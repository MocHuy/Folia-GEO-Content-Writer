"""Offline journal contracts: bounds, expiry, correlation and admin access."""
import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from httpx import ASGITransport, AsyncClient
from backend.app import create_app
from backend.core.operations import OperationJournal
from backend.storage.workspace import Store
from backend.core.fixtures import TEMPLATE
from backend.agent.events import bind_journal, unbind_journal, log


def article(identity='a'):
    a = copy.deepcopy(TEMPLATE['articles'][0])
    a.update(id=identity, activityId='activity', runId='run', status='checking')
    return a


def test_persistent_events_share_admin_data_and_do_not_copy_prompt(tmp_path):
    store = Store(tmp_path / 'journal.db')
    journal = OperationJournal(store)
    a = article()
    key = journal.summary(a, 'room')
    journal.event(key, {'node': 'source-curation', 'code': 'search_timeout', 'kind': 'handoff',
                        'operation': 'supplemental_research', 'message': 'Tavily phản hồi chậm.',
                        'input': {'prompt': 'VERY_PRIVATE_PROMPT'}, 'output': 'VERY_PRIVATE_OUTPUT'})
    journal.flush()
    reopened = OperationJournal(store)
    result = reopened.detail(key, ['room'])
    assert result['events'][0]['origin'] == 'dependency'
    assert result['events'][0]['reporter'] == 'curator'
    assert reopened.errors()[0]['id'] == result['events'][0]['id']
    assert 'VERY_PRIVATE' not in json.dumps(result)
    assert reopened.detail(key, ['other']) is None


def test_caps_preserve_errors_and_make_omissions_visible(tmp_path):
    journal = OperationJournal(Store(tmp_path / 'limits.db'), limits={'maxRunBytes': 2600, 'maxEventsPerRun': 3})
    key = journal.summary(article(), 'room')
    for i in range(30):
        journal.event(key, {'id': str(i), 'node': 'writer', 'kind': 'completed', 'message': 'Nội dung dài ' * 50})
    journal.event(key, {'id': 'failure', 'node': 'fact-check', 'code': 'invalid_batch', 'kind': 'warning', 'message': 'Thiếu mã.'})
    journal.flush()
    with journal.store.connect() as db:
        count, size = db.execute('SELECT count(*),SUM(stored_bytes) FROM operation_events WHERE run_id=?', (key,)).fetchone()
    assert count <= 3 and size <= 2600
    result = journal.detail(key, ['room'])
    assert any(e['id'] == 'failure' for e in result['events'])
    assert result['run']['droppedEvents'] > 0


def test_retention_drops_samples_then_events_then_summary(tmp_path):
    current = ['2026-01-01T00:00:00.000Z']
    journal = OperationJournal(Store(tmp_path / 'expiry.db'), clock=lambda: current[0])
    key = journal.summary(article(), 'room')
    journal.event(key, {'node': 'fact-check', 'code': 'invalid_batch', 'kind': 'warning',
                        'schemaErrors': [{'path': 'batch', 'rule': 'coverage', 'expectedIds': ['u:1'], 'actualIds': []}]})
    journal.flush()
    assert journal.detail(key, ['room'])['events'][0]['sample']
    current[0] = '2026-01-09T00:00:00.000Z'
    journal.flush(force_purge=True)
    assert 'sample' not in journal.detail(key, ['room'])['events'][0]
    current[0] = '2026-02-02T00:00:00.000Z'
    journal.flush(force_purge=True)
    assert journal.detail(key, ['room'])['events'] == []
    current[0] = '2026-04-05T00:00:00.000Z'
    journal.flush(force_purge=True)
    assert journal.detail(key, ['room']) is None


def test_room_and_global_caps_purge_oldest_runs_without_deleting_articles(tmp_path):
    store = Store(tmp_path / 'global-limits.db')
    current = ['2026-01-01T00:00:00.000Z']
    journal = OperationJournal(store, limits={'maxRunsPerRoom': 2, 'maxRuns': 3, 'maxTotalBytes': 6000, 'maxRoomBytes': 4000}, clock=lambda: current[0])
    original = copy.deepcopy(store.state['articles'])
    for i in range(6):
        current[0] = f'2026-01-0{i + 1}T00:00:00.000Z'
        key = journal.summary(article(str(i)), 'room' if i < 4 else 'other')
        journal.event(key, {'node': 'writer', 'message': 'Thông tin ngắn.'})
        journal.flush()
    with store.connect() as db:
        rows = db.execute('SELECT newsroom_id,count(*) FROM operation_runs GROUP BY newsroom_id').fetchall()
        assert sum(r[1] for r in rows) <= 3
        assert all(r[1] <= 2 for r in rows)
    assert journal.detail('room:0:activity', ['room']) is None
    assert store.state['articles'] == original


