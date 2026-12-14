import io
import json

import httpx
import pytest

from backend.llm.embeddings import UpstageEmbeddings, MODEL, ENDPOINT
from backend.domains.brand.semantic_dedup import DedupError
from backend.tools.trials.semantic_dedup_trial import main, ROOT


def body(n):
    return {'model':MODEL, 'data':[{'index':i,'embedding':[1, i+1]} for i in reversed(range(n))],
            'usage':{'prompt_tokens':n,'total_tokens':n,'private':'do not retain'}}


def test_order_batches_usage_and_no_labels():
    calls = []
    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        assert str(request.url) == ENDPOINT
        assert set(payload) == {'model','input'}
        assert payload['model'] == MODEL
        return httpx.Response(200,json=body(len(payload['input'])))
    client = UpstageEmbeddings('fake-only',transport=httpx.MockTransport(handler))
    try:
        result = client.embed(['question']*120)
        assert [len(c['input']) for c in calls] == [100,20]
        assert result['vectors'][0] == [1,1]
        assert result['vectors'][99] == [1,100]
        assert result['model']['revision'] is None
        assert client.requests[0]['usage'] == {'prompt_tokens':100,'total_tokens':100}
    finally:
        client.close()


@pytest.mark.parametrize('change,code',[
    (lambda b:b.update(model='secret-upstream'), 'embedding_model_mismatch'),
    (lambda b:b['data'].pop(), 'embedding_count_mismatch'),
    (lambda b:b['data'][0].update(index=0), 'embedding_invalid_indices'),
    (lambda b:b['data'][0].update(index=True), 'embedding_invalid_indices'),
    (lambda b:b['data'][0].update(index=3), 'embedding_invalid_indices'),
    (lambda b:b['data'][0].update(embedding=[0,0]), 'zero_embedding_vector'),
    (lambda b:b['data'][0].update(embedding=[1]), 'embedding_dimension_mismatch'),
    (lambda b:b['data'][0].update(embedding=['secret',1]), 'non_finite_or_non_numeric_embedding'),
])
def test_invalid_response(change,code):
    value = body(2)
    change(value)
    client = UpstageEmbeddings('fake-only',transport=httpx.MockTransport(lambda r:httpx.Response(200,json=value)))
    try:
        with pytest.raises(DedupError) as error:
            client.embed(['a','b'])
        assert error.value.issue['code'] == code
        assert 'secret' not in str(error.value)
        assert client.last_vectors is None
    finally:
        client.close()


@pytest.mark.parametrize('status',[400,401,403,429,500])
def test_http_no_retry_or_body_leak(status):
    client = UpstageEmbeddings('secret-key',transport=httpx.MockTransport(lambda r:httpx.Response(status,text='secret-key private body')))
    try:
        with pytest.raises(DedupError): client.embed(['a'])
        assert len(client.requests)==1
        assert client.requests[0]['http_status']==status
        assert 'secret' not in json.dumps(client.requests)
    finally: client.close()


@pytest.mark.parametrize('exception,code',[(httpx.ReadTimeout,'timeout_read'),(httpx.ConnectTimeout,'timeout_connect'),
    (httpx.WriteTimeout,'timeout_write'),(httpx.PoolTimeout,'timeout_pool'),(httpx.ConnectError,'embedding_transport_failed')])
