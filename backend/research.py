"""Tavily discovery and cached web snapshots. No environment access on import."""
import copy
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .agent.content import now
from .agent.retrieval import digest, snapshot
from .provider import ProviderError
from .research_fetch import DEFAULT_DOMAINS, PageFetcher, permitted_url
from .source_repository import normalized_content_hash

DEFAULT_DOMAIN_TIERS = {
    'www.fda.gov': 'A',
    'www.who.int': 'A',
    'www.nhs.uk': 'A',
    'sca.coffee': 'B',
    'www.ncausa.org': 'B',
    'www.aboutcoffee.org': 'B',
    'coffeeassoc.com': 'B',
    'vi.wikipedia.org': 'C',
    'en.wikipedia.org': 'C',
}


def parse_domain_tiers(config_value: str | dict | None) -> dict:
    """Parse and validate domain-to-tier mappings; unknown default to C."""
    mapping = dict(DEFAULT_DOMAIN_TIERS)
    if not config_value:
        return mapping
    if isinstance(config_value, dict):
        entries = config_value.items()
    elif isinstance(config_value, str):
        config_value = config_value.strip()
        if not config_value:
            return mapping
        if config_value.startswith('{'):
            try:
                parsed = json.loads(config_value)
                if not isinstance(parsed, dict):
                    raise ValueError('RESEARCH_DOMAIN_TIERS JSON phải là object.')
                entries = parsed.items()
            except json.JSONDecodeError:
                raise ValueError('Cấu hình RESEARCH_DOMAIN_TIERS JSON không hợp lệ.') from None
        else:
            entries = []
            for item in config_value.split(','):
                item = item.strip()
                if not item:
                    continue
                sep = ':' if ':' in item else '='
                if sep not in item:
                    raise ValueError(f'Cấu hình domain tier "{item}" không đúng định dạng domain:TIER.')
                domain, tier = item.split(sep, 1)
                entries.append((domain.strip(), tier.strip()))

    for domain, tier in entries:
        domain = domain.strip().lower().rstrip('.')
        tier = tier.strip().upper()
        if tier not in ('A', 'B', 'C'):
            raise ValueError(f'Trust tier "{tier}" không hợp lệ cho domain {domain}; chỉ nhận A, B, C.')
        mapping[domain] = tier
    return mapping


