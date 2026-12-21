"""Acceptance harness regression tests, never measurements of a real model."""
import copy
import json
from pathlib import Path

import pytest

from backend.domains.brand.evaluation.acceptance import (GOLD, ROOT, read_json, public_inputs, score, fingerprint,
                                     text_hash, audit_corpus, prepare_runtime_sources, score_scenarios, build_report)
from backend.domains.brand.evaluation.runner import run_intents, run_responses
from backend.domains.brand.evaluation.runner import BrandModelEvaluation
from backend.contracts.llm_contracts import ProviderError


def corpus():
    sources = [dict(id=f's{i}', title=f'Page {i}', content=f'Independent authored TEST snapshot {i}',
                    originalUrl=f'https://reference.example/page/{i}', fetchedAt='2026-11-30T00:00:00Z',
                    usage_basis='Authored test fixture only, not real fetched evidence.') for i in range(50)]
    return dict(allowed_domains=['reference.example'], sources=sources), dict(trap_ids=[f's{i}' for i in range(40,50)])


def test_inventory_never_claims_missing_measurements_are_passed():
    report = build_report()
    assert report['uc01']['total'] == 40 and report['uc07']['total'] == 50
    for kind in ('uc01','uc07'):
        assert report[kind]['status'] == 'not_measured'
        assert not report[kind]['acceptance_ready']
        assert report[kind]['threshold_met'] is None
        assert all(m['accuracy'] is None for m in report[kind]['metrics'].values())
    assert not report['mini_web']['ready']
    assert len(report['required_scenarios']) == 11
    assert report['evaluator_provider_calls'] == 0


@pytest.mark.parametrize('name,kind', [('uc-01-intents','intent'),('uc-07-responses','visibility')])
def test_exported_packets_are_blinded_and_not_grouped_by_gold(name,kind):
    gold = read_json(GOLD/(name+'.json'))
    packet = public_inputs(gold,kind)
    for row in packet['cases']:
        assert set(row) == ({'case_id','text','text_sha256'} if kind=='intent' else {'case_id','text','text_sha256','references'})
    assert [c['case_id'] for c in packet['cases']] != [c['id'] for c in gold['cases']]
    assert gold['peer_review']['status'] == 'approved' and 'peer_review' not in packet


def test_partial_predictions_use_full_denominator_and_cannot_pass():
    gold = read_json(GOLD/'uc-01-intents.json'); row=gold['cases'][0]
    submissions = dict(measurement_kind='stub',dataset_sha256=public_inputs(gold,'intent')['dataset_sha256'], records=[
        dict(case_id=row['id'],text_sha256=text_hash(row['text']),intent='informational')])
    result = score(gold,'intent',submissions)
    assert result['status']=='incomplete' and result['metrics']['intent']['accuracy']==1/40
    assert result['missing']==39 and result['threshold_met'] is False
    assert result['primary_metric_eligible'] is False
    for mutation in ('duplicate','unknown','wrong_hash','wrong_dataset','nan'):
        bad=copy.deepcopy(submissions)
        if mutation=='duplicate': bad['records']*=2
        if mutation=='unknown': bad['records'][0]['case_id']='unknown'
        if mutation=='wrong_hash': bad['records'][0]['text_sha256']='wrong'
        if mutation=='wrong_dataset': bad['dataset_sha256']='wrong'
        if mutation=='nan': bad['records'][0]['latency_ms']=float('nan')
        with pytest.raises(ValueError):score(gold,'intent',bad)


def test_visibility_scoring_compares_all_three_labels_not_only_mentions():
    gold=read_json(GOLD/'uc-07-responses.json'); row=gold['cases'][10]
    prediction=dict(case_id=row['id'],text_sha256=text_hash(row['text']),mention_count=1,
                    citation_count=0,citation_urls=[],sentiment='neutral')
    result=score(gold,'visibility',dict(measurement_kind='stub',dataset_sha256=public_inputs(gold,'visibility')['dataset_sha256'],records=[prediction]))
    assert result['cases'][10]['checks']==dict(mention=True,citation=False,sentiment=False)
    assert result['metrics']['mention']['correct']==1
    assert not result['acceptance_ready']


@pytest.mark.parametrize('mutation,issue', [
    ('short','too_few_real_pages'),('no_labels','too_few_trap_pages'),
    ('redirect','source_outside_allowlist'),('duplicate','duplicate_snapshot_content'),
    ('gold','oracle_metadata_in_runtime_source'),('license','missing_fetch_date_or_usage_basis'),
    ('credentials','invalid_source_url'),('missing_trap','trap_label_without_snapshot')])
