"""Brand discovery and bounded website ingestion without network/provider access."""
import copy
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.security.auth import authorize
from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.domain_policy import effective_policy
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_fetch import PageFetcher
from backend.domains.knowledge.search_context import plan_search
from backend.contracts.llm_contracts import ProviderError


def test_profile_domains_receive_tier_a_only_after_allowlist_approval():
    store = SimpleNamespace(state={'brand': {'websiteDomains': ['brand.example', 'https://www.brand.example/']}})
    assert effective_policy([], store) == []
    store.state['sourceDomains'] = [
        {'domain': 'brand.example', 'policyStatus': 'allowlist', 'trustTier': 'C'},
        {'domain': 'www.brand.example', 'policyStatus': 'pending', 'trustTier': 'C'},
    ]
    assert [(e['domain'], e['tier']) for e in effective_policy([], store)] == [('brand.example', 'A')]


def test_search_plan_uses_brand_fields_and_original_query_for_internal_matches():
    brand = {'description': 'Tea', 'audience': 'Researchers', 'competitors': [{'name': 'Other Tea'}]}
    source = {'id': 'internal', 'title': 'Tea', 'content': 'Tea preparation and brewing methods.'}
    class Client:
        def json(self, **request):
            payload = json.loads(request['user'])
            assert payload['brandContext'] == brand
            assert payload['depth'] == 'specialist'
            return {'data': {'query': 'Tea preparation original research'}}
    result = plan_search('Tea preparation', brand, [source], Client(), 'specialist')
    assert result['contextApplied']
    assert result['query'] == 'Tea preparation original research'
    assert result['internalSources'][0]['id'] == 'internal'


def test_brand_tier_is_exact_host_scoped_and_does_not_bypass_policy():
    store = SimpleNamespace(state={'brand': {'website': 'https://brand.example/'},
        'sourceDomains': [
            {'domain': host, 'policyStatus': 'allowlist', 'trustTier': 'C'}
            for host in ['brand.example', 'shop.brand.example', 'brand.example.other.test']]})
    assert {e['domain']: e['tier'] for e in effective_policy([], store)} == {
        'brand.example': 'A', 'shop.brand.example': 'C', 'brand.example.other.test': 'C'}
    store.state['sourceDomains'][0]['policyStatus'] = 'blocklist'
    assert 'brand.example' not in {e['domain'] for e in effective_policy([], store)}
    store.state['sourceDomains'][0].update(policyStatus='allowlist', archivedAt='2026-12-13')
    assert 'brand.example' not in {e['domain'] for e in effective_policy([], store)}


def test_research_projects_brand_tier_using_final_host_without_rewriting_snapshot():
    store = SimpleNamespace(state={'brand': {'website': 'https://brand.example'},
        'sourceDomains': [dict(domain=host, policyStatus='allowlist', trustTier='C')
                          for host in ['brand.example', 'other.example']]})
    research = ResearchService(store=store)
    source = dict(id='s', origin='web', originalUrl='https://brand.example/page',
                  finalUrl='https://other.example/page', trustTier='C', chunks=[{'id': 'c'}])
    result = {'sources': [source], 'chunks': [{'id': 'c', 'sourceId': 's'}]}
    research.project_policy(result)
    assert source['effectiveTrustTier'] == 'C'
    source['finalUrl'] = 'https://brand.example/page'
    research.project_policy(result)
    assert source['trustTier'] == 'C'
    assert source['effectiveTrustTier'] == source['chunks'][0]['effectiveTrustTier'] == 'A'
    assert result['chunks'][0]['effectiveTrustTier'] == 'A'


def website_fetcher(block=False):
    def handler(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\n' + ('Disallow: /' if block else 'Allow: /'))
        if request.url.path == '/':
            body = '<a href="/tea">Tea</a><a href="/tea#intro">duplicate</a><a href="https://evil.example/a">outside</a><a href="/bad">broken</a>'
        elif request.url.path == '/bad':
            return httpx.Response(404)
        else:
            body = '<main><h1>Tea preparation</h1><p>' + 'Tea preparation uses clean water. ' * 20 + '</p></main>'
        return httpx.Response(200, text=body, headers={'content-type': 'text/html; charset=utf-8'})
    return PageFetcher(['brand.example'], transport=httpx.MockTransport(handler), resolver=lambda _: ['93.184.216.34'])


def test_website_discovery_enforces_robots_and_exact_host():
    assert website_fetcher().discover_links('https://brand.example/') == ['https://brand.example/tea', 'https://brand.example/bad']
    with pytest.raises(ProviderError, match='robots'):
        website_fetcher(True).discover_links('https://brand.example/')


def test_website_endpoint_saves_successful_pages_and_preview_reuses_them_without_tavily(tmp_path):
    state = copy.deepcopy(TEMPLATE)
    state.update(sources=[], articles=[], brand={**state['brand'], 'websiteDomains': ['brand.example']},
                 sourceDomains=[{'domain': 'brand.example', 'policyStatus': 'allowlist', 'trustTier': 'C'}])
    research = ResearchService(fetcher=website_fetcher())
    research.safety = SimpleNamespace(check=lambda url: {'matches': []})
    app = create_app(tmp_path / 'website.db', initial_state=state, research_client=research)
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    response = client.post('/api/research/website', json={})
    assert response.status_code == 200, response.text
    result = response.json()
    assert len(result['sources']) == 1
    assert any(item['url'] == 'https://brand.example/bad' for item in result['skipped'])
    stored = app.state.store.state['sources']
    assert stored[0]['origin'] == 'web' and stored[0]['trustTier'] == 'A'
    response = client.post('/api/research/search', json={'query': 'Tea preparation', 'preview': True})
    assert response.status_code == 200, response.text
    assert response.json()['webUnavailable']
    assert response.json()['internalSources'][0]['id'] == stored[0]['id']
    assert response.json()['candidates'] == []
    authorize({'role': 'writer'}, 'research/website', 'POST')
    with pytest.raises(Exception):
        authorize({'role': 'reviewer'}, 'research/website', 'POST')
