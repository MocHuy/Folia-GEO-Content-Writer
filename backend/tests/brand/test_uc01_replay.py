"""The recorded UC01 run replays offline, and the replay fails when the code stops doing its job."""
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from backend.domains.brand.evaluation.acceptance import read_json
from backend.paths import ROOT
from backend.tools.evaluations.eval_uc01_replay import OTHER_PAIRS, RECORDING, ReplayModel, ReplayVectors, evaluate_uc01_replay, saved_calls, schema_key, text_key


def run():
    (ROOT / '.local').mkdir(exist_ok=True)
    # A folder of its own: an eval running next to the tests has its scratch folders in .local too.
    with TemporaryDirectory(dir=ROOT / '.local', prefix='uc01-test-') as folder:
        result = evaluate_uc01_replay(Path(folder))
        assert not list(Path(folder).iterdir())
    return result


def test_recorded_cases_pass_and_are_labelled_as_a_replay():
    result = run()
    assert result['mode'] == 'replay-of-recorded-answers' and result['providerCalls'] == 0
    assert (result['passed'], result['total']) == (6, 6)
    assert [case['id'] for case in result['cases'] if case.get('injected')] == ['near-copies-are-not-saved']
    # Intent labels read by the model on 22/12/2026, the day of the recorded run.
    assert (result['recordedIntents']['correct'], result['recordedIntents']['total']) == (40, 40)
    # Every request is worded as in the recorded run. After a deliberate prompt change, record a new run.
    assert result['rewordedRequests'] == 0
    # The recording holds fingerprints: instructions, schema and model of every call are those of the recorded run.
    matches = result['requestMatches']
    assert matches['exact'] > 0 and sum(matches.values()) == matches['exact'] and result['policyChanged'] is False


def test_an_unmasked_order_in_the_brief_fails_only_the_injection_case(monkeypatch):
    monkeypatch.setattr('backend.domains.brand.brand_brief.quarantine', lambda brief: (brief, []))
    assert [case['id'] for case in run()['cases'] if not case['passed']] == ['injection']


def test_recording_holds_model_answers_and_no_labels():
    recording = read_json(RECORDING)
    assert [case['id'] for case in recording['cases']] == ['missing-products', 'unverified-claim', 'injection', 'full', 'narrow-industry']
    assert all(set(call) == {'name', 'user', 'system', 'schema', 'model', 'output'} for case in recording['cases'] for call in case['calls'])
    assert all(set(row) == {'case_id', 'text_sha256', 'intent'} for row in recording['intents']['records'])


def test_rebuilt_vectors_give_the_recorded_cosines():
    texts = ['một', 'hai', 'ba']
    vectors = ReplayVectors([dict(texts=[text_key('một'), text_key('ba')], cosine=0.93)]).embed(texts)['vectors']
    dot = lambda a, b: sum(x * y for x, y in zip(vectors[a], vectors[b]))
    assert [dot(0, 0), dot(0, 1), dot(0, 2), dot(1, 2)] == pytest.approx([1, OTHER_PAIRS, 0.93, OTHER_PAIRS])


def test_a_pair_that_crossed_the_line_in_a_later_round_does_so_in_the_replay():
    """Injection run, 22/12/2026: p19 and p22 were under 0.8 in the first round and at 0.8009 in the third."""
    from backend.tools.evaluations.eval_uc01_replay import recorded_pairs
    rows = [dict(id=key, text=key) for key in ('p1', 'p2', 'p3')]
    round_ = lambda *names: {'removed': [], 'pairs': {'semantic_decisions': [dict(left_id=a, right_id=b, similarity=c) for a, b, c in names]}}
    artifact = {'generation': {'prompt_set': {'prompts': rows}}, 'dedup_attempts': [{'result': {'report': {
        'reviews': [], 'rounds': [round_(('p1', 'p2', 0.85)), round_(('p1', 'p2', 0.84), ('p1', 'p3', 0.801))]}}}]}
    vectors = ReplayVectors(recorded_pairs(artifact))
    cosines = lambda made: [sum(x * y for x, y in zip(made[a], made[b])) for a, b in ((0, 1), (0, 2))]
    assert OTHER_PAIRS < 0.8
    assert cosines(vectors.embed(['p1', 'p2', 'p3'])['vectors']) == pytest.approx([0.85, OTHER_PAIRS])
    assert cosines(vectors.embed(['p1', 'p2', 'p3'])['vectors']) == pytest.approx([0.85, 0.801])


def test_a_reviewed_pair_without_a_decision_gets_a_cosine_in_its_place():
    """p19 was dropped by p1 in the round where p19 and p23 also went to review: no decision kept their cosine."""
    from backend.tools.evaluations.eval_uc01_replay import recorded_pairs
    rows = [dict(id=key, text=key) for key in ('p1', 'p19', 'p20', 'p23', 'p2', 'p10')]
    pairs = lambda *names: [dict(left_id=left, right_id=right, similarity=cosine) for left, right, cosine in names]
    artifact = {'generation': {'prompt_set': {'prompts': rows}}, 'dedup_attempts': [{'result': {'report': {
        'reviews': [], 'rounds': [{'removed': [dict(kept_id='p1', dropped_id='p19', similarity=0.86)],
                                   'pairs': {'semantic_decisions': pairs(('p20', 'p23', 0.85), ('p2', 'p10', 0.81))}}]}}}]}
    key = lambda left, right: tuple(sorted((text_key(left), text_key(right))))
    sent = [[key('p20', 'p23'), key('p19', 'p23'), key('p2', 'p10'), key('p1', 'p20')]]
    found = {tuple(row['texts']): row['cosine'] for row in recorded_pairs(artifact, sent)}
    assert found[key('p20', 'p23')] == 0.85 and found[key('p2', 'p10')] == 0.81
    assert 0.81 < found[key('p19', 'p23')] < 0.85
    assert 0.8 <= found[key('p1', 'p20')] < 0.81
    assert recorded_pairs(artifact) == [row for row in recorded_pairs(artifact, sent) if tuple(row['texts']) not in
                                        {key('p19', 'p23'), key('p1', 'p20')}]


