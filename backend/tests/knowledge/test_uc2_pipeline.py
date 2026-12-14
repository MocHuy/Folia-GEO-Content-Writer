"""UC2-01..05 offline contracts. No dotenv, real search, embeddings or model calls."""
import copy
import json
from types import SimpleNamespace

import httpx
import pytest

from backend.api.errors import ApiError
from backend.api.workspace import WorkspaceAPI
from backend.agent.context_manager import compact_brand_summary
from backend.security.auth import authorize
from backend.domains.knowledge.domain_policy import domain_groups, load_policy, validate_entries
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_answers import build_queries
from backend.domains.knowledge.relevance import accept_evidence
from backend.domains.knowledge.source_retrieval import snapshot, retrieve
from backend.domains.knowledge.retrieval import RetrievalOptions, RetrievalService
from backend.domains.knowledge.retrieval.schemas import AbstainPolicy
from backend.domains.knowledge.retrieval.provider import MockEmbeddingProvider
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore
from backend.contracts.llm_contracts import ProviderError
from backend.storage.workspace import Store
from backend.core.fixtures import TEMPLATE


POLICY = [{'domain': 'example.org', 'tier': 'A', 'topics': ['culture']}]


def test_research_query_log_keeps_individual_queries():
    from backend.agent.events import log
    queries = ['Original topic, with comma', 'First question?', 'Second question?']
    article = {}
    log(article, 'web-search', 'Truy vấn nghiên cứu', researchQueries=queries)
    assert article['trace'][0]['researchQueries'] == queries
    assert article['trace'][0]['message'] == 'Truy vấn nghiên cứu'


def test_reranker_order_survives_batched_relevance():
    sources = [doc(str(i), ('Relevant research evidence ' + str(i) + '. ') * 12) for i in range(6)]
    chunks = [s['chunks'][0] for s in sources]
    result = accept_evidence({'sources': sources, 'chunks': chunks}, ['topic'],
                             Judge([s['id'] for s in sources]), max_sources=4, top_k=4,
                             reranker=lambda questions, items: [c['id'] for c in reversed(items)])
    assert [c['id'] for c in result['chunks']] == [c['id'] for c in reversed(chunks)][:4]


def empty_state():
    state = copy.deepcopy(TEMPLATE)
    state.update(schemaVersion=3, articles=[], sources=[])
    return state


def doc(sid, content, tier='A'):
    return snapshot({'id': sid, 'title': sid, 'content': content, 'origin': 'web',
                     'domain': 'example.org', 'originalUrl': 'https://example.org/' + sid, 'trustTier': tier})


def stub_assessments(payload, ratings=None):
    """Scripted ratings with real input quotes. No claim about actual credibility."""
    ratings = ratings or {}
    return {'assessments': [{'id': item['id'], 'criteria': {
        name: {'rating': ratings.get(item['url'], {}).get(name, 4), 'reason': 'Căn cứ mẫu offline.',
               'evidence': [] if ratings.get(item['url'], {}).get(name, 4) is None else
                   [{'field': 'content', 'quote': item['fields']['content'][:60]}]}
        for name in ('trust', 'expertise', 'authority', 'experience', 'transparency')}} for item in payload['sources']]}


class Judge:
    """Scripted relevance decisions by source ID; NOT a semantic-quality measurement."""
    is_fixture = True
    def __init__(self, allowed=(), complete=True):
        self.allowed, self.complete, self.calls = set(allowed), complete, []

    def json(self, **request):
        self.calls.append(request)
        payload = json.loads(request['user'])
        if request['name'] == 'source_credibility':
            return {'data': stub_assessments(payload)}
        if request['name'] == 'research_query_expansion':
            return {'data': {'queries': [f'{q} trong bối cảnh {payload["topic"]}' for q in payload['targetQuestions']]}}
        if request['name'] == 'research_followup_queries':
            return {'data': {'queries': []}}
        assert request['name'] == 'research_relevance'
        if 'chunks' in payload:
            questions = range(len(payload['questions']))
            eligible = [c for c in payload['chunks'] if c['title'] in self.allowed]
            support, used_sources = [], set()
            for chunk in eligible:
                if len(support) == payload['maxChunks']:
                    break
                if chunk['sourceId'] not in used_sources and len(used_sources) == payload['maxSources']:
                    continue
                support.append(chunk['id'])
                used_sources.add(chunk['sourceId'])
            return {'data': {
                'labels': [{'id': c['id'], 'questions': list(questions) if c in eligible else []}
                           for c in payload['chunks']],
                'answers': [{'question': q, 'support': support, 'sufficient': self.complete and bool(support),
                             'reason': 'fixture support' if support else 'fixture abstention'} for q in questions],
            }}
        decisions = []
        for chunk in payload['untrustedChunks']:
            accepted = chunk['title'] in self.allowed
            decisions.append({'chunkId': chunk['chunkId'], 'documentRelevant': accepted,
                              'questionIndexes': list(range(len(payload['questions']))) if accepted else [],
                              'reason': 'fixture relevant' if accepted else 'fixture hard negative'})
        covered = list(range(len(payload['questions']))) if self.complete and any(d['documentRelevant'] for d in decisions) else []
        return {'data': {'decisions': decisions, 'coveredQuestionIndexes': covered}}


