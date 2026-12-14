"""Offline B01 contracts; samples are fixtures, not model measurements."""

from backend.paths import ROOT as PROJECT_ROOT
import copy
import hashlib
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from backend.contracts.brand_visibility import (
    SCHEMAS, ContractError, validate_contract, validate_structure,
)

ROOT = PROJECT_ROOT / 'backend/assets/contracts/n2-b01'


def load(kind, folder='valid'):
    return json.loads((ROOT / 'examples' / folder / f'{kind}.json').read_text(encoding='utf-8'))


def validate(kind, value):
    return validate_contract(kind, value, brand=load('BrandProfile'),
                             prompts=load('PromptSet'), config=load('MeasurementConfig'))


@pytest.mark.parametrize('kind', SCHEMAS)
def test_exported_schemas_and_valid_examples(kind):
    exported = json.loads((ROOT / f'{kind}.schema.json').read_text(encoding='utf-8'))
    Draft202012Validator.check_schema(exported)
    assert exported == SCHEMAS[kind]
    assert validate(kind, load(kind))


@pytest.mark.parametrize('kind', SCHEMAS)
def test_invalid_examples(kind):
    with pytest.raises(ContractError):
        validate(kind, load(kind, 'invalid'))


@pytest.mark.parametrize('path', sorted((ROOT / 'examples/valid').glob('BrandProfile.*.json')))
def test_additional_valid_brand_examples(path):
    validate('BrandProfile', json.loads(path.read_text(encoding='utf-8')))


@pytest.mark.parametrize('path', sorted((ROOT / 'examples/invalid').glob('BrandProfile.*.json')))
def test_additional_invalid_brand_examples(path):
    with pytest.raises(ContractError):
        validate('BrandProfile', json.loads(path.read_text(encoding='utf-8')))


@pytest.mark.parametrize('kind', SCHEMAS)
def test_schema_version_is_not_data_version(kind):
    value = load(kind)
    value['version'] = 2
    validate(kind, value)
    value['schema_version'] = '2.0.0'
    with pytest.raises(ContractError):
        validate(kind, value)


@pytest.mark.parametrize('kind', SCHEMAS)
def test_unknown_fields_rejected(kind):
    value = load(kind)
    value['gold_verdict'] = 'do not accept unknown oracle fields'
    with pytest.raises(ContractError):
        validate(kind, value)


@pytest.mark.parametrize('mutation', ['span', 'missing_question', 'missing_info', 'persona_id'])
def test_brand_provenance_and_unknowns(mutation):
    b = load('BrandProfile')
    if mutation == 'span': b['provenance'][0]['end'] += 1
    if mutation == 'missing_question': b['clarification_questions'].pop()
    if mutation == 'missing_info': b['missing_info'].remove('products')
    if mutation == 'persona_id': b['attributes']['personas'].append(copy.deepcopy(b['attributes']['personas'][0]))
    with pytest.raises(ContractError): validate('BrandProfile', b)


@pytest.mark.parametrize('case', ['end_past_source', 'start_past_source', 'equal', 'reversed'])
def test_source_span_bounds(case):
    b = load('BrandProfile')
    p = b['provenance'][0]
    length = len(b['sources'][0]['text'])
    if case == 'end_past_source':
        # Slice equality alone would pass: Python clamps the oversized end.
        p.update(start=0, end=length + 20, quote=b['sources'][0]['text'])
    if case == 'start_past_source': p.update(start=length + 1, end=length + 2)
    if case == 'equal': p.update(start=2, end=2)
    if case == 'reversed': p.update(start=3, end=2)
    with pytest.raises(ContractError) as error:
        validate('BrandProfile', b)
    assert any(i['code'] == 'invalid_source_span' for i in error.value.issues)


def test_span_ending_exactly_at_source_length():
    b = load('BrandProfile')
    p = b['provenance'][-1]
    b['sources'][0]['text'] = b['sources'][0]['text'][:p['end']]
    assert 0 <= p['start'] < p['end'] == len(b['sources'][0]['text'])
    validate('BrandProfile', b)


