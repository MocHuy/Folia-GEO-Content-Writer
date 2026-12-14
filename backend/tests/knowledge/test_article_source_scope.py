"""Article isolation, brand sharing and newspaper extraction, entirely offline."""
import copy

import pytest

from backend.api.errors import ApiError
from backend.app import create_app
from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.article_sources import attach, sources_for_article, ingest
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.research_fetch import ArticleHTML
from backend.domains.knowledge.source_management import SourceManagement
from backend.domains.knowledge.source_retrieval import snapshot
from backend.domains.knowledge.source_scope import shared_brand_sources, article_source_count
from backend.tests.knowledge.test_research import fetcher, handler, approve_fixture_domain, URL

LEAD = {'username': 'lead', 'role': 'owner', 'newsroomRole': 'owner'}


def page(key, host='example.org'):
    return snapshot(dict(id=key, origin='web', title=key, originalUrl=f'https://{host}/{key}',
                         domain=host, content=(key + ' evidence from the full article. ') * 20))


def state():
    result = copy.deepcopy(TEMPLATE)
    result.update(sources=[], articles=[dict(id=k, title='Article ' + k, status='draft',
                  content=[], claims=[], trace=[], contentVersion=0) for k in ('a', 'b')])
    result['brand']['website'] = 'https://brand.example/'
    return result


def test_external_orphans_are_hidden_and_cannot_leak_between_articles(tmp_path):
    initial = state()
    own, orphan, brand = page('own'), page('orphan'), page('brand', 'brand.example')
    initial['sources'] = [own, orphan, brand]
    attach(initial['articles'][0], own)
    app = create_app(tmp_path / 'scope.db', initial_state=initial)
    store = app.state.store
    a, b = store.state['articles']
    assert {s['id'] for s in sources_for_article(a, store.state)} == {'own', 'brand'}
    assert {s['id'] for s in sources_for_article(b, store.state)} == {'brand'}
    assert {s['id'] for s in shared_brand_sources(store.state)} == {'brand'}
    workspace = app.state.api_handlers.dispatch('workspace', 'GET', {})
    assert {s['id'] for s in workspace['sources']} == {'brand'}
    assert workspace['sourceMembershipCount'] == len(SourceManagement(store).listing()['urls']) == 1
    attach(b, own)
    assert article_source_count(store.state) == 2
    # Historical snapshots remain available for audit after removing the shared UI.
    assert store.source_repo.get_snapshot(orphan['snapshotId'])


def test_fetch_requires_article_and_attaches_only_to_that_article(tmp_path):
    research = ResearchService(fetcher=fetcher(handler))
    app = create_app(tmp_path / 'scope.db', initial_state=state(), research_client=research)
    approve_fixture_domain(app, research)
    api = app.state.api_handlers
    with pytest.raises(ApiError) as error:
        api.dispatch('research/fetch', 'POST', {'url': URL}, LEAD)
    assert error.value.status == 400
    result = api.dispatch('research/fetch', 'POST', {'url': URL, 'articleId': 'a'}, LEAD)
    assert len(result['source']['content']) > 300
    assert len(SourceManagement(app.state.store).listing()['urls']) == 1
    assert sources_for_article(app.state.store.state['articles'][1], app.state.store.state) == []


def test_search_persists_only_selected_sources_in_the_target_article(tmp_path, monkeypatch):
    research = ResearchService(fetcher=fetcher(handler))
    app = create_app(tmp_path / 'scope.db', initial_state=state(), research_client=research)
    approve_fixture_domain(app, research)
    chosen, rejected = page('chosen'), page('rejected')
    monkeypatch.setattr(research, 'search_topic', lambda query, **kwargs: {'sources': [chosen], 'allSources': [chosen, rejected]})
    app.state.api_handlers.dispatch('research/search', 'POST', {'query': 'coffee', 'articleId': 'a'}, LEAD)
    assert {s['id'] for s in app.state.store.state['sources']} == {'chosen'}
    assert {s['id'] for s in sources_for_article(app.state.store.state['articles'][0], app.state.store.state)} == {'chosen'}