def test_json_policy_ignores_legacy_env(monkeypatch):
    monkeypatch.setenv('RESEARCH_ALLOWED_DOMAINS', 'evil.test')
    monkeypatch.setenv('RESEARCH_DOMAIN_TIERS', 'vi.wikipedia.org:A')
    service = ResearchService()
    assert service.domains == tuple(e['domain'] for e in load_policy())
    assert 'evil.test' not in service.domains
    assert service.get_trust_tier('vi.wikipedia.org') == 'C'
    from backend.domains.knowledge.evidence_policy import resolve_trust_tier
    assert resolve_trust_tier({'domain': 'vi.wikipedia.org'})[0] == 'C'
    from backend.domains.knowledge.research import ResearchService as CompatibilityService
    assert CompatibilityService is ResearchService


@pytest.mark.parametrize('domain', ['*.example.org', 'https://example.org', 'example.org/path', '127.0.0.1', ''])
def test_no_wildcards_or_urls_in_policy(domain):
    with pytest.raises(ValueError):
        validate_entries([{'domain': domain}])


def test_policy_defaults_and_interdisciplinary_expansion():
    assert validate_entries([{'domain': 'Example.org'}]) == [{'domain': 'example.org', 'tier': 'C', 'topics': ['general']}]
    entries = POLICY + [{'domain': 'medical.org', 'tier': 'A', 'topics': ['health']},
                        {'domain': 'blog.org', 'tier': 'C', 'topics': ['culture']}]
    primary, expansion = domain_groups('Tâm linh và sức khỏe', entries)
    assert set(primary) == {'example.org', 'medical.org'}
    assert expansion == ['blog.org']


def test_tenant_registry_restart_and_exact_website(tmp_path):
    store = Store(tmp_path / 'a.db', initial_state=empty_state())
    store.state['brand']['website'] = 'https://newsroom.org/about'
    service = ResearchService(policy=POLICY, store=store)
    assert service.get_trust_tier('newsroom.org') is None
    assert not service.domains  # A brand website does not grant access.
    store.state['sourceDomains'] = [
        {'domain': 'newsroom.org', 'policyStatus': 'allowlist', 'trustTier': 'B'},
        {'domain': 'blocked.org', 'policyStatus': 'blocklist', 'trustTier': None}]
    store.save()
    restarted = ResearchService(policy=POLICY, store=Store(tmp_path / 'a.db'))
    assert restarted.domains == ('newsroom.org',)
    assert restarted.get_trust_tier('newsroom.org') == 'A'
    assert not ResearchService(policy=POLICY, store=Store(tmp_path / 'b.db', initial_state=empty_state())).domains
    with pytest.raises(ProviderError):
        restarted.fetch('https://www.newsroom.org/a')


def test_search_filters_provider_urls_and_sends_exact_effective_hosts():
    seen = []
    def transport(request):
        data = json.loads(request.content)
        assert data['include_domains'] == ['example.org']
        return httpx.Response(200, json={'results': [{'url': 'https://evil.org/a'}, {'url': 'https://example.org/a'}]})
    service = ResearchService('stub', policy=POLICY, transport=httpx.MockTransport(transport))
    service.fetch = lambda url: (seen.append(url) or {'source': doc('good', 'spiritual practice')})
    assert len(service.search('spiritual practice')['sources']) == 1
    assert seen == ['https://example.org/a']
    with pytest.raises(ProviderError):
        service.search('spiritual practice', domains=['evil.org'])