def claim_profile(status='unverified', evidence_refs=None):
    b = load('BrandProfile')
    text = 'Trà số 1 Việt Nam'
    b['sources'].append(dict(id='claim-brief',kind='brief',reference='fixture:claim',text=text))
    b['attributes']['claims'] = [dict(text=text,status=status,evidence_refs=evidence_refs or [])]
    b['missing_info'].remove('claims')
    b['clarification_questions'] = [q for q in b['clarification_questions'] if q['field'] != 'claims']
    b['provenance'].append(dict(path='/attributes/claims/0/text',source_id='claim-brief',
                                quote=text,start=0,end=len(text)))
    return b


@pytest.mark.parametrize('status,refs', [('unverified', []), ('supported', ['evidence:1'])])
def test_claim_metadata_does_not_need_brief_quote(status, refs):
    validate('BrandProfile', claim_profile(status, refs))


def test_claim_text_still_requires_provenance():
    b = claim_profile(); b['provenance'].pop()
    with pytest.raises(ContractError, match='missing_provenance'): validate('BrandProfile', b)


def test_supported_claim_still_requires_evidence_reference():
    with pytest.raises(ContractError, match='evidence_required'):
        validate('BrandProfile', claim_profile('supported'))


@pytest.mark.parametrize('path', ['/attributes/claims/0/status', '/attributes/claims/0/evidence_refs/0'])
def test_provenance_paths_cannot_target_claim_metadata(path):
    b = claim_profile('supported', ['evidence:1'])
    p = copy.deepcopy(b['provenance'][-1]); p['path'] = path; b['provenance'].append(p)
    with pytest.raises(ContractError, match='unknown_attribute'): validate('BrandProfile', b)


def absent_profile():
    b = load('BrandProfile')
    text = 'Thương hiệu xác nhận không có tên gọi khác.'
    b['sources'].append(dict(id='clarification-1',kind='clarification',reference='fixture:clarification',text=text))
    b['confirmed_absent'] = ['aliases']
    b['missing_info'].remove('aliases')
    b['clarification_questions'] = [q for q in b['clarification_questions'] if q['field'] != 'aliases']
    b['provenance'].append(dict(path='/attributes/aliases',source_id='clarification-1',quote=text,start=0,end=len(text)))
    return b


def test_confirmed_absence_has_source_and_no_clarification_question():
    validate('BrandProfile', absent_profile())


@pytest.mark.parametrize('case', ['no_source', 'conflict', 'has_value', 'unknown_field', 'undeclared'])
def test_absence_state_invariants(case):
    b = absent_profile()
    if case == 'no_source': b['provenance'].pop()
    if case == 'conflict': b['missing_info'].append('aliases')
    if case == 'has_value': b['attributes']['aliases'] = ['Example']
    if case == 'unknown_field': b['confirmed_absent'] = ['typo']
    if case == 'undeclared': b['confirmed_absent'] = []; b['provenance'].pop()
    with pytest.raises(ContractError): validate('BrandProfile', b)


@pytest.mark.parametrize('field,value', [('topic', 'unknown'), ('persona', 'unknown'), ('mentions_brand', True)])
def test_prompt_links(field, value):
    p = load('PromptSet'); p['prompts'][0][field] = value
    with pytest.raises(ContractError): validate('PromptSet', p)


def test_structure_does_not_claim_semantic_quality():
    p = load('PromptSet')
    p['prompts'][0]['text'] = 'This is not Vietnamese and intent is unverified.'
    validate('PromptSet', p)  # a structural contract is deliberately not an intent classifier


@pytest.mark.parametrize('mutation', ['prompt', 'brand', 'corpus', 'repeats', 'retry'])
def test_config_pins(mutation):
    c = load('MeasurementConfig')
    if mutation == 'prompt': c['prompt_ids'] = ['unknown']
    if mutation == 'brand': c['brand_profile']['version'] = 2
    if mutation == 'corpus': c['corpora']['after'] = copy.deepcopy(c['corpora']['before'])
    if mutation == 'repeats': c['repeats'] = 2
    if mutation == 'retry': c['retry']['max_retries'] = 4
    with pytest.raises(ContractError): validate('MeasurementConfig', c)


def successful_task():
    return dict(prompt_id='p1',phase='before',repeat=1,status='succeeded',attempts=1,
                response=dict(text='Fixture response, not model output.', reference=None,
                              sha256=hashlib.sha256(b'Fixture response, not model output.').hexdigest()),
                analysis_reference=None,usage=load('MeasurementResult')['usage'],errors=[])


def partial():
    r = load('MeasurementResult'); r['status'] = 'partial'
    r['tasks'] = [successful_task()]
    r['progress'].update(succeeded=1,pending=5)
    return r


