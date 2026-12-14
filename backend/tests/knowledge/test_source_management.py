import copy
from types import SimpleNamespace

import pytest

from backend.api.errors import ApiError
from backend.agent.content import digest
from backend.domains.knowledge.article_sources import attach, attached_sources, sources_for_article, source_is_active, ingest, sync_usage
from backend.domains.knowledge.domain_policy import effective_policy
from backend.domains.knowledge.source_management import SourceManagement, date_match
from backend.domains.knowledge.source_retrieval import snapshot
from backend.storage.workspace import Store

LEAD = {'username': 'lead', 'newsroomRole': 'owner', 'newsroomId': 'default'}
TOPICS = ['công_nghệ', 'giáo_dục']


def test_article_excerpts_use_selected_question_chunks_and_pinned_content(setup):
    store, service = setup
    page = source()
    put(store, page, cite=False)
    article = store.state['articles'][0]
    chunk = {**page['chunks'][0], 'sourceId': page['id']}
    article['researchResult'] = {
        'questions': ['Câu hỏi nghiên cứu gốc?'], 'chunks': [chunk],
        'relevanceTrace': [{'chunkId': chunk['id'], 'accepted': True, 'questionIndexes': [0]}],
    }
    row = next(r for r in service.rows() if r['articleId'] == 'a')
    assert row['usedChunkCount'] == 1
    assert row['researchExcerpts'] == [{'quote': chunk['quote'], 'questions': ['Câu hỏi nghiên cứu gốc?']}]
    article['researchResult']['chunks'][0] = {**chunk, 'quote': 'Text not present in the pinned source.'}
    assert next(r for r in service.rows() if r['articleId'] == 'a')['researchExcerpts'] == []


def test_live_selected_chunks_are_visible_before_workflow_finishes(setup):
    store, service = setup
    page = source()
    put(store, page, cite=False)
    article = store.state['articles'][0]
    chunk = {**page['chunks'][0], 'sourceId': page['id']}
    before = copy.deepcopy(article)
    store.live_activity = {article['id']: {'researchSnapshot': {'researchResult': {
        'questions': ['Original question'], 'chunks': [chunk],
        'relevanceTrace': [{'chunkId': chunk['id'], 'accepted': True, 'questionIndexes': [0]}],
    }}}}
    row = next(r for r in service.rows() if r['articleId'] == 'a')
    assert row['usedChunkCount'] == 1
    assert row['researchExcerpts'][0]['quote'] == chunk['quote']
    assert article == before
    live_article = copy.deepcopy(article)
    extra = source(2)
    attach(live_article, extra)
    store.live_activity[article['id']]['researchSnapshot']['articleSources'] = live_article['articleSources']
    member = next(m for m in live_article['articleSources'] if m['sourceId'] == extra['id'])
    detail = service.detail({'articleId': article['id'], 'membershipId': member['id']})
    assert detail['source']['id'] == extra['id']
    assert article == before


def source(number=1, content=None, kind='web', host='example.com'):
    return snapshot(dict(id=f's{number}', title=f'Page {number}', collection='Web', origin=kind,
        originalUrl=f'https://{host}/{number}' if kind == 'web' else None,
        domain=host if kind == 'web' else None, categories=TOPICS[:], trustTier='B',
        content=content or ('Technical information for education and testing. ' * 8)))


