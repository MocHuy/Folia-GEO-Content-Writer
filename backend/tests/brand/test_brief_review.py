"""B02 semantic limitations, opt-in boundaries and offline evaluator regressions.

Characterization tests below deliberately expose accepted wrong meanings. They
are evidence of limitations, not passes measuring extraction quality.
"""
import io
import json
import pytest
from backend.domains.brand.brand_brief import BriefAnalysisError, SOURCE_ID, analyze_brief
from backend.tools.trials.brief_trial import main as trial
from backend.tools.evaluations.eval_briefs import DATASET, evaluate
from backend.tests.brand.test_brand_brief import Stub, minimal, record, add_record, candidate
from copy import deepcopy
from backend.domains.brand.brand_brief import analyze_brief, BriefAnalysisError, EXTRACTION_SCHEMA
from backend.contracts.brand_visibility import validate_contract
from backend.tests.brand.test_brand_brief import candidate, record, Stub

def add_fact(candidate, field, value, quote, state='present'):
    add_record(candidate, record(field, value, quote, state=state))


@pytest.mark.parametrize('prefix', ['Chưa thể xác nhận rằng: ', 'Không đúng khi nói rằng: ', 'Có người đang hỏi: '])
def test_absence_cannot_cherry_pick_clause(prefix):
    brief = 'Mộc Trà. ' + prefix + 'Không có tên gọi khác.'
    c = minimal(brief)
    add_fact(c,'aliases',[],'Không có tên gọi khác.','confirmed_absent')
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(brief,Stub(c),max_repairs=0)
    assert any(i['code'] == 'absence_context_incomplete' for i in error.value.issues)


def test_full_sentence_absence_remains_supported():
    brief = 'Mộc Trà.  Không có tên gọi khác.\n'
    c = minimal(brief)
    add_fact(c,'aliases',[],'Không có tên gọi khác.','confirmed_absent')
    assert analyze_brief(brief,Stub(c))['profile']['confirmed_absent'] == ['aliases']


def negation_result():
    brief = 'Tên thương hiệu: Mộc Trà. Chúng tôi không bán Cà phê. Sản phẩm đang bán: Trà sen.'
    c = minimal(brief)
    add_fact(c,'products',['Cà phê'],'Cà phê')
    return analyze_brief(brief,Stub(c))


def test_characterization_negation_is_not_a_guaranteed_semantic_guard():
    # Intentionally bad extraction that passes exact-span checks: documented gap.
    assert negation_result()['profile']['attributes']['products'] == ['Cà phê']


@pytest.mark.parametrize('brief', [
    'Đối thủ của chúng tôi là Mộc Trà. Tên thương hiệu của chúng tôi: Mộc An.',
    'Tên thương hiệu: Mộc Trà. Tên thương hiệu khác: Sen An. Chưa xác nhận tên nào đúng.',
])
def test_characterization_role_and_conflict_still_require_semantic_review(brief):
    p = analyze_brief(brief,Stub(minimal(brief)))['profile']
    assert p['attributes']['name'] == 'Mộc Trà' and 'name' not in p['missing_info']


def test_partial_value_preserved_without_inventing_detail():
    brief = 'Mộc Trà. Sản phẩm: Trà sen. Giá và khối lượng chưa rõ.'
    c = minimal(brief)
    add_fact(c,'products',['Trà sen'],'Trà sen')
    p = analyze_brief(brief,Stub(c))['profile']
    assert p['attributes']['products'] == ['Trà sen'] and 'products' not in p['missing_info']


@pytest.mark.parametrize('limit', [0,1,2])
def test_configurable_repair_bound(limit):
    client = Stub({})
    with pytest.raises(BriefAnalysisError) as error: analyze_brief('Mộc Trà',client,max_repairs=limit)
    assert len(client.calls) == error.value.attempts == 1+limit


@pytest.mark.parametrize('limit', [-1,3,True,'1'])
def test_bad_repair_limit_never_calls_client(limit):
    client = Stub({})
    with pytest.raises(BriefAnalysisError) as error: analyze_brief('Mộc Trà',client,max_repairs=limit)
    assert error.value.code == 'invalid_repair_limit' and not client.calls


class UnreadableEnvironment:
    def get(self,*args):
        raise AssertionError('Environment should not be read')


def no_client(*args):
    raise AssertionError('Client should not be constructed')