def test_successful_raw_response_without_parser_is_not_a_measurement():
    validate('MeasurementResult', partial())


def test_failed_call_keeps_error_and_unknown_usage():
    r = partial(); t = r['tasks'][0]
    t.update(status='failed',response=None, errors=[dict(code='timeout',stage='provider',message='Request timed out',retryable=True)])
    t['usage'] = dict(t['usage'],provider_calls=1,input_tokens=None,output_tokens=None,cost=None)
    r['usage'] = copy.deepcopy(t['usage'])
    r['progress'].update(succeeded=0,failed=1)
    validate('MeasurementResult', r)


@pytest.mark.parametrize('mutation', ['duplicate', 'response', 'hash', 'progress', 'completed', 'usage', 'metric', 'nan'])
def test_result_invariants(mutation):
    r = partial()
    if mutation == 'duplicate': r['tasks'].append(copy.deepcopy(r['tasks'][0]))
    if mutation == 'response': r['tasks'][0]['response'] = None
    if mutation == 'hash': r['tasks'][0]['response']['sha256'] = '0'*64
    if mutation == 'progress': r['progress']['pending'] = 6
    if mutation == 'completed': r['status'] = 'completed'
    if mutation == 'usage': r['usage']['cache_hits'] = 5
    if mutation == 'metric': r['metrics']['before']['share_of_voice']['mean'] = 0
    if mutation == 'nan': r['usage']['cost'] = float('nan')
    with pytest.raises(ContractError): validate('MeasurementResult', r)


def test_sample_std_and_valid_zero_are_distinct_from_missing():
    r = partial(); r['tasks'][0]['analysis_reference'] = 'fixture:analysis-1'
    r['metrics']['before']['brand_mentions'].update(n=1,missing=2,mean=0,std=None,unavailable_reason='partial_samples')
    validate('MeasurementResult', r)
    r['metrics']['before']['brand_mentions']['std'] = 0
    with pytest.raises(ContractError): validate('MeasurementResult', r)


def sov_fixture(brand_total, competitor_total, mean):
    r = partial()
    r['tasks'][0]['analysis_reference'] = 'fixture:analysis-1'
    s = r['metrics']['before']['share_of_voice']
    s.update(n=1, missing=2, mean=mean, std=None, unavailable_reason='partial_samples')
    s['pooled'].update(included=1,missing=2,brand_mentions=brand_total,
                       competitor_mentions=competitor_total,value=mean)
    return r


def test_pooled_ratio_and_mean_response_ratio_can_differ():
    r = sov_fixture(10, 2, 100 * 10 / 12)
    t = copy.deepcopy(r['tasks'][0]); t['repeat'] = 2; r['tasks'].append(t)
    r['progress'].update(succeeded=2,pending=4)
    s = r['metrics']['before']['share_of_voice']
    # Illustrative counts: response A (1 brand, 0 competitor), B (9 brand, 2 competitor).
    s.update(n=2,missing=1,mean=(100 + 100 * 9 / 11) / 2,std=12.8564869306645)
    s['pooled'].update(included=2,missing=1)
    validate('MeasurementResult', r)
    assert s['mean'] != s['pooled']['value']


def test_pooled_zero_denominator_is_null_not_zero():
    r = sov_fixture(0, 0, None)
    s = r['metrics']['before']['share_of_voice']
    s.update(n=0,missing=3,unavailable_reason='zero_denominator_and_partial_samples')
    validate('MeasurementResult', r)
    s['pooled']['value'] = 0
    with pytest.raises(ContractError, match='zero_denominator'): validate('MeasurementResult', r)


@pytest.mark.parametrize('case', ['ratio', 'coverage', 'unknown_totals'])
def test_pooled_contract_consistency(case):
    r = sov_fixture(1, 3, 25)
    s = r['metrics']['before']['share_of_voice']['pooled']
    if case == 'ratio': s['value'] = 50
    if case == 'coverage': s['included'] = 3
    if case == 'unknown_totals': s['brand_mentions'] = None
    with pytest.raises(ContractError): validate('MeasurementResult', r)


@pytest.mark.parametrize('kind', ['PromptSet', 'MeasurementConfig', 'MeasurementResult'])
def test_resolved_snapshots_required(kind):
    with pytest.raises(ContractError): validate_contract(kind, load(kind))