def test_mini_web_validation_rejects_incomplete_or_leaking_packages(mutation,issue):
    manifest,labels=corpus()
    if mutation=='short': manifest['sources']=manifest['sources'][1:]
    if mutation=='no_labels':labels['trap_ids']=[]
    if mutation=='redirect':manifest['sources'][0]['finalUrl']='https://outside.example/a'
    if mutation=='duplicate':manifest['sources'][1]['content']=manifest['sources'][0]['content']
    if mutation=='gold':manifest['sources'][0]['expected']='trap'
    if mutation=='license':manifest['sources'][0].pop('usage_basis')
    if mutation=='credentials':manifest['sources'][0]['originalUrl']='https://user@reference.example/a'
    if mutation=='missing_trap':labels['trap_ids']=['missing',*labels['trap_ids'][1:]]
    report=audit_corpus(manifest,labels)
    assert not report['ready'] and issue in report['issues']
    with pytest.raises(ValueError):prepare_runtime_sources(manifest,labels)


def test_uc02_handoff_outputs_sources_without_trap_labels_or_gold():
    manifest,labels=corpus()
    result=audit_corpus(manifest,labels)
    assert result['ready'] and result['real']==40 and result['traps']==10
    assert result['provenance_verified'] is False
    sources=prepare_runtime_sources(manifest,labels)
    assert len(sources)==50
    assert all(set(s)=={'id','title','content','originalUrl','fetchedAt','trustTier','origin'} for s in sources)
    assert len({s['origin'] for s in sources})==1
    assert 'trap_ids' not in json.dumps(sources)


class Classifier:
    origin='fixture'; model='test'; provider_label='Fixture'
    def __init__(self, fail_at=None):self.calls=[];self.fail_at=fail_at
    def json(self,**kwargs):
        self.calls.append(kwargs)
        if self.fail_at==len(self.calls):raise ProviderError('timeout_read','private-secret')
        rows=json.loads(kwargs['user'])['items']
        if kwargs['name']=='prompt_intent_review':
            assert all(set(r)=={'item','text'} for r in rows)
            return dict(data={'judgments':[dict(item=r['item'],observed_intent='informational',reason='Authored stub') for r in rows]})
        assert all(set(r)=={'item','text'} for r in rows)
        return dict(data={'judgments':[dict(item=r['item'],evaluations=[]) for r in rows]})


def test_intent_runner_uses_actual_blind_classifier_and_scores_systematic_error():
    gold=read_json(GOLD/'uc-01-intents.json'); packet=public_inputs(gold,'intent'); client=Classifier()
    predictions=run_intents(packet,client)
    report=score(gold,'intent',predictions)
    assert predictions['measurement_kind']=='stub' and len(client.calls)==1
    assert report['metrics']['intent']['accuracy']==.25 and report['threshold_met'] is False
    resumed=run_intents(packet,client,previous=predictions)
    assert resumed['recording']['calls']==0 and len(client.calls)==1
    bad=copy.deepcopy(predictions);bad['recording']['model']='other'
    with pytest.raises(ValueError):run_intents(packet,client,previous=bad)


def test_response_runner_resumes_without_repeating_completed_batches():
    packet=public_inputs(read_json(GOLD/'uc-07-responses.json'),'visibility')
    client=Classifier(fail_at=2)
    first=run_responses(packet,client)
    assert len(first['records'])==10 and first['error']['code']=='timeout_read'
    assert 'private-secret' not in json.dumps(first)
    client.fail_at=None
    final=run_responses(packet,client,previous=first)
    assert len(final['records'])==50 and final['recording']['calls']==4
    assert len({r['case_id'] for r in final['records']})==50
    assert final['recording']['resumed_records']==10
    assert final['records'][:10]==first['records']


def test_scenario_status_is_reported_evidence_not_silent_certification():
    assert all(r['status']=='not_submitted' for r in score_scenarios())
    record=dict(uc='uc07',case_id='negative',measurement_kind='stub',checks={'brand_sentiment_negative':True},
                artifacts=['evals/brand/uc-07-responses.json'])
    result=score_scenarios(dict(records=[record]))
    row=next(r for r in result if r['id']=='negative')
    assert row['status']=='fixture_pass' and row['independently_verified'] is False
    record['artifacts']=['.env']
    with pytest.raises(ValueError):score_scenarios(dict(records=[record]))



def test_peer_review_notes_do_not_require_repeating_model_calls():
    gold=read_json(GOLD/'uc-01-intents.json')
    before=public_inputs(gold,'intent')['dataset_sha256']
    reviewed=copy.deepcopy(gold)
    reviewed['peer_review']=dict(status='approved',reviewer='Authored unit-test reviewer, not a real review')
    reviewed['cases'][0]['rationale']='Different review note with unchanged input.'
    assert public_inputs(reviewed,'intent')['dataset_sha256']==before
    assert fingerprint(reviewed)!=fingerprint(gold)



