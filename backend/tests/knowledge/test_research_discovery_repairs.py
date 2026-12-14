"""Regressions for the reported coffee discovery failures; no live providers."""
import copy

import httpx
import pytest

from backend.domains.knowledge.domain_policy import domain_groups, load_policy
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_fetch import ArticleHTML
from backend.domains.knowledge.source_retrieval import retrieve
from backend.storage.workspace import Store
from backend.core.fixtures import TEMPLATE
from backend.tests.knowledge.test_research import BODY, URL, fetcher, handler
from backend.tests.knowledge.test_uc2_pipeline import Judge, doc


def test_coffee_domains_are_searched_separately_from_general_news():
    primary, expansion = domain_groups('Xu hướng tiêu dùng cà phê đặc sản của giới trẻ tại TP.HCM.', load_policy())
    assert 'sca.coffee' in primary and 'www.ncausa.org' in primary
    assert 'sj.sgu.edu.vn' in primary and 'jst.iuh.edu.vn' in primary
    assert {'vicofa.org.vn', 'wasi.org.vn'} <= set(primary)
    assert 'tuoitre.vn' not in primary and 'thanhnien.vn' not in primary
    assert 'tuoitre.vn' in expansion and 'thanhnien.vn' in expansion
    assert 'www.fda.gov' not in primary + expansion


def test_only_objectives_are_searched_when_no_budget_remains_for_followups():
    service = ResearchService('offline-key')
    calls = []
    service.search = lambda query, **kw: (calls.append((query, kw['domains'])) or
                                          {'sources': [], 'skipped': []})
    service.retrieve = lambda *args, **kw: {'coverage': 'insufficient', 'sources': [],
                                           'missingQuestions': ['coffee price', 'coffee taste']}
    result = service.search_topic('coffee research', queries=['coffee research', 'coffee price', 'coffee taste'],
                                  client=object(), max_searches=2)
    stages = [item['stage'] for item in result['trace']]
    assert stages == ['vi', 'vi']
    assert [q for q, _ in calls] == ['coffee price', 'coffee taste']
    assert result['budget']['searches'] == 2
    assert result['stopReason'] == 'search_budget_exhausted'


def test_page_requests_include_browser_compatible_headers():
    seen = []
    def capture(request):
        seen.append(request)
        return handler(request)
    fetcher(capture).fetch(URL)
    assert seen
    for request in seen:
        assert 'Mozilla/5.0' in request.headers['user-agent']
        assert 'FolioResearch/' in request.headers['user-agent']
        assert request.headers['accept-language'].startswith('vi-VN')
        assert request.headers['referer'] == f'https://{request.headers["host"]}/'


def test_article_recommendations_and_empty_lists_are_not_lost_article_content():
    parser = ArticleHTML()
    parser.feed('<html><head><title>Cà phê đặc sản</title></head><body><main>'
                '<div itemprop="articleBody"><p>' + 'Cà phê đặc sản được người trẻ quan tâm. ' * 12
                + '</p><ul><li></li></ul><ul><li data-url="/unrelated" data-title="Tin khác" '
                'data-avatar="/image"><h3>Tin nhân sự Gen Z không liên quan</h3></li></ul>'
                '</div></main></body></html>')
    result = parser.result()
    assert result['extraction']['status'] == 'extracted'
    assert 'lists_lost' not in result['extraction']['reasons']
    assert 'Tin nhân sự' not in result['content']
    assert 'Cà phê đặc sản' in result['content']


def test_block_children_inside_real_list_items_are_preserved():
    parser = ArticleHTML()
    parser.feed('<main><div itemprop="articleBody"><p>' + 'Cà phê được chọn theo giá và hương vị. ' * 8
                + '</p><ul><li><p>Giá cả phù hợp</p></li><li><p>Hương vị dễ uống</p></li></ul></div></main>')
    result = parser.result()
    assert result['extraction']['status'] == 'extracted'
    assert result['extraction']['extractedCounts']['lists'] == 2
    assert 'Giá cả phù hợp' in result['content'] and 'Hương vị dễ uống' in result['content']


