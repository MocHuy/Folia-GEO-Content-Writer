"""Tavily discovery and cached web snapshots. No environment access on import."""
import copy
import json
import threading
import time
from pathlib import Path

import httpx

from .agent.content import now
from .agent.retrieval import digest, snapshot
from .provider import ProviderError
from .research_fetch import DEFAULT_DOMAINS, PageFetcher, permitted_url


class ResearchService:
    def __init__(self, key='', domains=DEFAULT_DOMAINS, cache_path=None, transport=None, fetcher=None):
        self.key = key.strip()
        self.fetcher = fetcher or PageFetcher(domains)
        self.domains = self.fetcher.domains
        self.transport = transport
        self.cache_path = Path(cache_path) if cache_path else None
        self.lock = threading.RLock()
        self.slots = threading.BoundedSemaphore(2)
        self.cache = {}
        if self.cache_path and self.cache_path.exists():
            try:
                self.cache = json.loads(self.cache_path.read_text(encoding='utf-8'))
                if not isinstance(self.cache, dict):
                    self.cache = {}
            except (OSError, ValueError):
                self.cache = {}

    def status(self):
        return {'configured': bool(self.key), 'provider': 'Tavily', 'allowedDomains': list(self.domains),
                'canFetch': bool(self.domains), 'maxResults': 5}

    def _cached(self, key, ttl, function):
        key = digest({'domains': self.domains, 'key': key})
        with self.lock:
            entry = self.cache.get(key)
            if isinstance(entry, dict) and 0 <= time.time() - entry.get('at', 0) < ttl:
                return copy.deepcopy(entry['data']), True
        data = function()
        with self.lock:
            self.cache[key] = {'at': time.time(), 'data': copy.deepcopy(data)}
            self.cache = dict(sorted(self.cache.items(), key=lambda item: item[1]['at'])[-100:])
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.cache_path.with_suffix('.tmp')
                temp.write_text(json.dumps(self.cache, ensure_ascii=False), encoding='utf-8')
                temp.replace(self.cache_path)
        return data, False

    def fetch(self, url):
        url = permitted_url(url, self.domains)
        with self.slots:
            def load():
                page = self.fetcher.fetch(url)
                stamp = now()
                return snapshot({**page, 'id': 'web:' + digest(page['originalUrl'])[:24],
                    'collection': 'Web', 'origin': 'web', 'updatedAt': stamp, 'fetchedAt': stamp,
                    'license': None, 'usageBasis': 'Bản trích phục vụ nghiên cứu; kiểm tra điều khoản của trang trước khi tái sử dụng.'})
            source, cached = self._cached('page:' + url, 86400, load)
        # Recheck cached final URLs against the active allowlist as well.
        permitted_url(source['originalUrl'], self.domains)
        return {'source': source, 'cached': cached}

    def search(self, query):
        if not self.key:
            raise ProviderError('search_unconfigured', 'Chưa có TAVILY_API_KEY. Thêm khóa vào .env và khởi động lại backend, hoặc nhập URL trong Nguồn tài liệu.')
        if not self.domains:
            raise ProviderError('search_unconfigured', 'Chưa có domain nghiên cứu được cho phép.')
        query = query.strip()
        if not 3 <= len(query) <= 300:
            raise ProviderError('search_query', 'Từ khóa nghiên cứu phải dài 3–300 ký tự.')
        def discover():
            try:
                with httpx.Client(transport=self.transport, timeout=15, trust_env=False) as client:
                    response = client.post('https://api.tavily.com/search', headers={'Authorization': 'Bearer ' + self.key}, json={
                        'query': query, 'search_depth': 'basic', 'max_results': 5, 'include_domains': list(self.domains),
                        'include_answer': False, 'include_raw_content': False, 'include_images': False})
                if response.status_code != 200:
                    reason = 'Kiểm tra khóa API và hạn mức Tavily.' if response.status_code in (401, 403, 429, 432) else 'Hãy thử lại sau.'
                    raise ProviderError('search_http', f'Tavily không tìm kiếm được (HTTP {response.status_code}). {reason}', response.status_code)
                data = response.json()
                if not isinstance(data, dict) or not isinstance(data.get('results'), list):
                    raise ValueError()
                urls = []
                for item in data['results'][:10]:
                    if not isinstance(item, dict) or not isinstance(item.get('url'), str):
                        continue
                    try:
                        url = permitted_url(item['url'], self.domains)
                    except ProviderError:
                        continue
                    if url not in urls:
                        urls.append(url)
                return urls[:5]
            except httpx.TimeoutException:
                raise ProviderError('search_timeout', 'Tavily phản hồi quá chậm; hãy thử lại.') from None
            except httpx.HTTPError:
                raise ProviderError('search_connection', 'Không kết nối được Tavily.') from None
            except ProviderError:
                raise
            except (ValueError, TypeError):
                raise ProviderError('search_response', 'Tavily trả dữ liệu tìm kiếm không hợp lệ.') from None
        with self.slots:
            urls, cached = self._cached('search:' + query, 900, discover)
        sources, skipped = [], []
        for url in urls:
            try:
                source = self.fetch(url)['source']
                if source['id'] not in {item['id'] for item in sources}:
                    sources.append(source)
            except ProviderError as error:
                skipped.append({'url': url, 'code': error.code, 'message': str(error)})
        return {'query': query, 'provider': 'Tavily', 'cached': cached, 'sources': sources, 'skipped': skipped,
                'resultCount': len(urls), 'fetchedAt': now()}


def upsert_sources(state, sources):
    by_id = {source['id']: source for source in state['sources']}
    by_id.update({source['id']: source for source in sources})
    state['sources'] = list(by_id.values())


def real_sources(sources):
    return [source for source in sources if source.get('origin') == 'web' and source.get('originalUrl')]
