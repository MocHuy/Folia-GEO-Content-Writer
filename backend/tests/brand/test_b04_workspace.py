"""Offline API→service→SQLite and review mechanism tests, not model quality."""

from backend.paths import ROOT as PROJECT_ROOT
import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.domains.brand.semantic_dedup import deduplicate_prompt_set
from backend.tools.demos.semantic_dedup_demo import FixtureReview, DemoRefillClient
from backend.domains.brand.prompt_review import CRITERIA, review_candidates
from backend.contracts.llm_contracts import ProviderError
from backend.tools.evaluations.embedding_evaluation import summarize
from backend.tools.trials.semantic_dedup_trial import validate_pairs
from backend.tests.brand.test_semantic_dedup import MODEL as SYNTHETIC_MODEL, Generator, NearPair, SameAnswerReview

ROOT=PROJECT_ROOT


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
        return dict(data={'judgments':[dict(id=r['id'],observed_intent=r['intent'],**{k:self.state if k in ('natural_clear','grounded_presuppositions') else 'pass' for k in CRITERIA}) for r in rows]},usage={'totalTokens':12})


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
    assert reviewer.calls == 1
    if state != 'pass':
        assert result['report']['generator_calls'] == 2
        assert result['report']['generation'][-1]['reused_ids']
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


def test_unreadable_review_is_asked_once_more_then_fails_closed():
    # Run 12/12/2026 (fix-r1 narrow): one unreadable review stopped a whole set.
    d=data();batch=d['prompt_set']['prompts'][:2]
    good={'judgments':[dict(id=p['id'],observed_intent=p['intent'],intent='pass',natural_clear='pass',
                            useful_on_topic='pass',grounded_presuppositions='pass',reason='') for p in batch]}
    class Flaky:
        def __init__(self,replies):self.replies,self.calls=list(replies),0
        def json(self,**kw):
            self.calls+=1;reply=self.replies.pop(0)
            if isinstance(reply,Exception):raise reply
            return dict(data=reply)
    client=Flaky([ProviderError('invalid_json','private'),good])
    result=review_candidates(d['brand'],[],batch,client)
    assert result['status']=='accepted' and result['calls']==client.calls==2
    assert result['retried_after']=='invalid_json' and 'private' not in json.dumps(result)
    client=Flaky([{'judgments':[]},{'judgments':[]},good])
    result=review_candidates(d['brand'],[],batch,client)
    assert result['status']=='needs_review' and client.calls==2 and result['error']['code']=='review_failed'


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
    from backend.storage.workspace import Store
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
            rows = []
            for index in range(request['count']):
                row=copy.deepcopy(source['prompt_set']['prompts'][1])
                row.update(id=f'new-{self.generate}-{index}',text=row['text'].rstrip('?')+f' (test {self.generate}-{index})?')
                rows.append(row)
            return dict(data={'prompts':rows},usage=None)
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