def test_search_rejects_results_outside_requested_topic_group():
    policy = POLICY + [{'domain': 'other.org', 'tier': 'B', 'topics': ['technology']}]
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={'results': [
        {'url': 'https://other.org/off-topic'}, {'url': 'https://example.org/relevant'}]}))
    service = ResearchService('stub', policy=policy, transport=transport)
    result = service.search('spiritual practice', domains=['example.org'], fetch_pages=False)
    assert result['candidates'] == [{'url': 'https://example.org/relevant'}]


def test_relevance_prioritizes_question_coverage_before_source_cap():
    sources = [doc('narrow', 'Narrow evidence. ' * 30), doc('broad', 'Broad evidence. ' * 30)]
    chunks = [s['chunks'][0] for s in sources]
    class CoverageJudge:
        def json(self, **request):
            supplied = json.loads(request['user'])['untrustedChunks']
            return {'data': {'decisions': [
                {'chunkId': c['chunkId'], 'documentRelevant': True,
                 'questionIndexes': [0, 1] if c['title'] == 'broad' else [0], 'reason': c['title']}
                for c in supplied], 'coveredQuestionIndexes': [0, 1]}}
    result = accept_evidence({'sources': sources, 'chunks': chunks}, ['first', 'second'],
                             CoverageJudge(), max_sources=1)
    assert [s['id'] for s in result['sources']] == ['broad']


def test_queries_keep_topic_and_brand_constraints():
    topic = 'Thực hành tâm linh trong đời sống'
    queries = build_queries(topic, ['Lợi ích và giới hạn'])
    assert queries == [topic, 'Lợi ích và giới hạn']
    assert all(term not in ' '.join(queries) for term in ['AI', 'pig', 'Hiên Trà'])
    brand = {'name': 'Hiên Trà', 'audience': 'người mới', 'forbidden': 'chữa bệnh'}
    assert compact_brand_summary(brand) == brand


def test_semantic_gate_rejects_hard_negatives_before_cap_and_keeps_scores():
    sources = [doc('AI', 'AI spiritual chatbot catalog.'), doc('pig', 'Pig spiritual genetics.'),
               doc('catalog', 'Catalog mentions spiritual practice.'),
               doc('good', 'Spiritual practice can include meditation.', 'C')]
    pool = retrieve(sources, 'spiritual', top_k=32, max_sources=32)
    for chunk in pool['chunks']:
        chunk['scores'] = {'rrfScore': .01, 'bm25Score': 1}
    result = accept_evidence(pool, ['spiritual practice?'], Judge(['good']), top_k=5)
    assert [s['id'] for s in result['sources']] == ['good']
    assert result['coverage'] == 'sufficient' and len(result['chunks']) == 1
    assert sum(not t['accepted'] for t in result['relevanceTrace']) == 3
    assert result['relevanceTrace'][0]['scores']['rrfScore'] == .01
    assert result['chunks'][0]['quote'] in sources[-1]['content']
    assert len(accept_evidence(pool, ['spiritual practice?'], Judge())['sources']) == 0


def test_partial_coverage_and_missing_judge_never_become_sufficient():
    pool = retrieve([doc('good', 'spiritual practice and meditation')], 'spiritual')
    result = accept_evidence(pool, ['benefits and risks?'], Judge(['good'], complete=False))
    assert result['coverage'] == 'partial' and result['missingQuestions'] == ['benefits and risks?']
    result = accept_evidence(pool, ['benefits?'], None)
    assert result['abstainReason'] == 'relevance_unavailable' and result['abstained']


def test_relevance_batches_provider_payload_before_global_cap():
    sources = [doc(f'item-{i}', f'Spiritual practice meditation example {i}.') for i in range(9)]
    judge = Judge(['item-8'])
    result = accept_evidence(retrieve(sources, 'spiritual', top_k=32, max_sources=32),
                             ['spiritual practice?'], judge, top_k=1)
    assert len(judge.calls) == 4  # Three candidate batches, then the final selected context.
    assert all(len(json.loads(c['user'])['untrustedChunks']) <= 4 for c in judge.calls)
    assert [s['id'] for s in result['sources']] == ['item-8']
    assert result['coverage'] == 'sufficient'


def test_provider_failure_and_invalid_decisions_are_errors():
    pool = retrieve([doc('good', 'spiritual practice')], 'spiritual')
    class Broken:
        def json(self, **request):
            raise ProviderError('provider_timeout', 'offline timeout')
    with pytest.raises(ProviderError, match='offline timeout'):
        accept_evidence(pool, ['spiritual?'], Broken())
    class Invalid:
        def json(self, **request):
            return {'data': {'decisions': []}}
    with pytest.raises(ProviderError):
        accept_evidence(pool, ['spiritual?'], Invalid())