def test_transport_safe(exception,code):
    def handler(r): raise exception('secret-key request private')
    client=UpstageEmbeddings('fake',transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(DedupError) as error: client.embed(['a'])
        assert error.value.issue['code']==code
        assert len(client.requests)==1
    finally: client.close()


def test_cli_default_config_and_prevalidation():
    def forbidden(*a,**kw): raise AssertionError('must not construct')
    stream=io.StringIO()
    assert main([],environ={},client_factory=forbidden,output=stream)==0
    assert main(['--check-config'],environ={'UPSTAGE_API_KEY':'secret','HTTPS_PROXY':'secret'},client_factory=forbidden,output=stream)==0
    assert 'secret' not in stream.getvalue()
    assert main(['--enable-provider','--brand-file','absent.json','--prompt-set-file','absent.json',
                 '--output','outside.json'],environ={},client_factory=forbidden,output=stream)==1


def test_cli_pair_review_only_text_sent(tmp_path, monkeypatch):
    import backend.tools.trials.semantic_dedup_trial as trial
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    sent=[]
    def handler(r):
        payload=json.loads(r.content)
        sent.extend(payload['input'])
        return httpx.Response(200,json=body(len(payload['input'])))
    factory=lambda key,**kw:UpstageEmbeddings(key,transport=httpx.MockTransport(handler),**kw)
    assert main(['--enable-provider','--pairs-file',str(ROOT/'evals/b04-embedding-pairs.json')],
                environ={'UPSTAGE_API_KEY':'fake'},client_factory=factory,output=io.StringIO())==0
    saved=json.loads((tmp_path/'.local/b04-trial-result.json').read_text(encoding='utf-8'))
    assert saved['status']=='pair_review_only'
    assert len(saved['pairs'])==15 and len(sent)==6
    assert saved['request_count']==1
    assert len(saved['label_review'])==5
    assert 'same_meaning' not in json.dumps(sent)


def test_cli_30_fixture_real_adapter_mock_transport(tmp_path,monkeypatch):
    import backend.tools.trials.semantic_dedup_trial as trial
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    def handler(r):
        n=len(json.loads(r.content)['input'])
        return httpx.Response(200,json={'model':MODEL,'data':[
            {'index':i,'embedding':[int(i==j) for j in range(n)]} for i in range(n)]})
    factory=lambda key,**kw:UpstageEmbeddings(key,transport=httpx.MockTransport(handler),**kw)
    assert main(['--enable-provider','--brand-file',str(ROOT/'data/runtime/b04-trial-brand.json'),
                 '--prompt-set-file',str(ROOT/'data/runtime/b04-trial-prompts.json')],
                environ={'UPSTAGE_API_KEY':'fake'},client_factory=factory,output=io.StringIO())==0
    saved=json.loads((tmp_path/'.local/b04-trial-result.json').read_text(encoding='utf-8'))
    assert saved['status']=='passed' and saved['request_count']==1
    assert len(saved['pairs'])==435
    assert saved['dedup']['prompt_set']['version']==2


def test_fixture_inputs_match_authored_demo():
    original=json.loads((ROOT/'data/runtime/prompt-generation-demo.json').read_text(encoding='utf-8'))
    assert json.loads((ROOT/'data/runtime/b04-trial-brand.json').read_text(encoding='utf-8'))==original['brand_profile']
    assert json.loads((ROOT/'data/runtime/b04-trial-prompts.json').read_text(encoding='utf-8'))==original['result']['prompt_set']


def test_cli_failure_saved_without_secret(tmp_path,monkeypatch):
    import backend.tools.trials.semantic_dedup_trial as trial
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    factory=lambda key,**kw:UpstageEmbeddings(key,transport=httpx.MockTransport(
        lambda r:httpx.Response(401,text='secret private response')),**kw)
    assert main(['--enable-provider','--pairs-file',str(ROOT/'evals/b04-embedding-pairs.json')],
                environ={'UPSTAGE_API_KEY':'secret'},client_factory=factory,output=io.StringIO())==1
    raw=(tmp_path/'.local/b04-trial-result.json').read_text(encoding='utf-8')
    saved=json.loads(raw)
    assert saved['request_count']==1 and saved['requests'][0]['http_status']==401
    assert 'secret' not in raw and 'private response' not in raw


def test_invalid_json_and_cross_batch_dimension():
    for invalid_json in (True,False):
        calls=[]
        def handler(r):
            calls.append(r)
            if invalid_json: return httpx.Response(200,text='private non json')
            value=body(len(json.loads(r.content)['input']))
            if len(calls)==2: value['data'][0]['embedding']=[1,2,3]
            return httpx.Response(200,json=value)
        client=UpstageEmbeddings('fake',transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(DedupError) as error: client.embed(['a']*101)
            assert error.value.issue['code']==('embedding_invalid_json' if invalid_json else 'embedding_dimension_mismatch')
            assert client.last_vectors is None
        finally: client.close()

@pytest.mark.parametrize('scenario,budget,status,calls,embeds',[
    ('success',1,'passed',1,2), ('duplicate',2,'not_passed',2,3),
    ('error',2,'not_passed',2,1), ('duplicate',1,'not_passed',1,2)])
def test_cli_refill_flow(tmp_path,monkeypatch,scenario,budget,status,calls,embeds):
    import copy
    import backend.tools.trials.semantic_dedup_trial as trial
    from backend.llm.client import Client
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    source=ROOT/'data/runtime/b04-trial-prompts.json'
    original=source.read_bytes()
    initial=json.loads(original)
    texts=[p['text'] for p in initial['prompts']]
    indices={text:i for i,text in enumerate(texts)}
    indices[texts[1]]=0
    generated=[]
    def embedding(r):
        payload=json.loads(r.content)
        vectors=[]
        for text in payload['input']:
            index=indices.setdefault(text,0 if scenario=='duplicate' else len(indices))
            vectors.append([int(i==index) for i in range(128)])
        return httpx.Response(200,json={'model':MODEL,'data':[
            {'index':i,'embedding':v} for i,v in enumerate(vectors)]})
    def generation(r):
        payload=json.loads(r.content)
        data=json.loads(payload['messages'][1]['content'])
        if payload['response_format']['json_schema']['name']=='prompt_quality_review':
            from backend.domains.brand.prompt_review import CRITERIA
            judgments=[dict(id=p['id'],observed_intent=p['intent'],reason='',**{k:'pass' for k in CRITERIA}) for p in data['candidates']]
            return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'judgments':judgments})}}]})
        generated.append(data)
        assert data['count']==1 and len(data['retained_prompts'])==29
        assert payload['response_format']['json_schema']['name']=='brand_prompt_refill'
        assert payload['max_tokens']==1200
        if scenario=='error': return httpx.Response(400,text='secret private body')
        row=copy.deepcopy(initial['prompts'][1])
        row.update(id=f'new-{len(generated)}',text=f"{row['text'].rstrip('?')} (offline {len(generated)})?")
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'prompts':[row]})},
            'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':20,'total_tokens':30}})
    ef=lambda key,**kw:UpstageEmbeddings(key,transport=httpx.MockTransport(embedding),**kw)
    gf=lambda key,model,base:Client(key,model,base,transport=httpx.MockTransport(generation))
    rc=main(['--enable-provider','--brand-file',str(ROOT/'data/runtime/b04-trial-brand.json'),
        '--prompt-set-file',str(source),'--max-refills',str(budget)],
        environ={'UPSTAGE_API_KEY':'secret','UPSTAGE_MODEL':'solar-mini4'},
        client_factory=ef,generation_factory=gf,output=io.StringIO())
    saved=json.loads((tmp_path/'.local/b04-trial-result.json').read_text(encoding='utf-8'))
    assert saved['status']==status and rc==(0 if status=='passed' else 1)
    assert saved['generation']['call_count']==calls and saved['request_count']==embeds
    assert source.read_bytes()==original
    assert len(saved['pair_rounds'])==embeds
    if status=='passed':
        assert len(saved['dedup']['prompt_set']['prompts'])==30
        assert saved['dedup']['prompt_set']['version']==initial['version']+1
        assert any(p['left']=='new-1' or p['right']=='new-1' for p in saved['pair_rounds'][1]['pairs'])
        assert saved['generation']['calls'][0]['usage']['totalTokens']==30
    else: assert saved['dedup']['prompt_set'] is None
    if scenario=='error': assert saved['generation']['calls'][0]['error']['http_status']==400
    assert 'secret' not in json.dumps(saved)


@pytest.mark.parametrize('env',[
    {'UPSTAGE_API_KEY':'fake'},
    {'UPSTAGE_API_KEY':'fake','UPSTAGE_MODEL':'bad model'},
    {'UPSTAGE_API_KEY':'fake','UPSTAGE_MODEL':'solar-mini4','UPSTAGE_BASE_URL':'https://secret@other.invalid/v1'}])
def test_refill_config_before_any_client(tmp_path,monkeypatch,env):
    import backend.tools.trials.semantic_dedup_trial as trial
    monkeypatch.setattr(trial,'ROOT',tmp_path)
    constructed=[]
    def forbidden(*a,**kw):
        constructed.append(True)
        raise AssertionError('No construction allowed')
    assert main(['--enable-provider','--brand-file',str(ROOT/'data/runtime/b04-trial-brand.json'),
        '--prompt-set-file',str(ROOT/'data/runtime/b04-trial-prompts.json'),'--max-refills','1'],
        environ=env,client_factory=forbidden,generation_factory=forbidden,output=io.StringIO())==1
    assert not constructed
