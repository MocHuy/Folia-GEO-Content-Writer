"""Frozen mini-web corpus for UC-07 measurements.

Reads the committed UC02 snapshots plus the UC07 supplement. Evaluator labels are
never opened here: which pages are traps must stay unknown to the running system.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .visibility import host, normalized, snapshot_id

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / 'data/mini-web-seed/snapshots/manifest.json'
SUPPLEMENT = ROOT / 'data/mini-web-uc07/corpus.json'
GEO_EXPERIMENT = ROOT / 'data/mini-web-geo-experiment/articles.json'
HIENTRA_HOST = 'hientrablog.wordpress.com'


def _norm_host(value):
    raw = str(value or '').strip()
    if not raw:
        return None
    candidate = raw if '://' in raw else f'https://{raw}'
    parsed = host(candidate)
    if not parsed:
        return None
    return parsed[4:] if parsed.startswith('www.') else parsed


def is_hientra_newsroom(brand=None, *, wp_url=None):
    """True when the newsroom website or connected WordPress site is hientrablog.wordpress.com."""
    candidates = []
    if isinstance(brand, dict):
        if brand.get('website'):
            candidates.append(brand['website'])
        attrs = brand.get('attributes')
        if isinstance(attrs, dict):
            if attrs.get('website'):
                candidates.append(attrs['website'])
            for domain in attrs.get('website_domains') or []:
                candidates.append(domain)
    if wp_url:
        candidates.append(wp_url)
    return any(_norm_host(item) == HIENTRA_HOST for item in candidates)


@lru_cache(maxsize=2)
def _load(manifest, supplement, _stamps):
    pages = json.loads(Path(manifest).read_text(encoding='utf-8'))['sources']
    extra = json.loads(Path(supplement).read_text(encoding='utf-8'))
    excluded = set(extra['exclude_source_ids'])
    entries = []
    for page in [*pages, *extra['pages']]:
        if page['id'] in excluded:
            continue
        entry = {'id': page['id'], 'title': page['title'], 'content': page['content'], 'originalUrl': page['originalUrl']}
        entries.append(dict(entry, source_snapshot=snapshot_id(entry), source_version=1,
                            origin='mini_web' if page['origin'] == 'web' else 'self-authored-fixture'))
    if len({entry['id'] for entry in entries}) != len(entries):
        raise ValueError('Mini-web có mã nguồn trùng nhau.')
    return tuple(sorted(entries, key=lambda entry: entry['id']))


@lru_cache(maxsize=2)
def _load_geo(path, _stamp):
    pages = json.loads(Path(path).read_text(encoding='utf-8'))
    entries = []
    for page in pages:
        entry = {'id': page['id'], 'title': page['title'], 'content': page['content'], 'originalUrl': page['originalUrl']}
        entries.append(dict(entry, source_snapshot=snapshot_id(entry), source_version=1,
                            origin='synthetic', site=page.get('site'), group=page.get('group')))
    if len({entry['id'] for entry in entries}) != len(entries):
        raise ValueError('Mini-web đối chứng Hiên Trà có mã nguồn trùng nhau.')
    return tuple(sorted(entries, key=lambda entry: entry['id']))


def mini_web_corpus(manifest=None, supplement=None):
    """Corpus entries in a stable order, or an empty list when the package is absent."""
    manifest, supplement = Path(manifest or MANIFEST), Path(supplement or SUPPLEMENT)
    if not manifest.is_file() or not supplement.is_file():
        return []
    stamps = tuple(path.stat().st_mtime_ns for path in (manifest, supplement))
    return [dict(entry) for entry in _load(str(manifest), str(supplement), stamps)]


def geo_experiment_corpus(path=None):
    """50-page synthetic Hien Tra chamomile tea corpus for controlled GEO experiments."""
    target = Path(path or GEO_EXPERIMENT)
    if not target.is_file():
        return []
    return [dict(entry) for entry in _load_geo(str(target), target.stat().st_mtime_ns)]


def simulated_article_url(brand, title):
    """Address of the article inside the simulated web, on the brand's own site.

    Only for mini-web runs: without it the website-citation metric could never move
    for an article that has not been published.
    """
    domains = [domain for value in brand['attributes']['website_domains'] if (domain := host('https://' + value.strip()))]
    slug = re.sub(r'[^a-z0-9]+', '-', normalized(title)).strip('-')[:80]
    return f'https://{domains[0]}/bai-viet/{slug}' if domains and slug else None
