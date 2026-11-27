"""Offline API→service→SQLite and review mechanism tests, not model quality."""
import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.semantic_dedup import deduplicate_prompt_set
from backend.semantic_dedup_demo import FixtureReview, DemoRefillClient
from backend.prompt_review import CRITERIA, review_candidates
from backend.embedding_evaluation import summarize
from backend.semantic_dedup_trial import validate_pairs

ROOT=Path(__file__).resolve().parents[2]


def data():
    return dict(brand=json.loads((ROOT/'data/runtime/b04-trial-brand.json').read_text(encoding='utf-8')),
        prompt_set=json.loads((ROOT/'data/runtime/b04-trial-prompts.json').read_text(encoding='utf-8')),origin='authored_fixture')


class Vectors:
    origin='fixture'
    model=dict(provider='fixture',name='basis',revision=None)
    def __init__(self,collision=False,fail=False): self.calls=0;self.collision=collision;self.fail=fail
    def embed(self,texts):
        self.calls+=1
        if self.fail: raise ValueError('private secret')
        vectors=[[int(i==j) for j in range(128)] for i in range(len(texts))]
        if self.collision and self.calls==1: vectors[1]=vectors[0]
        return dict(vectors=vectors,model=self.model,usage=None)


def login(client,username='user'):
    assert client.post('/api/auth/login',json=dict(username={'writer': 'user', 'reviewer': 'user2'}.get(username, username),password='123')).status_code==200


@pytest.mark.parametrize('role,allowed',[('writer',True),('admin',True),('reviewer',False)])
def test_permissions_immutable_versions_and_idempotency(tmp_path,role,allowed):
    vector=Vectors()
    app=create_app(tmp_path/'w.sqlite3',embedding_factory=lambda:vector)
    client=TestClient(app,base_url='http://localhost')
    assert client.get('/api/b04/inputs').status_code==401
    login(client,role)
    source=data(); saved=client.post('/api/b04/inputs',json=source)
    assert saved.status_code==(200 if allowed else 403)
    if not allowed:
        assert client.post('/api/b04/runs',json={}).status_code==403
        return
    key=saved.json()['key']
    body=dict(input_key=key,request_id='request-0001',confirm_provider=True,max_refills=0)
    result=client.post('/api/b04/runs',json=body).json()
    assert result['status']=='passed' and vector.calls==1
    assert result['origin']=='fixture'
    assert client.post('/api/b04/runs',json=body).json()==result
    assert client.post('/api/b04/runs',json={**body,'request_id':'request-0002'}).json()==result
    assert vector.calls==1
    entries=client.get('/api/b04/inputs').json()
    assert len(entries)==2
    assert next(e for e in entries if e['key']==key)['prompt_set']==source['prompt_set']
    source['prompt_set']['prompts'][0]['text']+=' Khác?'
    assert client.post('/api/b04/inputs',json=source).status_code==409
    restarted=TestClient(create_app(tmp_path/'w.sqlite3'),base_url='http://localhost')
    login(restarted)
    assert restarted.get('/api/b04/runs').json()==[result]


def test_provider_failure_saved_but_not_as_valid_set(tmp_path):
    vectors = Vectors(fail=True)
    app = create_app(tmp_path/'w.sqlite3', embedding_factory=lambda: vectors)
    client = TestClient(app, base_url='http://localhost')
    login(client)
    key = client.post('/api/b04/inputs', json=data()).json()['key']
    body = dict(input_key=key, request_id='failure-0001', confirm_provider=True)
    failed = client.post('/api/b04/runs', json=body).json()
    assert failed['status'] == 'failed' and failed['result']['prompt_set'] is None
    assert len(client.get('/api/b04/inputs').json()) == 1
    assert 'secret' not in json.dumps(failed)
    vectors.fail = False
    assert client.post('/api/b04/runs', json=body).json() == failed
    retry = client.post('/api/b04/runs', json={**body, 'request_id': 'retry-00001'}).json()
    assert retry['status'] == 'passed' and retry['id'] != failed['id']
    assert client.post('/api/b04/runs', json={**body, 'request_id': 'retry-00002'}).json() == retry
    assert vectors.calls == 2


