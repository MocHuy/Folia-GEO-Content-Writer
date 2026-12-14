import copy
import json

import httpx

from backend.domains.knowledge.discovery import DiscoveryService
from backend.domains.knowledge.research import ResearchService
from backend.tests.knowledge.test_domain_registry_migration import MemoryStore


def assess(store, url, *, scope='domain', outcome='review_required'):
    attempt = {'id': 'assessment-1', 'domain': 'new.test', 'organization': 'Publisher',
        'sourceType': 'news_media', 'trustTier': 'B', 'categories': ['khác'],
        'accessValidated': outcome == 'review_required', 'stage': 'classification',
        'checkedAt': '2099-01-01T00:00:00Z', 'outcome': outcome,
        'checks': {'safeBrowsing': {'matches': []}, 'crawl': {'allowed': True},
                   'usage': {'outcome': 'allowed', 'scope': scope, 'evidenceId': 'terms', 'quote': 'Research allowed'}},
        'evidence': [{'id': 'terms', 'purpose': 'usage_terms', 'excerpt': 'Research allowed on this website.'}]}
    from backend.agent.content import now
    attempt['checkedAt'] = now()
    store.state.setdefault('domainAssessments', []).append(attempt)
    return {'assessment': attempt}


def service(store):
    def handler(request):
        assert not json.loads(request.content).get('include_domains') or json.loads(request.content)['include_domains'] == ['new.test']
        return httpx.Response(200, json={'results': [
            {'url': 'https://new.test/page', 'title': 'Real article', 'content': 'Candidate snippet'}]})
    research = ResearchService('fake-key', policy=[], store=store, transport=httpx.MockTransport(handler))
    return research, DiscoveryService(store, research, None)


def test_free_discovery_can_bootstrap_empty_registry_after_evidenced_checks(monkeypatch):
    store = MemoryStore()
    research, discovery = service(store)
    monkeypatch.setattr(discovery, 'assess', lambda url, **kw: assess(store, url))
    found = discovery.discover_for_research('topic query')
    assert found['candidates'][0]['url'] == 'https://new.test/page'
    assert research.domains == ('new.test',)
    assert store.state['sourceDomains'][0]['trustTier'] == 'B'
    assert store.state['domainDecisionHistory'][0]['actor'] == 'research-auto-discovery'


def test_incomplete_or_url_only_permission_stays_pending(monkeypatch):
    for scope, outcome in [('url', 'incomplete'), ('domain', 'incomplete')]:
        store = MemoryStore()
        _, discovery = service(store)
        monkeypatch.setattr(discovery, 'assess', lambda url, **kw: assess(store, url, scope=scope, outcome=outcome))
        found = discovery.discover_for_research('topic query')
        assert not found['candidates'] and found['pending']
        assert store.state.get('sourceDomains', []) == []
        assert len(store.state['discoveryCandidates']) == 1


def test_existing_block_is_never_overridden(monkeypatch):
    record = {'domain': 'new.test', 'policyStatus': 'blocklist', 'trustTier': 'C'}
    store = MemoryStore(sourceDomains=[copy.deepcopy(record)])
    _, discovery = service(store)
    monkeypatch.setattr(discovery, 'assess', lambda url, **kw: (_ for _ in ()).throw(AssertionError('must not assess')))
    found = discovery.discover_for_research('topic query')
    assert found['candidates'] == [] and store.state['sourceDomains'] == [record]


def test_article_search_uses_free_results_then_fetches_only_approved_url(monkeypatch):
    store = MemoryStore()
    research, _ = service(store)
    monkeypatch.setattr(DiscoveryService, 'assess', lambda self, url, **kw: assess(store, url))
    from backend.domains.knowledge.source_retrieval import snapshot
    page = snapshot({'id': 'web-1', 'origin': 'web', 'originalUrl': 'https://new.test/page',
            'newsroomId': store.newsroom_id,
            'title': 'Real page', 'content': 'Content from fetched page about topic query. ' * 30})
    fetched = []
    monkeypatch.setattr(research, 'fetch', lambda url, **kw: fetched.append(url) or {'source': page})
    result = research.search_topic('topic query', queries=['topic query'], max_searches=1)
    assert fetched == ['https://new.test/page']
    assert result['allSources'][0]['content'].startswith('Content from fetched page')
    assert result['sources'] == []  # Access permission cannot replace a credibility assessment.
    assert result['retrieval']['sourceAssessments'] == []  # Relevance must pass before credibility.
    assert result['trace'][0]['stage'] == 'free-discovery'


def test_discovery_caps_domains_across_queries_and_keeps_urls_on_selected_hosts(monkeypatch):
    # Exercise overflow with a small injected cap; production permits 15 hosts.
    from backend.domains.knowledge import discovery as discovery_module
    assert discovery_module.RESEARCH_DOMAIN_LIMIT == 15
    monkeypatch.setattr(discovery_module, 'RESEARCH_DOMAIN_LIMIT', 6)
    store = MemoryStore()
    _, discovery = service(store)
    candidates = [{'url': f'https://site{i}.test/page', 'domain': f'site{i}.test', 'title': str(i)} for i in range(9)]
    extra_page = {**candidates[0], 'url': 'https://site0.test/second-page'}
    monkeypatch.setattr(discovery, 'search', lambda query: {
        'candidates': candidates[:4] if query == 'topic query' else candidates[4:] + [extra_page]})
    calls = []
    def check(url, **kwargs):
        assert kwargs['automatic'] is True
        calls.append(url)
        result = assess(store, url)
        result['assessment'].update(domain=url.split('/')[2], id=url)
        return result
    monkeypatch.setattr(discovery, 'assess', check)
    events = []
    found = discovery.discover_for_research('topic query', queries=['topic query', 'second query'], on_event=events.append)
    assert calls == [c['url'] for c in candidates[:6]]
    assert found['assessedCount'] == len(store.state['sourceDomains']) == 6
    assert len(found['candidates']) == 7
    assert extra_page in found['candidates']
    assert found['resultCount'] == 10
    assert {p['url'] for p in found['pending']} == {c['url'] for c in candidates[6:]}
    assert all(p['code'] == 'domain_limit' for p in found['pending'])
    excluded = [e for e in events if e.get('code') == 'domain_limit']
    assert [(e['domain'], e['url']) for e in excluded] == [(c['domain'], c['url']) for c in candidates[6:]]
    assert all(e['phase'] == 'policy' and e['status'] == 'excluded' for e in excluded)
    plan = next(e for e in events if e['phase'] == 'plan')
    assert plan['targetDomains'] == 5
    assert plan['maxAssessments'] == 6


def test_automatic_access_does_not_require_identity_or_explicit_licence(monkeypatch):
    store = MemoryStore()
    _, discovery = service(store)
    def check(url, **kwargs):
        result = assess(store, url)
        result['assessment'].update(organization=None, sourceType='unknown', trustTier=None, metadataStatus='failed')
        result['assessment']['checks']['usage'] = {'outcome': 'unknown', 'scope': 'unknown'}
        return result
    monkeypatch.setattr(discovery, 'assess', check)
    found = discovery.discover_for_research('topic query')
    assert len(found['candidates']) == 1
    assert store.state['sourceDomains'][0]['trustTier'] == 'C'
    assert store.state['sourceDomains'][0]['metadataStatus'] == 'failed'
