"""Reviewed offline reconstruction of run 236c68112d834751afd84ceb43f37202.

These authored fixture responses reproduce observed failures, not a successful
provider run or a model-quality measurement. No artifact files or network used.
"""

from backend.tests.helpers.paths import FIXTURES as FIXTURES_ROOT
from copy import deepcopy
import json
from pathlib import Path
import hashlib

import pytest

from backend.domains.brand.brief_analysis import (
    analyze_brief_two_step, check_assignments,
)
from backend.domains.brand.brand_brief import (
    BriefAnalysisError, source_segments, analyze_brief,
)
from backend.tests.brand.test_brand_brief import candidate, record, Stub
from backend.contracts.brand_visibility import ContractError
from backend.tests.brand.test_brief_two_step import TwoStepStub
from backend.contracts.llm_contracts import ProviderError
from backend.llm.provider import configured_client


LINES = (
    'Tên thương hiệu: Mộc Trà Test N61.',
    'Giới thiệu: Thương hiệu cung cấp trà hoa cúc và hướng dẫn pha trà tại nhà.',
    'Sản phẩm: Trà hoa cúc đóng gói 50 g.',
    'Khách hàng mục tiêu: Người trưởng thành mới bắt đầu pha trà tại nhà.',
    'Giọng thương hiệu: Gần gũi, rõ ràng, dễ hiểu.',
    'Không có tên gọi khác.',
    'Chưa xác định đối thủ, khẩu hiệu và tên miền.',
    'Không đưa ra tuyên bố chữa bệnh hoặc công dụng y tế.',
)
BRIEF = '\n'.join(LINES)


def observed_routing():
    bindings = [
        ('name', 'present', 1), ('description', 'present', 2),
        ('products', 'present', 2), ('products', 'present', 3),
        ('audience', 'present', 4), ('voice', 'present', 5),
        ('aliases', 'confirmed_absent', 6),
        ('competitors', 'confirmed_absent', 7),
        ('tagline', 'confirmed_absent', 7),
        ('website_domains', 'confirmed_absent', 7),
        ('claims', 'confirmed_absent', 8),
    ]
    return {'assignments': [dict(field=f, state=s, segment_id=f'line-{n}')
                            for f, s, n in bindings]}


def observed_extraction():
    def row(field, value, line, state='present'):
        return record(field, value, LINES[line - 1],
                      state=state, segment_id=f'line-{line}')

    return candidate([
        row('name', 'Mộc Trà Test N61', 1),
        row('description', 'Thương hiệu cung cấp trà hoa cúc và hướng dẫn pha trà tại nhà.', 2),
        row('audience', 'Người trưởng thành mới bắt đầu pha trà tại nhà.', 4),
        row('voice', 'Gần gũi, rõ ràng, dễ hiểu.', 5),
        row('products', ['trà hoa cúc', 'Trà hoa cúc đóng gói 50 g'], 2),
        row('products', ['Trà hoa cúc đóng gói 50 g'], 3),
        row('aliases', [], 6, 'confirmed_absent'),
        row('competitors', [], 7, 'confirmed_absent'),
        row('tagline', None, 7, 'confirmed_absent'),
        row('website_domains', [], 7, 'confirmed_absent'),
        row('claims', [], 8, 'confirmed_absent'),
    ])


@pytest.mark.parametrize('field,line', [
    ('competitors', 7), ('tagline', 7), ('website_domains', 7), ('claims', 8),
])
def test_routing_rejects_observed_unsupported_absence(field, line):
    data = {'assignments': [dict(field=field, state='confirmed_absent',
                                 segment_id=f'line-{line}')]}
    before = deepcopy(data)
    with pytest.raises(ContractError) as caught:
        check_assignments(data, source_segments(BRIEF))
    assert any(i['code'] == 'absence_not_explicit' for i in caught.value.issues)
    assert data == before


@pytest.mark.parametrize('text', [
    'Chưa biết tên gọi khác.', 'Chưa xác định tên gọi khác.',
])
def test_unknown_alias_is_not_confirmed_absence(text):
    data = {'assignments': [dict(field='aliases', state='confirmed_absent', segment_id='line-1')]}
    with pytest.raises(ContractError) as caught:
        check_assignments(data, source_segments(text))
    assert caught.value.issues == [dict(code='absence_not_explicit', path='/assignments/0/state')]


