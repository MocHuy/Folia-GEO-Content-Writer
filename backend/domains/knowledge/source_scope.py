"""Only brand-owned material is shared; external evidence belongs to articles."""
from urllib.parse import urlsplit

from .domain_policy import brand_domains


def is_brand_material(source, brand):
    if source.get('origin') == 'brand-profile':
        return False
    url = source.get('finalUrl') or source.get('originalUrl')
    return bool(source.get('origin') == 'web' and url
                and urlsplit(url).hostname in brand_domains(brand))


def shared_brand_sources(state):
    return [{**s, 'sourceKind': 'brand_material'} for s in state.get('sources', [])
            if is_brand_material(s, state.get('brand', {}))]


def article_source_count(state):
    from .source_management import memberships
    return sum(not m.get('removedAt') for a in state.get('articles', []) for m in memberships(a))
