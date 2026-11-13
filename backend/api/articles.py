"""Article mutations and version-bound approval; called under the store lock."""
import copy
import re
from uuid import uuid4
from fastapi.responses import JSONResponse, Response
from .errors import ApiError, text
from .views import article_view, revoke_stale_approval
from ..auth import account_matches
from ..agent.content import approve, approval_current, can_approve, evidence_hash, invalidate, touch, now
from ..agent.retrieval import retrieve
from ..agent.workflow import log, word_count, SCHEMAS
from ..provider import validate
from ..store import start
from ..runtime import ACTIVE
from ..web import markdown
from ..research import real_sources
from ..agent.writer_contracts import prompt_set
from ..provider import ProviderError
from ..agent.validators import validate_article
from ..agent.workflow import comparison_sources
from ..agent.article_text import blocks, locations
from ..agent.schemas import STR, STRINGS, obj
from ..agent.writer_contracts import REF, validate_outline
from ..agent.writer import article_steps
from ..agent.events import begin_activity


def passage_note(article, body):
    location, offset, selection = (body.get(key) for key in ('location', 'offset', 'selection'))
    note = text(body.get('note'), 'Nhận xét', 3, 1000)
    if not isinstance(location, str) or type(offset) is not int or offset < 0 or not isinstance(selection, str) or not 1 <= len(selection) <= 1200 or re.search(r'\[\d+\]', selection):
        raise ApiError(400, 'Hãy chọn văn bản trong một đoạn, ngoài dấu trích dẫn.')
    original = dict(blocks(article)).get(location, '')
    if original[offset:offset + len(selection)] != selection:
        raise ApiError(409, 'Đoạn chọn đã đổi. Hãy chọn lại trên phiên bản hiện tại.')
    return {'location': location, 'offset': offset, 'selection': selection, 'note': note}


