"""Server-owned reuse of exact, context-bound verification units.

Reuse never marks a report complete: the final coverage and approval gates still
run against every occurrence in the current article. A changed evidence pool
invalidates all entries, including newly discovered contradictory evidence.
"""
import copy
from ...shared.crypto_utils import digest, evidence_hash

# Bump when a claim-level decision rule changes, so reused units never keep results from an older rule.
CACHE_VERSION = 2


def signature(article, unit, common):
    path = unit['path'].split('.sentence.')[0]
    parts = path.split('.')
    section = (article.get('content', [])[int(parts[1])]
               if parts[0] == 'content' and len(parts) > 1 else {})
    return digest({'unit': unit, 'common': common, 'heading': section.get('heading'),
                   'citations': [r for r in article.get('citations', []) if r.get('location') == path]},
                  sort_keys=True)


def remember(article, report=None):
    report = report or article.get('verification')
    if not report or report.get('mode') != 'ai':
        return
    cache = article.setdefault('verificationCache', {})
    by_id = {c['id']: c for c in report.get('claims', [])}
    for unit in report.get('units', []):
        classification = report.get('classifications', {}).get(unit['id'])
        key = report.get('reuseKeys', {}).get(unit['id'])
        if classification and key:
            cache[unit['id']] = {'key': key, 'classification': copy.deepcopy(classification),
                                 'claims': [copy.deepcopy(by_id[cid]) for cid in classification['claimIds']]}
    # Bound storage to the latest plan, never retain an unbounded version ledger.
    current = {u['id'] for u in report.get('units', [])}
    article['verificationCache'] = {uid: value for uid, value in cache.items() if uid in current}


def seed(article, report):
    cache = article.get('verificationCache', {})
    common = digest({'version': CACHE_VERSION, 'policy': report['policyVersion'],
                     'model': article.get('model'), 'title': article.get('title'),
                     'prompts': article.get('targetPrompts'), 'brand': article.get('brandSnapshot'),
                     'contract': article.get('writerContractVersion'), 'evidence': evidence_hash(article)}, sort_keys=True)
    report['reuseKeys'] = {u['id']: signature(article, u, common) for u in report['units']}
    reused_units = reused_claims = 0
    for unit in report['units']:
        saved = cache.get(unit['id'])
        if saved and saved['key'] == report['reuseKeys'][unit['id']]:
            report['classifications'][unit['id']] = copy.deepcopy(saved['classification'])
            report['claims'].extend(copy.deepcopy(saved['claims']))
            reused_units += 1
            reused_claims += sum(c.get('checked', False) for c in saved['claims'])
    report['reuse'] = {'units': reused_units, 'checkedClaims': reused_claims}
