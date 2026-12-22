"""Article mutations and version-bound approval; called under the store lock."""
import copy
import os
import re
from uuid import uuid4
from fastapi.responses import JSONResponse, Response
from .errors import ApiError, text
from .views import article_view, revoke_stale_approval, wordpress_publication
from backend.security.auth import account_matches, require_article_delete_owner
from ..agent.content import approve, approval_current, can_approve, content_hash, evidence_hash, invalidate, touch, now
from ..agent.retrieval import retrieve
from ..agent.workflow import log, word_count, SCHEMAS
from backend.contracts.llm_contracts import validate
from backend.core.fixtures import start
from backend.core.runtime import ACTIVE
from backend.api.web import markdown
from backend.domains.knowledge.research import real_sources
from ..agent.writer_contracts import prompt_set
from backend.contracts.llm_contracts import ProviderError
from ..domains.editorial.validators import validate_article
from ..agent.workflow import comparison_sources
from ..agent.article_text import blocks, locations
from ..agent.schemas import STR, STRINGS, obj
from ..agent.writer_contracts import META_DESCRIPTION, REF, validate_outline
from ..agent.writer import article_steps
from ..agent.events import begin_activity
from ..domains.authoring.ai_refresh import generate_refresh
from ..domains.authoring import (
    RefreshDomainError,
    apply_refresh_proposal,
    build_refresh_proposal,
    prepare_rewrite,
    reject_refresh_proposal,
    restore_revision,
)

DEFAULT_MAX_ACTIVE_ARTICLES = 5


def configured_max_active_articles() -> int:
    raw = os.environ.get('FOLIA_MAX_ACTIVE_ARTICLES', '').strip()
    if raw:
        try:
            return max(1, min(16, int(raw)))
        except ValueError:
            pass
    return DEFAULT_MAX_ACTIVE_ARTICLES


def _active_limit_message(limit: int) -> str:
    return f'Đã có {limit} bài đang xử lý.'


def passage_note(article, body):
    location, offset, selection = (body.get(key) for key in ('location', 'offset', 'selection'))
    note = text(body.get('note'), 'Nhận xét', 3, 1000)
    if not isinstance(location, str) or type(offset) is not int or offset < 0 or not isinstance(selection, str) or not 1 <= len(selection) <= 1200 or re.search(r'\[\d+\]', selection):
        raise ApiError(400, 'Hãy chọn văn bản trong một đoạn, ngoài dấu trích dẫn.')
    original = dict(blocks(article)).get(location, '')
    if original[offset:offset + len(selection)] != selection:
        raise ApiError(409, 'Đoạn chọn đã đổi. Hãy chọn lại trên phiên bản hiện tại.')
    return {'location': location, 'offset': offset, 'selection': selection, 'note': note}


def configured_article_model(article, client):
    model = article.get('model') or client.model
    return model if model in getattr(client, 'models', (model,)) else client.model