@pytest.mark.parametrize('verdict', ['same_answer', 'uncertain'])
def test_automatic_saved_pair_review_refills_only_confirmed_duplicates(tmp_path, verdict):
    body = {**data(), 'origin': 'user_supplied'}
    first, second = [row for row in body['prompt_set']['prompts'] if row['intent'] == 'informational'][:2]

    class MockEmbedding(NearPair):
        # Exercise production routing using synthetic vectors only.
        origin = 'provider'
        model = SYNTHETIC_MODEL

    generator = Generator()

    class MockChat(SameAnswerReview):
        def json(self, **kwargs):
            if kwargs['name'] == 'brand_prompt_refill':
                return generator.json(**kwargs)
            response = super().json(**kwargs)
            if kwargs['name'] == 'prompt_pair_review':
                for judgment in response['data']['judgments']:
                    judgment['verdict'] = verdict
            return response

    b04 = create_app(tmp_path/'automatic.sqlite3', ai_client=MockChat(),
                     embedding_factory=lambda: MockEmbedding(first['text'], second['text'])).state.b04
    writer = {'username': 'user', 'role': 'writer'}
    source = b04.dispatch('b04/inputs', 'POST', body, writer)
    initial = b04.dispatch('b04/runs', 'POST', {
        'input_key': source['key'], 'request_id': 'original-pair-review', 'confirm_provider': True, 'max_refills': 3,
    }, writer)
    assert initial['status'] == 'needs_review'
    request = {'auto_review_of': initial['id'], 'confirm_provider': True}
    repaired = b04.dispatch('b04/runs', 'POST', request, writer)
    if verdict == 'uncertain':
        assert repaired == initial
        assert not generator.calls
    else:
        assert repaired['status'] == 'passed'
        assert repaired['input']['review_of'] == initial['id']
        assert len(repaired['result']['prompt_set']['prompts']) == 30
        assert second['id'] not in repaired['result']['report']['kept_ids']
        assert second['id'] in initial['result']['report']['kept_ids']
        assert b04.dispatch('b04/runs', 'POST', request, writer) == repaired
        assert len(generator.calls) == 1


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
            count = json.loads(kwargs['user'])['count']
            texts = ['Làm sao đo lượng trà khi chỉ có thìa cà phê?',
                     'Nên ghi lại thời gian ngâm trà để điều chỉnh lần pha sau như thế nào?',
                     'Nên bảo quản trà đã mở gói trong phòng nhỏ như thế nào?']
            return {'data': {'prompts': [dict(first, id=f'p{31+index}', text=texts[index])
                                        for index in range(count)]}}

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


@pytest.mark.parametrize('quality,duplicate,expected', [('pass', False, 'passed'), ('fail', False, 'not_passed'), ('uncertain', False, 'needs_review'), ('pass', True, 'not_passed')])
def test_manual_addition_checks_quality_duplicate_and_preserves_snapshot(tmp_path, quality, duplicate, expected):
    class ManualVectors(Vectors):
        def embed(self, texts):
            response = super().embed(texts)
            if duplicate and self.calls > 1:
                response['vectors'][-1] = response['vectors'][0]
            return response
    vector = ManualVectors(collision=True)
    b04 = create_app(tmp_path/'manual.sqlite3', embedding_factory=lambda: vector).state.b04
    user = {'username': 'user', 'role': 'writer'}
    source = b04.dispatch('b04/inputs', 'POST', data(), user)
    body = dict(input_key=source['key'], request_id='manual-source', confirm_provider=True, max_refills=0)
    original = b04.dispatch('b04/runs', 'POST', body, user)
    assert len(original['result']['candidate_prompts']) == 29
    b04.chat = Review(quality)
    row = source['prompt_set']['prompts'][1]
    addition = {key: row[key] for key in ('topic', 'intent', 'persona')}
    addition['text'] = 'Làm sao đo lượng trà khi chỉ có thìa cà phê?'
    request = dict(review_of=original['id'], choices={}, addition=addition)
    draft = b04.dispatch('b04/inputs', 'POST', request, user)
    assert draft['key'] == b04.dispatch('b04/inputs', 'POST', request, user)['key']
    run_body = dict(body, input_key=draft['key'], request_id='manual-checked')
    checked = b04.dispatch('b04/runs', 'POST', run_body, user)
    assert checked['status'] == expected
    assert checked['result']['report']['generator_calls'] == 0
    review = checked['result']['report']['manual_check']
    assert review['accepted'] is (expected == 'passed')
    assert len(review['nearest']) == 3
    assert len(checked['result']['candidate_prompts']) == (30 if expected == 'passed' else 29)
    assert bool(checked['output_key']) is (expected == 'passed')
    assert b04.dispatch('b04/runs', 'POST', run_body, user) == checked
    assert b04.chat.calls == 1
    assert original['input']['prompt_set'] == source['prompt_set']
    assert len(b04.dispatch('b04/runs', 'GET', {}, user)) == 2
    from backend.api.errors import ApiError
    with pytest.raises(ApiError):
        b04.dispatch('b04/runs', 'POST', dict(run_body, max_refills=3, request_id='manual-no-refill'), user)
    with pytest.raises(ApiError):
        b04.dispatch('b04/inputs', 'POST', dict(request, addition=dict(addition, topic='unrelated')), user)



