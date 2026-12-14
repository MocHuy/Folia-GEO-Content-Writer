import copy
import json

import httpx

from backend.domains.knowledge.discovery import DiscoveryService
from backend.domains.knowledge.research import ResearchService
from backend.tests.knowledge.test_domain_registry_migration import MemoryStore
from backend.tests.knowledge.test_research_auto_discovery import assess


def test_two_questions_mean_two_searches_and_two_coverage_objectives(monkeypatch):
    service = ResearchService('offline', policy=[{'domain': 'example.org', 'tier': 'B', 'topics': ['general']}])
    questions = ['First specific question?', 'Second specific question?']
    searches, coverage_questions = [], []
    def search(query, **kwargs):
        searches.append((query, kwargs['max_results']))
        return {'sources': [], 'skipped': [], 'resultCount': kwargs['max_results']}
    def retrieve(sources, query, **kwargs):
        coverage_questions.extend(kwargs['questions'])
        return {'sources': [], 'coverage': 'insufficient', 'missingQuestions': kwargs['questions']}
    monkeypatch.setattr(service, 'search', search)
    monkeypatch.setattr(service, 'retrieve', retrieve)
    from types import SimpleNamespace
    offline_client = SimpleNamespace(json=lambda **request: {'data': {'queries': []}})
    result = service.search_topic('Context topic', questions,
        queries=['Context topic', *questions], client=offline_client)
    assert [q for q, _ in searches] == questions
    assert coverage_questions == questions
    assert sum(n for _, n in searches) == 15  # Reserve five URLs; the model had no useful follow-up.
    assert result['budget']['maxUrls'] == 20
    assert result['stopReason'] == 'search_plan_exhausted'
    assert sum(n for _, n in searches) <= result['budget']['maxUrls']


def test_new_domain_is_logged_approved_and_reused_before_collection_followup(monkeypatch):
    store = MemoryStore(sourceDomains=[{'domain': 'existing.test', 'policyStatus': 'allowlist', 'trustTier': 'B'}])
    order, queries = [], []
    def handler(request):
        body = json.loads(request.content)
        queries.append(body)
        url = 'https://existing.test/page' if len(queries) > 2 else 'https://new.test/page'
        if 'include_domains' in body:
            assert set(body['include_domains']) == {'existing.test', 'new.test'}
        return httpx.Response(200, json={'results': [{'url': url, 'title': 'Relevant article', 'content': 'snippet'}]})
    research = ResearchService('fake', policy=[], store=store, transport=httpx.MockTransport(handler))
    class Judge:
        def json(self, **request):
            if request['name'] == 'research_followup_queries':
                return {'data': {'queries': ['focused original question']}}
            assert request['name'] == 'research_candidate_relevance'
            return {'data': {'resultIds': [r['resultId'] for r in json.loads(request['user'])['searchResults']]}}
    def assess_page(self, url, **kwargs):
        result = assess(store, url)
        if kwargs.get('on_validated'):
            kwargs['on_validated']({'originalUrl': url, 'content': 'Actual validated content. ' * 10})
        return result
    monkeypatch.setattr(DiscoveryService, 'assess', assess_page)
    monkeypatch.setattr(research, 'stage_assessed_page', lambda url, page: order.append(('staged', url)))
    def fetch(url):
        order.append(('fetch', url))
        return {'source': {'id': url, 'origin': 'web', 'originalUrl': url,
                           'content': url + ' Actual source content. ' * 10, 'chunks': []}}
    monkeypatch.setattr(research, 'fetch', fetch)
    monkeypatch.setattr(research, 'retrieve', lambda sources, *a, **kw: {
        'sources': sources, 'coverage': 'sufficient', 'missingQuestions': []})
    events = []
    def observe(event):
        events.append(event)
        order.append((event['phase'], event.get('status')))
    result = research.search_topic('original question', client=Judge(), max_searches=3, on_event=observe,
        on_selection=lambda result, sources: order.append(('selection', len(result['sources']))))
    assert order.index(('selection', 1)) < order.index(('complete', 'complete'))
    assert len(result['sources']) == 1 and result['coverage'] == 'sufficient'
    assert 'include_domains' not in queries[0] and 'include_domains' in queries[1]
    assert order.index(('policy', 'allowed')) < order.index(('fetch', 'https://new.test/page'))
    assert ('staged', 'https://new.test/page') in order
    assert [e['scope'] for e in events if e['phase'] == 'query' and e['status'] == 'complete'] == ['free', 'allowlist']
    assert events[-1]['selectedDomains'] == 1
    assert events[-1]['timeBudgetSeconds'] == 600
    assert all(e['elapsedMs'] >= 0 and e['remainingMs'] >= 0 for e in events)
    assert not any(e['phase'] == 'expansion' for e in events)
    # Evidence coverage does not satisfy the separate five-page read target.
    assert result['queries'] == ['original question', 'focused original question']
    assert result['budget']['collectionTargetMet'] is False


