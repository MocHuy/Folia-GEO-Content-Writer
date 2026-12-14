"""Offline integration checks for automatic and manual brand website collection."""
import copy
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_fetch import PageFetcher
from backend.storage.workspace import Store


def setup(tmp_path, *, blocked=False):
    requested = []

    def handler(request):
        path = request.url.path
        requested.append(path)
        if path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\n' + ('Disallow: /' if blocked else 'Allow: /'))
        if path == '/sitemap.xml':
            return httpx.Response(200, text='<sitemapindex><sitemap><loc>https://brand.example/posts.xml</loc></sitemap></sitemapindex>', headers={'content-type': 'application/xml'})
        if path == '/posts.xml':
            return httpx.Response(200, text='<urlset><url><loc>https://brand.example/hidden</loc></url><url><loc>https://outside.example/leak</loc></url></urlset>', headers={'content-type': 'application/xml'})
        if path == '/broken':
            return httpx.Response(404)
        links = '<a href="/page/2">Next</a><a href="/broken">Broken</a>' if path == '/' else '<a href="/article">Article</a>' if path == '/page/2' else ''
        return httpx.Response(200, text='<main><h1>' + path + '</h1><p>' + ('Tea brewing instructions for a warm cup. ' * 20) + '</p>' + links + '</main>', headers={'content-type': 'text/html'})

    state = copy.deepcopy(TEMPLATE)
    state.update(sources=[], articles=[], brand={**state['brand'], 'website': 'https://brand.example/'})
    fetcher = PageFetcher(['brand.example'], transport=httpx.MockTransport(handler), resolver=lambda _: ['93.184.216.34'])
    app = create_app(tmp_path / 'website.db', initial_state=state, research_client=ResearchService(fetcher=fetcher))
    app.state.store.state['sourceDomains'] = [dict(domain='brand.example', policyStatus='allowlist',
                                                 trustTier='C', categories=['khác'])]
    app.state.store.research_client.safety = SimpleNamespace(check=lambda url: {'matches': []})
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'admin', 'password': '123'}).status_code == 200
    return app, client, requested


def test_save_collects_nested_sitemap_and_paginated_articles_and_persists(tmp_path):
    app, client, requested = setup(tmp_path)
    response = client.put('/api/brand', json=app.state.store.state['brand'])
    assert response.status_code == 200, response.text
    crawl = response.json()['websiteCrawl']
    assert len(crawl['sources']) == 4
    assert any(row['url'].endswith('/broken') for row in crawl['skipped'])
    urls = {s.get('originalUrl') for s in app.state.store.state['sources'] if s['origin'] == 'web'}
    assert urls == {'https://brand.example' + path for path in ('/', '/page/2', '/article', '/hidden')}
    assert '/leak' not in requested
    reloaded = Store(tmp_path / 'website.db')
    assert {s['id'] for s in reloaded.state['sources']} == {s['id'] for s in app.state.store.state['sources']}
    again = client.post('/api/research/website', json={}).json()
    assert again['sources'] == [] and again['alreadyStored'] == 4


def test_robots_failure_keeps_saved_profile_and_reports_reason(tmp_path):
    app, client, requested = setup(tmp_path, blocked=True)
    brand = {**app.state.store.state['brand'], 'name': 'Updated brand'}
    response = client.put('/api/brand', json=brand)
    assert response.status_code == 200
    assert app.state.store.state['brand']['name'] == 'Updated brand'
    result = response.json()['websiteCrawl']
    assert result['sources'] == [] and result['skipped']
    assert set(requested) == {'/robots.txt'}


def test_invalid_website_is_rejected_before_changing_profile(tmp_path):
    app, client, requested = setup(tmp_path)
    original = copy.deepcopy(app.state.store.state['brand'])
    response = client.put('/api/brand', json={**original, 'website': 'http://127.0.0.1/'})
    assert response.status_code == 400
    assert app.state.store.state['brand'] == original
    assert requested == []


def test_activation_collects_only_after_commit_not_when_saving_candidate(tmp_path, monkeypatch):
    from backend.tests.brand.test_brand_profile_api import make_client, save, activate
    from backend.tests.brand.test_brand_domain import rich_profile
    from backend.domains.knowledge import website_collection

    app, client = make_client(tmp_path)
    calls = []

    def collect(store, research):
        assert not store.lock._is_owned()
        assert store.state['brandProfileRef']
        calls.append(store.state['brandProfileRef'])
        return {'sources': [], 'skipped': []}

    monkeypatch.setattr(website_collection, 'collect_after_save', collect)
    profile = rich_profile()
    save(client, profile)
    assert not calls
    response = activate(client, profile)
    assert response.status_code == 200
    assert 'websiteCrawl' in response.json() and len(calls) == 1
    assert activate(client, profile).status_code == 200
    assert len(calls) == 1
