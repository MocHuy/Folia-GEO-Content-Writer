import json

import httpx
import pytest

from backend.llm.provider import configured_client
from backend.contracts.llm_contracts import ProviderError

CONFIG = {'LLM_PROVIDER': 'uit', 'BASE_URL': 'https://uit.test/v1', 'API_KEY': 'uit-key', 'MODEL': 'uit-model',
          'OPENAI_API_KEY': 'openai-key', 'OPENAI_MODEL': 'openai-model',
          'UPSTAGE_API_KEY': 'upstage-key', 'UPSTAGE_MODEL': 'upstage-model'}
SCHEMA = {'type': 'object', 'properties': {'ok': {'type': 'boolean'}}, 'required': ['ok'], 'additionalProperties': False}


def success():
    return httpx.Response(200, json={'choices': [{'message': {'content': '{"ok":true}'}}]})


def test_separate_credentials_fallback_order_budget_and_cooldown():
    seen, budget = [], []
    def handler(request):
        seen.append((request.url.host, request.headers['Authorization'], json.loads(request.content)['model']))
        return success() if request.url.host == 'api.upstage.ai' else httpx.Response(302)
    client = configured_client(CONFIG, transport=httpx.MockTransport(handler))
    bounded = client.for_model('uit-model').with_budget(lambda: budget.append(1))
    result = bounded.json('system', '{}', SCHEMA, 'smoke')
    assert seen == [('uit.test', 'Bearer uit-key', 'uit-model'),
                    ('api.openai.com', 'Bearer openai-key', 'openai-model'),
                    ('api.upstage.ai', 'Bearer upstage-key', 'upstage-model')]
    assert result['provider'] == 'Upstage'
    assert result['usage']['requestCount'] == len(budget) == 3
    seen.clear()
    client.json('system', '{}', SCHEMA, 'smoke')
    assert seen == [('api.upstage.ai', 'Bearer upstage-key', 'upstage-model')]


def test_missing_openai_key_skips_it_without_using_uit_key():
    seen = []
    def handler(request):
        seen.append(request.url.host)
        return success() if request.url.host == 'api.upstage.ai' else httpx.Response(403)
    config = {**CONFIG, 'OPENAI_API_KEY': ''}
    result = configured_client(config, transport=httpx.MockTransport(handler)).json('sys', '{}', SCHEMA, 'smoke')
    assert seen == ['uit.test', 'api.upstage.ai'] and result['data']['ok']


def test_redirect_uses_upstage_without_forwarding_primary_credentials():
    seen = []
    def handler(request):
        seen.append((request.url.host, request.headers['Authorization']))
        if request.url.host == 'uit.test':
            return httpx.Response(302, headers={'Location': 'https://login.test/'})
        return success()
    client = configured_client({**CONFIG, 'OPENAI_API_KEY': ''}, transport=httpx.MockTransport(handler))
    result = client.json('sys', '{}', SCHEMA, 'smoke')
    assert seen == [('uit.test', 'Bearer uit-key'), ('api.upstage.ai', 'Bearer upstage-key')]
    assert result['provider'] == 'Upstage'
    assert result['providerFallbacks'][0]['httpStatus'] == 302


@pytest.mark.parametrize('missing', ['UPSTAGE_API_KEY', 'UPSTAGE_MODEL'])
def test_upstage_fallback_requires_its_own_key_and_explicit_model(missing):
    client = configured_client({**CONFIG, 'OPENAI_API_KEY': '', missing: ''})
    assert not hasattr(client, 'clients')


def test_foreign_endpoint_cannot_receive_provider_key():
    config = {**CONFIG, 'UPSTAGE_BASE_URL': 'https://other.test/v1', 'OPENAI_API_KEY': ''}
    client = configured_client(config)
    assert not hasattr(client, 'clients')


def test_budget_exhaustion_never_triggers_another_provider():
    seen = []
    client = configured_client(CONFIG, transport=httpx.MockTransport(lambda r: seen.append(r) or success()))
    def reserve():
        raise ProviderError('run_budget', 'budget exhausted')
    with pytest.raises(ProviderError) as error:
        client.with_budget(reserve).json('sys', '{}', SCHEMA, 'smoke')
    assert error.value.code == 'run_budget' and seen == []


@pytest.mark.parametrize('status', [400, 401, 403, 404, 408, 413, 422, 429, 499, 500, 503])
def test_http_errors_trigger_upstage_failover(status):
    seen = []
    client = configured_client(CONFIG, transport=httpx.MockTransport(
        lambda r: seen.append(r.url.host) or (success() if r.url.host == 'api.upstage.ai' else httpx.Response(status))))
    result = client.json('sys', '{}', SCHEMA, 'smoke', max_attempts=1)
    assert seen == ['uit.test', 'api.openai.com', 'api.upstage.ai']
    assert result['provider'] == 'Upstage'
    assert result['providerFallbacks'][0]['httpStatus'] == status
