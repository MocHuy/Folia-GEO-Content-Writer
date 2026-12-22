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


def test_upstage_multi_key_failover_switches_model_and_cools_down_exhausted_key():
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append((request.headers['Authorization'], body['model']))
        if request.headers['Authorization'] == 'Bearer upstage-primary':
            return httpx.Response(429, json={'error': {'message': 'rate limit'}})
        if request.headers['Authorization'] == 'Bearer upstage-backup-1':
            return httpx.Response(401, json={'error': {'message': 'invalid key'}})
        return httpx.Response(200, json={'model': body['model'], 'choices': [{'message': {'content': '{"ok":true}'}}]})

    cfg = {
        'LLM_PROVIDER': 'upstage',
        'BASE_URL': 'https://api.upstage.ai/v1',
        'MODEL': 'solar-pro4',
        'MODELS': 'solar-pro4,solar-mini4',
        'UPSTAGE_API_KEY': 'upstage-primary',
        'UPSTAGE_API_KEY_FALLBACK': 'upstage-backup-1,upstage-backup-2',
    }
    client = configured_client(cfg, transport=httpx.MockTransport(handler))
    res = client.for_model('solar-mini4').json('sys', '{}', SCHEMA, 'smoke', max_attempts=1)
    assert res['data']['ok'] is True
    assert seen == [
        ('Bearer upstage-primary', 'solar-mini4'),
        ('Bearer upstage-backup-1', 'solar-mini4'),
        ('Bearer upstage-backup-2', 'solar-mini4'),
    ]

    seen.clear()
    res2 = client.json('sys', '{}', SCHEMA, 'smoke', max_attempts=1)
    assert res2['data']['ok'] is True
    assert seen == [('Bearer upstage-backup-2', 'solar-pro4')]


def test_upstage_embeddings_and_tavily_research_multi_key_failover():
    from backend.domains.knowledge.research import ResearchService
    from backend.domains.knowledge.retrieval.provider import EmbeddingProviderFactory
    from backend.llm.embeddings import UpstageEmbeddings

    emb_seen = []

    def emb_handler(request):
        emb_seen.append(request.headers['Authorization'])
        if request.headers['Authorization'] == 'Bearer emb-1':
            return httpx.Response(402)
        return httpx.Response(200, json={'model': 'solar-embedding-2-query', 'data': [{'index': 0, 'embedding': [1.0, 0.0]}]})

    emb = UpstageEmbeddings('emb-1', fallback_keys='emb-2', transport=httpx.MockTransport(emb_handler))
    vec = emb.embed(['cà phê phin'])
    assert emb_seen == ['Bearer emb-1', 'Bearer emb-2']
    assert len(vec['vectors']) == 1

    prov_seen = []

    def prov_handler(request):
        prov_seen.append(request.headers['Authorization'])
        if request.headers['Authorization'] == 'Bearer p-1':
            return httpx.Response(429)
        return httpx.Response(200, json={'data': [{'index': 0, 'embedding': [3.0, 4.0]}]})

    prov = EmbeddingProviderFactory.create(
        'upstage',
        api_key='p-1',
        fallback_keys='p-2',
        transport=httpx.MockTransport(prov_handler),
    )
    out = prov.embed_query('nhiệt độ pha')
    assert prov_seen == ['Bearer p-1', 'Bearer p-2']
    assert round(out[0], 2) == 0.6

    tavily_seen = []

    def tavily_handler(request):
        if request.url.host == 'api.tavily.com':
            tavily_seen.append(request.headers['Authorization'])
            if request.headers['Authorization'] == 'Bearer tv-1':
                return httpx.Response(432)
            return httpx.Response(200, json={'results': [{'url': 'https://sca.coffee/guide', 'title': 'Guide', 'content': 'Brewing water 90-95C.'}]})
        raise AssertionError(request.url)

    research = ResearchService('tv-1', fallback_keys='tv-2', domains=['sca.coffee'], transport=httpx.MockTransport(tavily_handler))
    found = research.search('ca phe phin', fetch_pages=False)
    assert tavily_seen == ['Bearer tv-1', 'Bearer tv-2']
    assert len(found['candidates']) == 1