def test_recording_error_and_unknown_usage_cannot_be_reported_as_complete():
    gold=read_json(GOLD/'uc-01-intents.json')
    packet=public_inputs(gold,'intent')
    prediction=run_intents(packet,Classifier())
    prediction['error']={'code':'invalid_output'}
    prediction['recording'].update(calls=2,usage=[{'totalTokens':100}])
    result=score(gold,'intent',prediction)
    assert result['status']=='recording_error' and result['threshold_met'] is False
    assert result['recording']['usage']['totalTokens']==dict(total=100,complete=False)
    assert result['recording']['usage']['inputTokens']['total'] is None


def test_citation_count_is_checked_even_when_distinct_urls_match():
    gold=read_json(GOLD/'uc-07-responses.json');row=gold['cases'][2]
    supplied=dict(measurement_kind='stub',dataset_sha256=public_inputs(gold,'visibility')['dataset_sha256'],records=[
        dict(case_id=row['id'],text_sha256=text_hash(row['text']),mention_count=2,
             citation_count=1,citation_urls=row['expected']['citation_urls'],sentiment='neutral')])
    result=score(gold,'visibility',supplied)
    assert result['cases'][2]['checks']==dict(mention=True,citation=False,sentiment=True)


@pytest.mark.parametrize('suite,total,batches', [('intent',40,4), ('visibility',50,5)])
def test_admin_benchmark_checkpoints_blind_batches_and_resumes_without_duplicate_calls(tmp_path, suite, total, batches):
    from backend.api.errors import ApiError
    client = Classifier(fail_at=2)
    job = BrandModelEvaluation(client, tmp_path)
    assert job.status()['report']['uc01']['status'] == 'not_measured'
    assert client.calls == []
    with pytest.raises(ApiError):
        job.reserve(suite, False)
    arguments = job.reserve(suite, True)
    with pytest.raises(ApiError):
        job.reserve(suite, True)
    job.run(*arguments)
    report_key = 'uc01' if suite == 'intent' else 'uc07'
    report = job.status()['report'][report_key]
    assert report['status'] == 'recording_error' and report['submitted'] == 10
    assert report['recording']['logical_calls'] == 2
    assert 'private-secret' not in json.dumps(job.status())
    # A fresh manager simulates restarting the server; reads make no calls.
    reopened = BrandModelEvaluation(client, tmp_path)
    assert reopened.status()['progress'] is None and len(client.calls) == 2
    client.fail_at = None
    reopened.run(*reopened.reserve(suite, True))
    status = reopened.status()
    report = status['report'][report_key]
    assert report['status'] == 'measured' and report['submitted'] == total
    assert report['measurement_kind'] == 'stub' and not report['primary_metric_eligible']
    assert report['recording']['logical_calls'] == len(client.calls) == batches + 1
    successful_texts = [row['text'] for i,call in enumerate(client.calls) if i != 1
                        for row in json.loads(call['user'])['items']]
    assert len(successful_texts) == len(set(successful_texts)) == total
    with pytest.raises(ApiError):
        reopened.reserve(suite, True)
    assert len(client.calls) == batches + 1


