import copy
import json

import httpx
import pytest

from fastapi.testclient import TestClient

from backend.agent.workflow import advance
from backend.app import create_app
from backend.tools.demos.n4_demo import FixtureClient, run_demo
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError
from backend.llm.provider import configured_client


SCHEMA = {'type': 'object', 'properties': {'message': {'type': 'string'}},
          'required': ['message'], 'additionalProperties': False}


def test_model_contract_uses_configured_endpoint_model_and_json_schema():
    def handler(request):
        data = json.loads(request.content)
        assert str(request.url) == 'http://model.example.test/v1/chat/completions'
        assert data['model'] == 'test-model'
        assert data['response_format']['json_schema']['schema'] == SCHEMA
        assert json.dumps(SCHEMA, ensure_ascii=False) in data['messages'][0]['content']
        assert 'reasoning_effort' not in data
        return httpx.Response(200, json={'model': data['model'], 'choices': [
            {'message': {'content': '{"message":"ok"}'}, 'finish_reason': 'stop'}]})
    client = configured_client({'API_KEY': 'stub-only', 'MODEL': 'test-model',
                                'BASE_URL': 'http://model.example.test/v1'}, httpx.MockTransport(handler))
    assert client.json('', '', SCHEMA, 'probe')['data'] == {'message': 'ok'}


@pytest.mark.parametrize('status', [302, 401, 502])
def test_model_http_error_does_not_echo_key_or_follow_redirect(status, monkeypatch):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda _: None)
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status, headers={'Location': 'https://other.example'}, text='private-key upstream body')
    client = Client('private-key', 'test', 'https://model.example.test/v1', httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as error:
        client.json('', '', SCHEMA, 'probe')
    assert error.value.http_status == status and len(calls) == (3 if status == 502 else 1)
    assert 'private-key' not in str(error.value)


@pytest.mark.parametrize('url', ['ftp://model.example.test/v1', 'https://user:pass@model.example.test/v1',
                               'https://model.example.test/v1?key=secret', 'https://model.example.test:bad/v1'])
def test_model_rejects_invalid_configuration(url):
    with pytest.raises(ValueError):
        Client('stub-only', 'test', url)


def test_model_schema_failure_keeps_rejected_output_out_of_public_error():
    output = {'evaluation': {'unexpected': 'private article text'}}
    def handler(request):
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(output)}, 'finish_reason': 'stop'}]})
    client = Client('stub-only', 'test', 'https://model.example.test/v1', httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as error:
        client.json('', '', SCHEMA, 'probe')
    assert error.value.output == output
    assert error.value.details[0]['path'] == '$'
    assert 'private article text' not in str(error.value)


@pytest.mark.parametrize('budget', [1, 2, 3])
def test_http_retries_respect_the_total_workflow_budget(budget, monkeypatch):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda _: None)
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(503)
    article = run_demo()
    article.update(stageIndex=2, runCallCount=0, maxRunCalls=budget, model='test-model')
    client = Client('stub', 'test-model', 'https://model.example.test/v1', httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as error:
        advance(article, {'sources': article['evidenceSources']}, client)
    assert article['runCallCount'] == len(requests) == budget
    assert error.value.code == ('run_budget' if budget < 3 else 'provider_http')


def test_http_retry_success_counts_both_requests(monkeypatch):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda _: None)
    requests = []
    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(429)
        body = json.loads(request.content)
        raw = FixtureClient().json(name='geo_editor', schema=body['response_format']['json_schema']['schema'])['data']
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(raw)}}]})
    article = run_demo()
    article.update(stageIndex=2, runCallCount=0, maxRunCalls=2, model='test-model')
    client = Client('stub', 'test-model', 'https://model.example.test/v1', httpx.MockTransport(handler))
    advance(article, {'sources': article['evidenceSources']}, client)
    assert article['runCallCount'] == len(requests) == 2
    assert article['editorReview']['verdict'] == 'pass'
    assert article['llmCalls'][-1]['requestCount'] == 2


def test_app_uses_the_configured_model_without_allowing_browser_overrides(tmp_path):
    provider = configured_client({'API_KEY': 'stub', 'MODEL': 'test-model', 'BASE_URL': 'https://model.example.test/v1'})
    app = create_app(tmp_path / 'model.sqlite3', provider, tick_seconds=100)
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    assert client.get('/api/health').json()['ai']['models'] == ['test-model']
    payload = {'title': 'Configured model article', 'engine': 'ai', 'run': False}
    response = client.post('/api/articles', json=payload)
    assert response.status_code == 201 and response.json()['model'] == 'test-model'
    assert client.post('/api/articles', json={**payload, 'model': 'browser-model'}).status_code == 400
    assert configured_client({}) is None


