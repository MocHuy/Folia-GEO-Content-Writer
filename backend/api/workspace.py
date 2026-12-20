"""Workspace/configuration endpoints and the stable local API dispatcher."""
import copy
import re
from fastapi.responses import JSONResponse
from .articles import ArticleAPI
from .errors import ApiError, text
from .views import article_progress_view, article_summary_view, article_view, source_summary_view, wordpress_publication
from .measurements import measure_keywords
from ..agent.content import invalidate
from ..agent.retrieval import corpus, digest
from ..agent.workflow import log
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.research import upsert_sources
from backend.domains.newsroom.scope import newsroom_id, scoped_sources, scoped_source, assign_source

def parse_brand_fields(brand):
    fields = {
        "name": ("Tên thương hiệu", 2, 80),
        "description": ("Giới thiệu thương hiệu", 10, 2000),
        "audience": ("Độc giả mục tiêu", 5, 1000),
        "voice": ("Giọng văn", 5, 1000),
        "tagline": ("Thông điệp thương hiệu", 0, 160),
        "forbidden": ("Từ và khẳng định không sử dụng", 0, 500),
    }
    return {
        key: text(brand.get(key, ""), label, minimum, maximum)
        for key, (label, minimum, maximum) in fields.items()
    }

class WorkspaceAPI:
    def __init__(self, store, ai_client, research_client=None, n5=None, brand_profiles=None):
        self.store = store
        self.ai_client = ai_client
        self.research_client = research_client
        self.articles = ArticleAPI(store, ai_client)
        self.n5 = n5
        self.brand_profiles = brand_profiles

    def dispatch(self, path, method, b, user=None):
        result = self._dispatch(path, method, b, user)
        if path == 'brand' and method == 'PUT' and isinstance(result, dict):
            from ..domains.knowledge.website_collection import collect_after_save
            return {**result, 'websiteCrawl': collect_after_save(self.store, self.research_client)}
        return result

    def _dispatch(self, path, method, b, user=None):
        if self.brand_profiles and self.brand_profiles.handles(path):
            return self.brand_profiles.dispatch(path, method, b, user)
        if self.n5 and self.n5.handles(path):
            return self.n5.dispatch(path, method, b, user)
        store = self.store
        state = store.state
        ai_client = self.ai_client
        view = article_view
        if path.startswith('research/manage/'):
            from ..domains.knowledge.source_management import SourceManagement
            action = path.rsplit('/', 1)[-1]
            if method == 'GET' and action not in ('list', 'stats', 'detail', 'impact'):
                raise ApiError(405, 'Thay đổi dữ liệu cần dùng POST.')
            try:
                return SourceManagement(store, self.research_client, ai_client).dispatch(action, b, user)
            except ProviderError as error:
                raise ApiError(502, str(error)) from None
        if path.startswith('research/discovery'):
            from ..domains.knowledge.discovery import DiscoveryService
            service = DiscoveryService(store, self.research_client, ai_client)
            try:
                if path == 'research/discovery' and method == 'GET':
                    return service.view()
                if path == 'research/discovery/search' and method == 'POST':
                    return service.search(b.get('query'))
                if path == 'research/discovery/assess' and method == 'POST':
                    return service.assess(b.get('url'), b.get('reassess') is True, b.get('termsUrl'))
                if path == 'research/discovery/decide' and method == 'POST':
                    return service.decide(b, user)
            except ProviderError as error:
                raise ApiError(502, str(error)) from None
            raise ApiError(405, 'Thao tác khám phá nguồn không hợp lệ.')
        if path == 'research/ingest' and method == 'POST':
            from ..domains.knowledge.article_sources import ingest
            try:
                return ingest(store, self.research_client, b, user)
            except ProviderError as error:
                raise ApiError(400, str(error)) from None
        if path == 'research/policy':
            if not self.research_client:
                raise ApiError(503, 'Chưa cấu hình nghiên cứu.')
            if method == 'GET':
                return self.research_client.status()
            raise ApiError(409, 'Dùng Source Discovery để đánh giá và xét duyệt domain.')
        # Network requests must not hold the workspace lock or block polling.
        if method == 'POST' and re.fullmatch(r'articles/[^/]+/refresh', path) and b.get('mode') == 'ai':
            return self.articles.refresh_ai(path.split('/')[1], b, user)
        if method == 'POST' and re.fullmatch(r'articles/[^/]+/claim-preview', path):
            return self.articles.claim_preview(path.split('/')[1], b)
        if method == 'POST' and path == 'research/website':
            from backend.domains.knowledge.website_collection import collect_website
            return collect_website(store, self.research_client)
        if method == 'POST' and path in {'research/search', 'research/fetch', 'research/answers', 'research/query-and-answer'}:
            if not self.research_client:
                raise ApiError(503, 'Chưa cấu hình công cụ nghiên cứu web.')
            target_article = None
            brand_only = b.get('sourceKind') == 'brand_material'
            if not (path == 'research/search' and b.get('preview')):
                if b.get('articleId'):
                    from ..domains.knowledge.source_management import SourceManagement
                    target_article = SourceManagement(store).article(b['articleId'], user, True)
                    if target_article.get('status') == 'published':
                        raise ApiError(409, 'Mở lại bài trước khi thay đổi nguồn.')
                elif not (path == 'research/fetch' and brand_only):
                    raise ApiError(400, 'Chọn bài viết trước khi đọc và lưu nguồn. Chỉ tài liệu thương hiệu được dùng chung.')
                if brand_only:
                    from ..domains.knowledge.source_scope import is_brand_material
                    if not is_brand_material({'origin': 'web', 'originalUrl': b.get('url')}, state['brand']):
                        raise ApiError(400, 'URL phải thuộc website trong hồ sơ thương hiệu để lưu dùng chung.')
            try:
                if path == 'research/search':
                    from backend.domains.knowledge.research import ResearchService
                    query = text(b.get('query'), 'Từ khóa', 3, 300)
                    if 'preview' in b and type(b['preview']) is not bool:
                        raise ApiError(400, 'preview phải là boolean.')
                    if b.get('preview'):
                        from backend.domains.knowledge.search_context import plan_search
                        depth = b.get('depth', 'auto')
                        if depth not in ('auto', 'overview', 'specialist'):
                            raise ApiError(400, 'Độ chuyên sâu không hợp lệ.')
                        with store.lock:
                            brand = copy.deepcopy(state['brand'])
                            from ..domains.knowledge.source_scope import shared_brand_sources
                            from ..domains.knowledge.article_sources import sources_for_article
                            if b.get('articleId'):
                                from ..domains.knowledge.source_management import SourceManagement
                                article = SourceManagement(store).article(b['articleId'])
                                library = sources_for_article(article, state)
                            else:
                                library = shared_brand_sources(state)
                        library = [s for s in library if s.get('origin') in {'web', 'brand-profile'}]
                        library, _ = self.research_client.eligible_sources(library)
                        plan = plan_search(query, brand, library, ai_client, depth)
                        if not self.research_client.status()['configured']:
                            return {**plan, 'candidates': [], 'webUnavailable': True}
                        return {**self.research_client.search(plan['query'], fetch_pages=False), **plan}
                    from ..domains.knowledge.article_sources import source_is_active
                    result = (self.research_client.search_topic(query, source_filter=source_is_active(target_article))
                              if isinstance(self.research_client, ResearchService) else self.research_client.search(query))
                    sources = result['sources']
                elif path == 'research/fetch':
                    if 'refresh' in b and type(b['refresh']) is not bool:
                        raise ApiError(400, 'refresh phải là boolean.')
                    result = self.research_client.fetch(text(b.get('url'), 'URL', 8, 2000), **({'refresh': True} if b.get('refresh') else {}))
                    sources = [result['source']]
                    if brand_only:
                        from ..domains.knowledge.source_scope import is_brand_material
                        if not is_brand_material(sources[0], state['brand']):
                            raise ApiError(400, 'Trang đích không thuộc website thương hiệu.')
                        sources = [{**s, 'sourceKind': 'brand_material'} for s in sources]
                else:
                    target_article = next((a for a in state['articles'] if a['id'] == b.get('articleId')), None)
                    if target_article is None:
                        raise ApiError(400, 'Chọn bài để lưu phạm vi tri thức và câu trả lời nghiên cứu.')
                    from backend.core.runtime import ACTIVE
                    if target_article.get('status') in ACTIVE or target_article.get('status') == 'published':
                        raise ApiError(409, 'Bài đang xử lý hoặc đã xuất bản; chưa thể thay đổi nguồn.')
                    writer = target_article.get('assignment', {}).get('writer')
                    if writer and writer != (user or {}).get('username') and (user or {}).get('newsroomRole', (user or {}).get('role')) not in ('owner', 'editor_in_chief'):
                        raise ApiError(403, 'Bạn không được giao sửa bài này.')
                    topic = str(b.get('topic') or '').strip()
                    prompts = b.get('prompts') or b.get('targetPrompts') or ()
                    questions = b.get('questions') or []
                    if isinstance(questions, str):
                        questions = [questions]
                    if not questions and topic:
                        questions = [topic]
                    if not questions:
                        raise ApiError(400, 'Cần ít nhất một câu hỏi nghiên cứu.')
                    urls = b.get('urls') or []
                    if urls:
                        sources = []
                        for u in urls:
                            fetched = self.research_client.fetch(u)['source']
                            sources.append(fetched)
                        result = {'sources': sources, 'discoveryMode': 'direct-url-fetch'}
                    elif topic:
                        from ..domains.knowledge.article_sources import source_is_active
                        result = self.research_client.search_topic(topic, [*prompts, *questions],
                                                                   source_filter=source_is_active(target_article))
                        sources = result['sources']
                    else:
                        raise ApiError(400, 'Cần chủ đề (topic) hoặc danh sách URLs.')
            except ProviderError as error:
                raise ApiError(503 if error.code == 'search_unconfigured' else 502, str(error)) from None
            scope = newsroom_id(getattr(store, 'newsroom_id', b.get('newsroomId', 'default')))
            sources = [assign_source(source, scope) for source in sources]
            with store.lock:
                if target_article is not None:
                    from ..domains.knowledge.article_sources import attach
                    from backend.core.runtime import ACTIVE
                    if target_article.get('status') in ACTIVE or target_article.get('status') == 'published':
                        raise ApiError(409, 'Bài đã thay đổi trong lúc tải nguồn. Hãy thử lại.')
                    if not any(a is target_article for a in state['articles']):
                        raise ApiError(409, 'Bài đã thay đổi trong lúc tải nguồn. Hãy thử lại.')
                    if path == 'research/search' or (path in {'research/answers', 'research/query-and-answer'} and not urls):
                        from ..domains.knowledge.article_sources import source_is_active
                        sources = list(filter(source_is_active(target_article), sources))
                upsert_sources(state, sources)
                if target_article is not None:
                    for source in sources:
                        attach(target_article, source, kind='brand_material' if brand_only else 'external_source')
                    invalidate(target_article)
                store.save()
                persisted = {source['id']: source for source in state['sources']}
                sources = [{**persisted[source['id']], **source} for source in sources]
            if path in {'research/answers', 'research/query-and-answer'}:
                from ..domains.knowledge.article_sources import attached_sources
                sources = attached_sources(target_article, state['sources'])
                sources, _ = self.research_client.eligible_sources(sources)
                if not ai_client:
                    raise ApiError(503, 'Chưa cấu hình AI client để trả lời câu hỏi trích dẫn.')
                from backend.domains.knowledge.research_answers import answer_question
                from backend.domains.knowledge.source_audit import validate_web_corpus
                audit = validate_web_corpus(sources, allowed_domains=self.research_client.domains)
                if not audit.valid:
                    raise ApiError(400, f'Kho nguồn không vượt qua validator ({"; ".join(audit.errors[:3])}).')
                answers = []
                for q in questions:
                    try:
                        ans = answer_question(q, sources, self.research_client.domains, ai_client,
                                              retriever=getattr(self.research_client, 'retrieve', None), source_repo=store.source_repo)
                    except ProviderError as error:
                        raise ApiError(502, str(error)) from None
                    answers.append({'question': q, **ans})
                return {
                    'ok': True,
                    'topic': topic,
                    'questions': questions,
                    'answers': answers,
                    'sources': sources,
                    'audit': audit.to_dict(),
                    'retrievalMethod': answers[0].get('retrievalMethod') if answers else None,
                    'searchTrace': result.get('trace', []),
                    'coverage': result.get('coverage', 'unassessed'),
                    'missingQuestions': result.get('missingQuestions', []),
                    'discoveryStatus': result.get('discoveryStatus', 'complete'),
                }
            if path == 'research/search':
                result['sources'] = sources
            else:
                result['source'] = sources[0]
            return result
        if getattr(store, 'managed_schema', False):
            store.sync_if_stale()
        with store.lock:
            ai = {'configured': bool(ai_client), 'provider': getattr(ai_client, 'provider', None), 'model': getattr(ai_client, 'model', None),
                  'models': list(getattr(ai_client, 'models', [ai_client.model])) if ai_client else []}
            ai_queue = getattr(store, 'ai_queue', None)
            nr_scope = getattr(store, 'newsroom_id', 'default')
            if path == 'health' and method == 'GET':
                return {'ok': True, 'mode': 'ai-enabled' if ai_client else 'demo', 'provider': ai['provider'] or 'local-fixtures', 'ai': ai, 'research': self.research_client.status() if self.research_client else None}
            if path == 'workspace' and method == 'GET':
                from ..domains.knowledge.source_scope import shared_brand_sources, article_source_count
                summary_mode = b.get('view') == 'summary'
                result = {key: value for key, value in state.items() if key not in {'contentCalendars', 'brandMemory'}}
                wordpress_jobs = {}
                for job in store.n5.jobs('wordpress'):
                    wordpress_jobs.setdefault((job.get('payload') or {}).get('articleId'), []).append(job)
                q_positions = ai_queue.queue_positions(nr_scope) if ai_queue is not None else {}
                view_fn = article_summary_view if summary_mode else view
                articles = []
                for a in state['articles']:
                    live_act = store.live_activity.get(a['id'])
                    if live_act is None and ai_queue is not None and a.get('status') in {'researching', 'writing', 'checking'}:
                        live_act = ai_queue.get_live_activity(nr_scope, a['id'])
                    item = view_fn(a, live_act)
                    if a['id'] in q_positions:
                        item = {**item, 'queuePosition': q_positions[a['id']]}
                    published = wordpress_publication(a, wordpress_jobs.get(a['id']), state['brand'])
                    articles.append({**item, 'wordpressPublication': published} if published else item)
                shared_sources = shared_brand_sources(state)
                if summary_mode:
                    shared_sources = [source_summary_view(s) for s in shared_sources]
                result.update(articles=articles,
                              sources=shared_sources, sourceMembershipCount=article_source_count(state),
                              mode='ai-enabled' if ai_client else 'demo', ai=ai,
                              research=self.research_client.status() if self.research_client else None)
                if summary_mode:
                    result['view'] = 'summary'
                if user and user.get('newsroomId'):
                    result['membership'] = {'id': user['newsroomId'], 'role': user.get('newsroomRole', user['role']),
                                            'canPublish': user.get('canPublish', False)}
                return result
            if path == 'articles' and method == 'GET':
                limit = max(1, min(200, int(b.get('limit') or 50)))
                offset = max(0, int(b.get('offset') or 0))
                status_filter = str(b.get('status') or '').strip()
                q_filter = str(b.get('q') or '').strip().lower()
                wordpress_jobs = {}
                for job in store.n5.jobs('wordpress'):
                    wordpress_jobs.setdefault((job.get('payload') or {}).get('articleId'), []).append(job)
                items = list(state['articles'])
                if status_filter:
                    items = [a for a in items if a.get('status') == status_filter]
                if q_filter:
                    items = [
                        a for a in items
                        if q_filter in (a.get('title') or '').lower() or q_filter in (a.get('keyword') or '').lower()
                    ]
                total = len(items)
                page_items = items[offset : offset + limit]
                projected = []
                for a in page_items:
                    item = article_summary_view(a, store.live_activity.get(a['id']))
                    published = wordpress_publication(a, wordpress_jobs.get(a['id']), state['brand'])
                    projected.append({**item, 'wordpressPublication': published} if published else item)
                return {'items': projected, 'total': total, 'limit': limit, 'offset': offset}
            if path == 'ai/test' and method == 'POST':
                if not ai_client:
                    raise ApiError(503, 'Chưa cấu hình AI.')
                target_client = ai_client
                requested_model = b.get('model')
                if requested_model:
                    if requested_model not in getattr(ai_client, 'models', []):
                        raise ApiError(400, f"Model '{requested_model}' không được hỗ trợ.")
                    try:
                        target_client = ai_client.for_model(requested_model)
                    except Exception as exc:
                        raise ApiError(400, f"Không thể chọn model '{requested_model}': {exc}") from None
                try:
                    r = target_client.json(system='Trả JSON xác nhận kết nối.', user='Xác nhận Folio.', schema={'type': 'object', 'properties': {'message': {'type': 'string'}}, 'required': ['message'], 'additionalProperties': False}, name='folio_probe', maxTokens=100)
                except ProviderError as error:
                    raise ApiError(502, str(error)) from None
                except Exception:
                    raise ApiError(502, 'Không kiểm tra được kết nối provider.') from None
                return {'ok': True, 'provider': getattr(target_client, 'provider_label', ai['provider']), 'model': r['model'], 'message': r['data']['message'], 'usage': r['usage']}
            if path == 'brand' and method == 'PUT':
                if state.get('brandProfileRef'):
                    raise ApiError(409, 'Brand đang dùng hồ sơ versioned; hãy lưu/kích hoạt phiên bản BrandProfile mới.')
                current = state['brand']
                if 'expectedBrandHash' in b and b['expectedBrandHash'] != digest(current):
                    raise ApiError(409, 'Hồ sơ tòa soạn đã đổi. Hãy tải lại trước khi lưu.')
                brand = copy.deepcopy(current)
                brand.update(parse_brand_fields(b))
                if 'website' in b:
                    from backend.domains.newsroom.service import newsroom_website
                    brand['website'] = newsroom_website(b['website'])
                if brand['forbidden'] != current.get('forbidden', ''):
                    brand.pop('forbiddenTerms', None)
                state['brand'] = brand
                state['sources'] = corpus(state['sources'], brand)
                from ..domains.knowledge.brand_knowledge import sync_brand_knowledge
                sync_brand_knowledge(state, getattr(store, 'newsroom_id', 'default'))
                for a in state['articles']:
                    invalidate(a)
                    if a['status'] == 'published':
                        a['status'] = 'review'
                    for c in a['claims']:
                        c.update(checked=False, verdict='unverifiable', sourceId=None, quote='', evidenceIds=[], evidence=[])
                    log(a, 'brand-change', 'Brand đổi; báo cáo và duyệt cũ mất hiệu lực.', 'warning')
                store.save()
                if 'expectedBrandHash' in b:
                    return {'brand': brand, 'brandHash': digest(brand)}
                return brand
            if path == 'articles' and method == 'POST':
                return self.articles.create(b, ai, user)
            match = re.fullmatch('articles/([^/]+)(?:/(progress|run|edit|revise|editor|validate|approve|reject|export|refresh|refresh-sources|refresh-approve|refresh-reject|refresh-restore|passage-note|claim-preview|claim-save|recheck))?', path)
            if match:
                if match[2] == 'progress' and method == 'GET':
                    target = next((a for a in state['articles'] if a['id'] == match[1]), None)
                    if not target:
                        raise ApiError(404, 'Không tìm thấy bài viết.')
                    known_ver = b.get('contentVersion')
                    if isinstance(known_ver, str) and known_ver.isdigit():
                        known_ver = int(known_ver)
                    elif not isinstance(known_ver, int):
                        known_ver = None
                    live_act = store.live_activity.get(target['id'])
                    if live_act is None and ai_queue is not None and target.get('status') in {'researching', 'writing', 'checking'}:
                        live_act = ai_queue.get_live_activity(nr_scope, target['id'])
                    q_pos = (ai_queue.queue_positions(nr_scope).get(target['id']) if ai_queue is not None else None)
                    prog = article_progress_view(
                        target,
                        live_act,
                        after_trace_id=b.get('afterTraceId'),
                        known_content_version=known_ver,
                        known_content_hash=b.get('contentHash'),
                    )
                    if q_pos:
                        prog['queuePosition'] = q_pos
                    return prog
                return self.articles.action(match, method, b, user)
            match = re.fullmatch(r'sources/([^/]+)/snapshots/([^/]+)', path)
            if match and method == 'DELETE':
                source = scoped_source(state['sources'], getattr(store, 'newsroom_id', 'default'), match[1])
                snapshot_id = match[2]
                with store.connect() as db:
                    snap = db.execute('SELECT source_id FROM source_snapshots WHERE id=?', (snapshot_id,)).fetchone() if source else None
                if not source or not snap or snap[0] != source['id'] or snapshot_id in source.get('deletedSnapshotIds', []):
                    raise ApiError(404, 'Không tìm thấy phiên bản snapshot.')
                if source.get('origin') != 'web':
                    raise ApiError(403, 'Chỉ quản lý snapshot của nguồn web tại kho tri thức.')
                if source.get('snapshotId') == snapshot_id:
                    raise ApiError(409, 'Đây là phiên bản hiện tại. Dùng Xóa tài liệu để gỡ nguồn khỏi kho.')
                removed = [*source.get('deletedSnapshotIds', []), snapshot_id]
                with store.connect() as db:
                    history = db.execute('SELECT version, id, captured_at FROM source_snapshots WHERE source_id=? ORDER BY version', (source['id'],)).fetchall()
                versions = [dict(version=v[0], snapshotId=v[1], capturedAt=v[2].isoformat() if hasattr(v[2], 'isoformat') else v[2])
                            for v in history if v[1] not in removed]
                store.update_source_metadata(source, dict(deletedSnapshotIds=removed, versions=versions, snapshotCount=len(versions)))
                return {'ok': True}
            if path.startswith('sources/') and method in {'GET', 'DELETE'}:
                s = scoped_source(state['sources'], getattr(store, 'newsroom_id', b.get('newsroomId', 'default')), path[8:])
                if not s:
                    raise ApiError(404, 'Không tìm thấy nguồn.')
                if method == 'DELETE':
                    if s.get('origin') != 'web':
                        raise ApiError(403, 'Hồ sơ thương hiệu được quản lý tại phần Thương hiệu.')
                    state['sources'].remove(s)
                    for article in state['articles']:
                        invalidate(article)
                    store.save()
                    return {'ok': True}
                return s
            match = re.fullmatch(r'newsrooms/([^/]+)/sources(?:/([^/]+))?', path)
            if match and method == 'GET':
                scope = newsroom_id(match[1])
                if match[2]:
                    source = scoped_source(state['sources'], scope, match[2])
                    if not source:
                        raise ApiError(404, 'Không tìm thấy nguồn.')
                    return source
                return scoped_sources(state['sources'], scope)
            match = re.fullmatch(r'newsrooms/([^/]+)/snapshots/([^/]+)', path)
            if match and method == 'GET':
                scope = newsroom_id(match[1])
                target_snap_id = match[2]
                snap = store.source_repo.get_snapshot(target_snap_id) if hasattr(store, 'source_repo') else None
                source = scoped_source(state['sources'], scope, snap['sourceId']) if snap else None
                if not source or target_snap_id in source.get('deletedSnapshotIds', []):
                    raise ApiError(404, 'Không tìm thấy snapshot.')
                return snap
            match = re.fullmatch(r'newsrooms/([^/]+)/chunks/([^/]+)', path)
            if match and method == 'GET':
                scope = newsroom_id(match[1])
                target_chunk_id = match[2]
                snap_id, sep, suffix = target_chunk_id.rpartition(':c')
                if sep and suffix.isdigit():
                    snap = store.source_repo.get_snapshot(snap_id)
                    source = scoped_source(state['sources'], scope, snap['sourceId']) if snap else None
                    if source and snap_id not in source.get('deletedSnapshotIds', []):
                        chunk = next((c for c in snap.get('chunks', []) if c['id'] == target_chunk_id), None)
                        if chunk:
                            return chunk
                raise ApiError(404, 'Không tìm thấy chunk.')
            if path == 'visibility' and method == 'POST':
                result = measure_keywords(state)
                store.save()
                return JSONResponse(result, status_code=201)
            raise ApiError(404, 'Không tìm thấy đường dẫn.')
