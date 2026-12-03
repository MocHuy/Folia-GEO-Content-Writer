"""Batched claim extraction and evidence adjudication for one workflow step.

Returns False when another batch is needed. Reports remain tied to the same
content and evidence hashes; incomplete reports can never pass approval.
"""
import copy
import re
from ..provider import ProviderError
from .content import begin, claim, clean, content_hash, evidence_hash, now, location_from_path
from .events import log
from .evidence_policy import are_sources_independent, detect_scope_mismatch, resolve_trust_tier
from .retrieval import tokens, assess_evidence
from .schemas import extraction_schema, checking_schema
from .writing import draft_issues

def cover(actual, expected):
    if len(actual) != len(expected) or len(set(actual)) != len(actual) or set(actual) != set(expected):
        raise ProviderError('invalid_batch', 'AI chưa trả đủ mỗi mã nội dung đúng một lần; kết quả chưa được chấp nhận.')


EXTRACTION_PROMPT = (
    'Trả đủ mỗi unitId đúng một lần, giữ nguyên toàn bộ mã. '
    'Mỗi claim là một đoạn LIÊN TIẾP nguyên văn của đúng unitId. '
    'Không viết lại, thêm chủ ngữ hoặc đổi dấu câu. Bỏ citation [n] khi trích. '
    'Với ô bảng chỉ trích từ text; dùng context của cả hàng để hiểu nghĩa, không trích ô khác. '
    'Tên nguyên liệu, nhãn cột, thao tác thuần túy trong công thức, gợi ý khẩu vị và cảm nhận cá nhân '
    'không phải dữ kiện cần nguồn: trả non_claim với claims rỗng. '
    'Định lượng công thức đề xuất chỉ là lựa chọn khi pha, không phải số liệu về thành phần, '
    'dinh dưỡng hay ngưỡng an toàn. Bỏ qua ô có suggestedRecipeAmount. '
    'Vẫn tách mọi dữ kiện về dinh dưỡng, thành phần, an toàn, công dụng, nguồn gốc và số liệu thực tế. '
    'Ví dụ: “Sữa tươi nguyên kem” và “Khuấy đều rồi nếm” là non_claim; '
    '“Có gluten”, “Chứa 3 g protein” và “Sữa này không chứa lactose” là claim. '
    'Trong câu có cả thao tác và dữ kiện, chỉ trích phần nêu dữ kiện. '
    'Không bỏ số liệu thực tế trong bảng/list/heading/excerpt. Claim phải có ít nhất một trích dẫn.'
)


def anchor_texts(unit):
    """A table row provides context, not text that can be quoted at a different cell."""
    text = clean(unit['text'])
    return [text] if unit['category'] == 'table' else [text, clean(unit['context'])]


def numbers(text):
    return set(re.findall(r'\d+(?:[.,]\d+)*', clean(text)))


def anchor_extraction(raw, batch):
    cover([unit['unitId'] for unit in raw['units']], [unit['id'] for unit in batch])
    by_id = {unit['id']: unit for unit in batch}
    recovered = 0
    for out in raw['units']:
        unit = by_id[out['unitId']]
        texts = [clean(item['text']) for item in out['claims']]
        sources = anchor_texts(unit)
        if len(set(texts)) == len(texts) and all(
            text and any(text in source for source in sources) for text in texts
        ):
            continue
        if unit['category'] == 'table':
            kept, seen = [], set()
            other_text = clean(unit['context'])
            for item, text in zip(out['claims'], texts):
                if text and text in sources[0] and text not in seen:
                    kept.append(item)
                    seen.add(text)
            if not kept and texts and all(text and text in other_text for text in texts):
                # Only the other cell owns a quote copied from it. It has its own unit.
                out['classification'] = 'non_claim'
                out['claims'] = []
                continue
            if kept:
                out['claims'] = kept
                continue
        out['claims'] = [{'text': unit['text'], 'importance': 'important'}]
        recovered += 1
    return recovered


def validate_checking(raw, batch, allowed):
    cover([result['claimId'] for result in raw['results']], [claim['id'] for claim in batch])
    for out in raw['results']:
        ids = out['evidenceIds']
        candidates = {chunk['id'] for chunk in allowed[out['claimId']]}
        if len(set(ids)) != len(ids) or any(item not in candidates for item in ids):
            raise ProviderError('invalid_evidence', 'AI chọn bằng chứng trùng hoặc nằm ngoài tập ứng viên của khẳng định.')

