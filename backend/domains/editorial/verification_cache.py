"""Server-owned reuse of exact, context-bound verification units.

Reuse never marks a report complete: the final coverage and approval gates still
run against every occurrence in the current article. A changed evidence pool
invalidates all entries, including newly discovered contradictory evidence.
"""
import copy
from ...shared.crypto_utils import digest, evidence_hash

CACHE_VERSION = 7


def _claim_candidate_signature(article, claim_obj, unit, bank, profile, context_common):
    from ...agent.verification import claim_candidate_evidence
    candidates = claim_candidate_evidence(article, claim_obj, unit, bank, profile)
    fields = ('id', 'sourceId', 'quote', 'domain', 'publishedAt', 'trustTier', 'effectiveTrustTier',
              'origin', 'profileField', 'productName')
    return digest({
        'common': context_common,
        'text': claim_obj.get('text', ''),
        'candidates': [{k: c.get(k) for k in fields if k in c} for c in candidates],
    }, sort_keys=True)


def _unit_heading(article, unit):
    path = unit['path'].split('.sentence.')[0]
    parts = path.split('.')
    section = (article.get('content', [])[int(parts[1])]
               if parts[0] == 'content' and len(parts) > 1 and parts[1].isdigit()
               and int(parts[1]) < len(article.get('content', [])) else {})
    return path, section.get('heading')


def signature(article, unit, common):
    path, heading = _unit_heading(article, unit)
    return digest({'unit': unit, 'common': common, 'heading': heading,
                   'citations': [r for r in article.get('citations', []) if r.get('location') == path]},
                  sort_keys=True)


def extraction_signature(article, unit, extract_common):
    """Evidence-independent key for claim extraction (invalidates on text/heading/citation edits)."""
    path, heading = _unit_heading(article, unit)
    return digest({'unit': unit, 'common': extract_common, 'heading': heading,
                   'citations': [r for r in article.get('citations', []) if r.get('location') == path]},
                  sort_keys=True)


def _reset_claim_for_recheck(claim):
    fresh = copy.deepcopy(claim)
    for key in (
        'evidenceAssessment', 'action', 'suggestedCorrection',
        'abstainReason', 'sourceId', 'quote', 'semanticMethod', 'statusChange',
        'supervisorAccepted', 'supervisorAcceptedReason', 'supervisorAcceptedBy',
        'premiseEvidenceIds',
    ):
        fresh.pop(key, None)
    fresh['verdict'] = 'unverifiable'
    fresh['explanation'] = ''
    fresh['checked'] = False
    fresh['reused'] = False
    fresh['evidenceIds'] = []
    fresh['evidence'] = []
    return fresh


def stamp_claim_candidate_key(article, report, claim_obj, unit, bank, profile):
    """Record the exact candidate signature at the moment a claim is verified against current evidence."""
    if not report or not claim_obj or not claim_obj.get('checked') or claim_obj.get('verdict') != 'supported':
        return
    context_common = report.get('contextCommon') or digest({
        'version': CACHE_VERSION, 'policy': report['policyVersion'],
        'model': article.get('model'), 'title': article.get('title'),
        'prompts': article.get('targetPrompts'), 'brand': article.get('brandSnapshot'),
        'contract': article.get('writerContractVersion'),
    }, sort_keys=True)
    report.setdefault('candidateKeys', {})[claim_obj['id']] = _claim_candidate_signature(
        article, claim_obj, unit, bank, profile, context_common,
    )