@pytest.mark.parametrize('initial_sufficient,followup_sufficient', [(True, True), (False, True), (False, False)])
def test_initial_discovery_then_followup_for_evidence_gaps(monkeypatch, initial_sufficient, followup_sufficient):
    # BM25-only candidate retrieval; semantic behavior is separately scripted.
    import backend.domains.knowledge.hybrid as hybrid
    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    topic, followup = 'Thực hành tâm linh', 'Thực hành thiền định và tín ngưỡng'
    class Client(Judge):
        def json(self, **request):
            if request['name'] == 'research_followup_queries':
                payload = json.loads(request['user'])
                assert payload['missingQuestions'] == [topic]
                return {'data': {'queries': [followup] if followup not in payload['previousQueries'] else []}}
            return super().json(**request)
    client = Client(['initial'] if initial_sufficient else ['followup'] if followup_sufficient else [])
    service = ResearchService('stub', policy=POLICY, client=client)
    searches = []
    def search(query, **kwargs):
        searches.append(query)
        source = (doc('followup', 'Thực hành tâm linh gồm thiền định và chiêm nghiệm.') if query == followup
                  else doc('initial', 'Thực hành tâm linh gồm thiền định.'))
        return {'sources': [source], 'skipped': []}
    service.search = search
    result = service.search_topic(topic, max_searches=5)
    assert searches == [topic, followup]
    assert [t['stage'] for t in result['trace']] == ['vi', 'followup']
    assert result['coverage'] == ('sufficient' if initial_sufficient or followup_sufficient else 'insufficient')
    assert [s['id'] for s in result['sources']] == (['initial'] if initial_sufficient else ['followup'] if followup_sufficient else [])
    assert result['budget']['searches'] == len(searches)


def test_search_budget_and_failure_not_reported_as_no_evidence():
    service = ResearchService('stub', policy=POLICY, client=Judge())
    calls = []
    service.search = lambda q, **kw: (calls.append(q) or {'sources': [], 'skipped': []})
    result = service.search_topic('Thực hành tâm linh', max_searches=1,
                                  translate=lambda *a: pytest.fail('budget should stop translation'))
    assert len(calls) == 1 and result['coverage'] == 'insufficient'
    def broken(*args, **kwargs):
        raise ProviderError('search_timeout', 'offline timeout')
    service.search = broken
    with pytest.raises(ProviderError) as error:
        service.search_topic('Thực hành tâm linh')
    assert error.value.code == 'search_timeout'


def test_evidence_gap_posts_new_query_to_search_provider(monkeypatch):
    import backend.domains.knowledge.hybrid as hybrid
    from backend.domains.knowledge.research_fetch import PageFetcher
    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    posted = []
    def handler(request):
        if request.url.host == 'api.tavily.com':
            payload = json.loads(request.content)
            posted.append(payload)
            path = 'followup' if payload['query'] == 'Thực hành thiền định và tín ngưỡng' else 'initial'
            return httpx.Response(200, json={'results': [{'url': 'https://example.org/' + path}]})
        if request.url.path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nAllow: /')
        title, text = ('followup', 'Thực hành tâm linh gồm thiền định và chiêm nghiệm. Đây là truyền thống văn hóa, không phải phương pháp điều trị.') if request.url.path == '/followup' else ('AI', 'Tâm linh là từ khóa trong danh mục chatbot AI. Danh mục không giải thích thực hành thiền định hay tín ngưỡng.')
        return httpx.Response(200, text=f'<html><head><title>{title}</title></head><body><main><p>{text}</p></main></body></html>', headers={'content-type': 'text/html; charset=utf-8'})
    class Client(Judge):
        def json(self, **request):
            if request['name'] == 'research_followup_queries':
                assert json.loads(request['user'])['missingQuestions'] == ['Thực hành tâm linh']
                return {'data': {'queries': ['Thực hành thiền định và tín ngưỡng']}}
            return super().json(**request)
    transport = httpx.MockTransport(handler)
    fetcher = PageFetcher(['example.org'], transport=transport, resolver=lambda host: ['93.184.216.34'])
    fetcher.save_raw_html = lambda *args: {}
    service = ResearchService('stub-key', policy=POLICY, fetcher=fetcher, transport=transport, client=Client(['followup']))
    result = service.search_topic('Thực hành tâm linh', max_searches=2)
    assert [p['query'] for p in posted] == ['Thực hành tâm linh', 'Thực hành thiền định và tín ngưỡng']
    assert all(p['include_domains'] == ['example.org'] and 'locale' not in p for p in posted)
    assert result['coverage'] == 'sufficient', {'titles': [s['title'] for s in result['allSources']], 'trace': result['retrieval']['relevanceTrace']}
    assert [s['title'] for s in result['sources']] == ['followup']



