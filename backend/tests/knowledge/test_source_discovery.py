import copy
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import httpx
import pytest

from backend.api.errors import ApiError
from backend.contracts.llm_contracts import ProviderError
from backend.agent.content import now
from backend.domains.knowledge.discovery import DiscoveryService, SafeBrowsing, normalize_url
from backend.domains.knowledge.domain_policy import effective_policy
from backend.domains.knowledge.article_sources import attach, attached_sources, sync_usage


class Store:
    newsroom_id = 'room'
    def __init__(self):
        self.state = {'articles': [], 'sources': [], 'brand': {'website': 'https://brand.test'}}
        self.lock = threading.RLock()

    @contextmanager
    def atomic_change(self):
        with self.lock:
            previous = copy.deepcopy(self.state)
            try:
                yield
            except BaseException:
                self.state = previous
                raise


def test_normalization_preserves_hosts_paths_queries():
    assert normalize_url('https://WWW.Example.com:443/a?b=2&a=1#x') == 'https://www.example.com/a?b=2&a=1'
    assert normalize_url('https://example.com/a') != normalize_url('https://www.example.com/a')
    assert normalize_url(' www.Example.com/a?b=2#x ') == 'https://www.example.com/a?b=2'


@pytest.mark.parametrize('url', ['http://example.com', 'https://u:p@example.com/', 'https://example.com:444/', 'https://example.com\\evil', 'https://example.com/\n'])
def test_invalid_urls_rejected(url):
    with pytest.raises(ProviderError):
        normalize_url(url)


def test_search_is_free_and_persists_candidates_without_approval():
    store = Store()
    def handler(request):
        import json
        assert 'include_domains' not in json.loads(request.content)
        return httpx.Response(200, json={'results': [{'url': 'https://new.test/page', 'title': 'Page', 'content': 'snippet'}]})
    research = SimpleNamespace(key='fake', transport=httpx.MockTransport(handler))
    service = DiscoveryService(store, research, None)
    assert service.search('topic')['candidates'][0]['domain'] == 'new.test'
    assert len(service.view()['discoveryCandidates']) == 1
    assert effective_policy([{'domain': 'seed.test', 'tier': 'A', 'topics': ['general']}], store) == []


def test_safe_browsing_missing_key_and_malformed_response_fail_closed():
    with pytest.raises(ProviderError, match='GOOGLE_SAFE'):
        SafeBrowsing().check('https://example.com/')
    for payload in ([], {'matches': 'invalid'}):
        with pytest.raises(ProviderError):
            SafeBrowsing('fake', httpx.MockTransport(lambda r: httpx.Response(200, json=payload))).check('https://example.com/')


def test_incomplete_reassessment_keeps_previous_decision(monkeypatch):
    store = Store()
    previous = {'domain': 'example.com', 'policyStatus': 'allowlist', 'trustTier': 'B', 'categories': ['công_nghệ']}
    store.state['sourceDomains'] = [previous]
    monkeypatch.setattr('backend.domains.knowledge.discovery.public_addresses', lambda h: ['93.184.216.34'])
    service = DiscoveryService(store, SimpleNamespace(safety=SafeBrowsing()), None)
    result = service.assess('https://example.com/', reassess=True)['assessment']
    assert result['outcome'] == 'incomplete'
    assert result['trustTier'] is None and result['categories'] == []
    assert store.state['sourceDomains'] == [previous]


def test_root_threat_blocks_domain_without_llm(monkeypatch):
    store = Store()
    monkeypatch.setattr('backend.domains.knowledge.discovery.public_addresses', lambda h: ['93.184.216.34'])
    safety = SimpleNamespace(check=lambda u: {'matches': [{'threatType': 'MALWARE'}]})
    service = DiscoveryService(store, SimpleNamespace(safety=safety), None)
    service.assess('https://example.com/')
    decision = store.state['sourceDomains'][0]
    assert decision['policyStatus'] == 'blocklist'
    assert decision['trustTier'] is None and decision['categories'] == []