def test_search_cannot_reattach_source_removed_during_search(tmp_path, monkeypatch):
    research = ResearchService(fetcher=fetcher(handler))
    initial = state()
    source = page('chosen')
    attach(initial['articles'][0], source)
    app = create_app(tmp_path / 'scope.db', initial_state=initial, research_client=research)
    service = SourceManagement(app.state.store)

    def search(query, *, source_filter):
        assert source_filter(source)
        [row] = service.listing()['urls']
        service.mutate_member(dict(articleId='a', membershipId=row['id'], token=row['token'], action='remove'), LEAD)
        return {'sources': [source]}

    monkeypatch.setattr(research, 'search_topic', search)
    result = app.state.api_handlers.dispatch('research/search', 'POST', {'query': 'coffee', 'articleId': 'a'}, LEAD)
    assert not result['sources']
    assert not service.listing()['urls']
    assert not sources_for_article(app.state.store.state['articles'][0], app.state.store.state)


def test_brand_checkbox_cannot_make_external_url_shared(tmp_path):
    app = create_app(tmp_path / 'scope.db', initial_state=state())
    with pytest.raises(ApiError, match='website'):
        ingest(app.state.store, None, {'articleIds': ['a'], 'url': URL, 'sourceKind': 'brand_material'}, LEAD)


def test_vietnamnet_maincontent_wins_over_embedded_related_article():
    paragraphs = [f'Paragraph {i}: ' + 'Full original reporting and interview details. ' * 12 for i in range(9)]
    parser = ArticleHTML()
    parser.feed('<html><body><nav>Menu</nav><div class="maincontent main-content" id="maincontent">'
                + ''.join('<p>' + p + '</p>' for p in paragraphs)
                + '<article data-vnnembedtype="article"><a>Unrelated teaser</a></article></div></body></html>')
    parser.close()
    result = parser.result()
    assert all(p.strip() in result['content'] for p in paragraphs)
    assert 'Unrelated teaser' not in result['content']
    assert 'Menu' not in result['content']
    assert result['extraction']['status'] == 'extracted'


def test_tiny_teaser_inside_large_page_is_incomplete():
    parser = ArticleHTML()
    parser.feed('<body>' + '<p>Page chrome with unrelated navigation text.</p>' * 200
                + '<article>' + 'Teaser with a few words. ' * 6 + '</article></body>')
    parser.close()
    assert 'suspected_teaser' in parser.result()['extraction']['reasons']


def test_brand_collection_is_limited_to_ten_pages(tmp_path):
    from types import SimpleNamespace
    from backend.domains.knowledge.website_collection import collect_website
    from backend.storage.workspace import Store
    store = Store(tmp_path / 'brand.db', initial_state=state())
    fetched = []
    def fetch(url):
        fetched.append(url)
        return {'source': page(str(len(fetched)), 'brand.example')}
    research = SimpleNamespace(domains=('brand.example',), fetch=fetch,
        fetcher=SimpleNamespace(discover_links=lambda *args, **kwargs: [f'https://brand.example/{i}' for i in range(25)]))
    result = collect_website(store, research)
    assert len(fetched) == len(result['sources']) == 10
    assert result['limited']
    assert all(s['sourceKind'] == 'brand_material' for s in result['sources'])


def test_old_teaser_snapshot_is_visible_but_excluded_from_future_retrieval(tmp_path):
    from backend.domains.knowledge.source_retrieval import retrievable_sources
    from backend.storage.workspace import Store
    initial = state()
    teaser = snapshot(dict(id='teaser', origin='web', title='Teaser', originalUrl=URL,
        domain='example.org', content='Short related article preview. ' * 5,
        extraction={'status': 'extracted', 'textRatio': 0.021, 'warnings': ['low_text_ratio']}))
    initial['sources'] = [teaser]
    attach(initial['articles'][0], teaser)
    store = Store(tmp_path / 'old.db', initial_state=initial)
    assert retrievable_sources([teaser]) == []
    assert SourceManagement(store).listing()['urls'][0]['contentStatus'] == 'needs_refresh'
    assert store.source_repo.get_snapshot(teaser['snapshotId'])