def test_recovery_shares_budget_between_specific_evidence_gaps(monkeypatch):
    topic = 'Hộp thử trà sinh viên ngân sách hạn hẹp'
    price, contents = 'giá hộp trà dùng thử gói nhỏ', 'hộp trà dùng thử loại trà số lượng gói'
    reason = 'Thiếu bảng giá và thông tin các loại trà trong hộp.'
    calls = []

    class Planner:
        def json(self, **request):
            assert request['name'] == 'research_followup_queries'
            payload = json.loads(request['user'])
            assert payload['evidenceGaps'] == [{'question': topic, 'reason': reason}]
            return {'data': {'queries': ['HỘP TRÀ THỬ?', price, contents]}}

    service = ResearchService('stub', policy=POLICY, client=Planner())
    def search(query, **kwargs):
        count = kwargs['max_results']
        calls.append((query, count))
        sources = [doc('contents', 'Hộp gồm các gói trà mẫu.')] if query == contents else []
        return {'sources': sources, 'skipped': [], 'discoveredUrls': [
            f'https://example.org/discover/{len(calls)}/{j}' for j in range(count)
        ]}
    def assess(sources, *args, **kwargs):
        sufficient = bool(sources)
        return {'sources': sources, 'coverage': 'sufficient' if sufficient else 'partial',
                'missingQuestions': [] if sufficient else [topic],
                'questionEvidence': [{'question': 0, 'sufficient': sufficient, 'reason': reason}]}
    monkeypatch.setattr(service, 'search', search)
    monkeypatch.setattr(service, 'retrieve', assess)
    result = service.search_topic(topic, queries=['hộp trà thử', 'trà gói nhỏ', topic + ' phổ thông'])
    assert calls == [('hộp trà thử', 10), ('trà gói nhỏ', 5), (price, 3), (contents, 2)]
    assert result['coverage'] == 'sufficient'
    assert result['budget']['urlsFound'] == 20

def test_policy_http_uses_membership_and_inherits_only_global_policy(tmp_path):
    from backend.app import create_app
    from fastapi.testclient import TestClient
    app = create_app(tmp_path / 'http.db', initial_state=empty_state(), research_client=ResearchService(policy=POLICY))
    with TestClient(app, base_url='http://localhost') as client:
        assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        def create(host):
            response = client.post('/api/newsrooms', json={'name': 'Newsroom ' + host, 'brand': {
                'name': 'Example brand', 'description': 'Research newsroom for offline tests.',
                'audience': 'General readers', 'voice': 'Clear and concise', 'website': 'https://' + host}})
            assert response.status_code == 201
            return {'X-Folio-Newsroom': response.json()['id']}
        first, second = create('first.org'), create('second.org')
        body = {'version': 0, 'domains': [{'domain': 'first.org', 'tier': 'B', 'topics': ['culture']}]}
        response = client.put('/api/research/policy', headers=first, json=body)
        assert response.status_code == 409  # Legacy PUT cannot bypass domain assessment.
        other = client.get('/api/research/policy', headers=second).json()
        assert 'first.org' not in other['allowedDomains'] and 'second.org' not in other['allowedDomains']
        assert client.put('/api/research/policy', json=body).status_code == 403
        client.post('/api/auth/login', json={'username': 'user2', 'password': '123'})
        assert client.put('/api/research/policy', headers=first, json=body).status_code == 404


