"""Article mutations and version-bound approval; called under the store lock."""
import copy
from uuid import uuid4
from fastapi.responses import JSONResponse, Response
from .errors import ApiError, text
from .views import article_view, revoke_stale_approval
from ..agent.content import approve, approval_current, can_approve, invalidate, touch, now
from ..agent.retrieval import retrieve
from ..agent.workflow import log, word_count, SCHEMAS
from ..provider import validate
from ..store import start
from ..runtime import ACTIVE
from ..web import markdown
from ..research import real_sources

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
        keyword = text(b.get('keyword') or title, 'Từ khóa', 2, 120)
        engine = b.get('engine', 'ai' if ai_client else 'demo')
        model = b.get('model') or ai['model']
        intent = b.get('intent', 'informational')
        if engine not in ('ai', 'demo') or intent not in ('informational', 'navigational', 'commercial', 'transactional'):
            raise ApiError(400, 'Chế độ hoặc intent không hợp lệ.')
        if engine == 'ai' and (not ai_client):
            raise ApiError(503, 'Chưa cấu hình AI.')
        if engine == 'ai' and model not in ('solar-mini4', 'solar-pro4'):
            raise ApiError(400, 'Model không hỗ trợ.')
        research_mode = b.get('researchMode', 'web' if getattr(store, 'research_client', None) and store.research_client.status()['configured'] else 'library')
        if research_mode not in ('web', 'library'):
            raise ApiError(400, 'Chế độ nguồn không hợp lệ.')
        if engine == 'ai' and research_mode == 'web' and b.get('run') is not False and not (getattr(store, 'research_client', None) and store.research_client.status()['configured']):
            raise ApiError(503, 'Chưa có TAVILY_API_KEY. Thêm khóa rồi khởi động lại backend, hoặc chọn kho nguồn web đã lưu.')
        if sum((a['status'] in ACTIVE for a in state['articles'])) >= 5:
            raise ApiError(409, 'Đã có 5 bài đang xử lý.')
        a = {'id': str(uuid4()), 'title': title, 'keyword': keyword, 'intent': intent, 'engine': engine, 'model': model, 'status': 'draft', 'score': None, 'content': [], 'excerpt': '', 'wordCount': 0, 'createdAt': now(), 'updatedAt': now(), 'author': 'Bạn', 'aiDisclosure': True, 'progress': 0, 'sourceIds': [], 'claims': [], 'trace': [], 'contentVersion': 0}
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
            result = view(a)
            store.save()
            return result
        if method == 'GET' and action == 'export':
            return Response(markdown(a), media_type='text/markdown', headers={'Content-Disposition': f"attachment; filename=\"folio-{a['id']}.md\""})
        if method != 'POST':
            raise ApiError(405, 'Phương thức không hỗ trợ.')
        if action == 'approve':
            if a['status'] == 'published' and approval_current(a):
                return a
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
            start(a, state['brand'])
        elif action in ('edit', 'recheck'):
            if not ai_client or a.get('engine') != 'ai' or a['status'] in ACTIVE or (a['status'] == 'published'):
                raise ApiError(409, 'Bài hiện không thể sửa/kiểm lại; cần AI đã cấu hình.')
            if action == 'edit':
                sections = b.get('content')
                excerpt = b.get('excerpt', a['excerpt'])
                if isinstance(sections, list):
                    sections = [{**s, 'list': s.get('list') or [], 'table': s.get('table') or []} for s in sections if isinstance(s, dict)]
                try:
                    validate(SCHEMAS['normalized'], {'excerpt': excerpt, 'sections': sections}, 'Bản sửa')
                except ValueError:
                    raise ApiError(400, 'Cấu trúc bản thảo không hợp lệ.') from None
                title = text(b.get('title', a['title']), 'Tiêu đề', 8, 180)
                excerpt = text(excerpt, 'Mở bài', 1, 1200)
                a.setdefault('versions', []).append({**copy.deepcopy({k: a.get(k) for k in ('title', 'excerpt', 'content', 'claims', 'contentHash', 'contentVersion', 'verification', 'approval')}), 'at': now()})
                a.update(title=title, excerpt=excerpt, content=sections, wordCount=word_count(sections))
            else:
                if not a['content'] or not a.get('evidenceSources'):
                    raise ApiError(409, 'Chưa có nội dung/nguồn để kiểm lại.')
                research = retrieve(real_sources(state['sources']), a['title'] + ' ' + a['keyword'], brand=state['brand'], top_k=16)
                a.update(evidenceSources=research['sources'], sourceIds=[s['id'] for s in research['sources']], researchResult=research, brandSnapshot=copy.deepcopy(state['brand']))
            invalidate(a)
            touch(a)
            a.update(status='checking', stageIndex=1, progress=65, claims=[], score=None, review=None, validationIssues=[], revisionCount=1, runCallCount=0, lastError=None, lastFailure=None, updatedAt=now())
            log(a, action, 'Kiểm chứng lại phiên bản hiện tại.')
        else:
            raise ApiError(404, 'Hành động không tồn tại.')
        store.save()
        return a