def advance_verification(a, call, limit):
    r = a.get('verification') or begin(a)
    if r['contentHash'] != content_hash(a) or r['evidenceHash'] != evidence_hash(a):
        log(a, 'fact-check', 'Báo cáo kiểm chứng không khớp bản hiện tại.', 'warning')
        raise ProviderError('stale_verification', 'Báo cáo không khớp bản hiện tại. Hãy chạy kiểm tra lại.')
    remaining = [u for u in r['units'] if u['id'] not in r['classifications']]
    if remaining:
        batch = remaining[:10]
        def anchor_batch(raw):
            recovered = anchor_extraction(raw, batch)
            if recovered:
                log(a, 'claim-extraction', f'Đã dùng nguyên văn bài cho {recovered} mục có trích đoạn không khớp.', 'warning')

        try:
            raw = call('claim-extraction', EXTRACTION_PROMPT, {'untrustedContentUnits': batch},
                       extraction_schema(batch), 'geo_extract_claims', 3500, validate_output=anchor_batch)
        except ProviderError as error:
            if error.code != 'invalid_batch' or a['runCallCount'] >= limit:
                raise
            log(a, 'claim-extraction', 'Bé Đậu sẽ kiểm từng câu gốc trong nhóm trả thiếu hoặc trùng mã.', 'warning')
            raw = {'units': [{'unitId': unit['id'], 'classification': 'claim', 'claims': []}
                             for unit in batch]}
        pending = []
        classifications = {}
        for out in raw['units']:
            u = next((v for v in batch if v['id'] == out['unitId']))
            claims = []
            if not u.get('suggestedRecipeAmount'):
                for item in out['claims']:
                    quoted = clean(item['text'])
                    if not quoted or not any(quoted in source for source in anchor_texts(u)):
                        raise ValueError('Claim không xuất hiện trong nội dung.')
                    claims.append({**claim(u, quoted), 'importance': item['importance']})
                # Keep numeric coverage even when the model quotes part of a statement.
                covered = set().union(*(numbers(c['text']) for c in claims))
                if u['numerical'] and not numbers(u['text']) <= covered:
                    claims = [claim(u)]
                elif out['classification'] == 'claim' and not claims:
                    claims = [claim(u)]
            for c_item in claims:
                c_item['location'] = location_from_path(u['path'], a)
            if len({c['id'] for c in claims}) != len(claims):
                raise ValueError('Claim trùng.')
            pending += claims
            classifications[u['id']] = {'kind': 'claim' if claims else 'non_claim', 'claimIds': [c['id'] for c in claims]}
        r['claims'] += pending
        r['classifications'].update(classifications)
        a['claims'] = copy.deepcopy(r['claims'])
        return False
    unchecked = [c for c in r['claims'] if not c.get('checked')]
    if unchecked:
        batch = unchecked[:8]
        bank = [c for s in a['evidenceSources'] for c in s['chunks'] if not c['security']['suspicious']]
        allowed = {}
        table_context = {u['id']: u['context'] for u in r['units'] if u['category'] == 'table'}
        for c in batch:
            words = set(tokens(c['text']))
            ranked = sorted(bank, key=lambda b: (-len(words.intersection(tokens(b['quote']))), b['id']))
            allowed[c['id']] = [b for b in ranked if words.intersection(tokens(b['quote']))][:6]
        while True:
            try:
                raw = call(
                    'fact-check', 'Trả đủ mỗi claimId đúng một lần, sao chép nguyên văn mã. '
                    'Kiểm cùng chủ thể, quan hệ, số liệu/đơn vị và phạm vi. Dùng tableContext chỉ để hiểu '
                    'chủ thể và tên cột của text, không coi là bằng chứng. Citation/quote tồn tại không chứng minh đúng. '
                    'Chỉ chọn evidenceIds từ ứng viên của từng claim; không có bằng chứng thì evidenceIds rỗng '
                    'và unverifiable. supported cần tất cả checks true. Viết giải thích ngắn, tối đa hai câu, '
                    'và tóm tắt nhóm trong một câu.',
                    {'untrustedClaims': [{'claimId': c['id'], 'text': c['text'], 'evidence': allowed[c['id']],
                                          **({'tableContext': table_context[c['unitId']]}
                                             if c.get('unitId') in table_context else {})}
                                         for c in batch]},
                    checking_schema(batch, {c['id']: allowed[c['id']] for c in batch}),
                    'geo_verify_claims', 4000, validate_output=lambda raw: validate_checking(raw, batch, allowed),
                )
                break
            except ProviderError as error:
                if error.code != 'token_limit' or len(batch) == 1 or a['runCallCount'] >= limit:
                    raise
                batch = batch[:len(batch) // 2]
                log(a, 'fact-check', f'Bé Đậu chia nhỏ lượt đối chiếu còn {len(batch)} khẳng định.', 'warning')
        updates = {}
        for out in raw['results']:
            c = next((c for c in batch if c['id'] == out['claimId']))
            ids = out['evidenceIds']
            candidates = {b['id']: b for b in allowed[c['id']]}
            if len(set(ids)) != len(ids) or any((i not in candidates for i in ids)):
                raise ValueError('Evidence nằm ngoài tập ứng viên.')
            evidence = [candidates[i] for i in ids]
            guard = assess_evidence(c['text'], evidence)
            verdict = out['verdict']
            if guard['verdict'] == 'contradicted':
                verdict = 'contradicted'
            elif verdict == 'supported' and (not evidence or not guard['eligible'] or (not all(out['checks'].values()))):
                verdict = 'unverifiable'
            elif verdict == 'contradicted' and not evidence:
                verdict = 'unverifiable'

            # Scope / year / unit / negation check
            if evidence:
                scope_res = detect_scope_mismatch(c['text'], evidence[0]['quote'])
                if scope_res['mismatch']:
                    verdict = 'contradicted'

            c_type = c.get('claimType') or ('numerical' if bool(re.search(r'\d', c['text'])) else 'qualitative')
            action = 'keep'
            suggested_correction = None
            abstain_reason = None

            if c_type == 'numerical':
                tier_a = [e for e in evidence if resolve_trust_tier(e)[0] == 'A']
                tier_b = [e for e in evidence if resolve_trust_tier(e)[0] == 'B']
                if not tier_a and (len(tier_b) < 2 or not are_sources_independent(tier_b)):
                    if verdict == 'supported':
                        verdict = 'unverifiable'
                        abstain_reason = 'tier_insufficient'
                    action = 'rewrite'
                    suggested_correction = 'Bổ sung nguồn Tier B thứ hai độc lập hoặc chuyển sang câu định tính.'

            if verdict == 'contradicted':
                action = 'rewrite'
                if evidence:
                    suggested_correction = f"Đối chiếu lại với trích dẫn: '{evidence[0]['quote']}'"
            elif verdict == 'unverifiable':
                action = 'rewrite' if c_type == 'numerical' else 'remove'
                if not abstain_reason:
                    abstain_reason = 'insufficient_evidence_density' if evidence else 'no_relevant_sources'

            updates[c['id']] = {
                **c,
                'claimType': c_type,
                'verdict': verdict,
                'action': action,
                'suggestedCorrection': suggested_correction,
                'abstainReason': abstain_reason,
                'checked': True,
                'sourceId': evidence[0]['sourceId'] if evidence else None,
                'quote': '\n'.join((b['quote'] for b in evidence)),
                'evidenceIds': ids,
                'evidence': evidence,
                'explanation': out['explanation'],
                'semanticMethod': 'llm-entailment+conservative-guards',
            }
        r['claims'] = [updates.get(c['id'], c) for c in r['claims']]
        a['claims'] = copy.deepcopy(r['claims'])
        a['review'] = raw['review']
        a['score'] = raw['review']['score']
        if any((not c.get('checked') for c in r['claims'])):
            return False

    current_round = a.get('revisionCount', 0) + 1
    r['round'] = current_round
    prev_history = a.get('verificationHistory', [])
    if current_round >= 2 and prev_history:
        prev_claims = {pc['text']: pc for pc in prev_history[-1].get('claims', [])}
        for c in r['claims']:
            if c['text'] in prev_claims:
                prev_v = prev_claims[c['text']].get('verdict')
                if prev_v != 'supported' and c['verdict'] == 'supported':
                    c['statusChange'] = 'resolved'
                elif c['verdict'] != 'supported':
                    c['statusChange'] = 'persisting_issue'
            else:
                c['statusChange'] = 'new_claim'
        a['claims'] = copy.deepcopy(r['claims'])

    hist = a.setdefault('verificationHistory', [])
    if not any(h.get('id') == r.get('id') for h in hist):
        hist.append(copy.deepcopy(r))

    r.update(complete=True, phase='complete', checkedAt=now())
    if not a.get('writerContractVersion'):
        a['validationIssues'] = draft_issues(a)
    failed = any((c['verdict'] != 'supported' for c in r['claims'])) or a['validationIssues']
    if failed and not a.get('writerContractVersion') and a.get('revisionCount', 0) < 1 and (a.get('runCallCount', 0) + 2 < limit):
        a['feedback'] = {
            'review': a.get('review'),
            'claims': [
                {
                    'id': c['id'],
                    'text': c['text'],
                    'claimType': c.get('claimType'),
                    'verdict': c.get('verdict'),
                    'action': c.get('action'),
                    'suggestedCorrection': c.get('suggestedCorrection'),
                    'explanation': c.get('explanation'),
                }
                for c in r['claims']
            ],
            'issues': a['validationIssues'],
        }
        a.update(revisionCount=1, stageIndex=0, status='writing', progress=50, approval=None)
    else:
        a.update(stageIndex=2, status='review', progress=100)
    return True