class ResearchService:
    def __init__(self, key='', domains=DEFAULT_DOMAINS, cache_path=None, transport=None, fetcher=None, store=None, tiers=None):
        self.key = key.strip()
        self.store = store
        self.tiers = parse_domain_tiers(tiers)
        self.fetcher = fetcher or PageFetcher(domains, transport=transport)
        if self.store and hasattr(self.store, 'source_repo') and not getattr(self.fetcher, 'log_attempt', None):
            self.fetcher.log_attempt = self.store.source_repo.log_fetch_attempt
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

    def get_trust_tier(self, domain: str) -> str:
        host = (domain or '').lower().rstrip('.')
        return self.tiers.get(host, 'C')

    def status(self):
        domain_stats = self.store.source_repo.get_domain_stats() if self.store and hasattr(self.store, 'source_repo') else {}
        recent_failures = self.store.source_repo.get_recent_failures(10) if self.store and hasattr(self.store, 'source_repo') else []
        return {
            'configured': bool(self.key),
            'provider': 'Tavily',
            'allowedDomains': list(self.domains),
            'canFetch': bool(self.domains),
            'maxResults': 5,
            'recentFailures': recent_failures,
            'domainStats': domain_stats,
        }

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
                fetch_call_id = f"fetch:{uuid4()}"
                page = self.fetcher.fetch(url, fetch_call_id=fetch_call_id)
                stamp = now()
                domain = page.get('domain') or urlsplit(page['originalUrl']).hostname
                trust_tier = self.get_trust_tier(domain)
                raw_source = {
                    **page,
                    'id': 'web:' + digest(page['originalUrl'])[:24],
                    'collection': 'Web',
                    'origin': 'web',
                    'updatedAt': stamp,
                    'fetchedAt': stamp,
                    'trustTier': trust_tier,
                    'duplicateOf': None,
                    'fetchStats': {
                        'attempts': 1,
                        'successes': 1,
                        'failures': 0,
                        'cacheHits': 0,
                        'lastOutcome': 'success',
                        'lastFailure': None,
                    },
                    'license': None,
                    'usageBasis': 'Bản trích phục vụ nghiên cứu; kiểm tra điều khoản của trang trước khi tái sử dụng.',
                }
                source = snapshot(raw_source)
                source['contentHash'] = normalized_content_hash(source['content'])
                if self.store and hasattr(self.store, 'source_repo'):
                    with self.store.connect() as db:
                        self.store.source_repo.register_snapshot(
                            db,
                            source,
                            raw_html_meta=page.get('rawHtml'),
                            extraction_quality=page.get('extraction'),
                            fetch_call_id=fetch_call_id,
                        )
                return source

            source, cached = self._cached('page:' + url, 86400, load)

        if cached:
            if 'fetchStats' in source:
                source['fetchStats']['attempts'] = source['fetchStats'].get('attempts', 0) + 1
                source['fetchStats']['cacheHits'] = source['fetchStats'].get('cacheHits', 0) + 1
                source['fetchStats']['lastOutcome'] = 'cached'
            if self.store and hasattr(self.store, 'source_repo'):
                cache_call_id = f"fetch:{uuid4()}"
                self.store.source_repo.log_fetch_attempt({
                    'fetchCallId': cache_call_id,
                    'url': source.get('originalUrl', url),
                    'requestedUrl': url,
                    'finalUrl': source.get('originalUrl', url),
                    'domain': source.get('domain', urlsplit(url).hostname),
                    'attempt': 1,
                    'outcome': 'cache-hit',
                    'httpStatus': 200,
                    'errorCode': None,
                    'errorMessage': None,
                    'failureStage': 'cache',
                    'retryable': False,
                    'durationMs': 0,
                    'cacheHit': True,
                    'snapshotId': source.get('snapshotId'),
                    'contentHash': source.get('contentHash'),
                })

        # Recheck cached final URLs against the active allowlist as well.
        permitted_url(source['originalUrl'], self.domains)
        return {'source': source, 'cached': cached}

    def discover_urls(self, query, *, domains=None):
        domains = self.domains if domains is None else tuple(domains)
        if not self.key:
            raise ProviderError('search_unconfigured', 'Chưa có TAVILY_API_KEY. Thêm khóa vào .env và khởi động lại backend, hoặc nhập URL trong Nguồn tài liệu.')
        if not domains:
            raise ProviderError('search_unconfigured', 'Chưa có domain nghiên cứu được cho phép.')
        query = query.strip()
        if not 3 <= len(query) <= 300:
            raise ProviderError('search_query', 'Từ khóa nghiên cứu phải dài 3–300 ký tự.')

        def discover():
            try:
                with httpx.Client(transport=self.transport, timeout=15, trust_env=False) as client:
                    response = client.post('https://api.tavily.com/search', headers={'Authorization': 'Bearer ' + self.key}, json={
                        'query': query, 'search_depth': 'basic', 'max_results': 5, 'include_domains': list(domains),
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
                        url = permitted_url(item['url'], domains)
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

        cache_key = 'search:' + query if domains == self.domains else 'search:' + ','.join(domains) + ':' + query
        with self.slots:
            return self._cached(cache_key, 900, discover)

    def search(self, query, *, on_page=None):
        query = query.strip()
        urls, cached = self.discover_urls(query)
        sources, skipped = [], []
        for url in urls:
            if on_page:
                on_page(url, 'opening')
            try:
                source = self.fetch(url)['source']
                if source['id'] not in {item['id'] for item in sources}:
                    sources.append(source)
                if on_page:
                    on_page(source.get('originalUrl') or url, 'read', source['title'])
            except ProviderError as error:
                if on_page:
                    on_page(url, 'unavailable')
                skipped.append({'url': url, 'code': error.code, 'message': str(error)})
        return {'query': query, 'provider': 'Tavily', 'cached': cached, 'sources': sources, 'skipped': skipped,
                'resultCount': len(urls), 'fetchedAt': now()}


def detect_duplicates(sources):
    """Mark duplicates using duplicateOf based on normalized contentHash (>= 200 chars)."""
    seen_hashes = {}
    for source in sources:
        content = source.get('content', '')
        chash = source.get('contentHash') or normalized_content_hash(content)
        source['contentHash'] = chash
        if len(content) >= 200 and chash in seen_hashes:
            canonical_id = seen_hashes[chash]
            if canonical_id != source['id']:
                source['duplicateOf'] = canonical_id
            else:
                source['duplicateOf'] = None
        else:
            source['duplicateOf'] = None
            if len(content) >= 200:
                seen_hashes[chash] = source['id']
    return sources


def retrievable_sources(sources):
    """Exclude duplicate sources from retrieval while preserving metadata."""
    return [source for source in sources if not source.get('duplicateOf')]


def upsert_sources(state, sources):
    by_id = {source['id']: source for source in state['sources']}
    by_id.update({source['id']: source for source in sources})
    state['sources'] = detect_duplicates(list(by_id.values()))


def real_sources(sources):
    return [source for source in retrievable_sources(sources) if source.get('origin') == 'web' and source.get('originalUrl')]