def test_automatic_refill_policy_uses_server_limit_and_rejects_stale_revision(tmp_path):
    from backend.api.errors import ApiError
    b04 = create_app(tmp_path/'policy.sqlite3', embedding_factory=Vectors, ai_client=FixtureReview()).state.b04
    user = {'username': 'user', 'role': 'writer'}
    source = b04.import_input(data())
    body = dict(input_key=source['key'], request_id='automatic-policy', max_refills=2,
                refill_policy='automatic', confirm_provider=True, workflow_revision=b04.config()['workflow_revision'])
    result = b04.dispatch('b04/runs', 'POST', body, user)
    assert result['max_refills'] == result['result']['report']['limits']['max_refills'] == 3
    with pytest.raises(ApiError) as error:
        b04.dispatch('b04/runs', 'POST', dict(body, workflow_revision='old-ui'), user)
    assert error.value.status == 409



@pytest.mark.parametrize('legacy', [False, True])
def test_api_resumes_failed_pair_batch_and_replays_tokens_without_calls(tmp_path, legacy):
    from backend.contracts.llm_contracts import ProviderError
    class Near(Vectors):
        def embed(self, texts):
            result = super().embed(texts)
            a,b = result['vectors'][:2]
            result['vectors'][1] = [0.8*x + 0.6*y for x,y in zip(a,b)]
            return result
    class Reviewer(FixtureReview):
        def __init__(self): self.calls = 0
        def json(self, **kwargs):
            self.calls += 1
            if self.calls == 1: raise ProviderError('timeout_read', 'secret')
            return super().json(**kwargs)
    reviewer = Reviewer()
    b04 = create_app(tmp_path/'resume.sqlite3', embedding_factory=Near, ai_client=reviewer).state.b04
    user = dict(username='user', role='writer')
    source = b04.import_input(data())
    body = dict(input_key=source['key'], max_refills=0, confirm_provider=True, request_id='original-pairs')
    old = b04.dispatch('b04/runs', 'POST', body, user)
    assert old['status'] == 'needs_review'
    if legacy:
        old['config']['retained_pair_report_version'] = 6
        old['result']['report'].pop('resume_checkpoint')
        with b04.store.connect() as db:
            db.execute('UPDATE b04_runs SET data=? WHERE id=?', (json.dumps(old), old['id']))
    request = dict(body, resume_of=old['id'], request_id='resume-pairs')
    result = b04.dispatch('b04/runs', 'POST', request, user)
    assert result['status'] == 'passed' and result['resumed_from'] == old['id']
    assert reviewer.calls == 2
    assert b04.dispatch('b04/runs', 'POST', request, user) == result and reviewer.calls == 2
    assert old['status'] == 'needs_review' and old['output_key'] is None
    from backend.api.errors import ApiError
    with pytest.raises(ApiError) as forbidden:
        b04.dispatch('b04/runs', 'POST', dict(request, request_id='other-resume'), dict(username='other', role='writer'))
    assert forbidden.value.status == 403 and reviewer.calls == 2


