"""Claim-level evidence decisions. The rubric is a product rule, not a trust score."""
import re

from .evidence_policy import are_sources_independent, detect_scope_mismatch, numerical_tier_sufficient, resolve_trust_tier, negation_conflict
from .retrieval import assess_evidence
from .brand_evidence import (
    BRAND_WEBSITE_LABEL,
    LABEL,
    brand_chunks,
    brand_website_claim_eligible,
    is_brand_chunk,
    is_brand_website_chunk,
    matches_profile,
)


def number_tokens(text):
    return {float(n.replace(',', '.')) for n in re.findall(r'\d+(?:[.,]\d+)?', text)}


def overlapping_ranges(left, right):
    pattern = r'(\d+(?:[.,]\d+)?)\s*(?:-|–|đến|to)\s*(\d+(?:[.,]\d+)?)\s*(giờ|hours?|h|phút|minutes?)\b'
    def ranges(text):
        return [(float(a.replace(',', '.')), float(b.replace(',', '.')),
                 'hours' if unit in {'giờ', 'hour', 'hours', 'h'} else 'minutes')
                for a, b, unit in re.findall(pattern, text.casefold())]
    return any(unit == other_unit and max(a, c) <= min(b, d)
               for a, b, unit in ranges(left) for c, d, other_unit in ranges(right))


def citation_pairs(article, claim):
    path = (claim.get('location') or {}).get('path', '').split('.sentence.')[0]
    refs = article.get('citations', [])
    if path == 'title':
        allowed = {'title', 'excerpt', 'content.0.paragraphs.0'}
        return {(r['sourceId'], r['chunkId']) for r in refs if r.get('location') in allowed}
    if path.startswith('content.') and path.endswith('.heading'):
        prefix = path.removesuffix('.heading') + '.'
        return {(r['sourceId'], r['chunkId']) for r in refs
                if r.get('location') == path or str(r.get('location') or '').startswith(prefix)}
    return {(r['sourceId'], r['chunkId']) for r in refs if r.get('location') == path}


def _alternative_numeric_branches(claim_text):
    """Split a claim listing alternative numeric options (e.g. '90-95°C hoặc 92-98°C') into branches."""
    if not re.search(r'\b(?:hoặc|hay|or)\b', claim_text, re.IGNORECASE):
        return []
    parts = [p.strip() for p in re.split(r'\b(?:hoặc|hay|or)\b', claim_text, flags=re.IGNORECASE) if p.strip()]
    numeric_parts = [(idx, part, number_tokens(part)) for idx, part in enumerate(parts) if number_tokens(part)]
    return numeric_parts if len(numeric_parts) >= 2 else []