class Review:
    def __init__(self,state):self.state=state;self.calls=0
    def json(self,**kw):
        self.calls+=1
        rows=json.loads(kw['user'])['candidates']
        return dict(data={'judgments':[dict(id=r['id'],**{k:self.state if k in ('natural_clear','grounded_presuppositions') else 'pass' for k in CRITERIA}) for r in rows]},usage={'totalTokens':12})


@pytest.mark.parametrize('state,status',[('fail','not_passed'),('uncertain','needs_review'),('pass','passed')])
def test_review_gate_budget_and_p31_regression(state,status):
    d=data(); initial=copy.deepcopy(d)
    class Refill(DemoRefillClient):
        def json(self,**kw):
            # Reconstructed regression from reported fragment, not saved real output.
            request=json.loads(kw['user'])
            row=copy.deepcopy(self.batch[0]);row['id']='p31' if 'p31' not in request['reserved_prompt_ids'] else 'p32'
            row['text']='Loại vỏ ấm gốm nào giữ hương thơm nhất?'
            return dict(data={'prompts':[row]},usage=None)
    reviewer=Review(state)
    result=deduplicate_prompt_set(d['prompt_set'],d['brand'],Vectors(collision=True),embedding_model=Vectors.model,
        generation_client=Refill(d['prompt_set'],d['brand']),review_client=reviewer,max_refills=2)
    assert result['status']==status and d==initial
    assert reviewer.calls==(1 if state=='pass' else 2)
    assert result['report']['review_calls']==reviewer.calls
    if state!='pass': assert result['prompt_set'] is None
    if state=='fail':
        assert result['report']['reviews'][0]['candidates'][0]['text']=='Loại vỏ ấm gốm nào giữ hương thơm nhất?'
        judgment=result['report']['reviews'][0]['judgments'][0]
        assert judgment['natural_clear']==judgment['grounded_presuppositions']=='fail'
    # Stub judgments test the gate, NOT whether a real model notices this wording.


def test_review_uncertain_without_client_and_bad_ids():
    d=data();batch=d['prompt_set']['prompts'][:2]
    assert review_candidates(d['brand'],[],batch,None)['status']=='needs_review'
    class Bad:
        def json(self,**kw):return dict(data={'judgments':[]})
    assert review_candidates(d['brand'],[],batch,Bad())['status']=='needs_review'


def test_eval_labels_and_zero_denominators():
    source=json.loads((ROOT/'evals/b04-semantic-review.json').read_text(encoding='utf-8'))
    rows,labels=validate_pairs(source)
    assert len(labels)>=30 and len({frozenset((p['left'],p['right'])) for p in labels})==len(labels)
    assert any(p['left']=='p13' and p['right']=='p15' for p in labels)
    assert any(p['left']=='bike-1' and p['right']=='bike-2' for p in labels)
    assert summarize([])['precision'] is None and summarize([])['recall'] is None
    sample=[dict(relation='same_meaning',cosine=.95,mismatch=False),dict(relation='same_meaning',cosine=.5,mismatch=True),
            dict(relation='related_distinct',cosine=.92,mismatch=True),dict(relation='different_topic',cosine=.1,mismatch=False)]
    r=summarize(sample)
    assert [r[k] for k in ('TP','FP','FN','TN')]==[1,1,1,1]
    assert r['precision']==r['recall']==.5 and len(r['disagreements'])==2


def test_concurrent_duplicate_run_does_not_call_twice(tmp_path):
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.store import Store
    started,release=threading.Event(),threading.Event()
    class Slow(Vectors):
        def embed(self,texts):
            started.set();assert release.wait(5)
            return super().embed(texts)
    vector=Slow();api=PromptDedupAPI(Store(tmp_path/'w.sqlite3'),lambda:vector)
    key=api.import_input(data())['key']
    body=dict(input_key=key,request_id='duplicate-0001',confirm_provider=True,max_refills=0)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first=executor.submit(api.run,body,{'username':'writer'})
        assert started.wait(5)
        try:
            second=api.run(body,{'username':'writer'})
            assert second['status']=='pending'
        finally: release.set()
        assert first.result()['status']=='passed'
    assert vector.calls==1