@pytest.mark.parametrize('similarity', [0.8, 0.95])
def test_human_distinct_pair_restores_removed_question_and_persists(tmp_path, similarity):
    import math
    from backend.api.errors import ApiError
    class Near(Vectors):
        def embed(self, texts):
            response = super().embed(texts)
            a, b = response['vectors'][:2]
            response['vectors'][1] = [similarity*x + math.sqrt(1-similarity**2)*y for x,y in zip(a,b)]
            return response
    class Same(FixtureReview):
        def __init__(self): self.calls = 0
        def json(self, **kwargs):
            self.calls += 1
            pairs = json.loads(kwargs['user'])['pairs']
            return dict(data={'judgments': [dict(pair_id=p['pair_id'], verdict='same_answer', reason='Same topic') for p in pairs]})
    reviewer = Same()
    b04 = create_app(tmp_path/'human.sqlite3', embedding_factory=Near, ai_client=reviewer).state.b04
    user = dict(username='user', role='writer')
    source = b04.import_input(data())
    body = dict(input_key=source['key'], max_refills=0, confirm_provider=True, request_id='before-human')
    original = b04.dispatch('b04/runs', 'POST', body, user)
    first, second = source['prompt_set']['prompts'][:2]
    assert len(original['result']['candidate_prompts']) == (29 if similarity >= 0.9 else 30)
    choices = {second['id']: second['text']}
    review_body = dict(review_of=original['id'], choices=choices, distinct_pairs=[[first['id'], second['id']]])
    if similarity >= 0.9:
        with pytest.raises(ApiError):
            b04.dispatch('b04/inputs', 'POST', review_body, user)
        return
    saved = b04.dispatch('b04/inputs', 'POST', review_body, user)
    before = reviewer.calls
    checked = b04.dispatch('b04/runs', 'POST', dict(body, input_key=saved['key'], request_id='after-human'), user)
    assert checked['status'] == 'passed'
    assert len(checked['result']['prompt_set']['prompts']) == 30
    assert reviewer.calls == before  # No paid pair review for the confirmed pair.
    assert checked['result']['report']['human_pair_decisions'] == saved['pair_decisions']
    outputs = b04.dispatch('b04/inputs', 'GET', {}, user)
    output = next(item for item in outputs if item['key'] == checked['output_key'])
    assert output['pair_decisions'] == saved['pair_decisions']
    assert original['status'] != 'passed' and len(original['result']['candidate_prompts']) == (29 if similarity >= 0.9 else 30)
    with pytest.raises(ApiError):
        b04.dispatch('b04/inputs', 'POST', dict(review_body, distinct_pairs=[[first['id'], 'unknown']]), user)
    with pytest.raises(ApiError):
        b04.dispatch('b04/inputs', 'POST', dict(review_body, choices={second['id']: 'Changed content'}), user)
    # Editing either question expires its old confirmation, even on a later saved output.
    edited = b04.dispatch('b04/inputs', 'POST', dict(review_of=checked['id'],
        choices={second['id']: 'Tôi nên dùng bao nhiêu nước cho một ấm trà nhỏ?'}), user)
    assert not edited.get('pair_decisions')



def test_apply_new_policy_restores_old_ai_removal_below_threshold_without_overwriting(tmp_path):
    from backend.api.errors import ApiError
    b04 = create_app(tmp_path/'migration.sqlite3', embedding_factory=Vectors, ai_client=FixtureReview()).state.b04
    user = dict(username='user', role='writer')
    source = b04.import_input(data())
    body = dict(input_key=source['key'], request_id='old-policy-input', max_refills=0, confirm_provider=True)
    old = b04.dispatch('b04/runs', 'POST', body, user)
    a, b = old['result']['candidate_prompts'][:2]
    old['config']['retained_pair_report_version'] = 7
    old['status'] = old['result']['status'] = 'needs_review'
    old['result']['prompt_set'] = None
    old['result']['candidate_prompts'] = [row for row in old['result']['candidate_prompts'] if row['id'] != b['id']]
    old['result']['report']['rounds'][0]['removed'] = [dict(kept_id=a['id'], dropped_id=b['id'], similarity=0.77, reason='same_answer')]
    with b04.store.connect() as db:
        db.execute('UPDATE b04_runs SET data=?,status=? WHERE id=?', (json.dumps(old), old['status'], old['id']))
    migrated = b04.dispatch('b04/inputs', 'POST', dict(review_of=old['id'], choices={}, apply_policy=True), user)
    assert len(migrated['prompt_set']['prompts']) == 30
    checked = b04.dispatch('b04/runs', 'POST', dict(body, input_key=migrated['key'], request_id='new-policy-check'), user)
    assert checked['status'] == 'passed' and checked['result']['report']['pair_review_calls'] == 0
    unchanged = next(run for run in b04.dispatch('b04/runs', 'GET', {}, user) if run['id'] == old['id'])
    assert len(unchanged['result']['candidate_prompts']) == 29
    with pytest.raises(ApiError):
        b04.dispatch('b04/inputs', 'POST', dict(review_of=checked['id'], choices={}, apply_policy=True), user)