@pytest.fixture
def setup(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    with store.atomic_change():
        store.state['sources'] = []
        store.state['articles'] = [dict(id=k, title=f'Article {k}', status='draft', contentVersion=1,
            content=[{'text': 'Existing draft'}], categories=['giáo_dục'], createdAt='2026-12-01T18:00:00Z') for k in ('a', 'b')]
        store.state['sourceDomains'] = [dict(domain='example.com', policyStatus='allowlist', trustTier='B',
            categories=TOPICS[:], registeredAt='2026-12-01T18:00:00Z')]
    research = SimpleNamespace(eligible_sources=lambda ss: (ss, []))
    return store, SourceManagement(store, research)


def put(store, source_value, ids=('a',), cite=True):
    with store.atomic_change():
        store.state['sources'] = [s for s in store.state['sources'] if s['id'] != source_value['id']] + [source_value]
        for a in store.state['articles']:
            if a['id'] not in ids:
                continue
            m = attach(a, source_value, kind='brand_material' if source_value['origin'] == 'brand-profile' else 'external_source')
            m['addedAt'] = '2026-12-01T18:00:00Z'
            if cite:
                a.setdefault('citations', []).append(dict(sourceId=source_value['id'], chunkId=source_value['chunks'][0]['id'], location=f'body.{source_value["id"]}'))
    return m


def count(stats, group, key):
    return next((s['count'] for s in stats[group] if s['label'] == key), 0)


def test_distinct_internal_citations_multilabel_and_brand_separation(setup):
    store, service = setup
    for n in range(1, 6):
        put(store, source(n))
    put(store, source(1), ('b',))
    put(store, source(6), ('b',), cite=False)
    put(store, source(7, kind='brand-profile'), ('b',))
    stats = service.statistics()
    assert count(stats, 'domains', 'example.com') == 2
    assert count(stats, 'urls', 'https://example.com/1') == 2
    assert count(stats, 'urls', 'https://example.com/6') == 0
    assert count(stats, 'urlCategories', 'công_nghệ') == 6
    assert count(stats, 'urlCategories', 'giáo_dục') == 6
    assert count(stats, 'domainCategories', 'công_nghệ') == 1
    assert count(stats, 'articleCategories', 'công_nghệ') == 0
    assert count(stats, 'articleCategories', 'giáo_dục') == 2
    assert count(service.statistics({'sourceKind': 'all'}), 'urlCategories', 'công_nghệ') == 7
    assert count(service.statistics({'sourceKind': 'brand_material'}), 'urlCategories', 'công_nghệ') == 1
    assert service.statistics({'category': 'giáo_dục'})['urlCategories'][0]['count'] == 6
    assert len(service.statistics({'category': 'giáo_dục'})['urlCategories']) == 1


def test_usage_dates_history_and_removed_membership(setup):
    store, service = setup
    m = put(store, source())
    a = store.state['articles'][0]
    a['sourceUsage'][0]['usedAt'] = '2026-12-01T18:00:00Z'
    assert count(service.statistics({'from': '2026-12-02', 'to': '2026-12-02'}), 'domains', 'example.com') == 1
    assert count(service.statistics({'to': '2026-12-01'}), 'domains', 'example.com') == 0
    service.mutate_member(dict(articleId='a', membershipId=m['id'], token=digest(m), action='remove'), LEAD)
    assert attached_sources(a, store.state['sources']) == []
    assert a['content'] == [{'text': 'Existing draft'}]
    assert a['citations'] and service.detail({'articleId': 'a', 'membershipId': m['id']})['usedExcerpts']
    assert count(service.statistics(), 'domains', 'example.com') == 1
    assert service.statistics()['urlCategories'] == []
    a['contentVersion'] = 2
    a['citations'] = []
    assert service.statistics()['domains'] == []
    assert count(service.statistics({'history': 'true'}), 'domains', 'example.com') == 1


def test_remove_keeps_history_and_other_articles_but_excludes_shared_and_rediscovered_source(setup):
    from backend.agent.supplemental_research import merge_sources

    store, service = setup
    # Share a first-party web page, not the retired synthetic profile source.
    with store.atomic_change():
        store.state['brand']['websiteDomains'] = ['brand.example']
    shared = source(host='brand.example')
    put(store, shared, ids=('a', 'b'))
    legacy = source(2)
    put(store, legacy, ids=('a',), cite=False)
    with store.atomic_change():
        a = store.state['articles'][0]
        a.pop('articleSources')  # Older articles use a projection of evidenceSources.
        a.update(verification={'id': 'old', 'complete': True}, approval={'id': 'old'},
                 researchResult={'sources': [shared, legacy]}, writerCheckpoint={'stale': True})
    row = next(r for r in service.listing({'articleId': 'a'})['urls'] if r['sourceId'] == shared['id'])
    assert service.mutate_member(dict(articleId='a', membershipId=row['id'], token=row['token'], action='remove'), LEAD) == {'ok': True}
    restored = Store(store.path)
    a, b = restored.state['articles']
    assert [s['id'] for s in sources_for_article(a, restored.state)] == [legacy['id']]
    assert [s['id'] for s in sources_for_article(b, restored.state)] == [shared['id']]
    assert a['sourceIds'] == [shared['id'], legacy['id']]
    assert a['citations'][0]['sourceId'] == shared['id']
    assert [s['id'] for s in a['evidenceHistory']] == [shared['id']]
    assert a['verification'] is None and a['approval'] is None and 'writerCheckpoint' not in a
    assert [s['id'] for s in restored.state['sources']] == [shared['id'], legacy['id']]
    assert restored.n5.audits('a')[0]['action'] == 'remove-article-source'
    assert not source_is_active(a)({**shared, 'snapshotId': 'new-version'})
    another = source(3)
    assert merge_sources(a, [another]) == [another['id']]
    assert a['sourceIds'] == [shared['id'], legacy['id'], another['id']]
    attach(a, shared, kind='brand_material')
    assert source_is_active(a)(shared)


def test_remove_rejects_stale_token_disallowed_roles_and_locked_articles(setup):
    store, service = setup
    m = put(store, source())
    body = dict(articleId='a', membershipId=m['id'], token=digest(m), action='remove')
    writer = {'username': 'assigned', 'newsroomRole': 'writer'}
    with store.atomic_change():
        store.state['articles'][0]['assignment'] = {'writer': 'assigned'}
    for request, user, expected in (
        (body, {'username': 'viewer', 'newsroomRole': 'reviewer'}, 403),
        (body, {**writer, 'username': 'other'}, 403),
        ({**body, 'token': 'stale'}, writer, 409),
        ({**body, 'articleId': 'b'}, LEAD, 404),
    ):
        with pytest.raises(ApiError) as error:
            service.mutate_member(request, user)
        assert error.value.status == expected
    for status in ('published', 'researching', 'draft'):
        with store.atomic_change():
            store.state['articles'][0]['status'] = status
        if status == 'draft':
            store.live_activity = {'a': None}
        with pytest.raises(ApiError) as error:
            service.mutate_member(body, LEAD)
        assert error.value.status == 409
    store.live_activity.clear()
    job = store.n5.enqueue(kind='wordpress', scope='wordpress:fixture', key='test-job',
                           payload={'articleId': 'a'}, actor=LEAD['username'])
    with pytest.raises(ApiError) as error:
        service.mutate_member(body, LEAD)
    assert error.value.status == 409 and 'WordPress' in error.value.message
    store.n5.transition(job['id'], {'awaiting_approval'}, 'cancelled', actor=LEAD['username'])
    assert service.mutate_member(body, writer) == {'ok': True}
    assert service.listing()['urls'] == []


def test_date_range_uses_saigon_days_and_never_fabricates_legacy_dates():
    assert date_match('2026-12-01T17:00:00Z', {'from': '2026-12-02', 'to': '2026-12-02'})
    assert not date_match('2026-12-01T16:59:59Z', {'from': '2026-12-02'})
    assert not date_match(None, {'from': '2026-12-02'})
    assert date_match(None, {})


def test_archive_requires_current_impact_and_keeps_evidence(setup):
    store, service = setup
    put(store, source())
    initial = service.impact('example.com')
    put(store, source(2), ('b',))
    with pytest.raises(ApiError) as error:
        service.mutate_domain(dict(domain='example.com', token=initial['token'], action='archive', reason='Retired'), LEAD)
    assert error.value.status == 409
    assert not store.state['sourceDomains'][0].get('archivedAt')
    current = service.impact('example.com')
    service.mutate_domain(dict(domain='example.com', token=current['token'], action='archive', reason='Retired'), LEAD)
    assert not effective_policy([], store)
    assert service.statistics()['domainCategories'] == []
    for article in store.state['articles']:
        assert article['citations'] and article['evidenceSources'] and article['sourceWarnings']
        assert article['content'] == [{'text': 'Existing draft'}]


def test_adoption_preserves_old_citation_snapshot_and_persists(setup):
    store, service = setup
    old = source()
    member = put(store, old)
    old_content = copy.deepcopy(store.state['articles'][0]['content'])
    newer = source(content='Updated source content. ' * 20)
    put(store, newer, cite=False)
    article = store.state['articles'][0]
    assert attached_sources(article, store.state['sources'])[0]['snapshotId'] == old['snapshotId']
    service.mutate_member(dict(articleId='a', membershipId=member['id'], token=digest(member), action='adopt'), LEAD)
    assert attached_sources(article, store.state['sources'])[0]['snapshotId'] == newer['snapshotId']
    assert article['content'] == old_content
    detail = service.detail(dict(articleId='a', membershipId=member['id']))
    assert detail['usedExcerpts'][0]['snapshotId'] == old['snapshotId']
    assert detail['usedExcerpts'][0]['quote'] in old['content']
    sync_usage(article)
    assert {u['snapshotId'] for u in article['sourceUsage']} == {old['snapshotId']}
    restored = Store(store.path)
    restored_article = restored.state['articles'][0]
    assert attached_sources(restored_article, restored.state['sources'])[0]['snapshotId'] == newer['snapshotId']
    assert SourceManagement(restored).detail(dict(articleId='a', membershipId=member['id']))['usedExcerpts'][0]['snapshotId'] == old['snapshotId']


def test_article_categories_are_multiple_manual_or_suggested_without_autosave(setup):
    store, service = setup
    calls = []
    class Client:
        def json(self, **kwargs):
            calls.append(kwargs)
            return {'data': {'categories': TOPICS[:]}}
    service.client = Client()
    assert service.categories({'articleId': 'a'}, LEAD, True)['categories'] == TOPICS
    assert store.state['articles'][0]['categories'] == ['giáo_dục']
    assert 'source' not in calls[0]['user'].lower()
    service.categories({'articleId': 'a', 'categories': TOPICS, 'expectedCategories': ['giáo_dục']}, LEAD)
    assert store.state['articles'][0]['categories'] == TOPICS
    assert store.state['articles'][0]['categoryAssignment']['mode'] == 'manual'
    with pytest.raises(ApiError):
        service.categories({'articleId': 'a', 'categories': [], 'expectedCategories': ['giáo_dục']}, LEAD)


def test_permissions_and_metadata_do_not_change_content(setup):
    store, service = setup
    m = put(store, source())
    old = copy.deepcopy(store.state['articles'][0]['evidenceSources'])
    body = dict(articleId='a', membershipId=m['id'], token=digest(m), action='metadata', title='New title', categories=TOPICS)
    with pytest.raises(ApiError):
        service.mutate_member(body, {'username': 'review', 'newsroomRole': 'reviewer'})
    writer = {'username': 'writer', 'newsroomRole': 'writer'}
    with pytest.raises(ApiError):
        service.mutate_member({**body, 'trustTier': None}, writer)
    service.mutate_member(body, writer)
    assert service.listing()['urls'][0]['title'] == 'New title'
    assert store.state['articles'][0]['evidenceSources'] == old


def test_batch_ingest_reports_each_article_and_legacy_attachment_is_retained(setup):
    store, _ = setup
    prior = source(2)
    with store.atomic_change():
        store.state['sources'] = [prior]
        store.state['articles'][0]['evidenceSources'] = [prior]
        store.state['articles'][1]['status'] = 'published'
    research = SimpleNamespace(domains=['example.com'], fetch=lambda *args, **kwargs: {'source': source()})
    results = ingest(store, research, dict(url='https://example.com/1', articleIds=['a', 'b', 'not-in-room']), LEAD)['results']
    assert [r['outcome'] for r in results] == ['attached', 'failed', 'failed']
    assert len(store.state['articles'][0]['articleSources']) == 2
    assert len(attached_sources(store.state['articles'][0], store.state['sources'])) == 2


def test_http_management_is_scoped_to_selected_newsroom(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    app = create_app(tmp_path / 'http.sqlite3')
    with TestClient(app, base_url='http://localhost') as client:
        credentials = {'username': 'source_owner', 'password': 'Folia sample password 2026!'}
        client.app.state.auth.register(**credentials)
        assert client.post('/api/auth/login', json=credentials).status_code == 200
        rooms = []
        for name in ('First newsroom', 'Second newsroom'):
            response = client.post('/api/newsrooms', json={'name': name, 'brand': {
                'name': name, 'description': 'Education and technology', 'audience': 'Readers', 'voice': 'Clear'}})
            assert response.status_code == 201
            rooms.append(response.json())
        headers = {'X-Folio-Newsroom': rooms[0]['id']}
        response = client.post('/api/articles', headers=headers, json={'title': 'Article for multiple labels', 'run': False})
        assert response.status_code == 201
        aid = response.json()['id']
        body = {'articleId': aid, 'expectedCategories': [], 'categories': TOPICS}
        assert client.post('/api/research/manage/categories', headers=headers, json=body).status_code == 200
        first = client.get('/api/research/manage/list', headers=headers).json()
        assert first['articles'][0]['categories'] == TOPICS
        other = {'X-Folio-Newsroom': rooms[1]['id']}
        assert client.get('/api/research/manage/list', headers=other).json()['articles'] == []
        assert client.post('/api/research/manage/categories', headers=other, json=body).status_code == 404
        assert client.get('/api/research/manage/categories', headers=headers).status_code == 405
    tenant = app.state.newsroom_services.get(rooms[0]['id']).store
    with tenant.atomic_change():
        attach(tenant.state['articles'][0], source())
    [member] = client.get('/api/research/manage/list', headers=headers).json()['urls']
    remove = dict(articleId=aid, membershipId=member['id'], token=member['token'], action='remove')
    assert client.post('/api/research/manage/member', headers=other, json=remove).status_code == 404
    assert client.post('/api/research/manage/member', headers=headers, json=remove).status_code == 200
    assert client.get('/api/research/manage/list', headers=headers).json()['urls'] == []