def test_automatic_access_is_saved_before_optional_metadata(monkeypatch):
    store = Store()
    monkeypatch.setattr('backend.domains.knowledge.discovery.public_addresses', lambda h: ['93.184.216.34'])
    class Fetcher:
        save_raw_html = None
        def __init__(self, *args, **kwargs): pass
        def fetch(self, url): return {'originalUrl': url, 'content': 'Public page content'}
        def discover_links(self, *args, **kwargs): return []
    monkeypatch.setattr('backend.domains.knowledge.discovery.PageFetcher', Fetcher)
    class Client:
        def json(self, **kwargs):
            assert kwargs['name'] == 'source_identity'
            assert store.state['sourceDomains'][0]['policyStatus'] == 'allowlist'
            raise ProviderError('connection', 'Metadata provider unavailable')
    research = SimpleNamespace(safety=SimpleNamespace(check=lambda url: {'matches': []}),
                               transport=None, fetcher=Fetcher())
    result = DiscoveryService(store, research, Client()).assess('https://example.com/page', automatic=True)
    record = store.state['sourceDomains'][0]
    assert record['policyStatus'] == 'allowlist' and record['metadataStatus'] == 'failed'
    assert record['organization'] is None and record['trustTier'] == 'C'
    assert result['assessment']['errorCode'] == 'connection'


def test_decision_requires_lead_and_exact_usage_evidence():
    store = Store()
    assessment = dict(id='a', domain='example.com', outcome='review_required', checkedAt=now(),
        checks={}, organization=None, sourceType='unknown', trustTier=None, categories=['khác'],
        evidence=[dict(id='terms', kind='fetched_content', purpose='usage_terms', url='https://example.com/terms', excerpt='Research use permitted.')])
    store.state['domainAssessments'] = [assessment]
    service = DiscoveryService(store, None, None)
    body = dict(assessmentId='a', policyStatus='allowlist', reason='Permitted research use', usageEvidence={'evidenceId': 'terms', 'quote': 'Invented'})
    lead = dict(newsroomId='room', newsroomRole='owner', username='owner')
    with pytest.raises(ApiError):
        service.decide(body, dict(newsroomId='room', role='writer'))
    with pytest.raises(ApiError):
        service.decide(body, lead)
    body['usageEvidence']['quote'] = 'Research use permitted.'
    service.decide(body, lead)
    assert effective_policy([], store)[0]['tier'] is None


def test_article_membership_versions_and_usage_are_independent():
    a, b = {'id': 'a'}, {'id': 'b'}
    source = dict(id='s', snapshotId='v1', originalUrl='https://example.com/p', domain='example.com', chunks=[{'id': 'c1'}])
    attach(a, source)
    attach(a, source)
    attach(b, source)
    assert len(a['articleSources']) == 1
    sync_usage(a)
    assert not a['sourceUsage']
    a['citations'] = [{'sourceId': 's', 'chunkId': 'c1', 'location': 'sections.0'}]
    sync_usage(a)
    sync_usage(a)
    assert len(a['sourceUsage']) == 1
    newer = {**source, 'snapshotId': 'v2'}
    attach(a, newer)
    assert b['articleSources'][0]['snapshotId'] == 'v1'
    assert a['articleSources'][0]['versions'] == ['v1', 'v2']
    assert attached_sources(b, [newer, {'id': 'unattached'}])[0]['snapshotId'] == 'v1'
    assert attached_sources({'id': 'empty'}, [source]) == []


