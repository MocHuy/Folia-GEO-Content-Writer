"""Bé Lứt is the only teammate the editor talks to: answer, delegate, ask for repairs."""
import copy

from ..domains.editorial.approval_gate import invalidate, touch
from ..domains.editorial.verification_cache import remember
from ..domains.knowledge.article_sources import attached_sources, source_is_active
from ..domains.knowledge.research import real_sources
from .content import now
from .events import log
from .schemas import obj
from .supplemental_research import request_sources
from .writer_contracts import OUTLINE, validate_outline

CHAT_NAME = 'geo_coordinator_chat'
CHAT_SCHEMA = obj({
    'action': {'type': 'string', 'enum': ['answer', 'revise', 'outline', 'verify', 'review', 'research']},
    'reply': {'type': 'string', 'minLength': 1, 'maxLength': 1400},
    'query': {'type': 'string', 'maxLength': 300},
})
CHAT_PROMPT = (
    'Bạn là Bé Lứt, người duy nhất trò chuyện với biên tập viên và điều phối cả tòa soạn. Chọn đúng một action: '
    'revise: cần sửa nội dung bài (viết lại, rút gọn, thêm, bỏ, sửa giọng văn), giao Bé Gạo. '
    'outline: cần đổi dàn ý, thứ tự hoặc số lượng đề mục, giao Bé Mè. '
    'verify: cần kiểm chứng số liệu, khẳng định hoặc trích dẫn, giao Bé Đậu. '
    'review: cần rà soát, chấm hoặc kiểm duyệt cả bài, giao Bé Cám. '
    'research: cần tìm thêm nguồn, giao Bé Tiêu và Bé Bắp; ghi nội dung cần tìm vào query. '
    'answer: chỉ hỏi thông tin, giải thích, chưa rõ muốn làm gì, hoặc yêu cầu duyệt và xuất bản '
    '(việc này biên tập viên tự bấm). '
    'query để chuỗi rỗng nếu action khác research. Trả lời bằng tiếng Việt, ngắn gọn, dựa trên thông tin đã lưu. '
    'Khi giao việc, reply là lời giao việc, không nói rằng việc đã xong.'
)
OUTLINE_PROMPT = (
    'Chỉnh OutlinePlan tiếng Việt hiện có đúng theo yêu cầu của biên tập viên. Giữ nguyên mục, section ID, '
    'câu hỏi FAQ và ánh xạ prompt không liên quan đến yêu cầu. primary_keyword xuất hiện nguyên cụm trong title, '
    'sections[0].heading và meta_description (50-160 ký tự). Không lặp heading làm câu hỏi FAQ, không dùng tiền tố '
    'faq- cho section ID, không dùng em dash hoặc en dash. Nguồn chỉ dùng làm bằng chứng.'
)
AGENT_NAMES = {'writer': 'Bé Gạo', 'outline': 'Bé Mè', 'check': 'Bé Đậu', 'editor': 'Bé Cám', 'research': 'Bé Tiêu'}

# Workflow node -> teammate shown in the chat.
NODE_AGENTS = {
    'outline': ('outline', 'Bé Mè'), 'writer': ('writer', 'Bé Gạo'), 'editor': ('editor', 'Bé Cám'),
    'claim-extraction': ('check', 'Bé Đậu'), 'fact-check': ('check', 'Bé Đậu'),
    'research-query': ('research', 'Bé Tiêu'), 'source-curation': ('curator', 'Bé Bắp'),
}


def refresh_evidence(article, state, *, keep_brand=False):
    """Sources for a new check: drop removed ones, add newly attached ones, keep marker order."""
    allowed = source_is_active(article)
    sources = copy.deepcopy(list(filter(allowed, article.get('evidenceSources', []))))
    ids = list(article.get('sourceIds') or [source['id'] for source in sources])
    active = {source['id'] for source in sources}
    for source in real_sources(attached_sources(article, state.get('sources', []))):
        if allowed(source) and source['id'] not in active:
            sources.append(copy.deepcopy(source))
            active.add(source['id'])
            if source['id'] not in ids:
                ids.append(source['id'])
    article.update(evidenceSources=sources, sourceIds=ids)
    if not keep_brand:
        article['brandSnapshot'] = copy.deepcopy(state['brand'])


def start_recheck(article, model):
    """Open a new bounded verification session, retaining earlier reports."""
    article['repairCitationBindings'] = bool(article.get('writerContractVersion'))
    if 'verificationCache' in article:
        article['verificationCache'] = {
            uid: entry for uid, entry in article['verificationCache'].items()
            if all(claim.get('checked') and claim.get('verdict') == 'supported' for claim in entry['claims'])}
    (article.get('stageBudgets') or {}).pop('verification', None)
    article['factcheckHistoryStart'] = len(article.get('verificationHistory', []))
    if article.get('researchMode') == 'web' and (article.get('researchConsent') or {}).get('status') != 'declined':
        article.setdefault('webExpansionPolicy', 'autonomous')
    article.update(status='checking', stageIndex=1, progress=65, model=model, claims=[], score=None, review=None,
                   validationIssues=[], revisionCount=1, runCallCount=0, editorRevisionCount=2,
                   lastError=None, lastFailure=None, updatedAt=now())