def test_only_brand_website_can_be_fetched_without_article(tmp_path):
    research = ResearchService(fetcher=fetcher(handler))
    initial = state()
    initial['brand']['website'] = 'https://example.org/'
    app = create_app(tmp_path / 'brand-api.db', initial_state=initial, research_client=research)
    approve_fixture_domain(app, research)
    api = app.state.api_handlers
    with pytest.raises(ApiError, match='website'):
        api.dispatch('research/fetch', 'POST', {'url': 'https://outside.example/page', 'sourceKind': 'brand_material'}, LEAD)
    source = api.dispatch('research/fetch', 'POST', {'url': URL, 'sourceKind': 'brand_material'}, LEAD)['source']
    assert source['sourceKind'] == 'brand_material'
    assert api.dispatch('workspace', 'GET', {})['sources'][0]['id'] == source['id']


def test_mcp_search_is_article_bound_or_brand_only(tmp_path):
    from backend.mcp_gateway.boundary import Boundary, Principal
    initial = state()
    own, orphan, brand = page('own'), page('orphan'), page('brand', 'brand.example')
    initial['sources'] = [own, orphan, brand]
    attach(initial['articles'][0], own)
    app = create_app(tmp_path / 'mcp-scope.db', initial_state=initial)
    principal = Principal('lead', 'default', 'offline-test', frozenset({'read'}))
    boundary = Boundary(app.state, principal, lambda: {**LEAD, 'newsroomId': 'default'})
    result = boundary.invoke('kb_search', {'query': 'evidence'}, 'brand-only')
    assert result['ok'], result
    assert {s['id'] for s in result['data']['sources']} == {'brand'}
    result = boundary.invoke('kb_search', {'query': 'evidence', 'articleId': 'a'}, 'article-a')
    assert result['ok'], result
    assert {s['id'] for s in result['data']['sources']} == {'own', 'brand'}
    result = boundary.invoke('kb_search', {'query': 'evidence', 'articleId': 'b'}, 'article-b')
    assert result['ok'], result
    assert {s['id'] for s in result['data']['sources']} == {'brand'}


def test_visibility_uses_cited_article_snapshot_and_brand_material(tmp_path):
    initial = state()
    own, orphan, brand = page('own'), page('orphan'), page('brand', 'brand.example')
    initial['sources'] = [own, orphan, brand]
    attach(initial['articles'][0], own)
    app = create_app(tmp_path / 'visibility-scope.db', initial_state=initial)
    revision = {'id': 'a', 'citations': [{'sourceId': own['id'], 'chunkId': own['chunks'][0]['id']}]}
    with app.state.store.connect() as db:
        baseline = app.state.visibility_jobs.base_corpus(db, revision)
        assert {s['id'] for s in baseline} == {'own', 'brand'}
        assert {s['id'] for s in app.state.visibility_jobs.base_corpus(db)} == {'brand'}


@pytest.mark.parametrize('extra', [False, True])
def test_recheck_keeps_six_citation_sources_and_appends_manual_sources(tmp_path, extra):
    from fastapi.testclient import TestClient
    from backend.tools.demos.n4_demo import FixtureClient, run_demo
    from backend.domains.editorial.validators import validate_article

    app = create_app(tmp_path / 'recheck.db', FixtureClient(), tick_seconds=100)
    article = run_demo()
    sources = [page(f'source-{i}') for i in range(6)]
    article.update(id='pinned', engine='ai', model='fixture', status='review',
                   evidenceSources=sources, sourceIds=[s['id'] for s in sources], citations=[])
    article['content'][0]['paragraphs'] = []
    for i, source in enumerate(sources):
        article['content'][0]['paragraphs'].append(f'Bằng chứng của nguồn này. [{i + 1}]')
        article['citations'].append(dict(sourceId=source['id'], chunkId=source['chunks'][0]['id'],
                                         location=f'content.0.paragraphs.{i}'))
    before = copy.deepcopy(article)
    if extra:
        attached = copy.deepcopy(article)
        attach(attached, page('manual'))
        article['articleSources'] = attached['articleSources']
    app.state.store.state['articles'].append(article)
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    response = client.post('/api/articles/pinned/recheck')
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['sourceIds'] == before['sourceIds'] + (['manual'] if extra else [])
    assert result['evidenceSources'][:6] == before['evidenceSources']
    assert len(result['evidenceSources']) == 6 + int(extra)
    assert result['content'] == before['content'] and result['citations'] == before['citations']
    assert not [i for i in validate_article(result)['issues'] if i['rule_id'] == 'compliance-citation']


