"""Offline regressions for refutations crowded out by repeated source chunks."""
from backend.agent.verification import advance_verification, checking_candidates
from backend.agent.eval_revision import revise_eval
from backend.contracts.llm_contracts import validate
from backend.domains.knowledge.factcheck_evaluation import (
    EVIDENCE, GOLD, REVIEW_CASE_IDS, load_suite, review_suite,
)
from backend.domains.knowledge.factcheck_eval_dataset import article_for
from backend.domains.knowledge.source_retrieval import snapshot


def test_uc4_calcium_refutation_reaches_checker_and_claim_report():
    data = review_suite(load_suite('fixture40', GOLD, EVIDENCE))
    cases = [next(c for c in data['cases'] if c['id'] == cid) for cid in REVIEW_CASE_IDS]
    source_ids = dict.fromkeys(sid for case in cases for sid in case['sourceIds'])
    sources = [snapshot(data['sources'][sid]) for sid in source_ids]
    wrong = cases[1]['text']
    article = article_for({'id': 'calcium-regression', 'article': {
        'title': 'Bản kiểm thử', 'excerpt': '', 'content': [
            {'heading': '', 'paragraphs': [wrong], 'list': [], 'table': []}]}}, sources)
    article['brandSnapshot'] = {'forbidden': ''}
    checked = []

    def call(node, prompt, payload, schema, name, budget, **kwargs):
        if name == 'geo_extract_claims':
            result = {'units': [{'unitId': u['id'],
                'classification': 'claim' if u['text'] == wrong else 'non_claim',
                'claims': [{'text': wrong, 'importance': 'important'}] if u['text'] == wrong else []}
                for u in payload['untrustedContentUnits']]}
        else:
            assert name == 'geo_verify_claims'
            rows = []
            for claim in payload['untrustedClaims']:
                evidence = next(e for e in claim['evidence'] if '700mg' in e['quote'])
                assert 'calcium' in evidence['quote']
                assert len(claim['evidence']) <= 6
                checks = dict(subject=True, predicate=True, quantity=False, scope=True)
                rows.append({'claimId': claim['claimId'], 'verdict': 'contradicted',
                    'evidenceIds': [evidence['id']], 'checks': checks,
                    'explanation': 'Nguồn nêu 700mg, câu viết 70mg.',
                    'assessments': [{'evidenceId': evidence['id'], 'relation': 'refutes',
                        'checks': checks, 'currency': 'unknown',
                        'reason': 'Nguồn nêu 700mg, câu viết 70mg.'}]})
                checked.append(claim['claimId'])
            result = {'results': rows, 'review': {'score': 0, 'summary': 'Kiểm thử offline.', 'issues': []}}
        kwargs['validate_output'](result)
        return result

    for _ in range(10):
        if advance_verification(article, call, 32):
            break
    assert article['verification']['complete']
    assert len(checked) == 1
    report = article['claims'][0]
    assert report['verdict'] == 'contradicted'
    assert report['action'] == 'rewrite'
    assert '700mg' in report['evidence'][0]['quote']

    corrected = wrong.replace('70mg', '700mg')

    def writer(node, prompt, payload, schema, name, budget, **kwargs):
        assert name == 'uc4_claim_revision'
        claim = payload['ClaimReport']['claims'][0]
        assert claim['verdict'] == 'contradicted'
        assert '700mg' in claim['evidence'][0]['quote']
        result = {'edits': {claim['id']: {
            'text': corrected, 'sourceIds': [claim['evidence'][0]['sourceId']]}}}
        validate(schema, result)
        kwargs['validate_output'](result)
        return result

    revise_eval(article, writer)
    assert article['content'][0]['paragraphs'][0].startswith(corrected + ' [')
    assert article['revisionChanges'][0]['after']


def test_candidates_fill_remaining_slots_and_exclude_unrelated_passages():
    bank = [{'id': str(i), 'sourceId': 'same', 'quote': 'Adults need calcium daily.'}
            for i in range(8)]
    other = {'id': 'other', 'sourceId': 'other', 'quote': 'Calcium requirements vary.'}
    unrelated = {'id': 'unrelated', 'sourceId': 'unrelated', 'quote': 'Office furniture.'}
    selected = checking_candidates('Adults need calcium daily.', bank + [other, unrelated])
    assert len(selected) == 6
    assert selected[:2] == [bank[0], other]
    assert unrelated not in selected
    assert checking_candidates('No matching terms', bank) == []