def test_pending_domains_have_a_public_reason_and_dont_become_evidence(monkeypatch):
    store = MemoryStore()
    research = ResearchService('fake', policy=[], store=store, transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={'results': [{'url': 'https://new.test/page', 'title': 'Candidate'}]})))
    monkeypatch.setattr(DiscoveryService, 'assess', lambda self, url, **kw: assess(store, url, outcome='incomplete'))
    events = []
    found = DiscoveryService(store, research, None).discover_for_research('original question', on_event=events.append)
    assert not found['candidates']
    assert any(e['phase'] == 'policy' and e['status'] == 'unavailable' and e['url'] == 'https://new.test/page' for e in events)
    assert store.state.get('sourceDomains', []) == []


def test_domain_cap_emits_explicit_decision_without_overwriting_approved_domain(monkeypatch):
    monkeypatch.setattr('backend.domains.knowledge.discovery.RESEARCH_DOMAIN_LIMIT', 1)
    store = MemoryStore(sourceDomains=[{'domain': 'existing.test', 'policyStatus': 'allowlist', 'trustTier': 'B'}])
    research = ResearchService('fake', policy=[], store=store, transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={'results': [
            {'url': 'https://existing.test/page', 'title': 'Existing'},
            {'url': 'https://overflow.test/page', 'title': 'Overflow'}]})))
    events = []
    result = DiscoveryService(store, research, None).discover_for_research('original question', on_event=events.append)
    policies = {e['domain']: e for e in events if e['phase'] == 'policy'}
    assert policies['existing.test']['status'] == 'reused'
    assert policies['overflow.test']['status'] == 'excluded'
    assert policies['overflow.test']['code'] == 'domain_limit'
    assert [c['domain'] for c in result['candidates']] == ['existing.test']
    assert result['pending'][0]['code'] == 'domain_limit'


def test_runtime_keeps_live_research_events_between_progress_updates_and_persists_them(tmp_path, monkeypatch):
    from backend.core.fixtures import TEMPLATE
    from backend.storage.workspace import Store
    from backend.core.runtime import tick
    from backend.agent.events import log
    initial = copy.deepcopy(TEMPLATE)
    initial['articles'] = [initial['articles'][0]]
    initial['articles'][0].update(status='researching', engine='ai')
    store = Store(tmp_path / 'live.sqlite3', initial_state=initial)
    observed = []
    def advance(article, state, client, research, *, observe, **kwargs):
        for index in range(2):
            event = {'phase': 'query', 'status': 'complete', 'message': 'Search complete', 'query': f'query {index}'}
            log(article, 'web-search', event['message'], 'research-step', researchEvent=event)
            observe({'node': 'web-search', 'message': event['message'], 'at': 'now',
                     'researchEventEntry': article['trace'][-1]})
        observe({'node': 'research-relevance', 'message': 'Selecting evidence', 'at': 'now'})
        observed.extend(store.live_activity[article['id']]['researchEvents'])
        article['status'] = 'review'
    monkeypatch.setattr('backend.core.runtime.advance', advance)
    tick(store, object())
    assert len(observed) == 2
    reopened = Store(store.path)
    assert [e['id'] for e in reopened.state['articles'][0]['trace'] if e.get('researchEvent')] == [e['id'] for e in observed]


def test_assessed_page_reuse_is_one_time_and_still_obeys_current_policy(monkeypatch):
    from backend.tests.knowledge.test_research import fetcher, handler, URL, HOST
    service = ResearchService(fetcher=fetcher(handler))
    page = service.fetcher.fetch(URL)
    service.stage_assessed_page(URL, page)
    calls = []
    original = service.fetcher.fetch
    monkeypatch.setattr(service.fetcher, 'fetch', lambda url, **kw: calls.append(url) or original(url, **kw))
    result = service.fetch(URL)
    assert result['source']['content'] == page['content'] and calls == []
    assert URL not in service.assessed_pages
    service.fetch(URL, refresh=True)
    assert calls == [URL]
    service.stage_assessed_page(URL, page)
    service.base_policy = []
    from backend.contracts.llm_contracts import ProviderError
    import pytest
    with pytest.raises(ProviderError):
        service.fetch(URL)