def assess_claim(claim, output, candidates, *, article=None):
    """Keep semantic judgments per chunk; never count a merely related B source."""
    bank = {c['id']: c for c in candidates}
    selected = [bank[i] for i in output['evidenceIds']]
    judgments = {r['evidenceId']: r for r in output.get('assessments', [])}
    alt_branches = _alternative_numeric_branches(claim['text'])
    covered_branches = set()
    branch_row_indices = []
    rows, supports, refutes = [], [], []
    for chunk in selected:
        judgment = judgments.get(chunk['id'])
        checks = judgment['checks'] if judgment else output['checks']
        guard = assess_evidence(claim['text'], [chunk])
        scope = detect_scope_mismatch(claim['text'], chunk['quote'])
        detail_reason = judgment['reason'] if judgment else output['explanation']
        if judgment:
            relation = judgment['relation']
        else:
            # Compatibility with saved/provider responses without per-chunk judgments.
            relation = ('entails' if output['verdict'] == 'supported' and all(checks.values())
                        and guard['eligible'] else 'refutes' if guard['verdict'] == 'contradicted' else 'neutral')
            if (relation == 'refutes' and checks['subject'] and scope['mismatch']
                    and scope['type'] in {'quantity', 'negation'}):
                # Legacy global scope=false also covered wrong quantities. A strong
                # lexical guard can still establish a direct same-subject conflict.
                checks = {**checks, 'scope': True}
                detail_reason = scope['reason']
        quote_nums = number_tokens(chunk['quote'])
        missing_numbers = not number_tokens(claim['text']) <= quote_nums
        matched_branch = False
        if relation == 'entails' and all(checks.values()) and alt_branches and (scope['mismatch'] or missing_numbers):
            # A claim contrasting two alternative ranges ("90-95°C hoặc 92-98°C") may draw each branch
            # from a different supporting passage; accept this passage if it cleanly backs >= 1 branch.
            for b_idx, b_text, b_nums in alt_branches:
                if b_nums <= quote_nums and not detect_scope_mismatch(b_text, chunk['quote'])['mismatch']:
                    covered_branches.add(b_idx)
                    matched_branch = True
        if relation == 'entails' and (not all(checks.values()) or ((scope['mismatch'] or missing_numbers) and not matched_branch)):
            relation = 'neutral'
            detail_reason = (scope['reason'] if scope['mismatch'] else
                             'Đoạn nguồn chưa chứa đủ số liệu của khẳng định.' if missing_numbers else
                             'Đoạn nguồn chưa khớp đủ các điều kiện của khẳng định.')
        if relation == 'refutes' and not (checks['subject'] and checks['scope']):
            relation = 'neutral'
            detail_reason = 'Nguồn khác chủ thể hoặc điều kiện; chưa trực tiếp bác bỏ khẳng định.'
        if relation == 'refutes' and overlapping_ranges(claim['text'], chunk['quote']) and not negation_conflict(claim['text'], chunk['quote']):
            relation = 'neutral'
            detail_reason = 'Các khoảng số liệu giao nhau; riêng khác biệt này chưa chứng minh khẳng định bị bác bỏ.'
        if is_brand_chunk(chunk) and (relation != 'entails' or not judgment or not article
                or chunk not in brand_chunks(article) or not matches_profile(claim, article, chunk)):
            # Profile is neither independent evidence nor a way to refute an outside source.
            continue
        if relation == 'entails':
            supports.append(chunk)
        elif relation == 'refutes':
            refutes.append(chunk)
        tier = None if is_brand_chunk(chunk) else resolve_trust_tier(chunk)[0]
        published = chunk.get('publishedAt', chunk.get('metadata', {}).get('publishedAt'))
        if matched_branch and relation == 'entails':
            branch_row_indices.append((len(rows), chunk['id']))
        rows.append({'evidenceId': chunk['id'], 'sourceId': chunk['sourceId'], 'quote': chunk['quote'],
                     'relation': relation, 'tier': tier,
                     'checks': checks, 'reason': detail_reason,
                     'currency': judgment.get('currency', 'unknown') if judgment and published else 'unknown',
                     'publishedAt': published})

    # If alternative numeric branches were used, EVERY branch must be backed by >= 1 entailing chunk;
    # otherwise revoke partial-branch support so no fabricated alternative number can sneak through.
    if branch_row_indices and len(covered_branches) < len(alt_branches):
        revoked_ids = {cid for _, cid in branch_row_indices}
        supports = [c for c in supports if c['id'] not in revoked_ids]
        for row_idx, _ in branch_row_indices:
            rows[row_idx]['relation'] = 'neutral'
            rows[row_idx]['reason'] = 'Chưa có đủ đoạn nguồn phủ toàn bộ các khoảng số liệu trong khẳng định.'

    def _first_party_numeric_ok(passages):
        if any(is_brand_chunk(e) for e in passages):
            return True
        return bool(
            article is not None
            and brand_website_claim_eligible(claim)
            and any(is_brand_website_chunk(e, article) for e in passages)
        )

    numerical = claim.get('claimType') == 'numerical' or bool(re.search(r'\d', claim['text']))
    a = [e for e in supports if resolve_trust_tier(e)[0] == 'A']
    sufficient_tier = not numerical or numerical_tier_sufficient(supports) or _first_party_numeric_ok(supports)
    bound_supports = supports
    reason = None
    if supports and refutes:
        verdict, reason = 'unverifiable', 'evidence_conflict'
        explanation = 'Các đoạn nguồn vừa hỗ trợ vừa bác bỏ cùng khẳng định; cần làm rõ mẫu sản phẩm và điều kiện trước khi kết luận.'
    elif refutes:
        verdict = 'contradicted'
        explanation = 'Có đoạn nguồn trực tiếp bác bỏ khẳng định trong cùng chủ thể và phạm vi. ' + next(r['reason'] for r in rows if r['relation'] == 'refutes')
    elif supports and sufficient_tier:
        verdict = 'supported'
        explanation = 'Các đoạn nguồn trực tiếp hỗ trợ khẳng định và đáp ứng quy tắc bằng chứng.'
    else:
        verdict = 'unverifiable'
        reason = 'tier_insufficient' if supports else 'no_relevant_sources'
        explanation = ('Số liệu chưa có một nguồn Tier A hoặc hai nguồn Tier B độc lập trực tiếp hỗ trợ.'
                       if supports else 'Chưa có đoạn nguồn trực tiếp hỗ trợ đầy đủ chủ thể, nội dung, số liệu và phạm vi.')
    pairs = citation_pairs(article, claim) if article is not None else None
    binding = 'unknown'
    if pairs is not None and article.get('writerContractVersion'):
        # The claim passes on the passages it cites. A supporting passage the checker found but the
        # sentence did not cite is only a hint to cite it; it must not lower an adequately cited claim.
        cited = [e for e in supports if is_brand_chunk(e) or (e['sourceId'], e['id']) in pairs]
        bound_supports = cited
        cited_sufficient = bool(cited) and (not numerical or numerical_tier_sufficient(cited) or _first_party_numeric_ok(cited))
        binding = 'pass' if cited and len(cited) == len(supports) else 'partial' if cited_sufficient else 'fail'
        if verdict == 'supported' and not cited_sufficient:
            verdict, reason = 'unverifiable', 'citation_mismatch'
            explanation = 'Đã tìm thấy bằng chứng hỗ trợ nhưng trích dẫn tại câu chưa trỏ đủ các đoạn nguồn dùng để kết luận.'
        elif verdict == 'supported' and binding == 'partial':
            explanation += ' Còn đoạn nguồn hỗ trợ chưa được trích tại câu; có thể thêm để người đọc đối chiếu.'
    bound_ids = {e['id'] for e in bound_supports}
    dates = [r['currency'] for r in rows if r['evidenceId'] in bound_ids]
    metrics = {
        'directSupport': 'pass' if supports else 'fail',
        'scope': 'pass' if supports else 'unknown',
        'independence': 'pass' if (are_sources_independent(supports) or _first_party_numeric_ok(supports)) else 'fail' if numerical and not a else 'unknown',
        'tierSufficiency': 'pass' if bound_supports and (not numerical or numerical_tier_sufficient(bound_supports) or _first_party_numeric_ok(bound_supports)) else 'fail',
        'currency': 'fail' if 'fail' in dates else 'pass' if dates and set(dates) == {'pass'} else 'unknown',
        'consistency': 'fail' if supports and refutes else 'pass' if supports or refutes else 'unknown',
        'citationBinding': binding,
    }
    relations = {r['evidenceId']: r['relation'] for r in rows}
    selected = [e for e in selected if e['id'] in relations]
    selected.sort(key=lambda e: ({'entails': 0, 'refutes': 1, 'neutral': 2}[relations[e['id']]],
                                 not is_brand_chunk(e) and pairs is not None and (e['sourceId'], e['id']) not in pairs,
                                 is_brand_chunk(e)))
    if verdict == 'supported' and any(is_brand_chunk(e) for e in supports):
        explanation = LABEL + ': hồ sơ mô tả thành phần của sản phẩm, không xác nhận công dụng. ' + explanation
    elif verdict == 'supported' and article is not None and any(is_brand_website_chunk(e, article) for e in supports) and not numerical_tier_sufficient(supports):
        explanation = BRAND_WEBSITE_LABEL + ': xác nhận quy cách/signature sản phẩm của thương hiệu. ' + explanation
    return {'verdict': verdict, 'abstainReason': reason, 'explanation': explanation,
            'evidenceAssessment': {'method': 'claim-evidence-rubric-v1', 'metrics': metrics, 'items': rows},
            'checks': output['checks'], 'evidence': selected, 'evidenceIds': [e['id'] for e in selected],
            'modelVerdict': output['verdict'], 'modelExplanation': output['explanation']}
