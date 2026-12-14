"""Backend-only N3 -> editorial adapter. Never accepts reports from a browser."""

from backend.paths import ROOT
import copy
import itertools
import re

from backend.api.errors import ApiError
from backend.shared.crypto_utils import clean, content_hash, evidence_hash


def validate_persisted_evidence(store, article):
    if article.get('engine') != 'ai':
        return
    try:
        for source in article.get('evidenceSources', []):
            research = getattr(store, 'research_client', None)
            if source.get('origin') == 'web' and hasattr(research, 'eligible_sources'):
                allowed, _ = research.eligible_sources([source])
                if not allowed:
                    raise ValueError('Evidence outside current domain policy.')
                from urllib.parse import urlsplit
                tier = research.get_trust_tier(urlsplit(source['originalUrl']).hostname)
                if source.get('effectiveTrustTier', source.get('trustTier', 'C')) != tier:
                    raise ValueError('Evidence tier policy changed; research again.')
            ref = store.source_repo.evidence_ref(source)
            resolved = store.source_repo.resolve_evidence(ref)
            if ref['newsroomId'] != getattr(store, 'newsroom_id', article.get('newsroomId', 'default')):
                raise ValueError('Wrong newsroom.')
            bank = {c['id']: c for c in resolved['chunks']}
            for chunk in source['chunks']:
                if any(chunk.get(k) != bank[chunk['id']].get(k) for k in ('quote', 'sourceId', 'snapshotId', 'originalUrl')):
                    raise ValueError('Changed evidence.')
    except (ValueError, KeyError, TypeError):
        raise ApiError(409, 'Bằng chứng thiếu snapshot đã lưu hoặc không khớp nguồn gốc.') from None


def grounding_errors(article, claims):
    from backend.agent.evidence_policy import are_sources_independent, resolve_trust_tier
    bank = {c['id']: {**c, 'origin': s.get('origin'), 'domain': s.get('domain', c.get('domain'))}
            for s in article.get('evidenceSources', []) for c in s.get('chunks', [])}
    from backend.agent.brand_evidence import brand_chunks, matches_profile
    profile_bank = {p['id']: p for p in brand_chunks(article)}
    errors = []
    for claim in claims:
        if claim.get('verdict') != 'supported':
            continue
        ids = claim.get('evidenceIds', [])
        profile = [profile_bank[i] for i in ids if i in profile_bank]
        if any(p not in claim.get('evidence', []) or not matches_profile(claim, article, p) for p in profile):
            errors.append('Mô tả sản phẩm không khớp hồ sơ thương hiệu của bài.')
        chunks = [bank[i] for i in ids if i in bank and i not in profile_bank]
        if not ids or len(chunks) + len(profile) != len(ids):
            errors.append('Claim thiếu bằng chứng trong snapshot hiện tại.')
            continue
        if article.get('engine') == 'ai' and any(c.get('origin') != 'web' for c in chunks):
            errors.append('Bài AI cần bằng chứng web, không dùng nguồn fixture.')
        if article.get('engine') == 'ai' and (claim.get('claimType') in {'numerical', 'quantitative'} or re.search(r'\d', clean(claim.get('text')))):
            a = [c for c in chunks if resolve_trust_tier(c)[0] == 'A']
            b = [c for c in chunks if resolve_trust_tier(c)[0] == 'B']
            if not a and not any(pair[0]['sourceId'] != pair[1]['sourceId'] and are_sources_independent(list(pair)) for pair in itertools.combinations(b, 2)):
                errors.append('Số liệu cần một nguồn A hoặc hai nguồn B độc lập.')
    return list(dict.fromkeys(errors))