@pytest.mark.parametrize('review_state,expected',[('fail','not_passed'),('uncertain','needs_review'),('pass','passed')])
def test_api_review_result_persisted_and_not_published(tmp_path,review_state,expected):
    source=data()
    class Chat:
        model='fake-chat'
        def __init__(self):self.generate=0;self.review=0
        def json(self,**kw):
            request=json.loads(kw['user'])
            if kw['name']=='prompt_quality_review':
                self.review+=1
                return Review(review_state).json(**kw)
            self.generate+=1
            row=copy.deepcopy(source['prompt_set']['prompts'][1])
            row.update(id=f'new-{self.generate}',text=row['text']+f' (test {self.generate})')
            return dict(data={'prompts':[row]},usage=None)
    chat=Chat();vector=Vectors(collision=True)
    app=create_app(tmp_path/'w.sqlite3',ai_client=chat,embedding_factory=lambda:vector)
    client=TestClient(app,base_url='http://localhost');login(client)
    assert client.post('/api/b04/inputs',json={}).status_code==400
    key=client.post('/api/b04/inputs',json=source).json()['key']
    request=dict(input_key=key,request_id='review-0001',confirm_provider=True,max_refills=2)
    assert client.post('/api/b04/runs',json={**request,'confirm_provider':False}).status_code==400
    result=client.post('/api/b04/runs',json=request).json()
    assert result['status']==expected
    assert chat.generate==chat.review==(1 if review_state=='pass' else 2)
    assert len(client.get('/api/b04/inputs').json())==(2 if review_state=='pass' else 1)
    assert client.get('/api/b04/runs').json()==[result]
    assert client.post('/api/b04/runs',json={**request,'max_refills':1}).status_code==409
    if review_state!='pass':assert result['result']['prompt_set'] is None


def test_reviewed_input_preserves_original_and_rechecks_replacement(tmp_path):
    b04 = create_app(tmp_path/'review.sqlite3', embedding_factory=Vectors).state.b04
    user = {'username': 'user', 'role': 'writer'}
    source = b04.dispatch('b04/inputs', 'POST', data(), user)
    request = dict(input_key=source['key'], request_id='original-0001', confirm_provider=True)
    original = b04.dispatch('b04/runs', 'POST', request, user)
    first = original['result']['candidate_prompts'][0]
    removed = b04.dispatch('b04/inputs', 'POST',
                           {'review_of': original['id'], 'choices': {first['id']: None}}, user)
    assert len(removed['prompt_set']['prompts']) == 29

    class Refill(FixtureReview):
        def json(self, **kwargs):
            if kwargs['name'] != 'brand_prompt_refill':
                return super().json(**kwargs)
            row = dict(first, id='p31', text='Làm sao đo lượng trà khi chỉ có thìa cà phê?')
            return {'data': {'prompts': [row]}}

    b04.chat = Refill()
    replenished = b04.dispatch('b04/runs', 'POST', {
        **request, 'input_key': removed['key'], 'request_id': 'refill-0001', 'max_refills': 2,
    }, user)
    assert replenished['status'] == 'passed'
    assert replenished['result']['report']['generator_calls'] == 1
    assert len(replenished['result']['prompt_set']['prompts']) == 30
    assert first['id'] not in replenished['result']['report']['kept_ids']
    replacement = 'Dùng cân để đo một phần trà cho ấm nhỏ như thế nào?'
    body = {'review_of': original['id'], 'choices': {first['id']: replacement}}
    edited = b04.dispatch('b04/inputs', 'POST', body, user)
    assert edited['review_of'] == original['id'] and edited['key'] != source['key']
    assert b04.dispatch('b04/inputs', 'POST', body, user)['key'] == edited['key']
    checked = b04.dispatch('b04/runs', 'POST', {**request, 'input_key': edited['key'], 'request_id': 'reviewed-0001'}, user)
    assert checked['status'] == 'passed'
    assert checked['result']['prompt_set']['prompts'][0]['text'] == replacement
    assert original['result']['prompt_set']['prompts'][0] == first