@pytest.mark.parametrize('field,text', [
    ('aliases', 'Không có tên gọi khác.'),
    ('claims', 'Không có tuyên bố thương hiệu.'),
])
def test_explicit_whole_field_absence_remains_accepted(field, text):
    data = {'assignments': [dict(field=field, state='confirmed_absent', segment_id='line-1')]}
    assert check_assignments(data, source_segments(text)) == data['assignments']


def test_observed_extraction_is_independently_rejected_by_final_source_validation():
    routing, extraction = observed_routing(), observed_extraction()
    original = deepcopy((routing, extraction))
    client = Stub(extraction)
    captures = []

    def observe(data, *, attempt, issues):
        captures.append((deepcopy(data), attempt, deepcopy(issues)))

    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief(BRIEF, client, max_repairs=0,
                               invalid_candidate_observer=observe)

    error = caught.value
    assert error.code == 'invalid_output' and error.attempts == 1
    assert len(client.calls) == 1
    issues = {(i['code'], i['path']) for i in error.issues}
    assert ('source_field_mismatch', '/string_list_records/0/value') in issues
    assert ('unsupported_value', '/string_list_records/0/value') in issues
    assert ('missing_provenance', '/string_list_records/0/value') in issues
    assert ('duplicate_record', '/string_list_records/1/value/0') in issues
    for index in range(1, 5):
        assert ('absence_not_explicit', f'/absent_records/{index}/quote') in issues
        assert ('missing_provenance', f'/absent_records/{index}/quote') in issues
    assert not any(path.startswith('/absent_records/0') for _, path in issues)
    assert not any(code in ('unassigned_record', 'missing_assignment')
                   for code, _ in issues)
    assert 'profile' not in error.as_dict()
    assert any(data == extraction and attempt == 1 for data, attempt, _ in captures)
    assert (routing, extraction) == original


def test_routing_label_policy_matches_final_validator():
    data = {'assignments': [dict(field='products', state='present', segment_id='line-2')]}
    with pytest.raises(ContractError) as caught:
        check_assignments(data, source_segments(BRIEF))
    assert caught.value.issues == [dict(code='source_field_mismatch', path='/assignments/0/segment_id')]


def valid_responses():
    routing = observed_routing()
    routing['assignments'] = [a for a in routing['assignments']
        if (a['state'] == 'present' and not (a['field'] == 'products' and a['segment_id'] == 'line-2'))
        or a['field'] == 'aliases']
    extraction = observed_extraction()
    extraction['string_list_records'] = extraction['string_list_records'][1:]
    extraction['absent_records'] = extraction['absent_records'][:1]
    return routing, extraction


@pytest.mark.parametrize('repairs', [0, 1, 2])
def test_source_repair_shares_budget_and_preserves_valid_absence(repairs):
    valid, extraction = valid_responses()
    client = TwoStepStub([observed_routing()] * repairs + [valid], [extraction])
    result = analyze_brief_two_step(BRIEF, client, max_repairs=repairs)
    assert len(client.calls) == result['attempts'] == 2 + repairs
    assert client.counts['brand_brief_extraction'] == 1
    profile = result['profile']
    assert profile['confirmed_absent'] == ['aliases']
    assert {'competitors', 'tagline', 'website_domains', 'claims'} <= set(profile['missing_info'])
    assert profile['attributes']['products'] == ['Trà hoa cúc đóng gói 50 g']


@pytest.mark.parametrize('repairs', [0, 1, 2])
def test_invalid_routing_exhausts_existing_budget_without_extraction(repairs):
    client = TwoStepStub([observed_routing()], [observed_extraction()])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(BRIEF, client, max_repairs=repairs)
    assert caught.value.attempts == len(client.calls) == 1 + repairs
    assert client.counts['brand_brief_extraction'] == 0


