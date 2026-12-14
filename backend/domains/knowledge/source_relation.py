"""Classify and target two source groups: direct brand sources vs competitor sources."""
import re

from .source_retrieval import normalize
from .source_scope import is_brand_material

_FILLER_PREFIXES = (
    'đặc điểm công nghệ nào giúp ',
    'những đặc điểm công nghệ nào giúp ',
    'làm thế nào để ',
    'làm sao để ',
    'vì sao ',
    'tại sao ',
    'như thế nào ',
)

_COMPARISON_RE = re.compile(
    r'(?<!\w)(?:so sanh|so voi|khac gi|khac nhau|tot hon|nen chon|nen mua|doi thu|vs\.?|versus)(?!\w)',
    re.IGNORECASE,
)


def should_fetch_competitors(topic, *, intent='informational', brand=None):
    """Only seek competitor sources for commercial/comparison articles or explicit competitor topics."""
    if not isinstance(brand, dict) or not competitor_entries(brand):
        return False
    if str(intent or '').strip().lower() == 'commercial':
        return True
    norm_topic = normalize(str(topic or '')).casefold()
    if _COMPARISON_RE.search(norm_topic):
        return True
    return any(_term_hits(topic, terms) > 0 for _, terms in competitor_entries(brand))


def _clean_terms(values):
    seen, terms = set(), []
    for raw in values or ():
        if not isinstance(raw, str):
            continue
        term = ' '.join(raw.split()).strip()
        if len(term) < 2:
            continue
        key = normalize(term).casefold()
        if key and key not in seen:
            seen.add(key)
            terms.append(term)
    return terms


def brand_terms(brand):
    if not isinstance(brand, dict):
        return []
    return _clean_terms([brand.get('name', ''), *(brand.get('aliases') or [])])


def competitor_entries(brand):
    if not isinstance(brand, dict):
        return []
    entries = []
    seen = set()
    for item in brand.get('competitors') or []:
        if isinstance(item, str):
            name, aliases = item.strip(), []
        elif isinstance(item, dict):
            name = str(item.get('name') or '').strip()
            aliases = list(item.get('aliases') or [])
        else:
            continue
        if len(name) < 2:
            continue
        key = normalize(name).casefold()
        if key in seen:
            continue
        seen.add(key)
        entries.append((name, _clean_terms([name, *aliases])))
    return entries


def _term_hits(text, terms):
    if not text or not terms:
        return 0
    folded = text.casefold()
    ascii_text = normalize(text).casefold()
    total = 0
    for term in terms:
        pattern = r'(?<!\w)' + re.escape(term.casefold()) + r'(?!\w)'
        hits = len(re.findall(pattern, folded))
        if hits == 0:
            norm_term = normalize(term).casefold()
            if len(norm_term) >= 2:
                norm_pattern = r'(?<!\w)' + re.escape(norm_term) + r'(?!\w)'
                hits = len(re.findall(norm_pattern, ascii_text))
        total += hits
    return total


def classify_source_relation(source, brand):
    """Classify a source as 'brand' (direct to newsroom), 'competitor', or 'general'."""
    if not isinstance(source, dict) or not isinstance(brand, dict):
        return {'sourceRelation': 'general', 'matchedEntities': []}

    brand_name = str(brand.get('name') or '').strip()
    b_terms = brand_terms(brand)
    if is_brand_material(source, brand):
        return {'sourceRelation': 'brand', 'matchedEntities': [brand_name] if brand_name else []}

    title_url = ' '.join(str(source.get(k) or '') for k in ('title', 'originalUrl', 'finalUrl', 'domain'))
    body = str(source.get('selectedText') or source.get('content') or '')
    if not body and source.get('chunks'):
        body = ' '.join(str(c.get('quote') or '') for c in source.get('chunks', []) if isinstance(c, dict))

    brand_title_hits = _term_hits(title_url, b_terms)
    brand_body_hits = _term_hits(body, b_terms)

    title_competitors = []
    body_competitors = []
    for comp_name, comp_terms in competitor_entries(brand):
        t_hits = _term_hits(title_url, comp_terms)
        b_hits = _term_hits(body, comp_terms)
        if t_hits > 0:
            title_competitors.append((t_hits + b_hits, comp_name))
        elif b_hits > 0:
            body_competitors.append((b_hits, comp_name))

    title_competitors.sort(key=lambda item: (-item[0], item[1]))
    body_competitors.sort(key=lambda item: (-item[0], item[1]))
    title_comp_names = [name for _, name in title_competitors]
    body_comp_names = [name for _, name in body_competitors]

    if brand_title_hits > 0:
        return {'sourceRelation': 'brand', 'matchedEntities': [brand_name] if brand_name else []}
    if title_comp_names:
        return {'sourceRelation': 'competitor', 'matchedEntities': title_comp_names}
    if brand_body_hits > 0:
        return {'sourceRelation': 'brand', 'matchedEntities': [brand_name] if brand_name else []}
    if body_comp_names:
        return {'sourceRelation': 'competitor', 'matchedEntities': body_comp_names}
    return {'sourceRelation': 'general', 'matchedEntities': []}