class ArticleAPI:
    def __init__(self, store, ai_client):
        self.store = store
        self.ai_client = ai_client

    def claim_preview(self, article_id, body):
        from ..domains.authoring.claim_edit import preview, target
        with self.store.lock:
            article = next((a for a in self.store.state['articles'] if a['id'] == article_id), None)
            if not article:
                raise ApiError(404, 'Không tìm thấy bài viết.')
            target(article, body)
            snapshot = copy.deepcopy(article)
        try:
            result = preview(snapshot, body, self.ai_client)
        except (ProviderError, ValueError, KeyError, TypeError):
            raise ApiError(502, 'Bé Gạo chưa tạo được bản sửa hợp lệ. Hãy thử lại.') from None
        with self.store.lock:
            article = next((a for a in self.store.state['articles'] if a['id'] == article_id), None)
            if not article or evidence_hash(article) != evidence_hash(snapshot):
                raise ApiError(409, 'Nguồn đã thay đổi trong lúc Bé Gạo sửa. Hãy thử lại.')
            target(article, body)
        return result

    def use_current_model(self, article):
        """Bind a new run to current configuration without rewriting prior traces/revisions."""
        previous = article.get('model')
        article['model'] = self.ai_client.model
        if previous and previous != article['model']:
            log(article, 'model-change', 'Lần chạy mới dùng model đang cấu hình.',
                previousModel=previous, model=article['model'])

    def refresh_ai(self, article_id, body, user):
        if not self.ai_client:
            raise ApiError(503, 'Cần cấu hình AI để tạo bản làm mới.')
        instruction = text(body.get('instruction'), 'Yêu cầu làm mới', 3, 2000)
        with self.store.lock:
            article = next((a for a in self.store.state['articles'] if a['id'] == article_id), None)
            if not article:
                raise ApiError(404, 'Không tìm thấy bài viết.')
            if article['status'] != 'published':
                raise ApiError(409, 'Chọn bài đã xuất bản để làm mới.')
            if body.get('contentVersion') != article.get('contentVersion') or body.get('contentHash') != content_hash(article):
                raise ApiError(409, 'Bài đã thay đổi, hãy tải lại trước khi làm mới.')
            snapshot = copy.deepcopy(article)
            brand = copy.deepcopy(self.store.state['brand'])
            from ..domains.authoring.refresh_sources import saved_selections, membership_hash
            selected_sources, source_urls = saved_selections(self.store, article, body)
            base_membership = membership_hash(article)
            from ..domains.knowledge.article_sources import sources_for_article
            research = retrieve(real_sources(sources_for_article(article, self.store.state)),
                                article['title'] + ' ' + instruction, brand=brand, top_k=16)
            sources = {s['id']: copy.deepcopy(s) for s in article.get('evidenceSources', [])}
            for source in research['sources']:
                full = next(s for s in sources_for_article(article, self.store.state) if s['id'] == source['id'])
                sources[source['id']] = copy.deepcopy(full)
            # Include source/evidence and prior proposal in the optimistic concurrency check.
            binding = copy.deepcopy(article.get('refreshProposal'))
        try:
            from ..domains.authoring.refresh_sources import fetch_sources
            added = list({s['id']: s for s in [*selected_sources, *fetch_sources(self.store, source_urls)]}.values())
            for source in added:
                sources[source['id']] = source
            proposal = generate_refresh(snapshot, list(sources.values()), brand, self.ai_client,
                                        scope=body.get('scope'), selected=body.get('locations'), instruction=instruction)
        except RefreshDomainError as error:
            raise ApiError(400, error.message) from None
        except ProviderError:
            raise ApiError(502, 'AI chưa tạo được đề xuất hợp lệ. Bài hiện tại được giữ lại để thử lại.') from None
        with self.store.lock:
            article = next((a for a in self.store.state['articles'] if a['id'] == article_id), None)
            if (not article or article['status'] != 'published'
                    or content_hash(article) != content_hash(snapshot)
                    or article.get('contentVersion') != snapshot.get('contentVersion')
                    or evidence_hash(article) != evidence_hash(snapshot)
                    or membership_hash(article) != base_membership
                    or self.store.state['brand'] != brand or article.get('refreshProposal') != binding):
                raise ApiError(409, 'Bài hoặc đề xuất đã thay đổi khi AI xử lý. Hãy tải lại và thử lại.')
            from ..domains.authoring.refresh_sources import permitted_sources
            saved_selections(self.store, article, body)
            if len(permitted_sources(self.store, added)) != len(added):
                raise ApiError(409, 'Quyền dùng nguồn đã đổi khi AI xử lý. Hãy thử lại.')
            proposal['requestedBy'] = user['username'] if user else 'local-editor'
            proposal['brandSnapshot'] = brand
            proposal['baseMembershipHash'] = base_membership
            proposal['selectedSavedSources'] = copy.deepcopy(body.get('savedSources', []))
            proposal['additionalSources'] = copy.deepcopy(added)
            article.update(refreshProposal=proposal, refreshState='proposal_pending')
            log(article, 'refresh-ai', 'AI đã tạo đề xuất làm mới để người dùng xem diff và xác nhận.')
            self.store.save()
            return article_view(article)

    def refresh(self, article, body, user=None):
        if article.get('status') != 'published':
            raise ApiError(409, 'Chỉ có thể làm mới bài đã xuất bản.')
        if 'edits' in body:
            proposal = article.get('refreshProposal')
            if not proposal or body.get('proposalId') != proposal['id']:
                raise ApiError(409, 'Hãy tải lại đề xuất trước khi gửi bản viết lại.')
            reason = text(body.get('reason'), 'Lý do sửa', 3, 1000)
            try:
                prepare_rewrite(article, proposal, body['edits'], reason)
            except RefreshDomainError as error:
                raise ApiError(409, error.message) from None
            log(article, 'refresh-rewrite', reason, actor=user['username'] if user else 'local-editor')
            self.store.save()
            return article_view(article)
        if body.get('contentVersion') is not None and body.get('contentVersion') != article.get('contentVersion'):
            raise ApiError(409, 'Phiên bản bài đã thay đổi; hãy tải lại trước khi phân tích.')
        if body.get('contentHash') is not None and body.get('contentHash') != (article.get('contentHash') or content_hash(article)):
            raise ApiError(409, 'Nội dung bài đã thay đổi; hãy tải lại trước khi phân tích.')
        max_age = body.get('maxAgeMonths', 12)
        if type(max_age) is not int or not 1 <= max_age <= 120:
            raise ApiError(400, 'maxAgeMonths phải là số nguyên từ 1 đến 120.')
        state = self.store.state
        from ..domains.knowledge.article_sources import sources_for_article
        library = real_sources(sources_for_article(article, state))
        query = f"{article.get('title', '')} {article.get('keyword', '')}".strip()
        research = retrieve(library, query, brand=state.get('brand'), top_k=16)
        source_map = {}
        for source in article.get('evidenceSources', []) + (research.get('sources') or []):
            if source.get('id'):
                source_map[source['id']] = source
        sources = list(source_map.values())
        try:
            proposal = build_refresh_proposal(
                article,
                sources,
                state.get('brand', {}),
                requested_prompts=body.get('targetPrompts', article.get('targetPrompts', [])),
                max_age_months=max_age,
            )
        except RefreshDomainError as error:
            raise ApiError(409, error.message) from None
        proposal['requestedBy'] = user['username'] if user else 'local-editor'
        article['refreshProposal'] = proposal
        article['refreshState'] = 'proposal_pending'
        begin_activity(article, 'Đã phân tích độ cũ, liên kết và độ lệch thương hiệu cho UC-08.')
        log(article, 'refresh-analysis', f"Đề xuất làm mới {proposal['decision']} đã sẵn sàng để duyệt.")
        self.store.save()
        return article_view(article, self.store.live_activity.get(article['id']))

    def refresh_decide(self, article, action, body, user=None):
        proposal = article.get('refreshProposal')
        if not proposal:
            raise ApiError(409, 'Bài chưa có đề xuất làm mới để xử lý.')
        if body.get('proposalId') != proposal.get('id'):
            raise ApiError(409, 'Đề xuất làm mới đã thay đổi; hãy tải lại bài.')
        actor = user['username'] if user else 'local-editor'
        try:
            if action == 'refresh-reject':
                reason = text(body.get('reason'), 'Lý do', 3, 1000)
                reject_refresh_proposal(proposal, actor=actor, reason=reason)
                article['refreshState'] = 'proposal_rejected'
                log(article, 'refresh-rejected', reason, 'warning', actor=actor)
            else:
                if set(body) != {'proposalId'}:
                    raise ApiError(400, 'Khi duyệt chỉ gửi mã đề xuất đã xem.')
                if proposal.get('brandSnapshot', self.store.state['brand']) != self.store.state['brand']:
                    raise ApiError(409, 'Hồ sơ thương hiệu đã đổi. Hãy tạo lại đề xuất.')
                from ..domains.authoring.refresh_sources import saved_selections, permitted_sources
                saved_selections(self.store, article, {'savedSources': proposal.get('selectedSavedSources', [])})
                added = proposal.get('additionalSources', [])
                if len(permitted_sources(self.store, added)) != len(added):
                    raise ApiError(409, 'Nguồn mới không còn được phép dùng. Hãy tạo lại đề xuất.')
                apply_refresh_proposal(article, proposal, actor=actor)
                if proposal.get('decision') != 'keep':
                    invalidate(article)
                    article['refreshState'] = 'applied_pending_review'
                    article['wordCount'] = word_count(article.get('content', []))
                    article['validationIssues'] = []
                    article['claims'] = []
                    article['score'] = None
                    begin_activity(article, 'Đã áp dụng đề xuất làm mới; bài đang chờ kiểm tra và duyệt lại.')
                    log(article, 'refresh-applied', 'Đã lưu phiên bản cũ và đưa bản làm mới về vòng kiểm duyệt.', 'warning', actor=actor)
                else:
                    article['refreshState'] = 'kept'
                    log(article, 'refresh-kept', 'Đã xác nhận bài hiện tại vẫn còn phù hợp.', 'info', actor=actor)
        except RefreshDomainError as error:
            raise ApiError(409, error.message) from None
        self.store.save()
        return article_view(article, self.store.live_activity.get(article['id']))

    def refresh_restore(self, article, body, user=None):
        if article.get('status') in ACTIVE:
            raise ApiError(409, 'Bài đang được xử lý; chưa thể khôi phục phiên bản.')
        revision_id = body.get('revisionId')
        if not isinstance(revision_id, str) or not revision_id:
            raise ApiError(400, 'Cần revisionId của phiên bản muốn khôi phục.')
        revision = self.store.n5.revision(revision_id)
        actor = user['username'] if user else 'local-editor'
        try:
            restore_revision(article, revision, actor=actor)
            invalidate(article)
            article.update(wordCount=word_count(article['content']), claims=[], review=None, score=None, validationIssues=[])
        except RefreshDomainError as error:
            raise ApiError(409, error.message) from None
        article['refreshProposal'] = None
        begin_activity(article, 'Đã khôi phục phiên bản cũ; bài đang chờ kiểm tra và duyệt lại.')
        log(article, 'refresh-restored', f'Khôi phục {revision_id} và lưu lại bản hiện tại.', 'warning', actor=actor)
        self.store.save()
        return article_view(article, self.store.live_activity.get(article['id']))

    def create(self, b, ai, user=None):
        article = self.prepare(b, ai, user)
        self.store.state['articles'].insert(0, article)
        self.store.save()
        return JSONResponse(article, status_code=201)

    def prepare(self, b, ai, user=None, *, article_id=None):
        store = self.store
        state = store.state
        ai_client = self.ai_client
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
        max_active = configured_max_active_articles()
        if sum((a['status'] in ACTIVE for a in state['articles'])) >= max_active:
            raise ApiError(409, _active_limit_message(max_active))
        a = {'id': article_id or str(uuid4()), 'title': title, 'requestedTopic': title, 'keyword': keyword, 'intent': intent, 'engine': engine, 'model': model, 'status': 'draft', 'score': None, 'content': [], 'excerpt': '', 'wordCount': 0, 'createdAt': now(), 'updatedAt': now(), 'author': 'Bạn', 'aiDisclosure': True, 'progress': 0, 'sourceIds': [], 'claims': [], 'trace': [], 'contentVersion': 0}
        try:
            a['targetPrompts'] = prompt_set(b.get('targetPrompts', [{'id': 'topic', 'text': title}]))
            for prompt in a['targetPrompts']:
                prompt['text'] = text(prompt['text'], 'Câu hỏi mục tiêu', 3, 300)
        except ProviderError as error:
            raise ApiError(400, str(error)) from None
        a['targetPromptsOrigin'] = 'selected' if 'targetPrompts' in b else 'topic'
        touch(a)
        if user:
            a['createdBy'] = user['username']
            a['author'] = user['username']
        a['researchMode'] = research_mode
        policy = b.get('webExpansionPolicy')
        if policy is not None and policy not in ('autonomous', 'ask'):
            raise ApiError(400, 'Chính sách mở rộng nguồn không hợp lệ.')
        if research_mode == 'web':
            a['webExpansionPolicy'] = policy or 'autonomous'
        elif policy:
            a['webExpansionPolicy'] = policy
        if b.get('run') is not False:
            ai_queue = getattr(store, 'ai_queue', None)
            if engine == 'ai' and ai_queue is not None:
                enforce_quota = (
                    os.environ.get('FOLIA_ENV', '').strip().lower() == 'production'
                    or os.environ.get('FOLIA_ENFORCE_AI_QUOTA', '').strip() == '1'
                )
                ai_queue.enqueue(
                    getattr(store, 'newsroom_id', 'default'),
                    a['id'],
                    actor=(user or {}).get('username', ''),
                    enforce_user_quota=enforce_quota,
                )
            start(a, state['brand'])
        else:
            log(a, 'draft', 'Lưu bản nháp.')
        return a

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
        max_active = configured_max_active_articles()
        if sum(a['status'] in ACTIVE for a in self.store.state['articles']) >= max_active:
            raise ApiError(409, _active_limit_message(max_active))

        kind = body.get('kind')
        model = configured_article_model(article, self.ai_client)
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
            article.update(status='writing', stageIndex=0, progress=45, runCallCount=0, model=model,
                           editorRevisionCount=2, saveAfterRevision=True, lastError=None, lastFailure=None, updatedAt=now())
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
            if recipient not in ('research', 'curator', 'outline', 'writer', 'check', 'editor', 'supervisor'):
                raise ApiError(400, 'Chọn một bé trong tòa soạn.')
            request = {'kind': kind, 'recipient': recipient, 'note': text(body.get('note'), 'Tin nhắn', 3, 1000)}
        elif kind == 'outline':
            if not article.get('outline'):
                raise ApiError(409, 'Bài chưa có dàn ý để sửa.')
            outline = body.get('outline')
            if isinstance(outline, dict):
                outline = {**outline, 'meta_description': text(
                    outline.get('meta_description'), 'Mô tả dàn ý',
                    META_DESCRIPTION['minLength'], META_DESCRIPTION['maxLength'],
                )}
            try:
                outline = validate_outline(outline, article.get('targetPrompts', article['outline']['target_prompts']))
            except (ValueError, TypeError, ProviderError) as error:
                raise ApiError(400, str(error)) from None
            if outline == article['outline']:
                raise ApiError(400, 'Dàn ý chưa thay đổi.')
            text(outline['title'], 'Tiêu đề dàn ý', 8, 180)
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
            article.update(editorialRequest=request, status='writing', runCallCount=0, model=model, lastError=None,
                           lastFailure=None, updatedAt=now())
            begin_activity(article, 'Đã nhận câu hỏi trong chat.')
            if body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient=request['recipient'])
            return
        invalidate(article)
        article.update(editorialRequest=request, status='writing', stageIndex=0, progress=45, model=model,
                       claims=[], score=None, review=None, validationIssues=[], runCallCount=0,
                       editorRevisionCount=2, revisionCount=1, saveAfterRevision=True,
                       lastError=None, lastFailure=None, updatedAt=now())
        if not article.get('brandSnapshot'):
            article['brandSnapshot'] = copy.deepcopy(self.store.state['brand'])
        if kind == 'chat':
            begin_activity(article, 'Đã nhận yêu cầu sửa bài trong chat.')
            if body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient='writer')
            log(article, 'writer-revision', 'Mình sẽ chỉnh và lưu bản thảo theo yêu cầu của bạn.', 'info')
        else:
            begin_activity(article, 'Đã nhận nhận xét biên tập.' if kind == 'comment' else 'Đã nhận dàn ý do biên tập viên chỉnh.')
            if kind == 'comment' and body.get('kind') != 'retry':
                log(article, 'editorial-chat', request['note'], actor=request['actor'], recipient=request.get('recipient', 'writer'),
                    selection=request['selection'])

    def delete(self, article_id, user):
        require_article_delete_owner(user)
        store = self.store
        if user['newsroomId'] != store.newsroom_id:
            raise ApiError(404, 'Không tìm thấy bài viết.')
        with store.lock:
            article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
            if article is None:
                raise ApiError(404, 'Không tìm thấy bài viết.')
            if article['status'] in ACTIVE or article_id in store.live_activity:
                raise ApiError(409, 'Dừng hoặc chờ bài xử lý xong trước khi xóa.')
            with store.atomic_change() as db:
                jobs = store.n5.jobs('wordpress', article_id, db=db)
                if any(job['state'] in {'awaiting_approval', 'queued', 'running', 'uncertain'} for job in jobs):
                    raise ApiError(409, 'Hủy, hoàn tất hoặc đối soát tác vụ WordPress của bài trước khi xóa.')
                from ..domains.editorial.content_calendar import mark_article_deleted
                mark_article_deleted(store.state, article)
                store.state['articles'].remove(article)
                store.n5.audit(user['username'], 'delete-article', 'deleted', db, articleId=article_id)
        return {'ok': True}

    def action(self, match, method, b, user=None):
        if method == 'DELETE' and not match[2]:
            return self.delete(match[1], user)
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
            revoked = stale(a)
            ai_queue = getattr(store, 'ai_queue', None)
            nr_scope = getattr(store, 'newsroom_id', 'default')
            live_act = store.live_activity.get(a['id'])
            if live_act is None and ai_queue is not None and a.get('status') in ACTIVE:
                live_act = ai_queue.get_live_activity(nr_scope, a['id'])
            result = view(a, live_act)
            if ai_queue is not None:
                q_pos = ai_queue.queue_positions(nr_scope).get(a['id'])
                if q_pos:
                    result = {**result, 'queuePosition': q_pos}
            published = wordpress_publication(a, store.n5.jobs('wordpress', a['id']), state['brand'])
            if published:
                result = {**result, 'wordpressPublication': published}
            if revoked:
                store.save()
            return result
        if method == 'GET' and action == 'export':
            return Response(markdown(a, newsroom_id=getattr(store, 'newsroom_id', None)), media_type='text/markdown', headers={'Content-Disposition': f"attachment; filename=\"folio-{a['id']}.md\""})
        if method == 'GET' and action == 'refresh-sources':
            from ..domains.authoring.refresh_sources import source_options
            return source_options(store, a)
        if method != 'POST':
            raise ApiError(405, 'Phương thức không hỗ trợ.')
        actor = user['username'] if user else 'local-editor'
        if action == 'archive':
            if a['status'] in ACTIVE or a['id'] in store.live_activity:
                raise ApiError(409, 'Dừng hoặc chờ bài xử lý xong trước khi lưu trữ.')
            if not a.get('archivedAt'):
                with store.atomic_change() as db:
                    a['archivedAt'] = now()
                    a['archivedBy'] = actor
                    log(a, 'archive', 'Đã chuyển bài viết vào kho lưu trữ.', actor=actor)
                    store.n5.audit(actor, 'archive-article', 'archived', db, articleId=a['id'])
            return view(a)
        if action == 'unarchive':
            if a.get('archivedAt'):
                with store.atomic_change() as db:
                    a.pop('archivedAt', None)
                    a.pop('archivedBy', None)
                    log(a, 'unarchive', 'Đã khôi phục bài viết khỏi kho lưu trữ.', actor=actor)
                    store.n5.audit(actor, 'unarchive-article', 'unarchived', db, articleId=a['id'])
            return view(a)
        if action == 'schedule':
            from ..domains.editorial.content_calendar import schedule_article
            from .routers.content_calendar import calendar_today
            result = schedule_article(
                store,
                a['id'],
                b,
                actor,
                ACTIVE,
                not_before=calendar_today(),
            )
            return {'article': view(result['article']), 'calendar': result['calendar']}
        if a.get('archivedAt'):
            raise ApiError(409, 'Bài viết đang trong kho lưu trữ. Hãy bỏ lưu trữ trước khi tiếp tục thao tác.')
        if (action in ('approve', 'reject', 'refresh-approve', 'refresh-reject') and user and user.get('newsroomId')
                and user.get('role') != 'owner' and account_matches(user, a.get('createdBy'))):
            raise ApiError(403, 'Không tự duyệt bài của chính mình.')
        if action == 'claim-save':
            from ..domains.authoring.claim_edit import save
            save(a, b)
            log(a, 'draft', 'Đã lưu câu chỉnh sửa. Cần kiểm chứng lại trước khi duyệt.')
            store.save()
            return view(a)
        if action == 'refresh':
            return self.refresh(a, b, user)
        if action == 'refresh-restore':
            return self.refresh_restore(a, b, user)
        if action in ('refresh-approve', 'refresh-reject'):
            return self.refresh_decide(a, action, b, user)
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
            if a['status'] != 'review' and not (a['status'] == 'published' and a.get('n5ApprovalId')):
                raise ApiError(409, 'Chỉ trả lại bài chờ duyệt.')
            reason = text(b.get('reason'), 'Lý do', 5, 1000)
            a.update(status='rejected', updatedAt=now(), rejectedBy=user['username'] if user else 'local-editor')
            a.pop('n5SubmissionId', None)
            a.pop('n5ApprovalId', None)
            a.update(approval=None, approvedAt=None)
            log(a, 'review', 'Yêu cầu sửa: ' + reason, 'warning')
        elif action == 'run':
            if 'researchDecision' in b:
                consent = a.get('researchConsent') or {}
                if (consent.get('status') != 'pending' or a['status'] != 'review'
                        or b.get('consentId') != consent.get('id')
                        or consent.get('contentHash') != content_hash(a)
                        or consent.get('evidenceHash') != evidence_hash(a)):
                    raise ApiError(409, 'Yêu cầu tìm bổ sung đã đổi. Hãy tải lại bài.')
                if b['researchDecision'] not in ('accept', 'decline'):
                    raise ApiError(400, 'Quyết định không hợp lệ.')
                consent.update(status='accepted' if b['researchDecision'] == 'accept' else 'declined',
                               decidedAt=now(), actor=user['username'] if user else 'local-editor')
                a.update(status='checking', stageIndex=1)
                begin_activity(a, 'Tiếp tục tìm nguồn.' if b['researchDecision'] == 'accept' else 'Tiếp tục rà soát để sửa bài theo nguồn hiện có.')
                store.save()
                return view(a)
            if (a.get('researchConsent') or {}).get('status') == 'pending':
                raise ApiError(409, 'Cần chọn tìm thêm trên web hoặc tiếp tục sửa với nguồn hiện có.')
            if b.get('stop') is True or b.get('stopResearch') is True:
                if b.get('stopResearch') is True and not b.get('stop') and (a['status'] != 'researching' or a.get('stageIndex', -1) >= 0):
                    raise ApiError(409, 'Chỉ dừng nghiên cứu đang chạy.')
                if a['status'] not in ACTIVE:
                    raise ApiError(409, 'Chỉ dừng bài đang xử lý.')
                stage = ('research' if a['status'] == 'researching'
                         else {0: 'writer', 1: 'fact-check', 2: 'editor'}.get(a.get('stageIndex', 0), 'workflow'))
                ai_queue = getattr(store, 'ai_queue', None)
                nr_id = getattr(store, 'newsroom_id', 'default')
                if ai_queue is not None:
                    ai_queue.cancel(nr_id, a['id'])
                    ai_queue.request_stop(nr_id, a['id'])
                if a['id'] in store.live_activity:
                    live = store.live_activity.get(a['id']) or {}
                    store.live_activity[a['id']] = {**live, 'stopRequested': True,
                        'message': 'Đang dừng theo yêu cầu sau thao tác hiện tại.'}
                    return view(a, store.live_activity[a['id']])
                a.update(status='failed', lastError='Đã dừng theo yêu cầu. Bạn có thể chọn Viết tiếp hoặc Viết lại.',
                         lastFailure={'stage': stage, 'code': 'user_stopped'}, updatedAt=now())
                store.save()
                return view(a)
            if a['status'] in ACTIVE or a['status'] == 'published':
                raise ApiError(409, 'Không thể chạy bài đang xử lý hoặc đã đăng.')
            if a.get('engine') == 'ai' and (not ai_client):
                raise ApiError(503, 'Chưa cấu hình AI.')
            if b.get('retryDomain'):
                if a['status'] in {'paused_by_budget', 'failed_budget'} and not a.get('domainRetryCheckpoint'):
                    raise ApiError(409, 'Bấm Chạy tiếp để hoàn thành giai đoạn đã tạm dừng trước.')
                url = text(b['retryDomain'], 'URL', 8, 2048)
                candidates = [entry['researchEvent'] for entry in a.get('trace', [])
                              if entry.get('researchEvent', {}).get('phase') == 'policy'
                              and entry['researchEvent'].get('url') == url]
                if not candidates or candidates[-1]['status'] not in {'pending', 'unavailable'}:
                    raise ApiError(409, 'Chỉ thử lại URL đã gặp lỗi tạm thời trong bài này.')
                from backend.domains.knowledge.discovery import DiscoveryService
                service = getattr(store, 'research_client', None)
                if service is None:
                    raise ApiError(503, 'Tìm kiếm web chưa khả dụng.')
                from backend.agent.run_budget import reserve, budget_stage
                class RetryClient:
                    def json(self, **request):
                        def reserve_attempt():
                            reserve(a, budget_stage('research', request.get('name', '')))
                        if callable(getattr(ai_client, 'with_budget', None)):
                            return ai_client.with_budget(reserve_attempt).json(**request)
                        reserve_attempt()
                        return ai_client.json(**request)
                a.setdefault('domainRetryCheckpoint', {'url': url, 'returnStatus': a['status']})
                try:
                    discovery = DiscoveryService(service.store, service, RetryClient())
                    result = discovery.assess(url, automatic=True)
                    decision = result.get('decision', {})
                    if result.get('reused') and decision.get('policyStatus') == 'allowlist' and decision.get('metadataStatus') in {'running', 'failed'}:
                        discovery.resume_metadata(decision)
                        result['decision'] = next(d for d in service.store.state['sourceDomains'] if d['domain'] == decision['domain'])
                except ProviderError as error:
                    if error.code != 'run_budget':
                        raise
                    a.update(status='paused_by_budget', lastError=str(error),
                             lastFailure={'stage': 'research', 'code': error.code})
                    store.save()
                    return view(a)
                attempt = result.get('assessment') or result['decision']
                approved = any(d['domain'] == attempt['domain'] and d['policyStatus'] == 'allowlist'
                               and not d.get('archivedAt') for d in service.store.state.get('sourceDomains', []))
                status = ('reused' if approved and result.get('reused') else 'allowed' if approved
                          else 'blocked' if attempt.get('outcome') == 'unsafe_url' or attempt.get('policyStatus') == 'blocklist'
                          else 'excluded' if attempt.get('outcome') == 'prohibited' or attempt.get('archivedAt') else 'unavailable')
                event = {**candidates[-1], 'status': status,
                         'message': attempt.get('reason') or 'Đã kiểm tra lại quyền truy cập.',
                         **{key: attempt.get(key) for key in ('organization', 'trustTier', 'categories')}}
                log(a, 'web-search', event['message'], 'research-step', researchEvent=event)
                a['status'] = a.pop('domainRetryCheckpoint')['returnStatus']
                store.save()
                return view(a)
            if b.get('resumeStage') is True or b.get('restartStage') is True:
                research_stopped = (a.get('engine') == 'ai' and a.get('stageIndex', -1) < 0
                                    and a['status'] in {'failed', 'review'})
                user_stopped = (a.get('engine') == 'ai' and a['status'] == 'failed'
                                and (a.get('lastFailure') or {}).get('code') == 'user_stopped')
                if a['status'] not in {'paused_by_budget', 'failed_budget'} and not research_stopped and not user_stopped:
                    raise ApiError(409, 'Chỉ tiếp tục giai đoạn đã dừng.')
                self.use_current_model(a)
                stage = a.get('budgetStage', 'research')
                ledger = a.setdefault('stageBudgets', {}).get(stage)
                from backend.agent.run_budget import STAGE_LIMITS, DEFAULT_RUN_CALLS, non_stage_calls, legacy_ceiling
                if ledger and (a.get('stageIndex', -1) < 0 or a.get('stageIndex') == 1):
                    if stage in STAGE_LIMITS:
                        ledger['limit'] += STAGE_LIMITS[stage]
                elif stage not in STAGE_LIMITS and non_stage_calls(a) >= legacy_ceiling(a):
                    a['maxRunCalls'] = non_stage_calls(a) + DEFAULT_RUN_CALLS
                if a.get('domainRetryCheckpoint'):
                    retry = a['domainRetryCheckpoint']
                    a.update(status=retry['returnStatus'], lastError=None, lastFailure=None)
                    return self.action(match, method, {'retryDomain': retry['url']}, user)
                if b.get('restartStage') is True:
                    if a.get('stageIndex', -1) < 0:
                        checkpoint = a.get('researchCheckpoint', {})
                        a['researchCheckpoint'] = ({key: checkpoint[key] for key in ('discovery', 'freeSearch') if key in checkpoint}
                                                   if stage == 'research' else {})
                        a.pop('researchAnswers', None)
                    elif a.get('stageIndex') == 0:
                        a.pop('writerCheckpoint', None)
                    elif a.get('stageIndex') == 1:
                        a.pop('verification', None)
                    elif a.get('stageIndex') == 2:
                        a.pop('editorReview', None)
                index = a.get('stageIndex', -1)
                a.update(status='researching' if index < 0 else 'writing' if index == 0 else 'checking',
                         lastError=None, lastFailure=None, updatedAt=now())
                log(a, 'resume', 'Tiếp tục xử lý từ điểm đã dừng.')
                store.save()
                return view(a)
            if b.get('resumeWriting') is True:
                if (a.get('engine') != 'ai' or a['status'] != 'failed' or a.get('stageIndex') != 0
                        or (a.get('lastFailure') or {}).get('stage') != 'writer'
                        or not a.get('outline') or not a.get('evidenceSources') or a.get('editorialRequest')):
                    raise ApiError(409, 'Bài hiện không thể tiếp tục viết từ dàn ý đã lưu.')
                self.use_current_model(a)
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
                a.update(researchMode=research_mode)
                policy = b.get('webExpansionPolicy')
                if policy is not None and policy not in ('autonomous', 'ask'):
                    raise ApiError(400, 'Chính sách mở rộng nguồn không hợp lệ.')
                if research_mode == 'web' and (a.get('researchConsent') or {}).get('status') != 'declined':
                    a['webExpansionPolicy'] = policy or a.get('webExpansionPolicy') or 'autonomous'
                elif policy:
                    a['webExpansionPolicy'] = policy
                self.use_current_model(a)
                ai_queue = getattr(store, 'ai_queue', None)
                if ai_queue is not None:
                    enforce_quota = (
                        os.environ.get('FOLIA_ENV', '').strip().lower() == 'production'
                        or os.environ.get('FOLIA_ENFORCE_AI_QUOTA', '').strip() == '1'
                    )
                    ai_queue.enqueue(
                        getattr(store, 'newsroom_id', 'default'),
                        a['id'],
                        actor=(user or {}).get('username', ''),
                        enforce_user_quota=enforce_quota,
                    )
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
            save_only = action == 'edit'
            if (not ai_client and not save_only) or a.get('engine') != 'ai' or a['status'] in ACTIVE or (a['status'] == 'published'):
                raise ApiError(409, 'Bài hiện không thể sửa/kiểm lại; cần AI đã cấu hình.')
            model = a.get('model') if save_only else configured_article_model(a, ai_client)
            switched_model = bool(a.get('model')) and model != a['model']
            if (action == 'recheck' and not switched_model and a['status'] == 'failed' and a.get('stageIndex') == 1
                    and (a.get('lastFailure') or {}).get('stage') in {'claim-extraction', 'fact-check'}
                    and (a.get('lastFailure') or {}).get('code') != 'stale_verification'
                    and a.get('content') and a.get('evidenceSources') and a.get('verification')):
                a.update(status='checking', model=model, runCallCount=0, editorRevisionCount=2,
                         lastError=None, lastFailure=None, updatedAt=now())
                begin_activity(a, 'Tiếp tục kiểm chứng bản thảo và nguồn đã lưu.')
                store.save()
                return view(a)
            if action == 'editor':
                if not a.get('writerContractVersion'):
                    raise ApiError(409, 'Bài dùng cấu trúc cũ. Chạy lại Writer để tạo bản thảo theo contract N4 trước khi chấm Editor.')
                if not a.get('content') or not a.get('evidenceSources'):
                    raise ApiError(409, 'Cần bản thảo và bằng chứng trước khi chấm Editor.')
                self.use_current_model(a)
                a.pop('editorReview', None)
                log(a, 'editor-resume', 'Tiếp tục biên tập bản thảo đã lưu, giữ kết quả kiểm chứng.',
                    previousRunCallCount=a.get('runCallCount', 0))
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
                        removed_ids = {m.get('sourceId') for m in a.get('articleSources', []) if m.get('removedAt')}
                        historical = {(ref['sourceId'], ref['chunkId'], ref['location']) for ref in a.get('citations', [])
                                      if ref['sourceId'] in removed_ids}
                        keys = [(ref['sourceId'], ref['chunkId'], ref['location']) for ref in metadata['citations']]
                        if any(location not in allowed or ((sid, cid) not in pairs and (sid, cid, location) not in historical)
                               for sid, cid, location in keys):
                            raise ValueError('Invalid citation')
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
                if not a['content']:
                    raise ApiError(409, 'Chưa có nội dung để kiểm lại.')
                removed = any(m.get('removedAt') for m in a.get('articleSources', []))
                if a.get('writerContractVersion') and not a.get('evidenceSources') and not removed:
                    raise ApiError(409, 'Chưa có nguồn để kiểm lại.')
                if switched_model:
                    # Recheck the saved draft against its original sources, without mixing model verdicts.
                    a.pop('editorialRequest', None)
                from ..domains.knowledge.article_sources import attached_sources, source_is_active, sources_for_article
                if a.get('evidenceSources') or removed:
                    # Keep historical marker numbers, but never use removed evidence for recheck.
                    allowed = source_is_active(a)
                    sources = copy.deepcopy(list(filter(allowed, a.get('evidenceSources', []))))
                    ids = list(a.get('sourceIds') or [s['id'] for s in sources])
                    active_ids = {s['id'] for s in sources}
                    for source in real_sources(attached_sources(a, state.get('sources', []))):
                        if allowed(source) and source['id'] not in active_ids:
                            sources.append(copy.deepcopy(source))
                            active_ids.add(source['id'])
                            if source['id'] not in ids:
                                ids.append(source['id'])
                    a.update(evidenceSources=sources, sourceIds=ids)
                    if not switched_model:
                        a['brandSnapshot'] = copy.deepcopy(state['brand'])
                else:
                    query = ' '.join([a['title'], a['keyword'], *[p['text'] for p in a.get('targetPrompts', [])]])
                    research = retrieve(real_sources(sources_for_article(a, state)), query, brand=state['brand'], top_k=16, max_sources=8)
                    a.update(evidenceSources=research['sources'], sourceIds=[s['id'] for s in research['sources']], researchResult=research, brandSnapshot=copy.deepcopy(state['brand']))
            from ..domains.editorial.verification_cache import remember as remember_verification
            remember_verification(a)
            invalidate(a)
            touch(a)
            a.pop('saveAfterRevision', None)
            if save_only:
                a.update(status='review', stageIndex=3, progress=100, claims=[], score=None,
                         review=None, validationIssues=[], lastError=None, lastFailure=None, updatedAt=now())
                log(a, 'draft', 'Đã lưu bản sửa của bạn.')
                store.save()
                return view(a)
            # An explicit check starts a new bounded session, retaining earlier reports.
            a['repairCitationBindings'] = bool(a.get('writerContractVersion'))
            # An explicit retry should reconsider unresolved claims even if nothing was edited.
            if 'verificationCache' in a:
                a['verificationCache'] = {uid: entry for uid, entry in a['verificationCache'].items()
                                          if all(c.get('checked') and c.get('verdict') == 'supported'
                                                 for c in entry['claims'])}
            (a.get('stageBudgets') or {}).pop('verification', None)
            a['factcheckHistoryStart'] = len(a.get('verificationHistory', []))
            if a.get('researchMode') == 'web' and (a.get('researchConsent') or {}).get('status') != 'declined':
                a.setdefault('webExpansionPolicy', 'autonomous')
            a.update(status='checking', stageIndex=1, progress=65, model=model, claims=[], score=None, review=None, validationIssues=[], revisionCount=1, runCallCount=0, lastError=None, lastFailure=None, updatedAt=now())
            a['editorRevisionCount'] = 2
            begin_activity(a, 'Đã nhận yêu cầu kiểm chứng lại.')
        else:
            raise ApiError(404, 'Hành động không tồn tại.')
        store.save()
        return view(a)