def normalize_claim_report(report, article):
    from backend.domains.editorial.units import units
    from backend.agent.claim_extraction import extract_atomic_claims
    if hasattr(report, 'to_dict'):
        report = report.to_dict()
    if not isinstance(report, dict):
        raise ApiError(400, 'ClaimReport phải là object.')
    report = copy.deepcopy(report)
    def reject(message):
        raise ApiError(409, message)
    if (report.get('articleId') != article['id'] or report.get('contentVersion') != article.get('contentVersion')
            or report.get('contentHash', '').removeprefix('sha256:') != content_hash(article)
            or report.get('evidenceHash', '').removeprefix('sha256:') != evidence_hash(article)
            or report.get('policyVersion') != 'grounding-python-v2'):
        reject('ClaimReport cũ hoặc không khớp bài/bằng chứng/policy hiện tại.')
    from jsonschema import Draft202012Validator
    import json
    from pathlib import Path
    schema = json.loads((ROOT / 'backend/assets/contracts/n3-03/ClaimReport.schema.json').read_text(encoding='utf-8'))
    if list(Draft202012Validator(schema).iter_errors(report)):
        reject('ClaimReport không đúng contract N3.')
    plan = units(article)
    bank = {c['id']: c for s in article.get('evidenceSources', []) for c in s.get('chunks', [])}
    result = []
    if len({c['id'] for c in report['claims']}) != len(report['claims']):
        reject('ClaimReport chứa ID claim trùng.')
    # All deterministic N3 claims must be covered by same-location anchored text.
    for expected in extract_atomic_claims(article):
        matches = [c for c in report['claims'] if c['location']['path'] == expected['location']['path']]
        joined = ' '.join(clean(c['text']) for c in matches)
        if not matches or not set(re.findall(r'\d+(?:[.,]\d+)*', expected['text'])) <= set(re.findall(r'\d+(?:[.,]\d+)*', joined)):
            reject('ClaimReport bỏ sót đơn vị nội dung hoặc số liệu.')
    for claim in report['claims']:
        location = claim['location']['path']
        matches = [u for u in plan if (u['path'] == location or u['path'].startswith(location + '.')
                   or location.startswith(u['path'] + '.'))
                   and clean(claim['text']) in clean(u['text'] if u['category'] == 'table' else u['context'])]
        if not matches:
            reject('Claim không xuất hiện nguyên văn tại vị trí báo cáo.')
        evidence = []
        for item in claim['evidence']:
            chunk = bank.get(item['chunkId'])
            if (not chunk or chunk['quote'] != item['quote'] or chunk['sourceId'] != item['sourceId']
                    or chunk['snapshotId'] != item['snapshotId'] or chunk.get('security', {}).get('suspicious')
                    or item['startOffset'] != chunk.get('startOffset', chunk.get('start'))
                    or item['endOffset'] != chunk.get('endOffset', chunk.get('end'))):
                reject('Bằng chứng ClaimReport không khớp quote/source/offset của snapshot.')
            evidence.append(copy.deepcopy(chunk))
        if claim['verdict'] == 'supported' and (not evidence or not all(claim['checks'].values())):
            reject('Claim supported chưa đủ checks hoặc bằng chứng.')
        result.append({**claim, 'unitId': matches[0]['id'], 'checked': True,
                       'evidenceIds': [c['id'] for c in evidence], 'evidence': evidence,
                       'sourceId': evidence[0]['sourceId'] if evidence else None,
                       'quote': '\n'.join(c['quote'] for c in evidence)})
    counts = {v: sum(c['verdict'] == v for c in result) for v in ['supported', 'contradicted', 'unverifiable']}
    summary = report['summary']
    if (summary['totalClaims'] != len(result) or any(summary[k] != v for k, v in counts.items())
            or summary['numericalClaims'] != sum(c['claimType'] == 'numerical' for c in result)
            or summary['passGate'] != bool(result and counts['supported'] == len(result))):
        reject('Tổng hợp ClaimReport không khớp các claim gốc.')
    errors = grounding_errors(article, result)
    if errors:
        reject(' '.join(errors))
    return {**report, 'contentHash': content_hash(article), 'evidenceHash': evidence_hash(article),
            'mode': 'ai' if article.get('engine') == 'ai' else 'demo-fixture', 'complete': True,
            'phase': 'complete', 'units': plan if article.get('engine') == 'ai' else [],
            'classifications': {u['id']: {'kind': 'claim' if any(c['unitId'] == u['id'] for c in result) else 'non_claim',
                                'claimIds': [c['id'] for c in result if c['unitId'] == u['id']]} for u in plan},
            'claims': result, 'adapterVersion': 'n3-editorial-v1'}


def attach_claim_report(store, article_id, report):
    from backend.domains.editorial.approval_gate import invalidate
    with store.lock:
        article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
        if not article:
            raise ApiError(404, 'Không tìm thấy bài.')
        checked = normalize_claim_report(report, article)
        with store.atomic_change() as db:
            invalidate(article)
            article.update(verification=checked, claims=copy.deepcopy(checked['claims']))
            store.n5.record('verification', article_id, {'verification': checked,
                            'sourceReport': report.to_dict() if hasattr(report, 'to_dict') else report}, db=db)
        return checked
