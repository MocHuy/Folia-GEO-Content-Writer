"""Claim-level evidence decisions. The rubric is a product rule, not a trust score."""
import re

from .evidence_policy import are_sources_independent, detect_scope_mismatch, resolve_trust_tier, negation_conflict
from .retrieval import assess_evidence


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
    return {(r['sourceId'], r['chunkId']) for r in article.get('citations', []) if r.get('location') == path}


def assess_claim(claim, output, candidates, *, article=None):
    """Keep semantic judgments per chunk; never count a merely related B source."""
    bank = {c['id']: c for c in candidates}
    selected = [bank[i] for i in output['evidenceIds']]
    judgments = {r['evidenceId']: r for r in output.get('assessments', [])}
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
        missing_numbers = not number_tokens(claim['text']) <= number_tokens(chunk['quote'])
        if relation == 'entails' and (not all(checks.values()) or scope['mismatch'] or missing_numbers):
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
        if relation == 'entails':
            supports.append(chunk)
        elif relation == 'refutes':
            refutes.append(chunk)
        tier = resolve_trust_tier(chunk)[0]
        published = chunk.get('publishedAt', chunk.get('metadata', {}).get('publishedAt'))
        rows.append({'evidenceId': chunk['id'], 'sourceId': chunk['sourceId'], 'quote': chunk['quote'],
                     'relation': relation, 'tier': tier,
                     'checks': checks, 'reason': detail_reason,
                     'currency': judgment.get('currency', 'unknown') if judgment and published else 'unknown',
                     'publishedAt': published})

    numerical = claim.get('claimType') == 'numerical' or bool(re.search(r'\d', claim['text']))
    a = [e for e in supports if resolve_trust_tier(e)[0] == 'A']
    b = [e for e in supports if resolve_trust_tier(e)[0] == 'B']
    sufficient_tier = not numerical or bool(a) or are_sources_independent(b)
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
        binding = 'pass' if supports and all((e['sourceId'], e['id']) in pairs for e in supports) else 'fail'
        if verdict == 'supported' and binding != 'pass':
            verdict, reason = 'unverifiable', 'citation_mismatch'
            explanation = 'Đã tìm thấy bằng chứng hỗ trợ nhưng trích dẫn tại câu chưa trỏ đủ các đoạn nguồn dùng để kết luận.'
    metrics = {
        'directSupport': 'pass' if supports else 'fail',
        'scope': 'pass' if supports else 'unknown',
        'independence': 'pass' if are_sources_independent(supports) else 'fail' if numerical and not a else 'unknown',
        'tierSufficiency': 'pass' if sufficient_tier and supports else 'fail',
        'currency': ('fail' if any(r['currency'] == 'fail' for r in rows if r['relation'] == 'entails') else
                     'pass' if supports and all(r['currency'] == 'pass' for r in rows if r['relation'] == 'entails') else 'unknown'),
        'consistency': 'fail' if supports and refutes else 'pass' if supports or refutes else 'unknown',
        'citationBinding': binding,
    }
    if verdict == 'supported' and metrics['currency'] == 'fail':
        verdict, reason = 'unverifiable', 'time_scope_mismatch'
        explanation = 'Bằng chứng chưa phù hợp mốc thời gian của khẳng định; cần giới hạn phạm vi hoặc bổ sung nguồn.'
    relations = {r['evidenceId']: r['relation'] for r in rows}
    selected.sort(key=lambda e: {'entails': 0, 'refutes': 1, 'neutral': 2}[relations[e['id']]])
    return {'verdict': verdict, 'abstainReason': reason, 'explanation': explanation,
            'evidenceAssessment': {'method': 'claim-evidence-rubric-v1', 'metrics': metrics, 'items': rows},
            'checks': output['checks'], 'evidence': selected, 'evidenceIds': [e['id'] for e in selected],
            'modelVerdict': output['verdict'], 'modelExplanation': output['explanation']}
