"""Reviewed run 9494... candidates; stub success is not UIT success."""

from backend.tests.helpers.paths import FIXTURES as FIXTURES_ROOT
from copy import deepcopy
import json
from pathlib import Path

import pytest

from backend.domains.brand.brief_analysis import analyze_brief_two_step, routing_repair_snapshot, routing_schema
from backend.domains.brand.brand_brief import BriefAnalysisError, source_segments
from backend.contracts.llm_contracts import ProviderError
from backend.tests.brand.test_b02_uit_observed_replay import LINES, valid_responses
from backend.tests.brand.test_brief_two_step import TwoStepStub


def observed():
    return json.loads((FIXTURES_ROOT / 'b02_9494_candidates.json').read_text(encoding='utf-8'))


def test_observed_three_candidates_fail_and_third_request_has_exact_previous_context():
    outputs = observed()
    before = deepcopy(outputs)
    client = TwoStepStub([outputs[str(i)] for i in (1, 2, 3)], [])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step('\r\n'.join(LINES), client, max_repairs=2)
    assert caught.value.attempts == len(client.calls) == 3
    assert client.counts['brand_brief_extraction'] == 0
    third = json.loads(client.calls[2]['user'])
    assert third['previous_assignments'] == outputs['2']['assignments']
    assert third['labelled_present_fields']['line-2'] == ['description']
    assert third['labelled_present_fields']['line-3'] == ['products']
    assert [i['code'] for i in third['repair_issues']] == ['source_field_mismatch']
    issue = third['repair_issues'][0]
    assert issue['binding'] == dict(field='products', state='present', segment_id='line-2')
    assert issue['path'] == '/assignments/2/segment_id'
    assert third['previous_assignments'][2] == issue['binding']
    assert not any(a['segment_id'] == 'line-7' for a in third['previous_assignments'])
    assert 'previous_assignments' not in json.loads(client.calls[0]['user'])
    assert outputs == before


def test_corrected_third_routing_preserves_good_assignments_and_reaches_extraction():
    outputs = observed()
    repaired = deepcopy(outputs['2'])
    repaired['assignments'].pop(2)  # Authored model response; never production deletion.
    _, extraction = valid_responses()
    extraction['string_list_records'].append(dict(field='forbidden', value=[LINES[7]],
        quote=LINES[7], source_id='brief-1', segment_id='line-8'))
    client = TwoStepStub([outputs['1'], outputs['2'], repaired], [extraction])
    result = analyze_brief_two_step('\r\n'.join(LINES), client, max_repairs=2)
    assert result['attempts'] == len(client.calls) == result['limits']['max_json_calls'] == 4
    assert client.counts == dict(brand_brief_routing=3, brand_brief_extraction=1)
    assert json.loads(client.calls[3]['user'])['assignments'] == repaired['assignments']
    profile = result['profile']
    assert profile['attributes']['products'] == ['Trà hoa cúc đóng gói 50 g']
    assert profile['attributes']['forbidden'] == [LINES[7]]
    assert {'competitors', 'tagline', 'website_domains', 'claims'} <= set(profile['missing_info'])
    assert profile['confirmed_absent'] == ['aliases']


@pytest.mark.parametrize('candidate', [None, {}, {'assignments': [dict(
    field='injected-value', state='present', segment_id='line-1')]},
    {'assignments': [dict(field='name', state='present', segment_id='invented')]},
    {'assignments': [dict(field='name', state='present', segment_id='line-1', quote='private')]},
])
def test_snapshot_omits_entire_structurally_unsafe_candidate(candidate):
    assert routing_repair_snapshot(candidate, routing_schema(source_segments('\r\n'.join(LINES)))) is None


def test_snapshot_preserves_duplicates_order_and_is_not_semantic_approval():
    candidate = observed()['2']
    candidate['assignments'].append(deepcopy(candidate['assignments'][0]))
    before = deepcopy(candidate)
    snapshot = routing_repair_snapshot(candidate, routing_schema(source_segments('\r\n'.join(LINES))))
    assert snapshot == candidate['assignments']
    snapshot[0]['field'] = 'voice'
    assert candidate == before


def test_schema_invalid_provider_output_does_not_replay_untrusted_content():
    client = TwoStepStub([ProviderError('invalid_output', 'fixture', output={
        'assignments': [{'field': 'private-instruction'}]})], [])
    with pytest.raises(BriefAnalysisError):
        analyze_brief_two_step('\r\n'.join(LINES), client, max_repairs=1)
    second = json.loads(client.calls[1]['user'])
    assert 'previous_assignments' not in second
    assert 'private-instruction' not in client.calls[1]['user']
