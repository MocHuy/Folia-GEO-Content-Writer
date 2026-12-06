"""Build a sourced B01 snapshot from the user's existing newsroom fields."""
import copy
import re
from urllib.parse import urlsplit
from uuid import uuid4

from .brand_brief import FIELDS, LABELS, SCALAR_FIELDS, fact_leaves


def forbidden_terms(brand):
    """Old newsroom forms stored all forbidden terms in one string; keep each term separate."""
    if brand.get('forbiddenTerms'):
        return copy.deepcopy(brand['forbiddenTerms'])
    terms = (term.strip() for term in re.split(r'[,;\n]', brand.get('forbidden') or ''))
    return list(dict.fromkeys(term for term in terms if term))


def workspace_profile(brand):
    attrs = {field: brand.get(field) or None for field in SCALAR_FIELDS}
    attrs.update(
        aliases=copy.deepcopy(brand.get('aliases', [])),
        products=list(dict.fromkeys(item['name'] for item in brand.get('products', []) if item.get('name'))),
        forbidden=forbidden_terms(brand),
        website_domains=copy.deepcopy(brand.get('websiteDomains', [])),
        personas=[dict(id=f'persona-{index + 1}', name=row['name'], need=row['need'])
                  for index, row in enumerate(brand.get('personas', []))],
        competitors=[dict(id=f'competitor-{index + 1}', name=row['name'], aliases=row.get('aliases', []))
                     for index, row in enumerate(brand.get('competitors', []))],
        claims=copy.deepcopy(brand.get('unverifiedClaims', [])),
    )
    if not attrs['website_domains'] and brand.get('website'):
        host = urlsplit(brand['website']).hostname
        if host:
            attrs['website_domains'] = [host]
    parts, evidence, offset = [], [], 0
    for field in FIELDS:
        leaves = list(fact_leaves(attrs[field], '/attributes/' + field))
        if not leaves:
            continue
        line = LABELS[field] + ': '
        for index, (path, value) in enumerate(leaves):
            if index:
                line += '; '
            start = offset + len(line)
            evidence.append(dict(path=path, source_id='newsroom-brand', quote=value, start=start, end=start + len(value)))
            line += value
        line += '\n'
        parts.append(line)
        offset += len(line)
    missing = [field for field in FIELDS if not attrs[field]]
    return dict(
        schema_version='1.0.0', id='brand-' + uuid4().hex, version=1,
        attributes=attrs, provenance=evidence,
        sources=[dict(id='newsroom-brand', kind='brand_kit', reference='workspace:brand', text=''.join(parts))],
        missing_info=missing, confirmed_absent=[], errors=[],
        clarification_questions=[dict(field=field, question=f'Bạn có thể bổ sung {LABELS[field]} không?') for field in missing],
    )
