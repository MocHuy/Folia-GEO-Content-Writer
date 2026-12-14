"""Offline transport retry and saved-editor recovery regressions."""
import copy
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tools.demos.n4_demo import run_demo
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError
from backend.agent.workflow import advance

SCHEMA = {'type': 'object', 'properties': {'message': {'type': 'string'}}, 'required': ['message']}


@pytest.mark.parametrize('error_type', [httpx.ConnectError, httpx.ReadError, httpx.ConnectTimeout, httpx.ReadTimeout])
def test_transport_recovers_with_bounded_backoff_and_accounts_for_requests(monkeypatch, error_type):
    waits, calls, reservations = [], [], []
    monkeypatch.setattr('backend.llm.client.time.sleep', waits.append)
    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            raise error_type('private upstream error', request=request)
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"message":"ok"}'}}]})
    client = Client('stub', 'model', 'https://offline.example/v1', httpx.MockTransport(handler),
                    before_request=lambda: reservations.append(1))
    result = client.json('', '', SCHEMA, 'probe')
    assert result['data'] == {'message': 'ok'}
    assert result['usage']['requestCount'] == len(calls) == len(reservations) == 3
    assert waits == [2, 5]


@pytest.mark.parametrize('budget', [1, 2, 3])
def test_transport_failure_stops_at_request_budget(monkeypatch, budget):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda _: None)
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ConnectError('private upstream data', request=request)
    article = run_demo()
    article.update(model='model', stageIndex=2, runCallCount=0, maxRunCalls=budget)
    client = Client('stub', 'model', 'https://offline.example/v1', httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as error:
        advance(article, {'sources': article['evidenceSources']}, client)
    assert len(calls) == article['runCallCount'] == budget
    assert error.value.code == ('connection' if budget == 3 else 'run_budget')
    assert 'private' not in str(error.value)


def test_client_without_request_budget_does_not_add_hidden_network_calls(monkeypatch):
    monkeypatch.setattr('backend.llm.client.time.sleep', lambda _: pytest.fail('Must not retry'))
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ConnectError('offline', request=request)
    with pytest.raises(ProviderError):
        Client('stub', transport=httpx.MockTransport(handler)).json('', '', SCHEMA, 'probe')
    assert len(calls) == 1


def test_resume_editor_preserves_draft_verification_and_approval_gate(tmp_path):
    provider = Client('stub', 'current-model', 'https://offline.example/v1',
                      httpx.MockTransport(lambda _: pytest.fail('Resume must queue, not call model')))
    app = create_app(tmp_path / 'editor.sqlite3', provider, tick_seconds=100)
    article = run_demo()
    article.update(id='editor-recovery', engine='ai', status='failed', stageIndex=2, model='old-model',
                   lastFailure={'stage': 'editor', 'code': 'connection'}, runCallCount=24,
                   lastError='Biên tập toàn bài: mất kết nối.', verification={'id': 'saved-checkpoint', 'complete': False},
                   versions=[{'id': 'previous', 'model': 'old-model'}])
    original = copy.deepcopy(article)
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user2', 'password': '123'})
    url = '/api/articles/editor-recovery'
    assert client.post(url + '/editor').status_code == 403
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    response = client.post(url + '/editor')
    assert response.status_code == 200, response.text
    for key in ('title', 'content', 'outline', 'evidenceSources', 'claims', 'verification', 'contentHash', 'contentVersion', 'versions'):
        assert article.get(key) == original.get(key), key
    assert article['status'] == 'checking' and article['stageIndex'] == 2
    assert article['model'] == 'current-model' and article['runCallCount'] == 0
    assert article['lastFailure'] is None and article['lastError'] is None
    assert client.post(url + '/editor').status_code == 409
    client.post('/api/auth/login', json={'username': 'user2', 'password': '123'})
    assert client.post(url + '/approve').status_code == 409