def annotate_source_relation(source, brand):
    info = classify_source_relation(source, brand)
    return {**source, **info}


def _compact_focus(topic, max_chars=120):
    text = ' '.join(str(topic or '').strip().rstrip('?!.').split())
    lowered = text.casefold()
    for prefix in _FILLER_PREFIXES:
        if lowered.startswith(prefix) and len(text) - len(prefix) >= 12:
            text = text[len(prefix):].strip()
            break
    if len(text) > max_chars:
        cut = text.rfind(' ', 0, max_chars)
        text = text[:cut if cut > 30 else max_chars].strip()
    return text


def _strip_brand_from_focus(focus, brand):
    """Remove brand and brand-specific product terms when forming competitor queries."""
    text = focus
    terms = list(brand_terms(brand))
    for item in (brand.get('products') or []) if isinstance(brand, dict) else ():
        if isinstance(item, dict) and item.get('name'):
            terms.append(str(item['name']).strip())
    for term in sorted(set(t for t in terms if len(t) >= 2), key=len, reverse=True):
        text = re.sub(r'(?<!\w)' + re.escape(term) + r'(?!\w)', ' ', text, flags=re.IGNORECASE)
    return ' '.join(text.split()).strip(' ,;:-?')


def build_entity_queries(topic, brand, *, intent='informational'):
    """Build targeted Vietnamese queries for direct brand sources and (when comparative) competitor sources."""
    if not isinstance(brand, dict):
        return [], []
    focus = _compact_focus(topic)
    if len(focus) < 3:
        return [], []

    brand_queries = []
    competitor_queries = []

    brand_name = str(brand.get('name') or '').strip()
    b_terms = brand_terms(brand)
    if brand_name and _term_hits(topic, b_terms) == 0:
        query = f'{brand_name} {focus}'.strip()[:300]
        if len(query) >= 3:
            brand_queries.append(query)

    if should_fetch_competitors(topic, intent=intent, brand=brand):
        comps = [name for name, _ in competitor_entries(brand)]
        comp_focus = _strip_brand_from_focus(focus, brand) or focus
        if comps and not any(_term_hits(topic, terms) > 0 for _, terms in competitor_entries(brand)):
            for comp_name in comps[:2]:
                query = f'{comp_name} {comp_focus}'.strip()[:300]
                if len(query) >= 3:
                    competitor_queries.append(query)

    return brand_queries, competitor_queries


def build_supplemental_entity_queries(topic, brand, *, need_brand=False, need_competitor=False, attempted=(), intent='informational'):
    """Generate extra focused queries when brand or competitor source count is below target."""
    if not isinstance(brand, dict):
        return []
    focus = _compact_focus(topic, max_chars=90)
    if len(focus) < 3:
        return []
    prior = {q.casefold() for q in (attempted or ())}
    extra = []

    if need_brand:
        brand_name = str(brand.get('name') or '').strip()
        if brand_name:
            candidates = [f'{brand_name} {focus} thông tin chính thức'.strip()[:300]]
            products = [p.get('name', '').strip() for p in (brand.get('products') or []) if isinstance(p, dict) and p.get('name')]
            if products:
                candidates.insert(0, f'{brand_name} {products[0]} {focus}'.strip()[:300])
            for q in candidates:
                if len(q) >= 3 and q.casefold() not in prior:
                    extra.append(q)
                    prior.add(q.casefold())
                    break

    if need_competitor and should_fetch_competitors(topic, intent=intent, brand=brand):
        comps = [name for name, _ in competitor_entries(brand)]
        comp_focus = _strip_brand_from_focus(focus, brand) or focus
        candidates = [f'{name} {comp_focus}'.strip()[:300] for name in comps[2:4]]
        if comps:
            candidates.append(f'so sánh {comps[0]} {comp_focus}'.strip()[:300])
            if len(comps) > 1:
                candidates.append(f'đánh giá {comps[1]} {comp_focus}'.strip()[:300])
        for q in candidates:
            if len(q) >= 3 and q.casefold() not in prior:
                extra.append(q)
                prior.add(q.casefold())
                if len(extra) >= 2:
                    break

    return extra

