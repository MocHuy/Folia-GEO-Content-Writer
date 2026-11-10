"""Authored offline candidates: conversion/repair evidence, never model accuracy."""
import json
from copy import deepcopy

import pytest

from backend.brand_brief import analyze_brief, BriefAnalysisError, EXTRACTION_SCHEMA
from backend.contracts.brand_visibility import validate_contract
from backend.eval_briefs import DATASET, evaluate
from backend.tests.test_brand_brief import candidate, record, Stub


def test_unlabelled_claim_is_complete_and_unverified():
    quote = 'Thiết bị tiết kiệm 20% điện.'
    c = candidate([record('claims', ['Thiết bị tiết kiệm 20% điện'], quote)])
    p = analyze_brief(quote, Stub(c), max_repairs=0)['profile']
    assert p['attributes']['claims'] == [dict(text='Thiết bị tiết kiệm 20% điện', status='unverified', evidence_refs=[])]


@pytest.mark.parametrize('quote', ['Chúng tôi không sử dụng tên gọi nào khác.', 'Tên gọi khác của chúng tôi không tồn tại.'])
def test_absence_without_fixed_template(quote):
    c = candidate([record('aliases', [], quote, state='confirmed_absent')])
    p = analyze_brief(quote, Stub(c), max_repairs=0)['profile']
    assert p['confirmed_absent'] == ['aliases'] and 'aliases' not in p['missing_info']


@pytest.mark.parametrize('quote', ['Chúng tôi không bán Cà phê.', 'Chúng tôi không biết tên gọi khác.'])
def test_unrelated_negation_or_unknown_is_not_absent_aliases(quote):
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(quote, Stub(candidate([record('aliases', [], quote, state='confirmed_absent')])), max_repairs=0)
    assert any(i['code'] == 'absence_not_explicit' for i in error.value.issues)


def test_observed_absence_sentence_cannot_fill_positive_fields():
    quote = 'Không có tên gọi khác.'
    c = candidate([record('tagline', quote, quote), record('aliases', [quote], quote),
                   record('forbidden', [quote], quote)])
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(quote, Stub(c), max_repairs=0)
    paths = {i['path'] for i in error.value.issues if i['code'] == 'source_state_mismatch'}
    assert paths == {'/scalar_records/0/value', '/string_list_records/0/value', '/string_list_records/1/value'}


def test_independent_source_field_and_conflict_errors_reach_repair():
    brief = 'Tên thương hiệu: A.\nTên thương hiệu: B.\nGiọng thương hiệu: Rõ ràng.\nTên miền: sai.'
    bad = candidate([record('name', 'A', 'Tên thương hiệu: A.'),
                     record('name', 'B', 'Tên thương hiệu: B.'),
                     record('description', 'Rõ ràng', 'Giọng thương hiệu: Rõ ràng.'),
                     record('products', ['private-value'], 'private-quote'),
                     record('website_domains', ['sai'], 'Tên miền: sai.')])
    before = deepcopy(bad)
    client = Stub(bad)
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(brief, client, max_repairs=1)
    repair = json.loads(client.calls[1]['user'])['repair_issues']
    codes = {i['code'] for i in repair}
    assert {'conflicting_record_value', 'source_field_mismatch', 'source_quote_not_found', 'schema_pattern'} <= codes
    assert all(i['explanation'] and i['path'].startswith('/') for i in repair)
    assert 'private-' not in json.dumps(repair)
    assert bad == before and error.value.attempts == 2
    assert 'profile' not in error.value.as_dict()


def test_bad_structural_row_does_not_hide_safe_row_source_error():
    c = candidate([record('name', ['wrong-type'], 'A'), record('products', ['A'], 'private-quote')])
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief('A', Stub(c), max_repairs=0)
    assert any(i['code'] == 'schema_type' and i['expected_type'] == 'string' for i in error.value.issues)
    assert any(i['code'] == 'source_quote_not_found' for i in error.value.issues)


@pytest.mark.parametrize('case_id', ['current-four-facts', 'other-industry', 'unlabelled-prose'])
def test_authored_four_fact_candidates_and_completeness(case_id):
    dataset = json.loads(DATASET.read_text(encoding='utf-8'))
    case = next(c for c in dataset['cases'] if c['id'] == case_id)
    lines = case['brief'].splitlines()
    # Explicit test-only source assignment. Never passed to runtime as answer keys.
    indices = ([0, 2, 3, 1] if case_id == 'current-four-facts' else
               [0, 1, 2, 3] if case_id == 'other-industry' else [0, 1, 1, 2])
    rows = [record(field, case['expected']['required_values']['/attributes/' + field], lines[index], segment_id=f'line-{index+1}')
            for field, index in zip(('name', 'products', 'audience', 'voice'), indices)]
    if case['expected']['absent_fields']:
        rows.append(record('aliases', [], lines[-1], state='confirmed_absent', segment_id=f'line-{len(lines)}'))
    result = analyze_brief(case['brief'], Stub(candidate(rows)), max_repairs=0)
    report = evaluate(dataset, dict(measurement_kind='stub', records=[dict(case_id=case_id, result=result)]))
    checked = next(c for c in report['cases'] if c['case_id'] == case_id)
    assert all(c['passed'] for c in checked['rule_checks'])
    assert checked['semantic_review'] == 'pending' and report['model_accuracy'] is None
    empty = analyze_brief(case['brief'], Stub(candidate()), max_repairs=0)
    validate_contract('BrandProfile', empty['profile'])
    report = evaluate(dataset, dict(measurement_kind='stub', records=[dict(case_id=case_id, result=empty)]))
    checked = next(c for c in report['cases'] if c['case_id'] == case_id)
    assert any(c['check'].startswith('required:') and not c['passed'] for c in checked['rule_checks'])