def test_assessment_collects_terms_and_separates_identity_topics(monkeypatch):
    store = Store()
    monkeypatch.setattr('backend.domains.knowledge.discovery.public_addresses', lambda h: ['93.184.216.34'])
    class Fetcher:
        save_raw_html = None
        def __init__(self, *a, **kw): pass
        def fetch(self, url): return {'originalUrl': url, 'content': 'Research use permitted. Technical documentation.'}
        def discover_links(self, *a, **kw): return ['https://example.com/terms']
    monkeypatch.setattr('backend.domains.knowledge.discovery.PageFetcher', Fetcher)
    calls = []
    class Client:
        def json(self, **kw):
            calls.append(kw['name'])
            if kw['name'] == 'source_usage':
                import json
                evidence = json.loads(kw['user'])[0]
                return {'data': {'outcome': 'allowed', 'scope': 'domain', 'evidenceId': evidence['id'], 'quote': 'Research use permitted.'}}
            if kw['name'] == 'source_identity':
                return {'data': {'organization': 'Example', 'sourceType': 'technical_documentation', 'evidenceIds': ['page']}}
            return {'data': {'categories': ['công_nghệ'], 'evidenceIds': ['page']}}
    research = SimpleNamespace(safety=SimpleNamespace(check=lambda u: {'matches': []}), transport=None, fetcher=Fetcher())
    service = DiscoveryService(store, research, Client())
    monkeypatch.setattr(service, 'search', lambda q: pytest.fail('URL assessment must not search the web'))
    result = service.assess('https://example.com/')['assessment']
    assert result['outcome'] == 'review_required' and result['trustTier'] == 'B'
    assert calls == ['source_usage', 'source_identity', 'source_topics']
    assert any(e.get('purpose') == 'usage_terms' for e in result['evidence'])
    assert not store.state.get('sourceDomains')


def test_discovery_and_decisions_survive_workspace_restart(tmp_path):
    from backend.storage.workspace import Store as WorkspaceStore
    store = WorkspaceStore(tmp_path / 'workspace.sqlite3')
    with store.atomic_change():
        store.state['discoveryCandidates'] = [{'id': 'candidate', 'url': 'https://example.com/'}]
        store.state['sourceDomains'] = [{'domain': 'example.com', 'policyStatus': 'allowlist', 'trustTier': None, 'categories': ['khác']}]
    restored = WorkspaceStore(tmp_path / 'workspace.sqlite3')
    assert restored.state['discoveryCandidates'] == store.state['discoveryCandidates']
    assert effective_policy([], restored)[0]['tier'] is None


def test_multi_article_ingestion_reuses_fetch_and_preserves_versions(tmp_path):
    from backend.storage.workspace import Store as WorkspaceStore
    from backend.domains.knowledge.article_sources import ingest
    from backend.domains.knowledge.source_retrieval import snapshot
    store = WorkspaceStore(tmp_path / 'workspace.sqlite3')
    with store.atomic_change():
        store.state['articles'] = [{'id': 'a', 'status': 'draft'}, {'id': 'b', 'status': 'draft'}]
    class Research:
        domains = ['example.com']
        calls = 0
        version = 1
        def fetch(self, url, **kwargs):
            self.calls += 1
            return {'source': snapshot(dict(id='web-source', title='Example', originalUrl=url, domain='example.com',
                collection='Web', origin='web', trustTier='B', content=('Source content version %s. ' % self.version) * 10))}
    research = Research()
    user = {'username': 'owner', 'newsroomRole': 'owner'}
    body = {'url': 'https://example.com/page', 'articleIds': ['a', 'b']}
    assert all(r['outcome'] == 'attached' for r in ingest(store, research, body, user)['results'])
    assert research.calls == 1
    assert all(r['outcome'] == 'existing' for r in ingest(store, research, body, user)['results'])
    old = store.state['articles'][1]['articleSources'][0]['snapshotId']
    research.version = 2
    ingest(store, research, {**body, 'articleIds': ['a'], 'refresh': True}, user)
    assert store.state['articles'][0]['articleSources'][0]['snapshotId'] == old
    assert store.state['articles'][0]['articleSources'][0]['candidateSnapshotId'] != old
    restored = WorkspaceStore(tmp_path / 'workspace.sqlite3')
    assert restored.state['articles'][1]['articleSources'][0]['snapshotId'] == old
    assert restored.state['articles'][1]['evidenceSources'][0]['content'] == restored.state['articles'][0]['evidenceSources'][0]['content']
    assert restored.state['articles'][0]['articleSources'][0]['candidateSource']['content'] != restored.state['articles'][0]['evidenceSources'][0]['content']
