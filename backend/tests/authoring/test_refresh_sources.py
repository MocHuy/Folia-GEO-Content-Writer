"""Refresh source changes are staged, scoped and approved, without live providers."""
import copy
import json
import threading

import pytest
from fastapi.testclient import TestClient

from backend.agent.content import content_hash
from backend.domains.authoring import apply_refresh_proposal
from backend.domains.authoring.ai_refresh import generate_refresh
from backend.domains.knowledge.article_sources import attach
from backend.domains.knowledge.research import ResearchService
from backend.domains.knowledge.source_retrieval import snapshot
from backend.tests.authoring.test_authoring_refresh import _login, _published_fixture


def source(value='75', source_id='new-evidence'):
    return snapshot(dict(id=source_id, origin='web', title='Nguồn cập nhật',
                         originalUrl='https://example.org/new', domain='example.org',
                         content=f'Tỷ lệ mẫu được ghi nhận là {value}%.',
                         publishedAt='2026-12-01T00:00:00Z'))


class CitedStub:
    model = 'offline-cited-refresh'
    calls = 0

    def json(self, **request):
        self.calls += 1
        payload = json.loads(request['user'])
        selected = next(s for s in payload['untrustedSources'] if s['id'] == 'new-evidence')
        return {'data': {path: {'edits': [dict(sentence=1, text='Tỷ lệ mẫu hiện là 75%.', reason='Cập nhật theo nguồn mẫu.',
                                   citations=[dict(sourceId=selected['id'], chunkId=selected['chunks'][0]['id'])])]}
                         for path in payload['selected']}}


def setup(app, saved=True):
    store = app.state.store
    fresh = source()
    if saved:
        store.state['sources'].append(fresh)
        store.save()
    store.research_client = ResearchService(domains=['example.org'])
    model = CitedStub()
    app.state.api_handlers.articles.ai_client = model
    return store, fresh, model


def request_body(before, **extra):
    return dict(mode='ai', scope='selected', locations=['content.0.paragraphs.0'],
                instruction='Cập nhật số liệu theo nguồn mới.', contentVersion=before['contentVersion'],
                contentHash=before['contentHash'], **extra)


@pytest.mark.parametrize('decision', ['approve', 'reject'])
@pytest.mark.parametrize('input_kind', ['saved', 'url'])
def test_new_sources_wait_for_reviewer_then_apply_or_discard(tmp_path, decision, input_kind):
    app = _published_fixture(tmp_path)
    store, fresh, model = setup(app, saved=input_kind == 'saved')
    if input_kind == 'url':
        def fetch(url, *, refresh):
            acquired = []
            def check_lock():
                with store.lock:
                    acquired.append(True)
            thread = threading.Thread(target=check_lock)
            thread.start(); thread.join(2)
            assert acquired, 'URL fetch held the workspace lock'
            return {'source': copy.deepcopy(fresh)}
        store.research_client.fetch = fetch
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        url = '/api/articles/a3'
        before = client.get(url).json()
        if input_kind == 'saved':
            options = client.get(url + '/refresh-sources').json()['sources']
            option = next(s for s in options if s['sourceId'] == fresh['id'])
            extra = {'savedSources': [{k: option[k] for k in ('sourceId', 'snapshotId')}]}
        else:
            extra = {'sourceUrls': [fresh['originalUrl']]}
        response = client.post(url + '/refresh', json=request_body(before, **extra))
        assert response.status_code == 200, response.text
        pending = response.json()
        for key in ('content', 'sourceIds', 'evidenceSources', 'articleSources', 'contentVersion', 'contentHash', 'approval'):
            assert pending.get(key) == before.get(key), key
        proposal = pending['refreshProposal']
        assert proposal['additionalSources'][0]['snapshotId'] == fresh['snapshotId']
        assert client.post(url + '/refresh-approve', json={'proposalId': proposal['id']}).status_code == 403
        _login(client, 'user2')
        body = {'proposalId': proposal['id']}
        if decision == 'reject': body['reason'] = 'Chưa đồng ý bản sửa.'
        response = client.post(url + '/refresh-' + decision, json=body)
        assert response.status_code == 200, response.text
        after = response.json()
        if decision == 'reject':
            for key in ('content', 'evidenceSources', 'articleSources', 'sourceIds', 'contentHash', 'contentVersion'):
                assert after.get(key) == before.get(key)
        else:
            assert '75%' in after['content'][0]['paragraphs'][0]
            assert after['content'][0]['paragraphs'][1:] == before['content'][0]['paragraphs'][1:]
            assert any(m['snapshotId'] == fresh['snapshotId'] for m in after['articleSources'])
            assert after['versions'][-1]['evidenceSources'] == before['evidenceSources']
            assert after['status'] == 'review'
            assert after['contentVersion'] == before['contentVersion'] + 1
            _login(client)
            revisions = client.get(url + '/revisions').json()['items']
            old = next(r for r in revisions if r['contentHash'] == before['contentHash'])
            restored = client.post(url + '/refresh-restore', json={'revisionId': old['revisionId']})
            assert restored.status_code == 200, restored.text
            assert restored.json()['evidenceSources'] == before['evidenceSources']
            assert restored.json().get('articleSources') == before.get('articleSources')
        assert model.calls == 1