@pytest.mark.parametrize('field,text', [
    ('aliases', 'Chưa xác định có hay không có tên gọi khác.'),
    ('tagline', 'Chưa chốt có hay không có khẩu hiệu.'),
    ('website_domains', 'Chưa biết có hay không có tên miền.'),
    ('claims', 'Không có tuyên bố thương hiệu về chữa bệnh.'),
    ('claims', 'Không đưa ra tuyên bố thương hiệu liên quan đến hiệu quả tài chính.'),
    ('claims', 'Không có tuyên bố thương hiệu về công dụng y tế.'),
])
def test_unknown_and_scoped_absence_variants_rejected_at_both_layers(field, text):
    route = dict(assignments=[dict(field=field, state='confirmed_absent', segment_id='line-1')])
    with pytest.raises(ContractError) as caught:
        check_assignments(route, source_segments(text))
    assert any(i['code'] == 'absence_not_explicit' for i in caught.value.issues)
    data = candidate([record(field, None if field == 'tagline' else [], text,
                             state='confirmed_absent', segment_id='line-1')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief(text, Stub(data), max_repairs=0)
    assert any(i['code'] == 'absence_not_explicit' for i in caught.value.issues)


@pytest.mark.parametrize('field,text', [
    ('aliases', 'Thương hiệu không có tên gọi khác.'),
    ('competitors', 'Không có đối thủ.'),
    ('claims', 'Thương hiệu không có bất kỳ tuyên bố thương hiệu nào.'),
])
def test_valid_absence_variants_materialize(field, text):
    route = dict(assignments=[dict(field=field, state='confirmed_absent', segment_id='line-1')])
    data = candidate([record(field, [], text, state='confirmed_absent', segment_id='line-1')])
    result = analyze_brief_two_step(text, TwoStepStub([route], [data]), max_repairs=0)
    assert result['profile']['confirmed_absent'] == [field]
    assert field not in result['profile']['missing_info']


def test_postfix_run_repair_has_stable_bindings_and_can_correct_all_errors():
    # Reviewed reconstruction of run 57e45..., attempt 2: only claims changed.
    partial = observed_routing()
    partial['assignments'][-1].update(field='forbidden', state='present')
    valid, extraction = valid_responses()
    valid['assignments'].append(dict(field='forbidden', state='present', segment_id='line-8'))
    extraction['string_list_records'].append(dict(field='forbidden', value=[LINES[7]],
        source_id='brief-1', segment_id='line-8', quote=LINES[7]))
    client = TwoStepStub([observed_routing(), partial, valid], [extraction])
    result = analyze_brief_two_step(BRIEF, client, max_repairs=2)
    assert result['attempts'] == len(client.calls) == 4
    repair = json.loads(client.calls[2]['user'])['repair_issues']
    absence = [i for i in repair if i['code'] == 'absence_not_explicit']
    assert {i['binding']['field'] for i in absence} == {'competitors', 'tagline', 'website_domains'}
    assert all(i['binding']['segment_id'] == 'line-7' for i in absence)
    assert any(i['code'] == 'source_field_mismatch' and i['binding']['field'] == 'products' for i in repair)
    assert all('bỏ assignment' in i['explanation'] for i in absence)
    assert result['profile']['attributes']['forbidden'] == [LINES[7]]
    assert result['profile']['attributes']['claims'] == []


def test_present_cannot_replace_explicit_absence_to_evade_routing():
    data = dict(assignments=[dict(field='aliases', state='present', segment_id='line-1')])
    with pytest.raises(ContractError) as caught:
        check_assignments(data, source_segments('Không có tên gọi khác.'))
    assert any(i['code'] == 'source_state_mismatch' for i in caught.value.issues)


@pytest.mark.parametrize('text', ['Chưa xác định khẩu hiệu.', 'Khẩu hiệu: Chưa biết.'])
def test_unknown_cannot_become_present_at_either_layer(text):
    route = dict(assignments=[dict(field='tagline', state='present', segment_id='line-1')])
    with pytest.raises(ContractError) as caught:
        check_assignments(route, source_segments(text))
    assert any(i['code'] == 'source_information_missing' for i in caught.value.issues)
    data = candidate([record('tagline', text, text, segment_id='line-1')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief(text, Stub(data), max_repairs=0)
    assert any(i['code'] == 'source_information_missing' for i in caught.value.issues)


def test_one_step_empty_present_repair_has_binding_without_replaying_value():
    text = 'Sản phẩm: Bút chì.'
    bad = candidate([record('products', [], text, segment_id='line-1')])
    good = candidate([record('products', ['Bút chì'], text, segment_id='line-1')])
    client = TwoStepStub([], [bad, good])
    result = analyze_brief(text, client, max_repairs=1)
    issues = json.loads(client.calls[1]['user'])['repair_issues']
    issue = next(i for i in issues if i['code'] == 'schema_minItems')
    assert issue['binding'] == dict(field='products', state='present', segment_id='line-1')
    assert 'value' not in issue['binding'] and 'quote' not in issue['binding']
    assert result['profile']['attributes']['products'] == ['Bút chì']


def test_extraction_missing_assignment_is_not_silently_dropped_and_repair_can_fill():
    route, good = valid_responses()
    bad = deepcopy(good)
    bad['string_list_records'] = []
    client = TwoStepStub([route], [bad, good])
    result = analyze_brief_two_step(BRIEF, client, max_repairs=1)
    issue = next(i for i in json.loads(client.calls[2]['user'])['repair_issues'] if i['code'] == 'missing_assignment')
    assert issue['binding'] == dict(field='products', state='present', segment_id='line-3')
    assert result['attempts'] == 3
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(BRIEF, TwoStepStub([route], [bad]), max_repairs=2)
    assert caught.value.attempts == 4 and 'profile' not in caught.value.as_dict()


@pytest.mark.parametrize('phase', ['routing', 'extraction'])
@pytest.mark.parametrize('code', ['timeout_read', 'provider_http', 'connection', 'context_length_exceeded'])
def test_provider_failures_do_not_consume_extra_semantic_repairs(phase, code):
    route, good = valid_responses()
    error = ProviderError(code, 'fixture failure')
    client = TwoStepStub([error if phase == 'routing' else route], [error])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(BRIEF, client, max_repairs=2)
    assert caught.value.code == 'provider_failed'
    assert caught.value.attempts == len(client.calls) == (1 if phase == 'routing' else 2)


def test_uit_transport_retries_and_shared_repairs_never_exceed_declared_budget(monkeypatch):
    import httpx
    from backend.llm import client as client_module
    monkeypatch.setattr(client_module.time, 'sleep', lambda _: None)
    route, good = valid_responses()
    outputs = [observed_routing(), route, candidate(), good]
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        if len(calls) % 3:
            return httpx.Response(503)
        data = outputs[len(calls) // 3 - 1]
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]})
    client = configured_client(dict(LLM_PROVIDER='uit', API_KEY='offline-key', MODEL='gemma-test',
                                    BASE_URL='http://testserver/v1'), transport=httpx.MockTransport(handler))
    result = analyze_brief_two_step(BRIEF, client, max_repairs=2)
    assert result['attempts'] == client.json_calls == 4
    assert len(calls) == result['limits']['max_transport_attempts'] == 12
    assert sum(u['usage']['requestCount'] for u in result['usage']) == 12


def test_repair_binding_never_replays_unknown_model_identifiers():
    from backend.domains.brand.brand_brief import bind_repair_issues
    bad = dict(assignments=[dict(field='private-value', state='injected-state', segment_id='secret-source')])
    issues = [dict(code='schema_enum', path='/assignments/0/field')]
    assert bind_repair_issues(issues, bad, source_segments(BRIEF)) == issues


def test_scoped_schema_failure_is_recorded_and_repair_stays_in_budget():
    route, good = valid_responses()
    bad = deepcopy(good)
    bad['string_list_records'][0]['value'] = []
    captures = []
    client = TwoStepStub([route], [bad, good])
    result = analyze_brief_two_step(BRIEF, client, max_repairs=1,
        invalid_candidate_observer=lambda data, **meta: captures.append((deepcopy(data), meta)))
    assert result['attempts'] == 3
    assert len(captures) == 1 and captures[0][0] == bad
    assert captures[0][1]['attempt'] == 2
    assert any(i['code'] == 'schema_minItems' for i in captures[0][1]['issues'])
    issue = next(i for i in json.loads(client.calls[2]['user'])['repair_issues'] if i['code'] == 'schema_minItems')
    assert issue['binding']['field'] == 'products'


def test_multiple_labelled_sentences_in_one_segment_keep_valid_assignments():
    text = 'Tên thương hiệu: Bút Việt. Sản phẩm: Bút chì.'
    route = dict(assignments=[dict(field=f, state='present', segment_id='line-1') for f in ('name', 'products')])
    data = candidate([record('name', 'Bút Việt', 'Tên thương hiệu: Bút Việt.', segment_id='line-1'),
                      record('products', ['Bút chì'], 'Sản phẩm: Bút chì.', segment_id='line-1')])
    profile = analyze_brief_two_step(text, TwoStepStub([route], [data]), max_repairs=0)['profile']
    assert profile['attributes']['name'] == 'Bút Việt'
    assert profile['attributes']['products'] == ['Bút chì']
    assert all(text[e['start']:e['end']] == e['quote'] for e in profile['provenance'])


def new_run_candidates():
    """Reviewed model outputs, not successful fixtures or runtime artifact reads."""
    return json.loads((FIXTURES_ROOT / 'b02_7fbc_candidates.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('ending', ['\n', '\r\n', '  \n', ' \r\n'])
def test_runtime_routing_source_policy_rejects_new_run_bad_binding(ending):
    data = new_run_candidates()['2']
    brief = ending.join(LINES)
    if ending == '\r\n':
        assert hashlib.sha256(brief.encode()).hexdigest() == '8e03d5489d0697f1e2a3bec6372a4f149316061c98892140a62d5ff373de9dca'
    client = TwoStepStub([data], [])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, client, max_repairs=2)
    assert caught.value.attempts == len(client.calls) == 3
    assert client.counts['brand_brief_extraction'] == 0
    assert any(i['code'] == 'source_field_mismatch' and i['binding'] == dict(
        field='products', state='present', segment_id='line-2') for i in caught.value.issues)
    # Assert the actual runtime segment, rather than source_segments() alone.
    assert json.loads(client.calls[0]['user'])['source_segments'][1]['text'] == LINES[1] + ending


def test_new_run_extraction_candidates_still_fail_final_validator_independently():
    outputs = new_run_candidates()
    assert outputs['3'] == outputs['4']
    client = TwoStepStub([], [outputs['3'], outputs['4']])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief('\r\n'.join(LINES), client, max_repairs=1)
    assert caught.value.attempts == len(client.calls) == 2
    assert {'source_field_mismatch', 'unsupported_value', 'missing_provenance', 'duplicate_record'} <= {
        i['code'] for i in caught.value.issues}


def test_new_run_replay_repairs_routing_before_extraction_with_shared_budget():
    outputs = new_run_candidates()
    corrected = deepcopy(outputs['2'])
    # Authored repair response; production must reject, never silently remove.
    corrected['assignments'].pop(2)
    extraction = deepcopy(outputs['3'])
    extraction['string_list_records'].pop(0)
    before = deepcopy(outputs)
    client = TwoStepStub([outputs['1'], outputs['2'], corrected], [extraction])
    result = analyze_brief_two_step('\r\n'.join(LINES), client, max_repairs=2)
    assert result['attempts'] == len(client.calls) == result['limits']['max_json_calls'] == 4
    assert client.counts == dict(brand_brief_routing=3, brand_brief_extraction=1)
    repair = json.loads(client.calls[2]['user'])['repair_issues']
    assert any(i['code'] == 'source_field_mismatch' and i['binding']['segment_id'] == 'line-2' for i in repair)
    profile = result['profile']
    assert profile['attributes']['products'] == ['Trà hoa cúc đóng gói 50 g']
    assert all(profile['sources'][0]['text'][e['start']:e['end']] == e['quote'] for e in profile['provenance'])
    assert outputs == before


@pytest.mark.parametrize('ending', ['\n', '\r\n', '  \n', ' \r\n'])
def test_every_accepted_new_run_assignment_has_independently_grounded_record(ending):
    outputs = new_run_candidates()
    records = outputs['3']
    accepted = []
    for assignment in outputs['2']['assignments']:
        client = TwoStepStub([dict(assignments=[assignment])], [candidate()])
        try:
            # Capture exactly the segment representation produced by orchestration.
            analyze_brief_two_step(ending.join(LINES), client, max_repairs=0)
        except BriefAnalysisError:
            pass
        if client.counts['brand_brief_extraction'] == 0:
            assert assignment['field'] == 'products' and assignment['segment_id'] == 'line-2'
            continue
        accepted.append(assignment)
        matching = candidate()
        for group, rows in records.items():
            if group == 'suggestions':
                continue
            matching[group] = [r for r in rows if r.get('field') == assignment['field']
                and r['segment_id'] == assignment['segment_id']]
        profile = analyze_brief(ending.join(LINES), Stub(matching), max_repairs=0)['profile']
        assert profile['provenance']
    assert len(accepted) == len(outputs['2']['assignments']) - 1