@pytest.mark.parametrize('resume', [False, True])
@pytest.mark.parametrize('old_model', ['gemini', 'legacy-enabled'])
def test_retry_uses_current_default_after_provider_change(tmp_path, resume, old_model):
    provider = configured_client({'API_KEY': 'stub', 'MODEL': 'current-model',
                                  'MODELS': 'current-model,legacy-enabled',
                                  'BASE_URL': 'https://model.example.test/v1'})
    app = create_app(tmp_path / 'switch-model.sqlite3', provider, tick_seconds=100)
    article = run_demo()
    article.update(id='switch-model', engine='ai', status='failed', stageIndex=0,
                   model=old_model, researchMode='library',
                   lastFailure={'stage': 'writer', 'code': 'invalid_output'})
    article['versions'] = [{'id': 'previous-version', 'model': old_model}]
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    previous_trace = copy.deepcopy(article['trace'])
    outline, sources = copy.deepcopy(article['outline']), copy.deepcopy(article['evidenceSources'])
    response = client.post('/api/articles/switch-model/run', json={'resumeWriting': resume, 'model': 'browser-override'})
    assert response.status_code == 200, response.text
    assert response.json()['model'] == 'current-model'
    assert provider.for_model(response.json()['model']).model == 'current-model'
    assert article['versions'] == [{'id': 'previous-version', 'model': old_model}]
    assert article['trace'][:len(previous_trace)] == previous_trace
    assert any(e['node'] == 'model-change' and e['model'] == 'current-model'
               and e['previousModel'] == old_model for e in article['trace'])
    if resume:
        assert article['outline'] == outline and article['evidenceSources'] == sources
    else:
        assert article['status'] == 'researching'


def test_retry_failed_writer_keeps_outline_and_web_sources(tmp_path):
    app = create_app(tmp_path / 'retry.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='failed-writer', engine='ai', status='failed', stageIndex=0, researchMode='web',
                   content=[], runCallCount=3, lastFailure={'stage': 'writer', 'code': 'invalid_output'})
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    path = '/api/articles/failed-writer/run'
    saved = client.get('/api/articles/failed-writer').json()
    response = client.post(path, json={'resumeWriting': True})
    assert response.status_code == 200
    resumed = response.json()
    assert resumed['status'] == 'writing' and resumed['stageIndex'] == 0
    assert resumed['runCallCount'] == 0 and resumed['lastFailure'] is None
    assert resumed['outline'] == saved['outline'] and resumed['evidenceSources'] == saved['evidenceSources']
    assert client.post(path, json={'resumeWriting': True}).status_code == 409


def test_recheck_failed_verification_keeps_checkpoint(tmp_path):
    from backend.agent.content import begin

    app = create_app(tmp_path / 'recheck.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='failed-check', engine='ai', status='failed', stageIndex=1, verification=None,
                   lastFailure={'stage': 'claim-extraction', 'code': 'invalid_claims'})
    report = begin(article)
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    response = client.post('/api/articles/failed-check/recheck')
    assert response.status_code == 200
    resumed = response.json()
    assert resumed['status'] == 'checking' and resumed['stageIndex'] == 1
    assert resumed['verification']['id'] == report['id'] and resumed['lastFailure'] is None