def test_legacy_wrong_scope_library_does_not_crash_web_retrieval(tmp_path, monkeypatch):
    monkeypatch.setattr('backend.domains.knowledge.hybrid.retrieve',
                        lambda sources, query, *args, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    state = copy.deepcopy(TEMPLATE)
    state.update(sources=[], articles=[])
    store = Store(tmp_path / 'tenant.sqlite3', initial_state=state)
    store.newsroom_id = 'room-a'
    judge = Judge(['Pha cà phê'])
    service = ResearchService('offline-key', store=store, fetcher=fetcher(handler), client=judge)
    from types import SimpleNamespace
    service.safety = SimpleNamespace(check=lambda url: {'matches': []})
    store.state['sourceDomains'] = [{'domain': 'example.org', 'policyStatus': 'allowlist',
                                    'trustTier': 'B', 'categories': []}]
    monkeypatch.setattr('backend.domains.knowledge.discovery.DiscoveryService.discover_for_research',
        lambda self, query, **kw: {'candidates': [{'url': URL}], 'pending': [], 'assessments': [],
                                  'resultCount': 1, 'assessedCount': 0})
    legacy = doc('legacy-default', 'Cà phê được pha bằng nước nóng.')
    service.search = lambda query, **kw: {'sources': [service.fetch(URL)['source']], 'skipped': []}
    result = service.search_topic('Pha cà phê', library_sources=[legacy], max_searches=1)
    assert result['coverage'] == 'sufficient'
    assert result['sources'] and all(s['newsroomId'] == 'room-a' for s in result['sources'])
    excluded = next(t for t in result['trace'] if t['stage'] == 'library-scope')
    assert excluded['sourceIds'] == ['legacy-default']
    with pytest.raises(ValueError, match='another newsroom'):
        service.retrieve([legacy], 'cà phê', client=judge)
    assert legacy.get('newsroomId', 'default') == 'default'


def test_homepages_are_not_fetched_and_failed_pages_explain_why():
    events, fetched = [], []
    service = ResearchService('offline-key', domains=['example.org'], transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={'results': [{'url': 'https://example.org/'}, {'url': URL}]})))
    from backend.contracts.llm_contracts import ProviderError
    def fail(url):
        fetched.append(url)
        raise ProviderError('fetch_incomplete', 'Nội dung nguồn chưa đầy đủ: short_body')
    service.fetch = fail
    result = service.search('cà phê', on_page=lambda *args: events.append(args))
    assert fetched == [URL]
    assert [e['code'] for e in result['skipped']] == ['search_non_article', 'fetch_incomplete']
    assert events[0][1] == 'excluded' and 'Trang chủ' in events[0][4]
    assert events[-1][1] == 'unavailable' and events[-1][3] == 'fetch_incomplete'
    assert 'short_body' in events[-1][4]


def test_reading_an_irrelevant_page_does_not_make_it_evidence(monkeypatch):
    monkeypatch.setattr('backend.domains.knowledge.hybrid.retrieve',
                        lambda sources, query, *args, **kw: retrieve(sources, query, top_k=32, max_sources=32))
    source = doc('unrelated', 'Nhân sự Gen Z và xu hướng người trẻ tại TP.HCM.')
    service = ResearchService('offline-key', domains=['example.org'], client=Judge())
    service.search = lambda *args, **kw: {'sources': [source], 'skipped': []}
    events = []
    result = service.search_topic('Xu hướng cà phê đặc sản của người trẻ tại TP.HCM',
                                  max_searches=1, on_page=lambda *args: events.append(args))
    assert result['coverage'] == 'insufficient' and result['sources'] == []
    assert events[-1][1] == 'excluded' and events[-1][3] == 'not_selected'


def test_topic_is_context_and_only_specific_question_is_searched(monkeypatch):
    from backend.tests.knowledge.test_research_query_generation import TOPIC, QUESTION
    seen = []
    service = ResearchService('offline-key', domains=['example.org'])
    service.search = lambda query, **kwargs: (seen.append(query) or {'sources': [], 'skipped': []})
    service.search_topic(TOPIC, [QUESTION], queries=[TOPIC, QUESTION], max_searches=1)
    assert seen == [QUESTION]


def test_discovery_balances_hosts_and_uses_ojs_html_landing_pages():
    urls = ['https://one.test/one', 'https://one.test/two', 'https://one.test/three',
            'https://two.test/index.php/journal/article/download/42/1/2',
            'https://two.test/index.php/journal/article/download/42/2', 'https://three.test/one']
    service = ResearchService('offline-key', domains=['one.test', 'two.test', 'three.test'],
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'results': [{'url': u} for u in urls]})))
    result = service.search('coffee research', fetch_pages=False)
    assert [c['url'] for c in result['candidates']] == [
        urls[0], 'https://two.test/index.php/journal/article/view/42', urls[-1], urls[1], urls[2]]