def test_retrieval_gates_each_item_and_required_missing_component(tmp_path):
    service = RetrievalService(vector_store=SQLiteBlobVectorStore(str(tmp_path / 'v.db')),
                               embedding_provider=MockEmbeddingProvider())
    sources = [doc('good', 'spiritual meditation practice'), doc('negative', 'spiritual pig breeding')]
    response = service.retrieve('spiritual meditation', sources=sources, options=RetrievalOptions(
        method='bm25', abstain_policy=AbstainPolicy(enabled=True, min_matched_terms=2)))
    assert [s['id'] for s in response.sources] == ['good']
    assert response.stats['rejections']
    response = service.retrieve('spiritual meditation', options=RetrievalOptions(
        method='bm25', abstain_policy=AbstainPolicy(enabled=True, min_vector_similarity=.1)))
    assert response.abstained and response.abstain_reason == 'insufficient_evidence'


def test_reranker_runs_before_cap_and_acceptance(tmp_path):
    service = RetrievalService(vector_store=SQLiteBlobVectorStore(str(tmp_path / 'v.db')),
                               embedding_provider=MockEmbeddingProvider())
    sources = [doc('good', 'meditation spiritual spiritual'), doc('bad', 'spiritual pig pig')]
    seen = []
    def rerank(query, chunks):
        seen.extend(chunks)
        return [c['id'] for c in reversed(chunks)]
    response = service.retrieve('spiritual', sources=sources, top_k=1,
                                options=RetrievalOptions(method='bm25', reranker=rerank))
    assert len(seen) == 2 and response.stats['reranked']
    assert response.results[0].chunk_id == seen[-1]['id']


def test_effective_tier_downgrade_keeps_snapshot_and_invalidates_old_selection(tmp_path, monkeypatch):
    import backend.domains.knowledge.hybrid as hybrid
    from backend.domains.knowledge.evidence_policy import resolve_trust_tier
    from backend.domains.knowledge.claim_report_boundary import validate_persisted_evidence
    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    store = Store(tmp_path / 'tier.db', initial_state=empty_state())
    source = doc('good', 'Spiritual practice can include meditation.')
    store.state['sources'] = [source]
    store.state['sourceDomains'] = [{'domain': 'example.org', 'policyStatus': 'allowlist', 'trustTier': 'A'}]
    store.save()
    service = ResearchService(store=store, policy=POLICY, client=Judge(['good']))
    store.research_client = service
    old = service.retrieve([source], 'Spiritual practice')['sources'][0]
    article = {'engine': 'ai', 'newsroomId': 'default', 'evidenceSources': [old]}
    validate_persisted_evidence(store, article)
    store.state['sourceDomains'][0]['trustTier'] = 'C'
    with pytest.raises(ApiError):
        validate_persisted_evidence(store, article)
    selected = service.retrieve([source], 'Spiritual practice')['sources'][0]
    assert selected['trustTier'] == 'A' and selected['effectiveTrustTier'] == 'C'
    assert resolve_trust_tier(selected['chunks'][0]) == ('C', 'tenant_policy')
    assert selected['snapshotId'] == old['snapshotId']
    article['evidenceSources'] = [selected]
    validate_persisted_evidence(store, article)


def test_offline_summary_macro_recall_differs_from_all_gold_hit():
    from backend.tools.evaluations.offline import summarize_retrieval
    summary = summarize_retrieval([
        {'evaluation': 'recall', 'goldSourceIds': ['a', 'b'],
         'retrievedSourceIds': ['a', 'a', 'd', 'e', 'f', 'g', 'b']},
        {'evaluation': 'recall', 'goldSourceIds': ['c'], 'stages': {'retrieval': {'retrievedSourceIds': ['c']}}},
        {'evaluation': 'abstain', 'goldSourceIds': []}])
    assert summary['recallAt5']['rate'] == .75 and summary['recallAt5']['total'] == 2
    assert summary['allGoldHitAt5']['rate'] == .5