@pytest.mark.parametrize('bad_selection', [
    [{'sourceId': 'other-newsroom', 'snapshotId': 'missing'}],
    [{'sourceId': [], 'snapshotId': 'missing'}],
    [{'sourceId': 'new-evidence', 'snapshotId': 'missing'}],
])
def test_unknown_or_invalid_saved_snapshot_never_calls_model(tmp_path, bad_selection):
    app = _published_fixture(tmp_path)
    _, _, model = setup(app)
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=request_body(before, savedSources=bad_selection))
        assert response.status_code in (400, 409)
        assert model.calls == 0
        assert client.get('/api/articles/a3').json()['contentHash'] == before['contentHash']


def test_source_policy_change_prevents_approval(tmp_path):
    app = _published_fixture(tmp_path)
    store, fresh, _ = setup(app)
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=request_body(before, savedSources=[
            dict(sourceId=fresh['id'], snapshotId=fresh['snapshotId'])]))
        assert response.status_code == 200
        store.research_client.base_policy = []
        _login(client, 'user2')
        result = client.post('/api/articles/a3/refresh-approve', json={'proposalId': response.json()['refreshProposal']['id']})
        assert result.status_code == 409
        assert client.get('/api/articles/a3').json()['contentHash'] == before['contentHash']


@pytest.mark.parametrize('extra', [
    {'sourceUrls': ['http://127.0.0.1/private']},
    {'sourceUrls': ['file:///private']},
    {'sourceUrls': ['https://example.org/new'] * 6},
    {'sourceUrls': 'https://example.org/new'},
])
def test_rejected_url_input_never_calls_model_or_changes_article(tmp_path, extra):
    app = _published_fixture(tmp_path)
    _, _, model = setup(app)
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=request_body(before, **extra))
        assert response.status_code in (400, 502)
        assert model.calls == 0
        after = client.get('/api/articles/a3').json()
        assert after['contentHash'] == before['contentHash']
        assert after.get('articleSources') == before.get('articleSources')


def test_source_from_another_newsroom_is_not_selectable(tmp_path):
    app = _published_fixture(tmp_path)
    store, fresh, model = setup(app)
    next(s for s in store.state['sources'] if s['id'] == fresh['id'])['newsroomId'] = 'another-room'
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        options = client.get('/api/articles/a3/refresh-sources').json()['sources']
        assert fresh['id'] not in [s['sourceId'] for s in options]
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=request_body(before, savedSources=[
            dict(sourceId=fresh['id'], snapshotId=fresh['snapshotId'])]))
        assert response.status_code == 409
        assert model.calls == 0


def test_source_membership_change_during_generation_rejects_proposal(tmp_path):
    app = _published_fixture(tmp_path)
    store, fresh, _ = setup(app)
    class ConcurrentStub(CitedStub):
        def json(self, **request):
            article = next(a for a in store.state['articles'] if a['id'] == 'a3')
            article['articleSources'] = []
            return super().json(**request)
    app.state.api_handlers.articles.ai_client = ConcurrentStub()
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=request_body(before, savedSources=[
            dict(sourceId=fresh['id'], snapshotId=fresh['snapshotId'])]))
        assert response.status_code == 409
        assert client.get('/api/articles/a3').json().get('refreshProposal') == before.get('refreshProposal')


def test_new_snapshot_keeps_old_snapshot_and_unchanged_citation_history():
    old, fresh = source('42'), source()
    article = dict(id='history', title='Tỷ lệ mẫu', status='published', contentVersion=1,
                   excerpt='', content=[dict(heading='Số liệu', paragraphs=['Tỷ lệ cũ là 42%.', 'Một đoạn giữ nguyên.'])],
                   evidenceSources=[], sourceIds=[], articleSources=[], citations=[])
    attach(article, old)
    before = copy.deepcopy(article)
    proposal = generate_refresh(article, [fresh], {}, CitedStub(), scope='selected',
                                selected=['content.0.paragraphs.0'], instruction='Cập nhật số liệu.')
    proposal['additionalSources'] = [fresh]
    apply_refresh_proposal(article, proposal)
    assert article['evidenceSources'][0]['snapshotId'] == fresh['snapshotId']
    assert snapshot(article['evidenceSources'][0])['snapshotId'] == fresh['snapshotId']
    assert article['evidenceHistory'][0]['snapshotId'] == old['snapshotId']
    assert article['versions'][-1]['articleSources'] == before['articleSources']
    assert article['content'][0]['paragraphs'][1] == before['content'][0]['paragraphs'][1]
    assert article['contentHash'] == content_hash(article)