@pytest.mark.parametrize('action', ['edit', 'recheck'])
def test_edit_or_recheck_keeps_existing_citation_but_excludes_removed_evidence(tmp_path, action):
    from fastapi.testclient import TestClient
    from backend.tools.demos.n4_demo import FixtureClient, run_demo
    from backend.agent.content import digest

    app = create_app(tmp_path / 'recheck-removed.db', FixtureClient(), tick_seconds=100)
    article = run_demo()
    first, second = page('first'), page('second')
    article.update(id='pinned', engine='ai', model='fixture', status='review', sourceIds=['first', 'second'],
                   evidenceSources=[first, second], citations=[])
    citation = dict(sourceId='first', chunkId=first['chunks'][0]['id'], location='content.0.paragraphs.0')
    article['citations'].append(citation)
    article['content'][0]['paragraphs'][0] = 'Đoạn văn có trích dẫn. [1]'
    app.state.store.state['articles'].append(article)
    service = SourceManagement(app.state.store)
    row = service.member(article, 'legacy:first')
    service.mutate_member(dict(articleId='pinned', membershipId=row['id'], token=digest(row), action='remove'),
                          {'username': 'user', 'role': 'writer'})
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    payload = {}
    if action == 'edit':
        payload = dict(content=article['content'], contentVersion=article['contentVersion'], citations=[citation])
        new_citation = {**citation, 'location': 'excerpt'}
        rejected = client.post('/api/articles/pinned/edit', json={**payload, 'citations': [citation, new_citation]})
        assert rejected.status_code == 400, rejected.text
    response = client.post(f'/api/articles/pinned/{action}', json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['sourceIds'] == ['first', 'second']
    assert result['content'][0]['paragraphs'][0].endswith('[1]')
    assert result['citations'] == [citation]
    assert [s['id'] for s in result['evidenceSources']] == ['second']
    assert [s['id'] for s in result['evidenceHistory']] == ['first']


def test_reattach_keeps_marker_order_and_pinned_snapshot():
    first, second = page('first'), page('second')
    article = dict(id='article', evidenceSources=[first, second], sourceIds=['first', 'second'])
    attach(article, first)
    assert article['sourceIds'] == ['first', 'second']
    assert [s['id'] for s in article['evidenceSources']] == article['sourceIds']
    changed = snapshot({**{k: v for k, v in first.items() if k not in ('chunks', 'snapshotId', 'contentHash')},
                        'content': first['content'] + ' New revision.'})
    attach(article, changed)
    assert article['evidenceSources'][0] == first
    assert article['articleSources'][0]['candidateSnapshotId'] == changed['snapshotId']


def test_legacy_recheck_retrieves_with_questions_and_eight_source_budget(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.tools.demos.n4_demo import FixtureClient, run_demo
    app = create_app(tmp_path / 'legacy.db', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='legacy', engine='ai', model='fixture', status='review', evidenceSources=[],
                   targetPrompts=[{'id': 'secondary', 'text': 'Câu hỏi riêng cần nguồn bổ sung?'}])
    article.pop('writerContractVersion')
    app.state.store.state['articles'].append(article)
    def retrieve(sources, query, **kwargs):
        assert kwargs['max_sources'] == 8
        assert article['targetPrompts'][0]['text'] in query
        return {'sources': [page('legacy-source')]}
    monkeypatch.setattr('backend.api.articles.retrieve', retrieve)
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    response = client.post('/api/articles/legacy/recheck')
    assert response.status_code == 200
    assert response.json()['sourceIds'] == ['legacy-source']