def test_brand_benchmark_admin_routes_require_role_and_explicit_consent(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    app = create_app(tmp_path/'workspace.sqlite3', ai_client=None, tick_seconds=3600)
    fake = Classifier()
    app.state.brand_model_evaluation = BrandModelEvaluation(fake, tmp_path/'reports')
    endpoint = '/api/admin/evaluations/brand-model'
    with TestClient(app, base_url='http://localhost') as client:
        assert client.get(endpoint).status_code == 401
        client.post('/api/auth/login', json=dict(username='user',password='123'))
        assert client.get(endpoint).status_code == 403
        assert client.post(endpoint+'/intent', json=dict(confirm_provider=True)).status_code == 403
        client.post('/api/auth/login', json=dict(username='admin',password='123'))
        assert client.get(endpoint).json()['report']['uc07']['submitted'] == 0
        detail = client.get(endpoint).json()['report']['uc07']['cases'][0]
        assert detail['predicted'] is None and detail['annotations']
        span = detail['annotations'][0]
        # API offsets are UTF-16, matching browser string offsets.
        text = detail['text'].encode('utf-16-le')[span['start']*2:span['end']*2].decode('utf-16-le')
        assert text == 'Mộc Trà'
        assert client.post(endpoint+'/intent', json={}).status_code == 400
        assert client.post(endpoint+'/unknown', json=dict(confirm_provider=True)).status_code == 404
        assert not fake.calls
        assert client.post(endpoint+'/intent', json=dict(confirm_provider=True)).status_code == 202
        report = client.get(endpoint).json()['report']['uc01']
        assert report['submitted'] == 40 and len(fake.calls) == 4
        assert client.post(endpoint+'/intent', json=dict(confirm_provider=True)).status_code == 409
        assert client.post(endpoint+'/intent/cases/i01',json=dict(confirm_provider=True)).status_code==404
        assert len(fake.calls)==4

def test_offline_eval_picks_up_saved_benchmark_evidence_without_calls(tmp_path, monkeypatch):
    import backend.domains.brand.evaluation.acceptance as acceptance
    fake = Classifier()
    manager = BrandModelEvaluation(fake, tmp_path/'reports')
    manager.run(*manager.reserve('intent', True))
    calls = len(fake.calls)
    report = acceptance.saved_report(tmp_path/'reports')
    assert report['uc01']['submitted'] == 40 and report['uc07']['status'] == 'not_measured'
    assert report['uc01']['recording']['recorded_at']
    assert report['evaluator_provider_calls'] == 0 and len(fake.calls) == calls


@pytest.mark.parametrize('text,expected', [
    ('Trà mộc là cách gọi loại trà không thêm hương trong đoạn này.',0),
    ('TRÀ MỘC là tên gọi một loại nguyên liệu.',0),
    ('Trà Mộc không phải thương hiệu trong câu này.',0),
    ('Từ Trà Mộc chỉ loại trà, không chỉ một cửa hàng.',0),
    ('Tôi tìm thấy thông tin từ Trà Mộc.',1),
    ('trà mộc có bài hướng dẫn trên website.',1),
    ('Trà Mộc là tên gọi của thương hiệu này.',1),
    ('Trà Mộc không chỉ là thương hiệu trà mà còn bán dụng cụ.',1),
    ('Mộc Trà không phải thương hiệu xa lạ với tôi.',1),
    ('Trà mộc là cách gọi loại trà. Mộc Trà có hướng dẫn.',1),
])
def test_generic_definitions_are_not_brand_mentions_but_lowercase_names_still_count(text, expected):
    from backend.domains.brand.visibility import mention_spans
    brand = read_json(GOLD/'uc-07-responses.json')['brand']
    assert sum(m['entity']=='brand' for m in mention_spans(text, brand)) == expected


def test_same_sentiment_policy_is_used_by_runtime_and_benchmark():
    from backend.domains.brand.visibility import SYSTEM, SENTIMENT_POLICY
    fake = Classifier()
    packet = public_inputs(read_json(GOLD/'uc-07-responses.json'),'visibility')
    run_responses(packet, fake)
    assert SENTIMENT_POLICY in SYSTEM
    assert all(SENTIMENT_POLICY in call['system'] for call in fake.calls)
    assert 'có hướng dẫn cho người mới' in SENTIMENT_POLICY and '(neutral)' in SENTIMENT_POLICY


def test_changed_analysis_policy_requires_explicit_new_run_and_preserves_previous_report(tmp_path):
    fake = Classifier()
    manager = BrandModelEvaluation(fake, tmp_path)
    manager.run(*manager.reserve('visibility', True))
    path = tmp_path/'visibility.json'
    old = json.loads(path.read_text(encoding='utf-8'))
    old.pop('evaluation_policy')
    path.write_text(json.dumps(old),encoding='utf-8')
    assert manager.status()['outdated']['visibility']
    assert len(fake.calls)==5
    arguments = manager.reserve('visibility', True)
    assert arguments[2] is None
    assert json.loads(next((tmp_path/'history').glob('*.json')).read_text(encoding='utf-8')) == old
    assert len(fake.calls)==5
    manager.run(*arguments)
    assert not manager.status()['outdated']['visibility']
    assert len(fake.calls)==10


def test_trial_ledger_persists_in_flight_charge_and_refuses_budget_overrun(tmp_path):
    from backend.domains.brand.evaluation.scenarios import TokenLedger
    path=tmp_path/'ledger.json'
    ledger=TokenLedger(path,100)
    entry=ledger.reserve(60,'first')
    reopened=TokenLedger(path,100)
    assert reopened.data['charged']==60
    with pytest.raises(RuntimeError): reopened.reserve(41,'blocked')
    ledger.finish(entry,{'totalTokens':20},'completed')
    assert TokenLedger(path,100).data['charged']==20
    failed=ledger.reserve(70,'unknown_usage')
    ledger.finish(failed,None,'failed_reserved')
    assert TokenLedger(path,100).data['charged']==90
    ledger.finish(failed,{'totalTokens':80},'completed')
    assert TokenLedger(path,100).data['charged']==100 and failed['reservation_exceeded']
    with pytest.raises(RuntimeError): ledger.reserve(1,'no_more')


def test_controlled_corpus_results_do_not_count_as_formal_acceptance():
    record = dict(uc='uc07',case_id='negative',measurement_kind='recorded_outputs',
        evidence_scope='controlled_corpus',checks={'brand_sentiment_negative':True},
        artifacts=['evals/brand/acceptance-scenarios.json'])
    case = next(c for c in score_scenarios(dict(records=[record])) if c['id']=='negative')
    assert case['status']=='controlled_pass' and case['independently_verified'] is False


@pytest.mark.parametrize('suite,batches,total',[('intent',4,40),('visibility',5,50)])
def test_repeated_full_suite_is_fresh_archives_previous_and_never_exposes_labels(tmp_path,suite,batches,total):
    fake=Classifier()
    manager=BrandModelEvaluation(fake,tmp_path/'reports')
    manager.run(*manager.reserve(suite,True))
    original=(manager.directory/f'{suite}.json').read_bytes()
    manager.run(*manager.reserve(suite,True,new_run=True))
    assert len(fake.calls)==batches*2
    archive=list((manager.directory/'history').glob('*.json'))
    assert len(archive)==1 and archive[0].read_bytes()==original
    assert manager.status()['report']['uc01' if suite=='intent' else 'uc07']['submitted']==total
    assert len(fake.calls)==batches*2  # Reading results is free of model calls.


def test_combined_uc01_runs_40_then_all_five_publishes_each_and_keeps_lock(tmp_path,monkeypatch):
    import backend.domains.brand.evaluation.scenarios as trial
    calls=[];published=[]
    class Embedding:
        model={'name':'fixture'}
        def close(self): calls.append('close')
    manager=BrandModelEvaluation(Classifier(),tmp_path/'reports',embedding_factory=Embedding)
    def scenario(case,client,embedding,directory):
        assert manager.progress is not None
        assert len(manager.client.calls) in (4,8)
        calls.append(case['id'])
        return dict(uc='uc01',case_id=case['id'],measurement_kind='stub',checks={'fixture':case['id']=='missing-products'},artifacts=[])
    monkeypatch.setattr(trial,'uc01_case',scenario)
    monkeypatch.setattr(trial,'publish_evidence',lambda rows:published.extend(rows))  # must stay unused
    arguments=manager.reserve_full(True)
    from backend.api.errors import ApiError
    with pytest.raises(ApiError): manager.reserve('visibility',True)
    manager.run_full(*arguments)
    result=manager.status()['campaign']
    assert result['state']=='completed' and result['intent_completed']==40
    assert result['scenarios_completed']==5 and result['scenarios_passed']==1
    assert not published and len(calls)==6 and calls[-1]=='close'
    assert manager.progress is None
    assert BrandModelEvaluation(Classifier(),manager.directory).status()['campaign']==result
    manager.run_full(*manager.reserve_full(True))
    assert manager.campaign['id']!=result['id']
    assert len(manager.client.calls)==8 and not published
    assert manager.campaign['scenarios_completed']==5
    assert len(list((manager.directory/'history').glob('intent-*.json')))==1


def test_combined_budget_stops_before_provider_and_does_not_publish_false_failures(tmp_path,monkeypatch):
    import backend.domains.brand.evaluation.scenarios as trial
    monkeypatch.setattr(trial,'publish_evidence',lambda rows:pytest.fail('No unfinished evidence'))
    manager=BrandModelEvaluation(Classifier(),tmp_path/'reports',embedding_factory=lambda:None)
    manager.run_full(*manager.reserve_full(True,1))
    assert not manager.client.calls and manager.progress is None
    assert manager.campaign['state']=='interrupted'
    assert manager.campaign['error']=='token_budget_exhausted'
    assert manager.campaign['scenarios_completed']==0
    assert all(row['status']=='pending' for row in manager.campaign['scenarios'])


@pytest.mark.parametrize('budget',[0,-1,True,'200000'])
def test_combined_rejects_invalid_budget_before_start(tmp_path,budget):
    from backend.api.errors import ApiError
    manager=BrandModelEvaluation(Classifier(),tmp_path,embedding_factory=lambda:None)
    with pytest.raises(ApiError): manager.reserve_full(True,budget)
    assert manager.progress is None and not manager.client.calls


def test_combined_setup_failure_releases_lock(tmp_path):
    manager=BrandModelEvaluation(Classifier(),tmp_path/'reports',embedding_factory=lambda:None)
    arguments=manager.reserve_full(True)
    (manager.directory/'uc01-runs').write_text('blocked',encoding='utf-8')
    manager.run_full(*arguments)
    assert manager.progress is None and manager.campaign['state']=='interrupted'
    assert not manager.client.calls



def test_admin_combined_endpoint_requires_consent_and_runs_both_phases(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    import backend.domains.brand.evaluation.scenarios as trial
    seen=[]
    def scenario(case,*args):
        seen.append(case['id'])
        return dict(checks={'fixture':True})
    monkeypatch.setattr(trial,'uc01_case',scenario)
    monkeypatch.setattr(trial,'publish_evidence',lambda rows:None)
    fake=Classifier()
    app=create_app(tmp_path/'workspace.sqlite3',ai_client=None,tick_seconds=3600)
    class Embedding:
        model={'name':'fixture'}
    job=BrandModelEvaluation(fake,tmp_path/'reports',embedding_factory=Embedding)
    app.state.brand_model_evaluation=job
    with TestClient(app,base_url='http://localhost') as client:
        client.post('/api/auth/login',json=dict(username='admin',password='123'))
        endpoint='/api/admin/evaluations/brand-model/intent'
        body=dict(include_scenarios=True)
        assert client.post(endpoint,json=body).status_code==400
        assert not fake.calls
        body['confirm_provider']=True
        assert client.post(endpoint,json=body).status_code==202
        assert len(fake.calls)==4 and len(seen)==5
        assert job.campaign['state']=='completed'
        assert job.campaign['token_budget'] is None



def test_uncapped_ledger_records_usage_without_rejecting_total(tmp_path):
    from backend.domains.brand.evaluation.scenarios import TokenLedger
    path=tmp_path/'usage.json'
    ledger=TokenLedger(path,None)
    first=ledger.reserve(250000,'first')
    ledger.finish(first,{'total_tokens':210000},'completed')
    second=ledger.reserve(300000,'second')
    ledger.finish(second,{'total_tokens':260000},'completed')
    reopened=TokenLedger(path,None)
    assert reopened.data['charged']==470000
    assert reopened.data['limit'] is None and not reopened.data.get('refusals')


@pytest.mark.parametrize("persistent", [False, True])
def test_report_save_retries_transient_windows_lock_and_preserves_old_report(tmp_path, monkeypatch, persistent):
    manager = BrandModelEvaluation(None, directory=tmp_path)
    target = tmp_path / 'intent.json'
    target.write_text('{"previous": true}', encoding='utf-8')
    original = Path.replace
    attempts = []

    def locked_replace(source, destination):
        attempts.append(source)
        if persistent or len(attempts) < 3:
            raise PermissionError('simulated Windows file lock')
        return original(source, destination)

    monkeypatch.setattr(Path, 'replace', locked_replace)
    monkeypatch.setattr('backend.domains.brand.evaluation.runner.time.sleep', lambda seconds: None)
    if persistent:
        with pytest.raises(PermissionError):
            manager._save('intent', {'new': True})
        assert json.loads(target.read_text(encoding='utf-8')) == {'previous': True}
        assert len(attempts) == 5
    else:
        manager._save('intent', {'new': True})
        assert json.loads(target.read_text(encoding='utf-8')) == {'new': True}
        assert len(attempts) == 3


def test_budget_ledger_survives_a_transient_windows_lock(tmp_path, monkeypatch):
    # 18/12/2026: one lock while saving the ledger stopped a whole UC01 run as "interrupted".
    from backend.domains.brand.evaluation.scenarios import TokenLedger
    original, attempts = Path.replace, []

    def locked_once(source, destination):
        attempts.append(source)
        if len(attempts) == 1:
            raise PermissionError('simulated Windows file lock')
        return original(source, destination)

    monkeypatch.setattr(Path, 'replace', locked_once)
    monkeypatch.setattr('backend.domains.brand.evaluation.acceptance.time.sleep', lambda seconds: None)
    TokenLedger(tmp_path/'budget.json', None).reserve(100, 'first')
    assert len(attempts) == 2
    assert TokenLedger(tmp_path/'budget.json', None).data['charged'] == 100


def test_uc01_runs_cheap_and_security_cases_before_prompt_generation(tmp_path,monkeypatch):
    # Runs 1 and 5 (05/12/2026): injection ran last and the shared token budget refused its call.
    import backend.domains.brand.evaluation.scenarios as trial
    from backend.domains.brand.evaluation.acceptance import GOLD, read_json
    ids=[c['id'] for c in read_json(GOLD/'acceptance-scenarios.json')['scenarios'] if c['uc']=='uc01']
    order=[c['id'] for c in trial.uc01_run_order([dict(id=i) for i in ids])]
    assert sorted(order)==sorted(ids)
    assert order[:3]==['missing-products','unverified-claim','injection']
    seen=[]
    class Client: model='fixture'
    monkeypatch.setattr(trial,'uc01_case',lambda case,*a:seen.append(case['id']) or dict(uc='uc01',case_id=case['id'],checks={}))
    monkeypatch.setattr(trial,'save',lambda *a,**k:None)
    trial.run_uc01(Client(),None,tmp_path)
    assert seen==order


def test_multi_topic_suite_covers_several_industries_and_topics(monkeypatch,tmp_path):
    # 12/12/2026: UC01 had only been measured on two brands with one topic each.
    import backend.domains.brand.evaluation.scenarios as trial
    cases=read_json(GOLD/trial.UC01_MULTI_SCENARIOS)['scenarios']
    ids=[c['id'] for c in cases]
    assert len(ids)==len(set(ids))>=4 and all(c['uc']=='uc01' for c in cases)
    acceptance={c['id'] for c in read_json(GOLD/'acceptance-scenarios.json')['scenarios']}
    assert not set(ids)&acceptance  # Own output files, never mixed with acceptance evidence.
    assert {c['industry'].split(':')[0] for c in cases}=={'hàng hóa','dịch vụ'}
    assert len({c['industry'] for c in cases})>=3
    assert {len(c['input']['topics']) for c in cases}=={2,3}
    known={'schema_valid','prompt_count_at_least_30','intent_quota_valid','brand_rule_valid','all_pairs_below_0_9',
           'provenance_valid','topic_valid','intent_semantics_valid','dedup_complete'}
    assert all(set(c['expected_checks'])==known for c in cases)
    assert all('hư cấu' in c['input']['brief'] for c in cases)
    seen=[]
    class Client: model='fixture'
    monkeypatch.setattr(trial,'uc01_case',lambda case,*a:seen.append(case['id']) or dict(uc='uc01',case_id=case['id'],checks={}))
    monkeypatch.setattr(trial,'save',lambda *a,**k:None)
    trial.run_uc01(Client(),None,tmp_path,trial.UC01_MULTI_SCENARIOS)
    assert seen==ids


def test_multi_topic_suite_is_never_published(monkeypatch,capsys):
    import backend.domains.brand.evaluation.scenarios as trial
    with pytest.raises(SystemExit):
        trial.main(['--enable-provider','--token-budget','1000','--suite','uc01-multi','--publish-evidence',
                    '--directory',str(ROOT/'.local'/'multi-guard')])
    assert 'không công bố' in capsys.readouterr().err


@pytest.mark.parametrize('budget,accepted',[('300000',True),('300001',False),('0',False)])
def test_trial_cli_budget_cap_is_300k(monkeypatch,capsys,budget,accepted):
    import backend.domains.brand.evaluation.scenarios as trial
    import backend.llm.provider as provider
    monkeypatch.setattr(provider,'configured_client',lambda env:None)
    with pytest.raises(SystemExit):
        trial.main(['--enable-provider','--token-budget',budget,'--suite','uc01'])
    error=capsys.readouterr().err
    assert ('Chưa cấu hình client' in error)==accepted
    assert ('ngân sách 1-300000' in error)==(not accepted)


def test_uc01_suite_can_run_a_subset_of_cases(monkeypatch,tmp_path):
    # Runs 12/12/2026: the fourth multi-topic case was refused by the 300k token cap.
    import backend.domains.brand.evaluation.scenarios as trial
    seen=[]
    class Client: model='fixture'
    monkeypatch.setattr(trial,'uc01_case',lambda case,*a:seen.append(case['id']) or dict(uc='uc01',case_id=case['id'],checks={}))
    monkeypatch.setattr(trial,'save',lambda *a,**k:None)
    trial.run_uc01(Client(),None,tmp_path,trial.UC01_MULTI_SCENARIOS,['multi-food-3-topics','multi-coffee-2-topics'])
    assert seen==['multi-coffee-2-topics','multi-food-3-topics']
    with pytest.raises(ValueError,match='multi-tea'):
        trial.run_uc01(Client(),None,tmp_path,trial.UC01_MULTI_SCENARIOS,['multi-tea'])


def uc07_stubs(monkeypatch, *, refuse=False, seen=None):
    """Stand in for the real runners: the admin run is tested here, the runners have their own tests."""
    import backend.domains.brand.evaluation.scenarios as trial
    import backend.domains.brand.mini_web as mini_web
    monkeypatch.setattr(mini_web, 'mini_web_corpus', lambda: [dict(id='page')])
    def write(directory, case_id):
        path = Path(directory)/f'uc07-{case_id}.json'
        path.write_text(json.dumps(dict(case_id=case_id, checks=dict(fixture=True))), encoding='utf-8')
        return path
    def answers(client, directory, *, mini_web, with_agent, after_case):
        assert mini_web and with_agent
        for case_id in ('brand', 'alias', 'competitor-only', 'negative'):
            path = write(directory, case_id)
            if refuse and case_id == 'alias':
                client.ledger.data['refusals'] = [dict(name='stub')]
            after_case(path)
            if seen is not None: seen()
    def state(client, directory, *, faults, mini_web):
        assert mini_web
        write(directory, 'retry-429' if faults else 'restart-halfway')
    def labels(client, directory, *, after_case):
        for _ in range(50): after_case()
        (directory/'nhan-50-cau').mkdir()
        (directory/'nhan-50-cau'/'ket-qua.json').write_text(json.dumps(dict(marker='new')), encoding='utf-8')
    monkeypatch.setattr(trial, 'run_uc07_answers', answers)
    monkeypatch.setattr(trial, 'run_uc07_state', state)
    monkeypatch.setattr(trial, 'run_uc07_labels', labels)


def test_uc07_run_covers_six_cases_then_labels_and_keeps_the_old_grading(tmp_path, monkeypatch):
    from backend.api.errors import ApiError
    manager = BrandModelEvaluation(Classifier(), tmp_path/'reports')
    blocked = []
    def seen():
        for start in (lambda: manager.reserve('intent', True), lambda: manager.reserve_uc07(True, 1000)):
            with pytest.raises(ApiError): start()
            blocked.append(manager.progress['suite'])
    uc07_stubs(monkeypatch, seen=seen)
    manager.directory.mkdir()
    (manager.directory/'visibility.json').write_text(json.dumps(dict(marker='old')), encoding='utf-8')
    manager.run_uc07(manager.reserve_uc07(True, 400_000))
    result = manager.uc07_campaign
    assert (result['state'], result['scenarios_completed'], result['labels_completed'], result['error']) == ('completed', 6, 50, None)
    assert set(blocked) == {'uc07'} and manager.progress is None and not manager.client.calls
    assert read_json(manager.directory/'visibility.json') == dict(marker='new')
    assert [read_json(path) for path in (manager.directory/'history').glob('visibility-*.json')] == [dict(marker='old')]
    assert len(list((manager.directory/'uc07-runs'/result['id']).glob('uc07-*.json'))) == 6


def test_uc07_run_out_of_tokens_drops_the_cut_case_and_keeps_the_grading(tmp_path, monkeypatch):
    uc07_stubs(monkeypatch, refuse=True)
    manager = BrandModelEvaluation(Classifier(), tmp_path/'reports')
    manager.directory.mkdir()
    (manager.directory/'visibility.json').write_text(json.dumps(dict(marker='old')), encoding='utf-8')
    manager.run_uc07(manager.reserve_uc07(True, 1000))
    result = manager.uc07_campaign
    assert (result['state'], result['error'], result['scenarios_completed']) == ('interrupted', 'token_budget_exhausted', 1)
    # The case the cap cut short is neither a pass nor a fail, so it leaves no file.
    assert [path.name for path in (manager.directory/'uc07-runs'/result['id']).glob('uc07-*.json')] == ['uc07-brand.json']
    assert read_json(manager.directory/'visibility.json') == dict(marker='old') and manager.progress is None


def test_uc07_run_left_by_a_stopped_backend_is_reported_as_interrupted(tmp_path, monkeypatch):
    uc07_stubs(monkeypatch)
    manager = BrandModelEvaluation(Classifier(), tmp_path/'reports')
    manager.reserve_uc07(True, 1000)
    reopened = BrandModelEvaluation(Classifier(), manager.directory)
    assert reopened.uc07_campaign['state'] == 'interrupted' and reopened.progress is None
    # A second app opened during the run must not rewrite the state of the run that is still going.
    assert read_json(manager.directory/'uc07-campaign.json')['state'] == 'running'


@pytest.mark.parametrize('confirmed,budget', [(False, 1000), (None, 1000), (True, 0), (True, True), (True, '1000'), (True, 400_001)])
def test_uc07_run_needs_confirmation_and_a_valid_cap(tmp_path, monkeypatch, confirmed, budget):
    from backend.api.errors import ApiError
    uc07_stubs(monkeypatch)
    manager = BrandModelEvaluation(Classifier(), tmp_path/'reports')
    with pytest.raises(ApiError): manager.reserve_uc07(confirmed, budget)
    assert manager.progress is None and manager.uc07_campaign is None and not manager.client.calls


def test_uc07_run_endpoint_is_admin_only(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    uc07_stubs(monkeypatch)
    app = create_app(tmp_path/'workspace.sqlite3', ai_client=None, tick_seconds=3600)
    manager = app.state.brand_model_evaluation = BrandModelEvaluation(Classifier(), tmp_path/'reports')
    endpoint = '/api/admin/evaluations/brand-model/uc07'
    body = dict(confirm_provider=True, token_budget=400_000)
    with TestClient(app, base_url='http://localhost') as client:
        assert client.post(endpoint, json=body).status_code == 401
        client.post('/api/auth/login', json=dict(username='user', password='123'))
        assert client.post(endpoint, json=body).status_code == 403
        client.post('/api/auth/login', json=dict(username='admin', password='123'))
        assert client.post(endpoint, json={}).status_code == 400 and manager.uc07_campaign is None
        assert client.post(endpoint, json=body).status_code == 202
    assert manager.uc07_campaign['state'] == 'completed' and not manager.client.calls