def test_recheck_uses_current_model_and_keeps_saved_draft_and_sources(tmp_path):
    from backend.agent.content import begin

    requests = []

    def handle(request):
        body = json.loads(request.content)
        requests.append((body['model'], body['response_format']['json_schema']['name']))
        payload = json.loads(body['messages'][1]['content'])
        raw = {'units': [{'unitId': unit['id'], 'classification': 'non_claim', 'claims': []}
                         for unit in payload['untrustedContentUnits']]}
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(raw)}}]})

    provider = configured_client({'LLM_PROVIDER': 'upstage', 'UPSTAGE_API_KEY': 'stub', 'MODEL': 'solar-pro4',
                                  'BASE_URL': 'https://api.upstage.ai/v1'}, transport=httpx.MockTransport(handle))
    assert provider is not None
    app = create_app(tmp_path / 'model-switch.sqlite3', provider, tick_seconds=100)
    article = run_demo()
    article.update(id='old-model', engine='ai', model='retired-model', status='checking', stageIndex=1,
                   runCallCount=0, stageBudgets={'verification': {'limit': 60, 'calls': 60, 'retries': 0, 'fallbacks': 0}})
    report = begin(article)
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    app.state.tick()
    assert article['status'] == 'failed'
    assert article['lastFailure'] == {'stage': 'workflow', 'code': 'model_unavailable', 'httpStatus': None}
    assert not requests

    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    saved = client.get('/api/articles/old-model').json()
    # The old generic error can also be persisted across a backend restart.
    article.update(lastFailure={'stage': 'workflow', 'code': 'internal_error', 'httpStatus': None})
    response = client.post('/api/articles/old-model/recheck')
    assert response.status_code == 200
    queued = response.json()
    assert queued['model'] == 'solar-pro4' and queued['status'] == 'checking'
    for key in ('content', 'contentHash', 'contentVersion', 'outline', 'evidenceSources', 'sourceIds'):
        assert queued[key] == saved[key]
    assert queued['lastFailure'] is None and queued['verification'] is None
    assert 'verification' not in queued['stageBudgets']
    assert 'repairCitationBindings' not in queued and article['repairCitationBindings'] is True
    assert not queued['approval'] and not requests

    app.state.tick()
    assert requests and set(requests) == {('solar-pro4', 'geo_extract_claims')}
    assert article['verification']['id'] != report['id'] and article['status'] != 'failed'


@pytest.mark.parametrize('saved_model', ['retired-model', 'alternate-model'])
@pytest.mark.parametrize('resume', [False, True])
def test_run_queues_current_model_without_calling_provider(tmp_path, saved_model, resume):
    def handle(_):
        pytest.fail('Queuing must not call a provider')

    provider = Client('stub', 'test-model', 'https://model.example.test/v1', httpx.MockTransport(handle),
                      models=['test-model', 'alternate-model'])
    app = create_app(tmp_path / 'retry-model.sqlite3', provider, tick_seconds=100)
    article = run_demo()
    article.update(id='retry-model', engine='ai', model=saved_model, status='failed', stageIndex=0,
                   lastFailure={'stage': 'writer', 'code': 'invalid_output'})
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    response = client.post('/api/articles/retry-model/run', json={'resumeWriting': resume})
    assert response.status_code == 200
    assert response.json()['model'] == provider.model


def test_app_resumes_after_the_writer_checkpoint_without_rewriting(tmp_path):
    calls = []
    def handler(request):
        body = json.loads(request.content)
        name = body['response_format']['json_schema']['name']
        schema = body['response_format']['json_schema']['schema']
        calls.append(name)
        if name == 'geo_extract_claims':
            payload = json.loads(body['messages'][1]['content'])
            raw = {'units': [{'unitId': unit['id'], 'classification': 'non_claim', 'claims': []}
                             for unit in payload['untrustedContentUnits']]}
        else:
            raw = FixtureClient().json(name=name, schema=schema)['data']
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(raw)}}]})
    provider = Client('stub', 'test-model', 'https://model.example.test/v1', httpx.MockTransport(handler))
    path = tmp_path / 'resume.sqlite3'
    app = create_app(path, provider, tick_seconds=100)
    article = run_demo()
    article.update(id='resume-writer', engine='ai', model='test-model', status='writing', stageIndex=0,
                   runCallCount=0, maxRunCalls=24, editorRevisionCount=2)
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    app.state.tick()
    assert article['stageIndex'] == 1 and calls == ['geo_draft']
    expected_hash = article['contentHash']
    restarted = create_app(path, provider, tick_seconds=100)
    restored = next(a for a in restarted.state.store.state['articles'] if a['id'] == article['id'])
    assert restored['writerContext'] == article['writerContext']
    for _ in range(20):
        restarted.state.tick()
        if restored['status'] not in {'writing', 'checking', 'researching'}:
            break
    assert restored['status'] == 'review' and restored['contentHash'] == expected_hash
    assert restored['editorReview']['verdict'] == 'pass'
    assert calls.count('geo_draft') == calls.count('geo_editor') == 1
    assert restored['runCallCount'] == len(calls)
    assert not restored.get('approval')
