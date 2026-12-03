"""Workspace/configuration endpoints and the stable local API dispatcher."""
import copy
import re
from fastapi.responses import JSONResponse
from .articles import ArticleAPI
from .errors import ApiError, text
from .views import article_view
from .measurements import measure_keywords
from ..agent.content import invalidate
from ..agent.retrieval import corpus, digest
from ..agent.workflow import log
from ..provider import ProviderError
from ..research import upsert_sources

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
        if self.brand_profiles and self.brand_profiles.handles(path):
            return self.brand_profiles.dispatch(path, method, b, user)
        if self.n5 and self.n5.handles(path):
            return self.n5.dispatch(path, method, b, user)
        store = self.store
        state = store.state
        ai_client = self.ai_client
        view = article_view
        # Network requests must not hold the workspace lock or block polling.
        if method == 'POST' and re.fullmatch(r'articles/[^/]+/refresh', path) and b.get('mode') == 'ai':
            return self.articles.refresh_ai(path.split('/')[1], b, user)
        if method == 'POST' and path in {'research/search', 'research/fetch'}:
            if not self.research_client:
                raise ApiError(503, 'Chưa cấu hình công cụ nghiên cứu web.')
            try:
                if path == 'research/search':
                    result = self.research_client.search(text(b.get('query'), 'Từ khóa', 3, 300))
                    sources = result['sources']
                else:
                    result = self.research_client.fetch(text(b.get('url'), 'URL', 8, 2000))
                    sources = [result['source']]
            except ProviderError as error:
                raise ApiError(503 if error.code == 'search_unconfigured' else 502, str(error)) from None
            with store.lock:
                upsert_sources(state, sources)
                store.save()
            return result
        with store.lock:
            ai = {'configured': bool(ai_client), 'provider': getattr(ai_client, 'provider', None), 'model': getattr(ai_client, 'model', None),
                  'models': list(getattr(ai_client, 'models', [ai_client.model])) if ai_client else []}
            if path == 'health' and method == 'GET':
                return {'ok': True, 'mode': 'ai-enabled' if ai_client else 'demo', 'provider': ai['provider'] or 'local-fixtures', 'ai': ai, 'research': self.research_client.status() if self.research_client else None}
            if path == 'workspace' and method == 'GET':
                result = {key: value for key, value in state.items() if key not in {'contentCalendars', 'brandMemory'}}
                result.update(articles=[view(a, store.live_activity.get(a['id'])) for a in state['articles']],
                              mode='ai-enabled' if ai_client else 'demo', ai=ai,
                              research=self.research_client.status() if self.research_client else None)
                if user and user.get('newsroomId'):
                    result['membership'] = {'id': user['newsroomId'], 'role': user.get('newsroomRole', user['role']),
                                            'canPublish': user.get('canPublish', False)}
                store.save()
                return result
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
                if brand['forbidden'] != current.get('forbidden', ''):
                    brand.pop('forbiddenTerms', None)
                state['brand'] = brand
                state['sources'] = corpus(state['sources'], brand)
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
            match = re.fullmatch('articles/([^/]+)(?:/(run|edit|revise|editor|validate|approve|reject|export|refresh|refresh-approve|refresh-reject|refresh-restore|passage-note|recheck))?', path)
            if match:
                return self.articles.action(match, method, b, user)
            if path.startswith('sources/') and method == 'GET':
                s = next((s for s in state['sources'] if s['id'] == path[8:]), None)
                if not s:
                    raise ApiError(404, 'Không tìm thấy nguồn.')
                return s
            if path == 'visibility' and method == 'POST':
                result = measure_keywords(state)
                store.save()
                return JSONResponse(result, status_code=201)
            raise ApiError(404, 'Không tìm thấy đường dẫn.')