def remember(article, report=None):
    report = report or article.get('verification')
    if not report or report.get('mode') != 'ai':
        return
    cache = article.setdefault('verificationCache', {})
    by_id = {c['id']: c for c in report.get('claims', [])}
    report_cand_keys = report.get('candidateKeys') or {}
    evidence_unchanged = report.get('evidenceHash') == evidence_hash(article)
    bank = profile = context_common = None
    for unit in report.get('units', []):
        classification = report.get('classifications', {}).get(unit['id'])
        key = report.get('reuseKeys', {}).get(unit['id'])
        extract_key = (report.get('extractKeys') or {}).get(unit['id'])
        if classification and key:
            unit_claims = [copy.deepcopy(by_id[cid]) for cid in classification['claimIds'] if cid in by_id]
            prev_entry = cache.get(unit['id'])
            prev_cand_keys = (prev_entry.get('candidateKeys') or {}) if (prev_entry and prev_entry.get('key') == key) else {}
            candidate_keys = {}
            for c in unit_claims:
                if not (c.get('checked') and c.get('verdict') == 'supported'):
                    continue
                if c['id'] in report_cand_keys:
                    candidate_keys[c['id']] = report_cand_keys[c['id']]
                elif c['id'] in prev_cand_keys:
                    candidate_keys[c['id']] = prev_cand_keys[c['id']]
                elif evidence_unchanged:
                    if bank is None:
                        from ...agent.verification import build_verification_bank
                        from ...agent.brand_evidence import brand_chunks
                        bank = build_verification_bank(article)
                        profile = brand_chunks(article)
                        context_common = report.get('contextCommon') or digest({
                            'version': CACHE_VERSION, 'policy': report['policyVersion'],
                            'model': article.get('model'), 'title': article.get('title'),
                            'prompts': article.get('targetPrompts'), 'brand': article.get('brandSnapshot'),
                            'contract': article.get('writerContractVersion'),
                        }, sort_keys=True)
                    ck = _claim_candidate_signature(
                        article, c, unit, bank, profile, context_common,
                    )
                    candidate_keys[c['id']] = ck
                    report.setdefault('candidateKeys', {})[c['id']] = ck
            cache[unit['id']] = {
                'key': key,
                'extractKey': extract_key,
                'classification': copy.deepcopy(classification),
                'claims': unit_claims,
                'candidateKeys': candidate_keys,
            }
    # Bound storage to the latest plan, never retain an unbounded version ledger.
    current = {u['id'] for u in report.get('units', [])}
    article['verificationCache'] = {uid: value for uid, value in cache.items() if uid in current}


def seed(article, report):
    cache = article.get('verificationCache', {})
    extract_common = digest({'version': CACHE_VERSION, 'policy': report['policyVersion'],
                             'model': article.get('model'), 'title': article.get('title')}, sort_keys=True)
    context_common = digest({'version': CACHE_VERSION, 'policy': report['policyVersion'],
                             'model': article.get('model'), 'title': article.get('title'),
                             'prompts': article.get('targetPrompts'), 'brand': article.get('brandSnapshot'),
                             'contract': article.get('writerContractVersion')}, sort_keys=True)
    common = digest({'version': CACHE_VERSION, 'policy': report['policyVersion'],
                     'model': article.get('model'), 'title': article.get('title'),
                     'prompts': article.get('targetPrompts'), 'brand': article.get('brandSnapshot'),
                     'contract': article.get('writerContractVersion'), 'evidence': evidence_hash(article)}, sort_keys=True)
    report['contextCommon'] = context_common
    report['candidateKeys'] = {}
    report['reuseKeys'] = {u['id']: signature(article, u, common) for u in report['units']}
    report['extractKeys'] = {u['id']: extraction_signature(article, u, extract_common) for u in report['units']}
    reused_units = reused_claims = reused_extractions = 0
    bank = profile = None
    for unit in report['units']:
        saved = cache.get(unit['id'])
        if saved and saved['key'] == report['reuseKeys'][unit['id']]:
            report['classifications'][unit['id']] = copy.deepcopy(saved['classification'])
            saved_cand_keys = saved.get('candidateKeys') or {}
            for claim in saved['claims']:
                report['claims'].append({**copy.deepcopy(claim), 'reused': True})
                if claim['id'] in saved_cand_keys:
                    report['candidateKeys'][claim['id']] = saved_cand_keys[claim['id']]
            reused_units += 1
            reused_claims += sum(c.get('checked', False) for c in saved['claims'])
        elif saved and saved.get('extractKey') and saved['extractKey'] == report['extractKeys'][unit['id']]:
            # Evidence changed while text stayed identical: reuse extracted claims, and keep
            # already-supported claims whose candidate evidence pool is byte-for-byte unchanged.
            report['classifications'][unit['id']] = copy.deepcopy(saved['classification'])
            saved_cand_keys = saved.get('candidateKeys') or {}
            if saved_cand_keys and bank is None:
                from ...agent.verification import build_verification_bank
                from ...agent.brand_evidence import brand_chunks
                bank = build_verification_bank(article)
                profile = brand_chunks(article)
            for claim in saved['claims']:
                prev_ck = saved_cand_keys.get(claim['id'])
                if prev_ck and claim.get('checked') and claim.get('verdict') == 'supported':
                    cur_ck = _claim_candidate_signature(article, claim, unit, bank, profile, context_common)
                    if cur_ck == prev_ck:
                        report['claims'].append({**copy.deepcopy(claim), 'reused': True})
                        report['candidateKeys'][claim['id']] = cur_ck
                        reused_claims += 1
                        continue
                report['claims'].append(_reset_claim_for_recheck(claim))
            reused_extractions += 1
    report['reuse'] = {'units': reused_units, 'checkedClaims': reused_claims, 'extractions': reused_extractions}