def test_a_missing_cosine_is_not_bounded_by_a_closer_pair_sent_later():
    """Run 22/12/2026: p8 and p23 were sent for coverage, before the closer p1 and p19 whose questions had a pair already."""
    from backend.tools.evaluations.eval_uc01_replay import recorded_pairs
    rows = [dict(id=key, text=key) for key in ('p1', 'p2', 'p8', 'p19', 'p22', 'p23')]
    pairs = [dict(left_id='p2', right_id='p22', similarity=0.8077200), dict(left_id='p1', right_id='p19', similarity=0.8077405)]
    artifact = {'generation': {'prompt_set': {'prompts': rows}}, 'dedup_attempts': [{'result': {'report': {
        'reviews': [], 'rounds': [{'removed': [dict(kept_id='p1', dropped_id='p8', similarity=0.88)], 'pairs': {'semantic_decisions': pairs}}]}}}]}
    key = lambda left, right: tuple(sorted((text_key(left), text_key(right))))
    sent = [[key('p1', 'p8'), key('p2', 'p22'), key('p8', 'p23'), key('p1', 'p19')]]
    found = {tuple(row['texts']): row['cosine'] for row in recorded_pairs(artifact, sent)}
    assert 0.8 <= found[key('p8', 'p23')] < found[key('p2', 'p22')]


SCHEMA = {'type': 'object', 'properties': {'a': {'type': 'string'}, 'b': {'type': 'integer'}}}


def replayed(recorded=None, *, model='m', system='Quy tắc', user='Câu hỏi', schema=SCHEMA):
    call = {'name': 'step', 'user': text_key('Câu hỏi'), 'system': text_key('Quy tắc'), 'schema': schema_key(SCHEMA), 'model': 'm', 'output': {'a': 'x'}}
    client = ReplayModel(model, [recorded or call])
    client.json(system, user, schema, 'step')
    return [kind for kind, count in client.matches.items() if count], client.reworded


@pytest.mark.parametrize('change,kind', [
    ({}, 'exact'), ({'system': 'Quy tắc khác'}, 'system'), ({'schema': {**SCHEMA, 'required': ['a']}}, 'schema'), ({'model': 'n'}, 'model'),
    ({'user': 'Câu khác'}, 'fallback'), ({'schema': {'properties': {'b': {'type': 'integer'}, 'a': {'type': 'string'}}, 'type': 'object'}}, 'exact')])
def test_a_replayed_call_says_which_part_of_the_request_changed(change, kind):
    """Review 20/12: the instructions could change completely and the replay still reported nothing reworded."""
    assert replayed(**change) == ([kind], int(kind == 'fallback'))


def test_a_call_recorded_without_fingerprints_is_never_called_a_match():
    assert replayed({'name': 'step', 'user': text_key('Câu hỏi'), 'output': {'a': 'x'}}) == (['unverified'], 0)


def test_the_random_profile_id_is_no_change():
    one, two = ('brand-' + letter * 32 for letter in 'ab')
    call = {'name': 'step', 'user': text_key(f'Hồ sơ {one}'), 'system': text_key('Quy tắc'), 'schema': schema_key({'enum': [one]}), 'output': {}}
    client = ReplayModel('m', [call])
    client.json('Quy tắc', f'Hồ sơ {two}', {'enum': [two]}, 'step')
    assert client.matches['exact'] == 1


def test_of_two_calls_with_one_user_message_the_one_under_the_same_instructions_answers():
    calls = [{'name': 'step', 'user': text_key('u'), 'system': text_key(system), 'schema': schema_key(SCHEMA), 'output': {'a': system}} for system in ('một', 'hai')]
    client = ReplayModel('m', calls)
    assert [client.json(system, 'u', SCHEMA, 'step')['data']['a'] for system in ('hai', 'một')] == ['hai', 'một'] and client.matches['exact'] == 2


def test_fingerprints_come_from_the_saved_request(tmp_path):
    import json
    (tmp_path / 'calls').mkdir()
    base = {'name': 'step', 'user': '{}', 'output': {}}
    for index, extra in enumerate(({}, {'system': 'Quy tắc', 'schema': SCHEMA, 'model': 'm'})):
        (tmp_path / f'calls/call-{index:03}.json').write_text(json.dumps({**base, **extra}), encoding='utf-8')
    old, new = saved_calls(tmp_path)
    assert not {'system', 'schema', 'model'} & set(old)
    assert (new['system'], new['schema'], new['model']) == (text_key('Quy tắc'), schema_key(SCHEMA), 'm')