def test_reviewing_does_not_reset_exhausted_automatic_refill_budget(tmp_path):
    b04 = create_app(tmp_path/'budget.sqlite3', embedding_factory=Vectors, ai_client=FixtureReview()).state.b04
    user = dict(username='user', role='writer')
    b04.import_input(data())
    value = data()
    value['prompt_set']['id'] = 'prompts-exhausted-budget'
    value['prompt_set']['prompts'] = value['prompt_set']['prompts'][:29]
    draft = b04.import_input(value, review_of='authored-prior-run', refills_used=3)
    body = dict(input_key=draft['key'], request_id='exhausted-check', max_refills=3,
                refill_policy='automatic', confirm_provider=True)
    checked = b04.dispatch('b04/runs', 'POST', body, user)
    assert checked['max_refills'] == 0 and checked['result']['report']['generator_calls'] == 0
    first = checked['result']['candidate_prompts'][0]
    revised = b04.dispatch('b04/inputs', 'POST', dict(review_of=checked['id'], choices={first['id']: first['text']}), user)
    assert revised['refills_used'] == 3
    again = b04.dispatch('b04/runs', 'POST', dict(body, input_key=revised['key'], request_id='exhausted-recheck'), user)
    assert again['max_refills'] == 0 and again['result']['report']['generator_calls'] == 0


def test_unexpected_b04_failure_keeps_exception_class_without_message(tmp_path,monkeypatch):
    import backend.api.prompt_dedup as boundary
    def broken(*args,**kwargs): raise RuntimeError('private secret')
    monkeypatch.setattr(boundary,'deduplicate_prompt_set',broken)
    app=create_app(tmp_path/'w.sqlite3',embedding_factory=Vectors)
    client=TestClient(app,base_url='http://localhost')
    login(client,'writer')
    key=client.post('/api/b04/inputs',json=data()).json()['key']
    response=client.post('/api/b04/runs',json=dict(input_key=key,request_id='request-fail1',confirm_provider=True,max_refills=0))
    result=response.json()
    assert result['status']=='failed'
    assert result['error']=={'code':'b04_execution_failed','exception':'RuntimeError'}
    assert 'private secret' not in response.text


def test_review_rule_failure_message_is_vietnamese_without_codes(tmp_path):
    from backend.api.errors import ApiError
    b04 = create_app(tmp_path/'message.sqlite3', embedding_factory=Vectors).state.b04
    user = {'username': 'user', 'role': 'writer'}
    source = b04.dispatch('b04/inputs', 'POST', data(), user)
    original = b04.dispatch('b04/runs', 'POST', dict(input_key=source['key'], request_id='message-0001', confirm_provider=True), user)
    first = original['result']['candidate_prompts'][0]
    assert first['intent'] != 'navigational'
    body = {'review_of': original['id'], 'choices': {first['id']: 'Mộc Trà bán ấm pha trà nào cho người mới?'}}
    with pytest.raises(ApiError) as error:
        b04.dispatch('b04/inputs', 'POST', body, user)
    assert error.value.status == 400
    assert error.value.message == ('Tập đang rà chưa đạt quy tắc B03: '
                                   f"câu {first['id']}: nhắc tên thương hiệu ngoài câu điều hướng; "
                                   'Quá 10% số câu nhắc tên thương hiệu.')
    assert 'brand_outside_navigational' not in error.value.message