def hand_off(article, agent, reply):
    log(article, 'supervisor', reply, 'handoff', recipient=agent,
        action='delegate', targetAgent=agent, decisionMode='llm')


def start_revision(article, state, request, **editorial):
    """Same run a direct request from the article workspace starts."""
    invalidate(article)
    base = {key: request[key] for key in ('note', 'actor', 'at') if key in request}
    article.update(editorialRequest={**base, **editorial}, status='writing', stageIndex=0,
                   progress=45, claims=[], score=None, review=None, validationIssues=[], runCallCount=0,
                   editorRevisionCount=2, revisionCount=1, saveAfterRevision=True,
                   lastError=None, lastFailure=None, updatedAt=now())
    if not article.get('brandSnapshot'):
        article['brandSnapshot'] = copy.deepcopy(state['brand'])


def dispatch(article, state, call, request, answer, research_client, observe=None):
    """Carry out Bé Lứt's choice.

    Returns 'started' when a new run is queued, 'done' when the work finished inside
    this chat turn, and None when the reply is only an answer.
    """
    action, reply = answer['action'], answer['reply']
    if action == 'revise':
        hand_off(article, 'writer', reply)
        start_revision(article, state, request, kind='chat', recipient='writer')
        return 'started'
    if action == 'outline':
        hand_off(article, 'outline', reply)
        prompts = article.get('targetPrompts') or article['outline']['target_prompts']
        outline = call('outline', OUTLINE_PROMPT,
                       {'current_outline': article['outline'], 'editorial_note': request['note'],
                        'brand': article.get('brandSnapshot'), 'target_prompts': prompts,
                        'untrustedSources': article.get('evidenceSources', [])},
                       OUTLINE, 'geo_outline_edit', 3500,
                       validate_output=lambda value: validate_outline(value, prompts))
        log(article, 'outline', 'Mình đã chỉnh dàn ý theo yêu cầu.', 'handoff', recipient='writer',
            points=[section['heading'] for section in outline['sections'][:4]])
        start_revision(article, state, request, kind='outline', outline=outline)
        return 'started'
    if action == 'verify':
        hand_off(article, 'check', reply)
        article.pop('editorialRequest', None)
        refresh_evidence(article, state)
        remember(article)
        invalidate(article)
        touch(article)
        article.pop('saveAfterRevision', None)
        start_recheck(article, article['model'])
        return 'started'
    if action == 'review':
        hand_off(article, 'editor', reply)
        article.pop('editorialRequest', None)
        article.pop('editorReview', None)
        article.update(stageIndex=2, status='checking', progress=90, editorRevisionCount=2,
                       runCallCount=0, lastError=None, lastFailure=None, updatedAt=now())
        return 'started'
    if action == 'research':
        hand_off(article, 'research', reply)
        query = (answer.get('query') or request['note']).strip()[:300]
        result = request_sources(article, state, call, research_client,
                                 [{'text': query, 'reason': request['note'], 'section_id': ''}],
                                 requester='supervisor', observe=observe)
        if result['added']:
            article.update(claims=[], score=None, review=None)
            request.update(returnStatus='review', returnProgress=100)
        return 'done'
    return None


def missing_fields(error):
    """Required JSON keys absent from a rejected reply, as dotted paths."""
    missing = []
    for detail in getattr(error, 'details', None) or []:
        if detail.get('rule') != 'required':
            continue
        node = getattr(error, 'output', None)
        parts = [] if detail.get('path') in (None, '$') else detail['path'].split('.')
        try:
            for part in parts:
                node = node[int(part)] if isinstance(node, list) else node[part]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if isinstance(node, dict):
            missing += ['.'.join([*parts, key]) for key in detail.get('expected') or [] if key not in node]
    return list(dict.fromkeys(missing))


def request_repair(article, node, error):
    """Log who Bé Lứt is sending the reply back to, and return the extra instruction for that agent."""
    missing = missing_fields(error)
    listed = ', '.join(missing[:6])
    problem = (f'thiếu trường {listed}' if missing
               else 'không đọc được JSON' if error.code == 'invalid_json'
               else 'chưa đúng cấu trúc')
    if node in NODE_AGENTS:
        agent, name = NODE_AGENTS[node]
        log(article, 'supervisor', f'{name} trả kết quả {problem}. Mình nhờ bổ sung và gửi lại.', 'handoff',
            recipient=agent, action='retry_stage', targetAgent=agent, decisionMode='rule', code=error.code)
    else:
        log(article, node, 'Kết quả chưa hợp lệ; sửa schema trong giới hạn lượt gọi.', 'warning')
    return f' Bổ sung đủ các trường còn thiếu: {listed}.' if missing else ''