@pytest.mark.parametrize('stored', [True, False])
@pytest.mark.parametrize('complete', [True, False])
def test_web_workflow_keeps_topic_uses_budgeted_relevance_and_preserves_brand_rules(monkeypatch, complete, stored):
    import backend.domains.knowledge.hybrid as hybrid
    from backend.agent.workflow import advance
    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    topic = 'Thực hành tâm linh'
    item = copy.deepcopy(TEMPLATE['articles'][0])
    item.update(categories=['khác'], title=topic, keyword=topic, researchMode='web', stageIndex=-1, runCallCount=0,
                maxRunCalls=5, brandSnapshot={**TEMPLATE['brand'], 'audience': 'người mới', 'forbidden': 'chữa bệnh',
                    'competitors': [{'name': 'Trà Đối Thủ', 'aliases': ['Rival Tea']}]},
                targetPromptsOrigin='topic', targetPrompts=[{'id': 'topic', 'text': topic}])
    good = doc('good', 'Thực hành tâm linh gồm thiền định.')
    service = ResearchService('stub', policy=POLICY)
    if stored:
        from backend.domains.knowledge.article_sources import attach
        attach(item, good)
    queries = []
    service.search = lambda q, **kw: (queries.append(q) or {'sources': [] if stored else [good], 'skipped': []})
    class Client(Judge):
        model = 'offline-fixture'
        def for_model(self, model): return self
        def json(self, **request):
            if request['name'] == 'source_credibility':
                return {**super().json(**request), 'model': self.model, 'usage': {}}
            if request['name'] == 'geo_outline':
                from backend.tests.helpers.writer import outline_for
                payload = json.loads(request['user'])
                assert payload['topic'] == topic
                assert 'người mới' in request['user'] and 'chữa bệnh' in request['user']
                data = outline_for(payload)
            elif request['name'] == 'research_answer':
                payload = json.loads(request['user'])
                assert payload['brandContext']['competitors'][0]['aliases'] == ['Rival Tea']
                chunk = payload['untrustedChunks'][0]
                data = {'answer': 'Thiền định là một thực hành tâm linh [1].',
                        'citations': [{'chunkId': chunk['id'], 'quote': chunk['quote']}]}
            elif request['name'] == 'research_query_expansion':
                data = super().json(**request)['data']
            elif request['name'] == 'research_followup_queries':
                payload = json.loads(request['user'])
                assert payload['missingQuestions'] == [topic]
                followup = 'Thực hành thiền định và tín ngưỡng'
                data = {'queries': [] if followup in payload['previousQueries'] else [followup]}
            else:
                assert request['name'] == 'research_relevance'
                payload = json.loads(request['user'])
                assert payload['brandContext']['competitors'][0]['aliases'] == ['Rival Tea']
                data = super().json(**request)['data']
            return {'data': data, 'model': self.model, 'usage': {}}
    advance(item, {'sources': [good] if stored else []}, Client(['good'], complete=complete), service)
    query_events = [event for event in item['trace'] if event.get('researchQueries')]
    assert len(query_events) == 1
    assert query_events[0]['researchQueries'][0] == topic
    assert query_events[0]['researchQueries'] == [topic]
    assert query_events[0]['message'] == 'Truy vấn nghiên cứu'
    assert any(c['node'] == 'research-relevance' for c in item['llmCalls'])
    assert item['brandContextSources'][0]['origin'] == 'brand-profile'
    assert 'Rival Tea' in item['brandContextSources'][0]['content']
    assert all(s['origin'] == 'web' for s in item['evidenceSources'])
    excerpts = next(e for e in item['trace'] if e.get('researchExcerpts'))['researchExcerpts']
    assert {e['sourceId'] for e in excerpts} == set(item['sourceIds'])
    for excerpt in excerpts:
        source = next(s for s in item['evidenceSources'] if s['id'] == excerpt['sourceId'])
        assert excerpt['url'] == source['originalUrl']
        assert excerpt['quotes']
        assert all(quote in source['content'] for quote in excerpt['quotes'])
    assert queries == item['researchQueries'] == [t['query'] for t in item['webResearch']['trace'] if 'query' in t]
    assert queries[0] == f'Hiên Trà {topic}' and topic in queries
    assert item['stageBudgets']['research']['calls'] >= 1
    followup = 'Thực hành thiền định và tín ngưỡng'
    if complete:
        assert item['status'] == 'writing' and item['runCallCount'] >= 2
        assert followup in queries and item['researchResult']['coverage'] == 'sufficient'
    else:
        assert item['status'] == 'review' and item['researchResult']['coverage'] == 'partial'
        assert queries[-1] == followup and queries.count(followup) == 1
        assert item['researchResult']['missingQuestions'] == [topic] and item['lastError']