def test_concurrent_events_are_correlated_and_duplicate_ids_do_not_inflate_counts(tmp_path):
    journal = OperationJournal(Store(tmp_path / 'threads.db'))
    a = article()
    binding = bind_journal(a, 'room', journal)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda i: log(a, 'writer' if i % 2 else 'fact-check', 'Đã hoàn tất.', 'completed',
                                        taskId=str(i), operation='geo_draft' if i % 2 else 'geo_verify_claims'), range(20)))
    finally:
        unbind_journal(binding)
    key = journal.summary(a, 'room')
    journal.flush()
    assert len(journal.detail(key, ['room'])['events']) == 20
    journal.event(key, a['trace'][0])
    journal.flush()
    result = journal.detail(key, ['room'])
    assert sum(v['completed'] for v in result['run']['agents'].values()) == 20
    assert all(e['taskId'] for e in result['events'])


def test_attribution_metadata_is_curator_and_secrets_are_redacted(tmp_path):
    journal = OperationJournal(Store(tmp_path / 'sanitize.db'))
    key = journal.summary(article(), 'room')
    journal.event(key, {'node': 'research-query', 'operation': 'source_identity', 'code': 'invalid_output',
                        'message': 'token=PRIVATE Bearer PRIVATE2 https://u:pass@example.org/path?api_key=PRIVATE3',
                        'schemaErrors': [{'path': 'x', 'rule': 'missing', 'prompt': 'PRIVATE4'}]})
    result = journal.detail(key, ['room'])
    assert result['events'][0]['agent'] == 'curator'
    assert 'PRIVATE' not in json.dumps(result)
    assert 'u:pass' not in json.dumps(result)


@pytest.mark.anyio
@pytest.mark.parametrize('anyio_backend', ['asyncio'])
async def test_only_admin_can_filter_journal_by_owner_and_newsroom(tmp_path, anyio_backend):
    from backend.tests.newsroom.test_newsrooms import room_payload
    app = create_app(tmp_path / 'api.db', tick_seconds=100)
    transport = ASGITransport(app=app)
    owner, outsider, admin = [AsyncClient(transport=transport, base_url='http://localhost') for _ in range(3)]
    endpoint = '/api/admin/operations'
    async with owner, outsider, admin:
        assert (await owner.get(endpoint)).status_code == 401
        for client, username in ((owner, 'journal_owner'), (outsider, 'journal_other')):
            credentials = {'username': username, 'password': 'Folia sample password 2026!'}
            app.state.auth.register(**credentials)
            assert (await client.post('/api/auth/login', json=credentials)).status_code == 200
        room = (await owner.post('/api/newsrooms', json=room_payload('Nhật ký thử'))).json()['id']
        second_room = (await owner.post('/api/newsrooms', json=room_payload('Tòa soạn thứ hai'))).json()['id']
        other_room = (await outsider.post('/api/newsrooms', json=room_payload('Tòa soạn bên ngoài'))).json()['id']
        journal = app.state.operations
        key = journal.summary(article(), room)
        second_key = journal.summary(article('second'), second_room)
        other_key = journal.summary(article('other'), other_room)
        journal.event(key, {'node': 'source-curation', 'code': 'search_timeout', 'message': 'Tavily chậm.'})
        detail = f'{endpoint}/runs/{key}'
        for client in (owner, outsider):
            assert (await client.get(endpoint)).status_code == 403
            assert (await client.get(detail)).status_code == 403
            assert (await client.get('/api/operations')).status_code in (403, 404)
            assert (await client.get('/api/operations/runs/' + key)).status_code in (403, 404)
        assert (await admin.post('/api/auth/login', json={'username': 'admin', 'password': '123'})).status_code == 200
        response = await admin.get(endpoint)
        assert response.status_code == 200, response.text
        assert {run['id'] for run in response.json()['runs']} == {key, second_key, other_key}
        assert {entry['id']: entry['owner'] for entry in response.json()['rooms']} == {
            room: 'journal_owner', second_room: 'journal_owner', other_room: 'journal_other',
        }
        filtered = (await admin.get(endpoint, params={'account': 'journal_owner'})).json()
        assert {run['id'] for run in filtered['runs']} == {key, second_key}
        filtered = (await admin.get(endpoint, params={'account': 'journal_owner', 'room': room})).json()
        assert [run['id'] for run in filtered['runs']] == [key]
        filtered = (await admin.get(endpoint, params={'account': 'journal_owner', 'room': other_room})).json()
        assert filtered['runs'] == []
        assert (await admin.get('/api/admin/errors')).json()[0]['runId'] == key
        assert (await admin.get(detail)).json()['events'][0]['code'] == 'search_timeout'
