import copy
from types import SimpleNamespace

import pytest

from backend.api.workspace import WorkspaceAPI
from backend.api.errors import ApiError
from backend.security.auth import authorize
from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.domain_policy import effective_policy
from backend.domains.knowledge.research import ResearchService
from backend.storage.workspace import Store


def test_deleted_domain_stays_excluded_after_other_edits():
    base = [dict(domain=host, tier='C', topics=['general']) for host in ('example.org', 'example.com')]
    store = SimpleNamespace(state={'brand': {}, 'sourceDomains': [
        dict(domain='example.org', policyStatus='blocklist', trustTier='C', categories=['general']),
        dict(domain='example.com', policyStatus='allowlist', trustTier='A', categories=['health']),
    ], 'researchPolicy': {
        'domains': [dict(domain='example.com', tier='A', topics=['health'])],
        'excludedDomains': ['example.org'],
    }})
    assert effective_policy(base, store) == [dict(domain='example.com', tier='A', topics=['health'])]


def test_delete_source_persists_and_respects_scope(tmp_path):
    state = copy.deepcopy(TEMPLATE)
    state.update(articles=[], sources=[
        dict(id='local', title='Local', content='Evidence', origin='web', newsroomId='default'),
        dict(id='other', title='Other', content='Other evidence', origin='web', newsroomId='other'),
    ])
    path = tmp_path / 'workspace.db'
    store = Store(path, initial_state=state)
    api = WorkspaceAPI(store, None)
    with pytest.raises(ApiError) as error:
        api.dispatch('sources/other', 'DELETE', {})
    assert error.value.status == 404
    assert api.dispatch('sources/local', 'DELETE', {}) == {'ok': True}
    assert [s['id'] for s in Store(path).state['sources']] == ['other']
    with pytest.raises(ApiError):
        authorize({'role': 'reviewer'}, 'sources/local', 'DELETE')
    authorize({'role': 'writer'}, 'sources/local', 'DELETE')


def test_legacy_policy_edit_cannot_bypass_domain_review(tmp_path):
    path = tmp_path / 'policy.db'
    state = copy.deepcopy(TEMPLATE)
    state.update(articles=[], sources=[])
    store = Store(path, initial_state=state)
    base = [dict(domain='example.org', tier='C', topics=['general'])]
    service = ResearchService(policy=base, store=store)
    api = WorkspaceAPI(store, None, service)
    owner = dict(username='owner', role='owner', newsroomRole='owner', newsroomId='room')
    before = copy.deepcopy(store.state)
    for body in (dict(version=0, domains=[], excludedDomains=['example.org']),
                 dict(version=1, domains=base, excludedDomains=[])):
        with pytest.raises(ApiError) as error:
            api.dispatch('research/policy', 'PUT', body, owner)
        assert error.value.status == 409
    assert store.state == before
    assert ResearchService(policy=base, store=Store(path)).domains == ()


def test_delete_snapshot_keeps_article_evidence_and_survives_restart_refresh(tmp_path):
    from backend.domains.knowledge.research import upsert_sources
    state = copy.deepcopy(TEMPLATE)
    state.update(articles=[], sources=[dict(id='page', title='Page', content='Old evidence.',
                  origin='web', originalUrl='https://example.org/page', newsroomId='default')])
    path = tmp_path / 'snapshots.db'
    store = Store(path, initial_state=state)
    old_id = store.state['sources'][0]['snapshotId']
    old = store.source_repo.get_snapshot(old_id)
    new = dict(id='page', title='Page', content='New evidence.', origin='web',
               originalUrl='https://example.org/page', newsroomId='default')
    upsert_sources(store.state, [new])
    store.save()
    source = store.state['sources'][0]
    current_id = source['snapshotId']
    assert source['snapshotCount'] == 2
    api = WorkspaceAPI(store, None)
    with pytest.raises(ApiError) as error:
        api.dispatch(f'sources/page/snapshots/{current_id}', 'DELETE', {})
    assert error.value.status == 409
    for route in (f'sources/other/snapshots/{old_id}', 'sources/page/snapshots/missing'):
        with pytest.raises(ApiError) as error:
            api.dispatch(route, 'DELETE', {})
        assert error.value.status == 404
    # Deletion edits one metadata row, without loading blobs or saving the workspace.
    original_save = store.save
    original_get = store.source_repo.get_snapshot
    def forbidden(*args, **kwargs):
        raise AssertionError('Snapshot deletion must not hydrate blobs or rewrite the workspace')
    store.save = forbidden
    store.source_repo.get_snapshot = forbidden
    assert api.dispatch(f'sources/page/snapshots/{old_id}', 'DELETE', {}) == {'ok': True}
    assert api.dispatch('sources/page', 'GET', {})['snapshotCount'] == 1
    # External sources remain accessible by ID, but are not shared brand material.
    assert api.dispatch('workspace', 'GET', {})['sources'] == []
    with pytest.raises(ApiError) as error:
        api.dispatch(f'sources/page/snapshots/{old_id}', 'DELETE', {})
    assert error.value.status == 404
    store.save = original_save
    store.source_repo.get_snapshot = original_get
    restarted = Store(path)
    source = restarted.state['sources'][0]
    assert source['snapshotId'] == current_id
    assert source['snapshotCount'] == 1
    assert all(v['snapshotId'] != old_id for v in source['versions'])
    assert restarted.source_repo.get_snapshot(old_id)['content'] == old['content']
    # Re-fetching a source cannot resurrect deleted history.
    refreshed = {k: v for k, v in source.items() if k not in ('deletedSnapshotIds', 'versions', 'snapshotCount')}
    upsert_sources(restarted.state, [refreshed])
    restarted.save()
    assert old_id in Store(path).state['sources'][0]['deletedSnapshotIds']
    with pytest.raises(ApiError) as error:
        WorkspaceAPI(restarted, None).dispatch(f'newsrooms/default/snapshots/{old_id}', 'GET', {})
    assert error.value.status == 404
    with pytest.raises(ApiError) as error:
        WorkspaceAPI(restarted, None).dispatch(f'newsrooms/default/chunks/{old["chunks"][0]["id"]}', 'GET', {})
    assert error.value.status == 404
    with pytest.raises(ApiError):
        authorize({'role': 'reviewer'}, f'sources/page/snapshots/{old_id}', 'DELETE')


def test_delete_snapshot_http_route_accepts_encoded_ids(tmp_path):
    from urllib.parse import quote
    from fastapi.testclient import TestClient
    from backend.app import create_app
    from backend.domains.knowledge.research import upsert_sources
    app = create_app(tmp_path / 'http-snapshot.db', tick_seconds=3600)
    store = app.state.store
    sid = 'web:test-page'
    source = dict(id=sid, title='Page', content='Old content.', origin='web',
                  originalUrl='https://example.org/page', newsroomId='default')
    upsert_sources(store.state, [source])
    store.save()
    old_id = source['snapshotId']
    upsert_sources(store.state, [{k: v for k, v in dict(source, content='New content.').items()
                                 if k not in ('snapshotId', 'chunks', 'contentHash', 'blobId')}])
    store.save()
    endpoint = f'/api/sources/{quote(sid, safe="")}/snapshots/{quote(old_id, safe="")}'
    with TestClient(app, base_url='http://localhost') as client:
        assert client.delete(endpoint).status_code == 401
        assert client.post('/api/auth/login', json={'username': 'user2', 'password': '123'}).status_code == 200
        assert client.delete(endpoint).status_code == 403
        assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        response = client.delete(endpoint)
        assert response.status_code == 200, response.text
        assert response.json() == {'ok': True}