def test_trial_default_does_not_read_env_file_or_construct_client():
    out = io.StringIO()
    assert trial(['--brief-file','does-not-exist'],environ=UnreadableEnvironment(),client_factory=no_client,output=out) == 0
    assert json.loads(out.getvalue())['provider_calls'] == 0


def test_trial_enabled_without_file_still_does_not_read_environment():
    with pytest.raises(SystemExit):
        trial(['--enable-provider'],environ=UnreadableEnvironment(),client_factory=no_client)


def test_trial_missing_key_never_constructs_client(tmp_path):
    path = tmp_path/'brief.txt'; path.write_text('Mộc Trà',encoding='utf-8')
    out = io.StringIO()
    assert trial(['--enable-provider','--brief-file',str(path)],environ={},client_factory=no_client,output=out) == 2
    assert json.loads(out.getvalue())['error']['code'] == 'provider_unconfigured'


@pytest.mark.parametrize('content', [b'\xff', b'x'*48_001, b'   '], ids=['invalid-utf8','too-large','blank'])
def test_trial_bad_file_never_reads_environment(tmp_path,content):
    path = tmp_path/'brief.txt'; path.write_bytes(content)
    assert trial(['--enable-provider','--brief-file',str(path)],environ=UnreadableEnvironment(),
                 client_factory=no_client,output=io.StringIO()) == 2


def test_trial_enabled_with_injected_stub_not_real_network(tmp_path):
    path = tmp_path/'brief.txt'; path.write_text('Mộc Trà',encoding='utf-8')
    calls = []
    def factory(*args):
        calls.append(args)
        return Stub(dict(assignments=[dict(field='name',state='present',segment_id='line-1')]),
                    candidate([record('name','Mộc Trà','Mộc Trà',segment_id='line-1')]))
    out = io.StringIO()
    assert trial(['--enable-provider','--brief-file',str(path),'--max-repairs','1'],
                 environ={'UPSTAGE_API_KEY':'stub-only'},client_factory=factory,output=out) == 0
    value = json.loads(out.getvalue())
    assert value['result']['origin'] == 'fixture'
    assert value['limits']['max_json_calls'] == 3 and len(calls) == 1


def test_evaluator_detects_accepted_negation_error_without_calling_model():
    dataset = json.loads(DATASET.read_text(encoding='utf-8'))
    report = evaluate(dataset,dict(measurement_kind='stub',records=[dict(case_id='negated-product',result=negation_result())]))
    row = next(c for c in report['cases'] if c['case_id'] == 'negated-product')
    assert any(c['check'] == 'forbidden:/attributes/products' and not c['passed'] for c in row['rule_checks'])
    assert row['semantic_review'] == 'pending' and report['model_accuracy'] is None
    assert len(report['cases']) == len(dataset['cases'])
    assert sum(r['status']=='not_submitted' for r in report['cases']) == len(dataset['cases']) - 1


def test_dataset_covers_requested_categories_and_has_explicit_expectations():
    data = json.loads(DATASET.read_text(encoding='utf-8'))
    assert len({c['category'] for c in data['cases']}) == 9
    assert len({c['id'] for c in data['cases']}) == len(data['cases'])
    for c in data['cases']:
        assert c['brief'].strip() and c['expected']['review_notes']
        assert {'required_values','missing_fields','empty_fields','questions_for','absent_fields','forbidden_values'} <= set(c['expected'])


@pytest.mark.parametrize('kind,records', [('model_accuracy',[]),('stub',[dict(case_id='unknown')]),
    ('stub',[dict(case_id='negated-product'),dict(case_id='negated-product')])])
def test_evaluator_rejects_bad_provenance_or_record_ids(kind,records):
    with pytest.raises(ValueError):
        evaluate(json.loads(DATASET.read_text(encoding='utf-8')),dict(measurement_kind=kind,records=records))


def test_evaluator_does_not_count_unsubmitted_or_failed_as_successes():
    report = evaluate(json.loads(DATASET.read_text(encoding='utf-8')),
                      dict(measurement_kind='recorded_outputs',records=[dict(case_id='full',result={})]))
    assert next(c for c in report['cases'] if c['case_id'] == 'full')['status'] == 'no_profile'
    assert report['model_accuracy'] is None


# Brief minimal review.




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