def test_describe_rule_issues_deduplicates_and_limits():
    from backend.domains.brand.prompt_generation import describe_rule_issues
    issues = [dict(code='too_few_prompts', path='/prompts')] * 2 + [dict(code='future_code', path='/x')] + [
        dict(code='unknown_topic', path=f'/prompts/{i}/topic', prompt_id=f'p{i}') for i in range(6)] + [
        dict(code='b01.brand_intent', path='/prompts/0')]
    text = describe_rule_issues(issues)
    assert text.startswith('Chưa đủ 30 câu hỏi; Lỗi kiểm tra khác; câu p0: chủ đề không có')
    assert text.endswith('; và 3 lỗi khác') and '_' not in text
    assert describe_rule_issues([dict(code='b01.brand_intent', path='/prompts/0')]) == 'Bộ câu hỏi chưa khớp hợp đồng dữ liệu B01'


def test_prompt_sets_can_be_renamed_and_hidden_without_losing_snapshots(tmp_path):
    vector = Vectors()
    client = TestClient(create_app(tmp_path/'w.sqlite3', embedding_factory=lambda: vector), base_url='http://localhost')
    login(client)
    source = data()
    key = client.post('/api/b04/inputs', json=source).json()['key']
    run = client.post('/api/b04/runs', json=dict(input_key=key, request_id='rename-0001',
                                                  confirm_provider=True, max_refills=0)).json()
    set_id = source['prompt_set']['id']
    path = '/api/b04/sets/' + set_id

    renamed = client.patch(path, json=dict(name='  Bộ   mùa hè  '))
    assert renamed.status_code == 200 and renamed.json() == dict(id=set_id, name='Bộ mùa hè')
    assert {row.get('set_name') for row in client.get('/api/b04/inputs').json()} == {'Bộ mùa hè'}
    assert client.patch(path, json=dict(name='x' * 81)).status_code == 400
    assert client.patch(path, json=dict(name=3)).status_code == 400
    assert client.patch(path, json=dict(name='')).json()['name'] is None
    assert all('set_name' not in row for row in client.get('/api/b04/inputs').json())
    assert client.patch('/api/b04/sets/prompts-missing', json=dict(name='A')).status_code == 404

    reviewer = TestClient(client.app, base_url='http://localhost')
    login(reviewer, 'reviewer')
    assert reviewer.delete(path).status_code == 403

    assert client.delete(path).json() == dict(id=set_id, deleted=True)
    assert client.get('/api/b04/inputs').json() == [] and client.get('/api/b04/runs').json() == []
    assert client.delete(path).status_code == 404
    assert client.patch(path, json=dict(name='A')).status_code == 404
    # The immutable run stays for measurements that already used it.
    with client.app.state.b04.store.connect() as db:
        assert db.execute('SELECT count(*) FROM b04_runs WHERE id=?', (run['id'],)).fetchone()[0] == 1


def test_a_newer_set_with_the_same_topics_replaces_the_older_one(tmp_path):
    client = TestClient(create_app(tmp_path/'w.sqlite3', embedding_factory=Vectors), base_url='http://localhost')
    login(client)
    first = data()
    client.post('/api/b04/inputs', json=first)
    client.patch('/api/b04/sets/' + first['prompt_set']['id'], json=dict(name='Bộ pha trà'))
    second = data()
    # Same topics in another order and case still count as the same combination.
    second['prompt_set'] = {**second['prompt_set'], 'id': 'prompts-' + '2' * 32,
                            'topics': [topic.upper() for topic in reversed(second['prompt_set']['topics'])]}
    second['prompt_set']['prompts'] = [{**row, 'topic': row['topic'].upper()} for row in second['prompt_set']['prompts']]
    assert client.post('/api/b04/inputs', json=second).status_code == 200
    listed = client.get('/api/b04/inputs').json()
    assert [row['prompt_set']['id'] for row in listed] == [second['prompt_set']['id']]
    assert listed[0]['set_name'] == 'Bộ pha trà'  # The name follows the newer set.
    assert client.patch('/api/b04/sets/' + first['prompt_set']['id'], json=dict(name='A')).status_code == 404
    # Deleting the newest removes the topic group; the older set does not come back.
    client.delete('/api/b04/sets/' + second['prompt_set']['id'])
    assert client.get('/api/b04/inputs').json() == []


