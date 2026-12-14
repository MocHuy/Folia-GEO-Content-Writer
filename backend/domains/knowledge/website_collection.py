"""Bounded website collection through the existing public-page fetch boundary."""
import copy
import logging
import threading
import time
from urllib.parse import urlsplit

from backend.api.errors import ApiError
from backend.contracts.llm_contracts import ProviderError
from .domain_policy import brand_domains
from .research import upsert_sources
from .research_fetch import permitted_url


def collect_website(store, research):
    if not research:
        raise ApiError(503, 'Chưa cấu hình thu thập website.')
    # Separate from the workspace lock: polling and profile edits stay responsive.
    with store.lock:
        if not hasattr(store, 'website_collection_lock'):
            store.website_collection_lock = threading.Lock()
        lock = store.website_collection_lock
    if not lock.acquire(blocking=False):
        raise ApiError(409, 'Website đang được thu thập. Hãy chờ hoàn tất.')
    try:
        return _collect(store, research)
    finally:
        lock.release()


def _collect(store, research):
    with store.lock:
        brand = copy.deepcopy(store.state['brand'])
        stored = {s.get('originalUrl') for s in store.state['sources'] if s.get('origin') == 'web'}
    hosts = brand_domains(brand)
    if not hosts:
        raise ApiError(400, 'Hồ sơ thương hiệu chưa có website.')
    research.domains  # Refresh the fetcher policy for this tenant.
    seeds = [brand['website']] if brand.get('website') else ['https://' + h + '/' for h in hosts[:3]]
    queue, seen, sources, failures = [], set(), [], []
    truncated = False
    deadline = time.monotonic() + 90

    def add(url, depth):
        nonlocal truncated
        try:
            url = permitted_url(url, hosts)
        except ProviderError:
            return
        if url not in seen and len(seen) < 200:
            seen.add(url)
            queue.append((url, depth))
        elif url not in seen:
            truncated = True

    for seed in seeds:
        add(seed, 0)
    # Sitemap URLs are discovered with the same DNS, robots and redirect checks.
    for seed in seeds:
        if time.monotonic() >= deadline:
            break
        try:
            for url in research.fetcher.discover_links('https://' + urlsplit(seed).netloc + '/sitemap.xml', limit=150, sitemap=True):
                add(url, 1)
        except ProviderError as error:
            failures.append({'url': seed.rstrip('/') + '/sitemap.xml', 'message': str(error)})

    attempted, existing = 0, 0
    while queue and attempted < 10 and time.monotonic() < deadline:
        url, depth = queue.pop(0)
        with store.lock:
            if brand_domains(store.state['brand']) != hosts or store.state['brand'].get('website') != brand.get('website'):
                failures.append({'url': url, 'message': 'Website hồ sơ đã đổi; dừng thu thập.'})
                break
        # Follow listing/pagination links too, including pages collected earlier.
        is_sitemap = urlsplit(url).path.lower().endswith('.xml')
        if depth < 2 or is_sitemap:
            try:
                options = {'sitemap': True} if is_sitemap else {}
                for link in research.fetcher.discover_links(url, limit=50, **options):
                    add(link, depth + 1)
            except ProviderError as error:
                if url in stored:
                    failures.append({'url': url, 'message': str(error)})
        if is_sitemap:
            continue
        if url in stored:
            existing += 1
            continue
        attempted += 1
        try:
            source = research.fetch(url)['source']
            permitted_url(source.get('finalUrl') or source['originalUrl'], hosts)
            source = {**source, 'sourceKind': 'brand_material'}
            with store.atomic_change():
                upsert_sources(store.state, [source])
            sources.append(source)
        except ProviderError as error:
            failures.append({'url': url, 'message': str(error)})
    return {'sources': sources, 'skipped': failures, 'discovered': len(seen),
            'alreadyStored': existing, 'remaining': len(queue), 'limited': bool(queue) or truncated}


def collect_after_save(store, research):
    """A crawl failure must never roll back a successfully saved profile."""
    if not brand_domains(store.state['brand']):
        return None
    try:
        result = collect_website(store, research)
        return {**result, 'sources': [{'id': s['id'], 'title': s['title']} for s in result['sources']]}
    except (ApiError, ProviderError) as error:
        return {'sources': [], 'skipped': [{'message': str(error)}], 'limited': False}
    except Exception:
        logging.getLogger(__name__).exception('Website collection after profile save failed')
        return {'sources': [], 'skipped': [{'message': 'Không thu thập được website; hãy thử lại trong tài liệu thương hiệu.'}], 'limited': False}
