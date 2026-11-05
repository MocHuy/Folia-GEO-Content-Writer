"""B02 semantic limitations, opt-in boundaries and offline evaluator regressions.

Characterization tests below deliberately expose accepted wrong meanings. They
are evidence of limitations, not passes measuring extraction quality.
"""
import io
import json

import pytest

from backend.brand_brief import BriefAnalysisError, SOURCE_ID, analyze_brief
from backend.brief_trial import main as trial
from backend.eval_briefs import DATASET, evaluate
from backend.tests.test_brand_brief import Stub, minimal


def add_fact(candidate, brief, path, quote):
    start = brief.index(quote)
    candidate['provenance'].append(dict(path=path,source_id=SOURCE_ID,quote=quote,
                                        start=start,end=start+len(quote)))


@pytest.mark.parametrize('prefix', ['Chưa thể xác nhận rằng: ', 'Không đúng khi nói rằng: ', 'Có người đang hỏi: '])
def test_absence_cannot_cherry_pick_clause(prefix):
    brief = 'Mộc Trà. ' + prefix + 'Không có tên gọi khác.'
    c = minimal(brief); c['confirmed_absent'] = ['aliases']
    add_fact(c,brief,'/attributes/aliases','Không có tên gọi khác.')
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(brief,Stub(c),max_repairs=0)
    assert any(i['code'] == 'absence_context_incomplete' for i in error.value.issues)


def test_full_sentence_absence_remains_supported():
    brief = 'Mộc Trà.  Không có tên gọi khác.\n'
    c = minimal(brief); c['confirmed_absent'] = ['aliases']
    add_fact(c,brief,'/attributes/aliases','Không có tên gọi khác.')
    assert analyze_brief(brief,Stub(c))['profile']['confirmed_absent'] == ['aliases']


def negation_result():
    brief = 'Tên thương hiệu: Mộc Trà. Chúng tôi không bán Cà phê. Sản phẩm đang bán: Trà sen.'
    c = minimal(brief); c['attributes']['products'] = ['Cà phê']
    add_fact(c,brief,'/attributes/products/0','Cà phê')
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


def test_partial_field_preserved_when_model_requests_clarification():
    brief = 'Mộc Trà. Sản phẩm: Trà sen. Giá và khối lượng chưa rõ.'
    c = minimal(brief); c['attributes']['products'] = ['Trà sen']; c['missing_info'] = ['products']
    add_fact(c,brief,'/attributes/products/0','Trà sen')
    p = analyze_brief(brief,Stub(c))['profile']
    assert p['attributes']['products'] == ['Trà sen'] and 'products' in p['missing_info']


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
        return Stub(minimal())
    out = io.StringIO()
    assert trial(['--enable-provider','--brief-file',str(path),'--max-repairs','1'],
                 environ={'UPSTAGE_API_KEY':'stub-only'},client_factory=factory,output=out) == 0
    value = json.loads(out.getvalue())
    assert value['result']['origin'] == 'fixture'
    assert value['limits']['max_json_calls'] == 2 and len(calls) == 1


def test_evaluator_detects_accepted_negation_error_without_calling_model():
    dataset = json.loads(DATASET.read_text(encoding='utf-8'))
    report = evaluate(dataset,dict(measurement_kind='stub',records=[dict(case_id='negated-product',result=negation_result())]))
    row = next(c for c in report['cases'] if c['case_id'] == 'negated-product')
    assert any(c['check'] == 'forbidden:/attributes/products' and not c['passed'] for c in row['rule_checks'])
    assert row['semantic_review'] == 'pending' and report['model_accuracy'] is None
    assert len(report['cases']) == 11 and sum(r['status']=='not_submitted' for r in report['cases']) == 10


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
    assert report['cases'][0]['status'] == 'no_profile'
    assert report['model_accuracy'] is None