def test_ojs_landing_page_is_labeled_as_abstract_and_excludes_reference_noise():
    parser = ArticleHTML()
    parser.feed('<html><head><meta name="generator" content="Open Journal Systems 3.4">'
                '<title>Nghiên cứu cà phê</title></head><body><main><h1>Nghiên cứu cà phê</h1>'
                '<section class="item abstract"><h2>Tóm tắt</h2><p>'
                + 'Khảo sát người tiêu dùng Gen Z tại TP.HCM về lựa chọn cà phê. ' * 5
                + '</p></section><section>Danh mục tài liệu khác không phải abstract</section></main></body></html>')
    result = parser.result()
    assert result['extraction']['textScope'] == 'article-abstract'
    assert result['extraction']['status'] == 'extracted'
    assert 'Khảo sát' in result['content'] and 'Danh mục tài liệu khác' not in result['content']


def test_pdf_is_reported_as_unsupported_type_not_a_charset_failure():
    from backend.contracts.llm_contracts import ProviderError
    def pdf(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(404)
        return httpx.Response(200, content=b'%PDF-1.7\xff\x00', headers={'content-type': 'application/pdf'})
    with pytest.raises(ProviderError) as error:
        fetcher(pdf).fetch(URL)
    assert error.value.code == 'fetch_type'


def test_unrelated_search_metadata_is_rejected_before_reading_any_page():
    import json
    from backend.tests.knowledge.test_research_query_generation import TOPIC, QUESTION
    rows = [{'url': 'https://example.org/coffee', 'title': 'Cà phê đặc sản của Gen Z tại TP.HCM',
             'content': 'Mô tả tìm kiếm, không phải bằng chứng.'},
            {'url': 'https://example.org/milk', 'title': 'Quyết định mua sữa trẻ em tại TP.HCM',
             'content': 'Nghiên cứu sản phẩm không liên quan.'}]
    class Client:
        def json(self, **request):
            payload = json.loads(request['user'])
            assert request['name'] == 'research_candidate_relevance'
            assert request['temperature'] == 0.1
            assert payload['questions'] == [TOPIC, QUESTION]
            assert payload['searchResults'][1]['title'] == rows[1]['title']
            return {'data': {'resultIds': ['r0']}}
    service = ResearchService('offline-key', domains=['example.org'], transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={'results': rows})))
    fetched, events = [], []
    def fetch(url):
        fetched.append(url)
        return {'source': doc('real-coffee', 'Nội dung được tải thực, không phải mô tả tìm kiếm.')}
    service.fetch = fetch
    result = service.search(QUESTION, candidate_client=Client(), questions=[TOPIC, QUESTION],
                            on_page=lambda *args: events.append(args))
    assert fetched == ['https://example.org/coffee']
    assert result['skipped'][0]['code'] == 'search_irrelevant'
    assert result['sources'][0]['content'] == 'Nội dung được tải thực, không phải mô tả tìm kiếm.'
    assert not any(e[0].endswith('/milk') and e[1] == 'opening' for e in events)


@pytest.mark.parametrize('objective_count', [2, 3, 7, 12])
def test_allowlist_collection_stops_at_target_with_twenty_url_cap(objective_count):
    requests = []
    def search(request):
        import json
        body = json.loads(request.content)
        requests.append(body)
        # Deliberately return more results than the provider was asked for.
        return httpx.Response(200, json={'results': [
            {'url': f'https://example.org/{len(requests)}/{i}'} for i in range(30)]})
    service = ResearchService('offline-key', domains=['example.org'], transport=httpx.MockTransport(search))
    fetched = []
    def fetch(url):
        fetched.append(url)
        return {'source': {'id': url, 'originalUrl': url, 'title': url, 'content': url * 20}}
    service.fetch = fetch
    result = service.search_topic('article topic', queries=['article topic', *[
        f'research objective {i}' for i in range(objective_count)]])
    assert len(requests) == 1
    assert all(r['max_results'] == 10 and r['include_domains'] == ['example.org'] for r in requests)
    assert sum(t.get('resultCount', 0) for t in result['trace']) == len(requests) * 10
    assert result['budget']['maxUrls'] == 20
    assert result['budget']['urlsFound'] == 10
    assert result['budget']['collectionTargetMet']
    assert len(fetched) == len(requests) * 5
    assert result['stopReason'] == 'search_plan_exhausted'
