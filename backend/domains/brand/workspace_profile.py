"""Build a sourced B01 snapshot from the user's existing newsroom fields."""
import copy
import re
from urllib.parse import urlsplit
from uuid import uuid4

from .brand_brief import FIELDS, LABELS, SCALAR_FIELDS, clarification_question, fact_leaves


def forbidden_terms(brand):
    """Old newsroom forms stored all forbidden terms in one string; keep each term separate."""
    if brand.get('forbiddenTerms'):
        return copy.deepcopy(brand['forbiddenTerms'])
    terms = (term.strip() for term in re.split(r'[,;\n]', brand.get('forbidden') or ''))
    return list(dict.fromkeys(term for term in terms if term))


SUGGESTION_SOURCE = dict(id='newsroom-suggestion', kind='brand_kit', reference='onboarding:ai-suggestion')


def workspace_profile(brand, suggested=None):
    """`suggested` names the personas and competitors an AI proposed during onboarding and the user
    kept unchanged. They get their own source, so the profile does not present them as typed facts."""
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
    suggested = suggested or {}
    marked = {f'/attributes/{field}/{index}' for field in ('personas', 'competitors')
              for index, row in enumerate(attrs[field]) if row['name'] in set(suggested.get(field) or [])}
    texts = {'newsroom-brand': [], SUGGESTION_SOURCE['id']: []}
    offsets = {key: 0 for key in texts}
    evidence = []
    for field in FIELDS:
        leaves = list(fact_leaves(attrs[field], '/attributes/' + field))
        if not leaves:
            continue
        for source_id in texts:
            own = [(path, value) for path, value in leaves
                   if (source_id == SUGGESTION_SOURCE['id']) == any(path.startswith(mark + '/') for mark in marked)]
            if not own:
                continue
            line = LABELS[field] + ': '
            for index, (path, value) in enumerate(own):
                if index:
                    line += '; '
                start = offsets[source_id] + len(line)
                evidence.append(dict(path=path, source_id=source_id, quote=value, start=start, end=start + len(value)))
                line += value
            line += '\n'
            texts[source_id].append(line)
            offsets[source_id] += len(line)
    sources = [dict(id='newsroom-brand', kind='brand_kit', reference='workspace:brand', text=''.join(texts['newsroom-brand']))]
    if texts[SUGGESTION_SOURCE['id']]:
        sources.append(dict(SUGGESTION_SOURCE, text=''.join(texts[SUGGESTION_SOURCE['id']])))
    missing = [field for field in FIELDS if not attrs[field]]
    return dict(
        schema_version='1.0.0', id='brand-' + uuid4().hex, version=1,
        attributes=attrs, provenance=evidence,
        sources=sources,
        missing_info=missing, confirmed_absent=[], errors=[],
        clarification_questions=[clarification_question(field) for field in missing],
    )