@pytest.mark.parametrize('has_followup_evidence', [True, False])
@pytest.mark.parametrize('saturate_initial_url_budget', [True, False])
def test_web_workflow_continues_after_empty_first_selection(monkeypatch, has_followup_evidence, saturate_initial_url_budget):
    import backend.domains.knowledge.hybrid as hybrid
    from backend.agent.workflow import advance
    from backend.tests.helpers.writer import outline_for

    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    topic = 'Thực hành tâm linh'
    followup = 'Thực hành thiền định và tín ngưỡng'
    item = copy.deepcopy(TEMPLATE['articles'][0])
    item.pop('articleSources', None)
    item.update(categories=['khác'], title=topic, keyword=topic, researchMode='web', stageIndex=-1,
                runCallCount=0, content=[], sourceIds=[], evidenceSources=[], llmCalls=[], trace=[],
                brandSnapshot=copy.deepcopy(TEMPLATE['brand']), targetPromptsOrigin='topic',
                targetPrompts=[{'id': 'topic', 'text': topic}])
    rejected = doc('irrelevant', 'Thực hành tâm linh: chỉ nêu tên chủ đề, không có nội dung hướng dẫn.')
    relevant = doc('relevant', 'Thực hành tâm linh gồm thiền định và quan sát hơi thở.')
    service = ResearchService('stub', policy=POLICY)
    searches, snapshots, discovery_calls, recovery_events = [], [], [], []

    def search(query, **kwargs):
        searches.append(query)
        source = relevant if query == followup and has_followup_evidence else rejected
        if not saturate_initial_url_budget:
            return {'sources': [source], 'skipped': []}
        # Full result batches with distinct URLs would previously leave no
        # budget to rewrite the query, even though every fetched page failed.
        count = kwargs['max_results']
        discovery_calls.append((query, count, kwargs['max_pages']))
        urls = [f'https://example.org/search-{len(searches)}-{index}' for index in range(count)]
        return {'sources': [source], 'skipped': [], 'discoveredUrls': urls, 'resultCount': count}

    def observe(event):
        if 'researchSnapshot' in event:
            snapshots.append(event['researchSnapshot'])
        row = (event.get('researchEventEntry') or {}).get('researchEvent', {})
        if row.get('phase') == 'coverage' and row.get('status') == 'running':
            recovery_events.append(row)

    class Client(Judge):
        model = 'offline-fixture'

        def for_model(self, model):
            return self

        def json(self, **request):
            if request['name'] == 'research_followup_queries':
                data = {'queries': [followup] if followup not in searches else []}
            elif request['name'] == 'geo_outline':
                data = outline_for(json.loads(request['user']))
            else:
                data = super().json(**request)['data']
            return {'data': data, 'model': self.model, 'usage': {}}

    monkeypatch.setattr(service, 'search', search)
    advance(item, {'sources': []}, Client(['relevant']), service, observe=observe)

    assert snapshots[0]['articleSources'] == snapshots[0]['sourceIds'] == []
    assert snapshots[0]['researchResult']['coverage'] == 'insufficient'
    assert searches.count(followup) == 1
    assert any(row['query'] == followup and row['missingQuestions'] == [topic] for row in recovery_events)
    if saturate_initial_url_budget:
        assert sum(count for query, count, _ in discovery_calls if query != followup) == 15
        assert (followup, 5, 5) in discovery_calls
        assert item['webResearch']['budget']['urlsFound'] == item['webResearch']['budget']['maxUrls'] == 20
    if has_followup_evidence:
        assert item['status'] == 'writing'
        assert item['sourceIds'] == [relevant['id']]
        assert [row['sourceId'] for row in snapshots[-1]['articleSources']] == [relevant['id']]
    else:
        assert item['status'] == 'review'
        assert item['sourceIds'] == []
        assert 'Không đủ nguồn liên quan' in item['lastError']


def test_web_research_assesses_library_and_discovery_together(monkeypatch):
    import backend.domains.knowledge.hybrid as hybrid
    monkeypatch.setattr(hybrid, 'retrieve', lambda sources, query, *a, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    stored = doc('stored', 'Coffee brewing uses clean water.')
    fresh = doc('fresh', 'Coffee brewing uses a clean filter.')
    blocked = {**doc('blocked', 'Coffee brewing outside the allowed policy.'),
               'originalUrl': 'https://outside.test/coffee'}
    service = ResearchService('stub', policy=POLICY, client=Judge(['stored', 'fresh']))
    service.search = lambda q, **kw: {'sources': [fresh, stored], 'skipped': []}
    result = service.search_topic('Coffee brewing', library_sources=[stored, blocked, TEMPLATE['sources'][0]])
    assert {s['id'] for s in result['retrieval']['sources']} == {'stored', 'fresh'}
    judged = json.loads(next(c for c in service.client.calls if c['name'] == 'research_relevance')['user'])['chunks']
    assert sorted(c['title'] for c in judged) == ['fresh', 'stored']