def test_reviewed_sets_follow_their_root_set(tmp_path):
    from backend.api.prompt_dedup import set_meta
    client = TestClient(create_app(tmp_path/'w.sqlite3', embedding_factory=Vectors), base_url='http://localhost')
    store = client.app.state.b04.store
    brand = {'id': 'brand-x', 'version': 2}

    def put(db, key, set_id, topics, review_of=None):
        data = {'prompt_set': {'id': set_id, 'version': 1, 'topics': topics, 'brand_profile': brand}}
        if review_of:
            data['review_of'] = review_of
        db.execute('INSERT INTO b04_inputs (key,set_id,version,data) VALUES (?,?,1,?)', (key, set_id, json.dumps(data)))

    with store.connect() as db:
        put(db, 'old', 'prompts-old', ['Pha cà phê'])
        db.execute("INSERT INTO b04_runs (id,owner,token,fingerprint,input_key,status,data) VALUES ('run-old','u','t1','f1','old','needs_review',?)",
                   (json.dumps({'input': {'prompt_set': {'id': 'prompts-old'}}}),))
        put(db, 'old-reviewed', 'prompts-old-2', ['Pha cà phê'], review_of='run-old')
        put(db, 'new', 'prompts-new', ['pha cà phê'])
        db.execute("INSERT INTO b04_runs (id,owner,token,fingerprint,input_key,status,data) VALUES ('run-new','u','t2','f2','new','needs_review',?)",
                   (json.dumps({'input': {'prompt_set': {'id': 'prompts-new'}}}),))
        put(db, 'new-reviewed', 'prompts-new-2', ['pha cà phê'], review_of='run-new')
        meta = set_meta(db)
    # The reviewed copy of the replaced set is hidden with it; the newer set's copy stays and names its root.
    assert meta['prompts-old']['replaced'] and meta['prompts-old-2']['deleted'] and meta['prompts-old-2']['root'] == 'prompts-old'
    assert not meta['prompts-new-2']['deleted'] and meta['prompts-new-2']['root'] == 'prompts-new'
    login(client)
    listed = {row['key']: row for row in client.get('/api/b04/inputs').json()}
    assert set(listed) == {'new', 'new-reviewed'} and listed['new-reviewed']['set_root'] == 'prompts-new'
    summary = {row['key']: row for row in client.get('/api/b04/inputs?view=summary').json()}
    assert set(summary) == {'new', 'new-reviewed'}
    assert summary['new-reviewed']['set_root'] == 'prompts-new'
    assert 'prompt_set' not in summary['new'] and summary['new']['set_id'] == 'prompts-new'


@pytest.mark.parametrize('text,accepted', [
    ('Cửa hàng mộc trà bán những dụng cụ pha trà nào?', False), ('Website của Mộc Trà có hướng dẫn pha trà không?', False),
    ('Vì sao gỗ mộc trà trộn với hương liệu lại đổi màu?', True)])
def test_a_saved_set_cannot_hide_the_brand_behind_lower_case(tmp_path, text, accepted):
    """Review 20/12: a lower-case name was stored as "does not name the brand", past the 10% limit counted on the server."""
    client = TestClient(create_app(tmp_path/'w.sqlite3', embedding_factory=Vectors), base_url='http://localhost')
    login(client)
    source = data()
    row = next(row for row in source['prompt_set']['prompts'] if not row['mentions_brand'])
    row.update(text=text, mentions_brand=False)
    answer = client.post('/api/b04/inputs', json=source)
    assert answer.status_code == (200 if accepted else 400), answer.text
    assert len(client.get('/api/b04/inputs').json()) == int(accepted)