class ArticleAPI:
    def __init__(self, store, ai_client):
        self.store = store
        self.ai_client = ai_client

    def create(self, b, ai, user=None):
        store = self.store
        state = store.state
        ai_client = self.ai_client
        view = article_view
        stale = revoke_stale_approval
        title = text(b.get('title'), 'Chủ đề', 8, 180)
        keyword = text(b.get('keyword') or title[:120], 'Từ khóa', 2, 120)
        engine = b.get('engine', 'ai')
        model = b.get('model') or ai['model']
        intent = b.get('intent', 'informational')
        if engine not in ('ai', 'demo') or intent not in ('informational', 'navigational', 'commercial', 'transactional'):
            raise ApiError(400, 'Chế độ hoặc intent không hợp lệ.')
        if engine == 'ai' and not ai_client and b.get('run') is not False:
            raise ApiError(503, 'Chưa cấu hình AI.')
        if engine == 'ai' and ai_client and model not in ai['models']:
            raise ApiError(400, 'Model không hỗ trợ.')
        research_mode = b.get('researchMode', 'web' if getattr(store, 'research_client', None) and store.research_client.status()['configured'] else 'library')
        if research_mode not in ('web', 'library'):
            raise ApiError(400, 'Chế độ nguồn không hợp lệ.')
        if engine == 'ai' and b.get('run') is not False and research_mode == 'web' and not (
                getattr(store, 'research_client', None) and store.research_client.status()['configured']):
            raise ApiError(503, 'Tìm kiếm web chưa khả dụng. Hãy chọn kho nguồn đã lưu.')
        if sum((a['status'] in ACTIVE for a in state['articles'])) >= 5:
            raise ApiError(409, 'Đã có 5 bài đang xử lý.')
        a = {'id': str(uuid4()), 'title': title, 'requestedTopic': title, 'keyword': keyword, 'intent': intent, 'engine': engine, 'model': model, 'status': 'draft', 'score': None, 'content': [], 'excerpt': '', 'wordCount': 0, 'createdAt': now(), 'updatedAt': now(), 'author': 'Bạn', 'aiDisclosure': True, 'progress': 0, 'sourceIds': [], 'claims': [], 'trace': [], 'contentVersion': 0}
        try:
            a['targetPrompts'] = prompt_set(b.get('targetPrompts', [{'id': 'topic', 'text': title}]))
        except ProviderError as error:
            raise ApiError(400, str(error)) from None
        a['targetPromptsOrigin'] = 'selected' if 'targetPrompts' in b else 'topic'
        touch(a)
        if user:
            a['createdBy'] = user['username']
            a['author'] = user['username']
        a['researchMode'] = research_mode
        state['articles'].insert(0, a)
        if b.get('run') is not False:
            start(a, state['brand'])
        else:
            log(a, 'draft', 'Lưu bản nháp.')
        store.save()
        return JSONResponse(a, status_code=201)

    def queue_revision(self, article, body, user):
        if not self.ai_client or article.get('engine') != 'ai':
            raise ApiError(409, 'Cần bài viết bằng AI và dịch vụ AI sẵn sàng.')
        if article['status'] in ACTIVE or article['status'] == 'published':
            raise ApiError(409, 'Bài đang xử lý hoặc đã xuất bản.')
        if (type(body.get('contentVersion')) is not int
                or body['contentVersion'] != article.get('contentVersion')
                or body.get('contentHash') != article.get('contentHash')):
            raise ApiError(409, 'Phiên bản bài đã đổi. Hãy tải lại trước khi gửi.')
        if not any(not chunk.get('security', {}).get('suspicious')
                   for source in real_sources(article.get('evidenceSources', []))
                   for chunk in source.get('chunks', [])):
            raise ApiError(409, 'Cần nguồn web đã đối chiếu trước khi AI sửa bài.')
        if sum(a['status'] in ACTIVE for a in self.store.state['articles']) >= 5:
            raise ApiError(409, 'Đã có 5 bài đang xử lý.')

        kind = body.get('kind')
        if kind == 'feedback':
            report = article.get('editorReview') or {}
            verification = article.get('verification') or {}
            current_hash = article.get('contentHash')
            unverified = sum(c.get('checked') and c['verdict'] != 'supported' for c in article.get('claims', []))
            editor_needs_changes = report.get('contentHash') == current_hash and report.get('verdict') == 'revise'
            if (not article.get('outline') or not article.get('writerContractVersion')
                    or not verification.get('complete') or verification.get('contentHash') != current_hash
                    or verification.get('evidenceHash') != evidence_hash(article)
                    or not (unverified or editor_needs_changes)):
                raise ApiError(409, 'Cần góp ý kiểm chứng hoặc biên tập của bản hiện tại.')
            if editor_needs_changes:
                article['writerFeedback'] = copy.deepcopy(report)
            else:
                article.pop('writerFeedback', None)
            article.update(status='writing', stageIndex=0, progress=45, runCallCount=0,
                           editorRevisionCount=2, lastError=None, lastFailure=None, updatedAt=now())
            begin_activity(article, 'Đã giao Bé Gạo sửa các góp ý trên bản thảo.')
            log(article, 'writer-revision', 'Bé Gạo nhận các góp ý của bản thảo để chỉnh bài.', 'warning')
            return
        if kind == 'retry' and article.get('editorialRequest'):
            request = copy.deepcopy(article['editorialRequest'])
            kind = request['kind']
        elif kind == 'chat':
            if not article.get('outline') or not article.get('writerContractVersion') or not article.get('content'):
                raise ApiError(409, 'Cần có bản thảo trước khi nhắn Bé Gạo sửa bài.')
            recipient = body.get('recipient', 'writer')
            if recipient not in ('research', 'outline', 'writer', 'check', 'editor'):
                raise ApiError(400, 'Chọn một bé trong tòa soạn.')
            request = {'kind': kind, 'recipient': recipient, 'note': text(body.get('note'), 'Tin nhắn', 3, 1000)}
        elif kind == 'outline':
            if not article.get('outline'):
                raise ApiError(409, 'Bài chưa có dàn ý để sửa.')
            try:
                outline = validate_outline(body.get('outline'), article.get('targetPrompts', article['outline']['target_prompts']))
            except (ValueError, TypeError, ProviderError) as error:
                raise ApiError(400, str(error)) from None
            if outline == article['outline']:
                raise ApiError(400, 'Dàn ý chưa thay đổi.')
            text(outline['title'], 'Tiêu đề dàn ý', 8, 180)
            text(outline['meta_description'], 'Mô tả dàn ý', 1, 500)
            for section in outline['sections']:
                text(section['heading'], 'Tên đề mục', 1, 180)
            for item in outline['faq']:
                text(item['question'], 'Câu hỏi', 1, 180)
            request = {'kind': kind, 'outline': copy.deepcopy(outline)}
        elif kind == 'comment':
            recipient = body.get('recipient', 'writer')
            if recipient not in ('writer', 'check'):
                raise ApiError(400, 'Chọn Bé Gạo hoặc Bé Đậu.')
            request = {'kind': kind, 'recipient': recipient, **passage_note(article, body)}
        else:
            raise ApiError(400, 'Yêu cầu biên tập không hợp lệ.')

        request.update(actor=user['username'] if user else 'local-editor', at=now())
        if kind == 'chat' and request.get('recipient', 'writer') != 'writer':
            request.setdefault('returnStatus', article['status'])
            request.setdefault('returnProgress', article['progress'])
            request.setdefault('returnCallCount', article.get('runCallCount', 0))
            request.setdefault('returnError', article.get('lastError'))
            request.setdefault('returnFailure', article.get('lastFailure'))
            article.update(editorialRequest=request, status='writing', runCallCount=0, lastError=None,
                           lastFailure=None, updatedAt=now())
            begin_activity(article, 'Đã nhận câu hỏi trong chat.')
            if body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient=request['recipient'])
            return
        invalidate(article)
        article.update(editorialRequest=request, status='writing', stageIndex=0, progress=45,
                       claims=[], score=None, review=None, validationIssues=[], runCallCount=0,
                       editorRevisionCount=2, revisionCount=1, lastError=None, lastFailure=None, updatedAt=now())
        if not article.get('brandSnapshot'):
            article['brandSnapshot'] = copy.deepcopy(self.store.state['brand'])
        if kind == 'chat':
            begin_activity(article, 'Đã nhận yêu cầu sửa bài trong chat.')
            if body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient='writer')
            log(article, 'writer-revision', 'Mình sẽ chỉnh bản thảo theo yêu cầu rồi gửi Bé Đậu kiểm chứng.', 'info')
        else:
            begin_activity(article, 'Đã nhận nhận xét biên tập.' if kind == 'comment' else 'Đã nhận dàn ý do biên tập viên chỉnh.')
            if kind == 'comment' and body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient=request.get('recipient', 'writer'),
                    selection=request['selection'])

    def action(self, match, method, b, user=None):
        store = self.store
        state = store.state
        ai_client = self.ai_client
        view = article_view
        stale = revoke_stale_approval
        a = next((a for a in state['articles'] if a['id'] == match[1]), None)
        action = match[2]
        if not a:
            raise ApiError(404, 'Không tìm thấy bài viết.')
        if method == 'GET' and (not action):
            result = view(a, store.live_activity.get(a['id']))
            store.save()
            return result
        if method == 'GET' and action == 'export':
            return Response(markdown(a), media_type='text/markdown', headers={'Content-Disposition': f"attachment; filename=\"folio-{a['id']}.md\""})
        if method != 'POST':
            raise ApiError(405, 'Phương thức không hỗ trợ.')
        if (action in ('approve', 'reject') and user and user.get('newsroomId')
                and user.get('role') != 'owner' and account_matches(user, a.get('createdBy'))):
            raise ApiError(403, 'Không tự duyệt bài của chính mình.')
        if action == 'approve':
            if a['status'] == 'published' and approval_current(a):
                return view(a)
            stale(a)
            errors = can_approve(a)
            if errors:
                store.save()
                raise ApiError(409, ' '.join(errors))
            approve(a, user['username'] if user else 'local-editor')
            a.update(status='published', updatedAt=a['approvedAt'])
            log(a, 'publish-local', f"{user['username'] if user else 'Người duyệt'} duyệt bản local; không gọi WordPress.", 'approval')
        elif action == 'reject':
            if a['status'] != 'review':
                raise ApiError(409, 'Chỉ trả lại bài chờ duyệt.')
            reason = text(b.get('reason'), 'Lý do', 5, 1000)
            a.update(status='rejected', updatedAt=now(), rejectedBy=user['username'] if user else 'local-editor')
            a.pop('n5SubmissionId', None)
            a.pop('n5ApprovalId', None)
            log(a, 'review', 'Yêu cầu sửa: ' + reason, 'warning')
        elif action == 'run':
            if a['status'] in ACTIVE or a['status'] == 'published':
                raise ApiError(409, 'Không thể chạy bài đang xử lý hoặc đã đăng.')
            if a.get('engine') == 'ai' and (not ai_client):
                raise ApiError(503, 'Chưa cấu hình AI.')
            if b.get('resumeWriting') is True:
                if (a.get('engine') != 'ai' or a['status'] != 'failed' or a.get('stageIndex') != 0
                        or (a.get('lastFailure') or {}).get('stage') != 'writer'
                        or not a.get('outline') or not a.get('evidenceSources') or a.get('editorialRequest')):
                    raise ApiError(409, 'Bài hiện không thể tiếp tục viết từ dàn ý đã lưu.')
                a.update(status='writing', runCallCount=0, lastError=None, lastFailure=None, updatedAt=now())
                begin_activity(a, 'Tiếp tục viết từ dàn ý và nguồn đã lưu.')
                store.save()
                return view(a)
            if a.get('engine') == 'ai':
                research_mode = b.get('researchMode', a.get('researchMode', 'library'))
                if research_mode not in ('web', 'library'):
                    raise ApiError(400, 'Chế độ nguồn không hợp lệ.')
                if research_mode == 'web' and not (getattr(store, 'research_client', None) and store.research_client.status()['configured']):
                    raise ApiError(503, 'Tìm kiếm web chưa khả dụng. Hãy chọn kho nguồn đã lưu.')
                a.update(researchMode=research_mode, model=a.get('model') or ai_client.model)
            start(a, state['brand'])
        elif action == 'passage-note':
            if a['status'] in ACTIVE or b.get('contentHash') != a.get('contentHash'):
                raise ApiError(409, 'Phiên bản bài đang đổi. Hãy chọn lại đoạn.')
            passage = passage_note(a, b)
            log(a, 'editorial-chat', passage['note'], 'passage-note',
                actor=user['username'] if user else 'local-editor', selection=passage['selection'],
                location=passage['location'], offset=passage['offset'], contentHash=a.get('contentHash'))
        elif action == 'revise':
            self.queue_revision(a, b, user)
        elif action == 'validate':
            if a['status'] in ACTIVE or not a['content']:
                raise ApiError(409, 'Cần bản thảo đã dừng xử lý để kiểm tra.')
            result = validate_article(a, state['articles'], comparison_sources(a, state))
            a.update(writerValidation=result, validationIssues=[i['message'] for i in result['issues'] if i['severity'] == 'error'])
        elif action in ('edit', 'recheck', 'editor'):
            if action == 'editor' and b:
                raise ApiError(403, 'EditorReview chỉ do server tính, không nhận điểm hoặc verdict từ trình duyệt.')
            if not ai_client or a.get('engine') != 'ai' or a['status'] in ACTIVE or (a['status'] == 'published'):
                raise ApiError(409, 'Bài hiện không thể sửa/kiểm lại; cần AI đã cấu hình.')
            if (action == 'recheck' and a['status'] == 'failed' and a.get('stageIndex') == 1
                    and (a.get('lastFailure') or {}).get('stage') in {'claim-extraction', 'fact-check'}
                    and (a.get('lastFailure') or {}).get('code') != 'stale_verification'
                    and a.get('content') and a.get('evidenceSources') and a.get('verification')):
                a.update(status='checking', runCallCount=0, editorRevisionCount=2,
                         lastError=None, lastFailure=None, updatedAt=now())
                begin_activity(a, 'Tiếp tục kiểm chứng bản thảo và nguồn đã lưu.')
                store.save()
                return view(a)
            if action == 'editor':
                if not a.get('writerContractVersion'):
                    raise ApiError(409, 'Bài dùng cấu trúc cũ. Chạy lại Writer để tạo bản thảo theo contract N4 trước khi chấm Editor.')
                if not a.get('content') or not a.get('evidenceSources'):
                    raise ApiError(409, 'Cần bản thảo và bằng chứng trước khi chấm Editor.')
                a.pop('editorReview', None)
                a.update(stageIndex=2, status='checking', progress=90,
                         editorRevisionCount=2, runCallCount=0, lastError=None, lastFailure=None)
                begin_activity(a, 'Đã nhận yêu cầu đánh giá bản thảo.')
                store.save()
                return view(a)
            if action == 'edit':
                if a.get('writerContractVersion') and (type(b.get('contentVersion')) is not int or b['contentVersion'] != a.get('contentVersion')):
                    raise ApiError(409, 'Phiên bản bài đã đổi. Tải lại trước khi lưu.')
                sections = b.get('content')
                excerpt = b.get('excerpt', a['excerpt'])
                if isinstance(sections, list):
                    sections = [{**{k: s[k] for k in ('id', 'heading', 'level', 'format', 'targetPromptIds', 'paragraphs') if k in s},
                                 'list': s.get('list') or [], 'table': s.get('table') or []} for s in sections if isinstance(s, dict)]
                if not isinstance(sections, list) or not sections:
                    raise ApiError(400, 'Cần danh sách sections hợp lệ.')
                try:
                    normalized = [{k: s[k] for k in ('heading', 'paragraphs', 'list', 'table')} for s in sections]
                    schema = copy.deepcopy(SCHEMAS['normalized'])
                    if a.get('writerContractVersion'):
                        schema['properties']['sections']['maxItems'] = 33
                    validate(schema, {'excerpt': excerpt, 'sections': normalized}, 'Bản sửa')
                    if a.get('writerContractVersion'):
                        known = {p['id'] for p in a.get('targetPrompts', [])}
                        ids = [s.get('id') for s in sections]
                        if any(not isinstance(value, str) or not value for value in ids) or len(set(ids)) != len(ids):
                            raise ValueError('Invalid section ID')
                        if any(s.get('level') not in (2, 3) or not isinstance(s.get('targetPromptIds'), list)
                               or any(not isinstance(pid, str) or pid not in known for pid in s['targetPromptIds']) for s in sections):
                            raise ValueError('Invalid section metadata')
                        if any(s.get('format', 'paragraph') not in {'paragraph', 'list', 'steps', 'table'} for s in sections):
                            raise ValueError('Invalid section format')
                except (ValueError, KeyError, TypeError):
                    raise ApiError(400, 'Cấu trúc bản thảo không hợp lệ.') from None
                title = text(b.get('title', a['title']), 'Tiêu đề', 8, 180)
                excerpt = text(excerpt, 'Mở bài', 1, 1200)
                metadata = {}
                if a.get('writerContractVersion'):
                    metadata = {'metaDescription': b.get('metaDescription', a.get('metaDescription', '')),
                                'secondaryKeywords': b.get('secondaryKeywords', a.get('secondaryKeywords', [])),
                                'citations': b.get('citations', a.get('citations', []))}
                    try:
                        validate(obj({'metaDescription': {'type': 'string', 'maxLength': 500},
                                      'secondaryKeywords': STRINGS,
                                      'citations': {'type': 'array', 'maxItems': 500, 'items': obj({**REF['properties'], 'location': STR})}}), metadata)
                        allowed = locations({**a, 'content': sections})
                        pairs = {(s['id'], c['id']) for s in a.get('evidenceSources', []) for c in s.get('chunks', []) if not c.get('security', {}).get('suspicious')}
                        if any(ref['location'] not in allowed or (ref['sourceId'], ref['chunkId']) not in pairs for ref in metadata['citations']):
                            raise ValueError('Invalid citation')
                        keys = [(ref['sourceId'], ref['chunkId'], ref['location']) for ref in metadata['citations']]
                        if len(set(keys)) != len(keys):
                            raise ValueError('Duplicate citation')
                        metadata['secondaryKeywords'] = [value.strip() for value in metadata['secondaryKeywords'] if value.strip()]
                    except ValueError:
                        raise ApiError(400, 'Metadata hoặc citation chưa đúng source/chunk/vị trí hiện tại.') from None
                a.setdefault('versions', []).append({**copy.deepcopy({k: a.get(k) for k in ('title', 'excerpt', 'content', 'claims', 'contentHash', 'contentVersion', 'verification', 'approval')}), 'at': now()})
                faq_ids = {s.get('id') for s in a['content'] if any(f['question'] == s['heading'] for f in a.get('faq', []))}
                a.update(title=title, excerpt=excerpt, content=sections, wordCount=word_count(sections), **metadata)
                if user:
                    a['lastEditedBy'] = user['username']
                if a.get('writerContractVersion'):
                    a['faq'] = [{'question': s['heading'], 'answer': s['paragraphs'][0]} for s in sections if s.get('id') in faq_ids and s['paragraphs']]
                    a['steps'] = article_steps(sections)
                elif 'faq' in a:
                    a['faq'] = [f for f in a['faq'] if any(s['heading'] == f['question'] and f['answer'] in s['paragraphs'] for s in sections)]
            else:
                if not a['content'] or not a.get('evidenceSources'):
                    raise ApiError(409, 'Chưa có nội dung/nguồn để kiểm lại.')
                research = retrieve(real_sources(state['sources']), a['title'] + ' ' + a['keyword'], brand=state['brand'], top_k=16)
                a.update(evidenceSources=research['sources'], sourceIds=[s['id'] for s in research['sources']], researchResult=research, brandSnapshot=copy.deepcopy(state['brand']))
            invalidate(a)
            touch(a)
            a.update(status='checking', stageIndex=1, progress=65, claims=[], score=None, review=None, validationIssues=[], revisionCount=1, runCallCount=0, lastError=None, lastFailure=None, updatedAt=now())
            a['editorRevisionCount'] = 2
            begin_activity(a, 'Đã lưu bản sửa và gửi kiểm chứng.' if action == 'edit' else 'Đã nhận yêu cầu kiểm chứng lại.')
        else:
            raise ApiError(404, 'Hành động không tồn tại.')
        store.save()
        return view(a)
