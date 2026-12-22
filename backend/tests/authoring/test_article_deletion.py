from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tests.newsroom.test_newsroom_deletion import create_room, login
from backend.tests.newsroom.test_newsrooms import invite_collaborator


def create_article(client, headers, **overrides):
    response = client.post('/api/articles', headers=headers, json={
        'title': 'Bài viết kiểm thử xóa', 'engine': 'demo', 'run': False, **overrides,
    })
    assert response.status_code == 201, response.text
    return response.json()['id']


def test_only_actual_newsroom_owner_can_delete(tmp_path):
    app = create_app(tmp_path / 'workspace.db')
    owner = login(app, 'room_owner')
    collaborator = login(app, 'room_collaborator')
    room = create_room(owner)
    room_id = room['id']
    headers = {'X-Folio-Newsroom': room_id}
    article_id = create_article(owner, headers)
    target = '/api/articles/' + article_id
    other_room = create_room(collaborator, 'Tòa soạn khác')
    other_headers = {'X-Folio-Newsroom': other_room['id']}
    other_id = create_article(collaborator, other_headers)

    anonymous = TestClient(app, base_url='http://localhost')
    assert anonymous.delete(target, headers=headers).status_code == 401
    assert owner.delete(target).status_code == 403
    assert collaborator.delete(target, headers=headers).status_code == 404
    assert collaborator.delete(target, headers=other_headers).status_code == 404
    assert owner.get(target, headers=headers).status_code == 200

    admin = TestClient(app, base_url='http://localhost')
    assert admin.post('/api/auth/login', json={'username': 'admin', 'password': '123'}).status_code == 200
    assert admin.delete(target).status_code == 403
    assert admin.delete(target, headers=headers).status_code == 404

    invite_collaborator(owner, collaborator, room_id, 'room_collaborator')
    member_url = f'/api/newsrooms/{room_id}/members/room_collaborator'
    for role in ('writer', 'reviewer', 'editor_in_chief'):
        changed = owner.put(member_url, json={'role': role, 'canPublish': True})
        assert changed.status_code == 200, changed.text
        denied = collaborator.delete(target, headers=headers)
        assert denied.status_code == 403
        assert denied.json() == {'error': 'Chỉ chủ tòa soạn được xóa bài viết.'}

    with app.state.store.connect() as db:
        db.execute("UPDATE newsroom_members SET role='owner' WHERE newsroom_id=? AND username=?",
                   (room_id, 'room_collaborator'))
        db.execute("UPDATE newsroom_members SET role='writer' WHERE newsroom_id=? AND username=?",
                   (room_id, 'room_owner'))
    assert collaborator.delete(target, headers=headers).status_code == 403
    assert owner.delete(target, headers=headers).status_code == 403
    with app.state.store.connect() as db:
        db.execute("UPDATE newsroom_members SET role='owner' WHERE newsroom_id=? AND username=?",
                   (room_id, 'room_owner'))

    deleted = owner.delete(target, headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {'ok': True}
    assert owner.delete(target, headers=headers).status_code == 404
    assert owner.get(target, headers=headers).status_code == 404
    assert owner.get(target + '/revisions', headers=headers).status_code == 404
    assert owner.get('/api/workspace', headers=headers).json()['articles'] == []
    assert collaborator.get('/api/articles/' + other_id, headers=other_headers).status_code == 200

    tenant = app.state.newsroom_services.get(room_id).store
    assert tenant._load()['articles'] == []
    [event] = tenant.n5.audits(article_id)
    assert (event['action'], event['actor']) == ('delete-article', 'room_owner')


def test_delete_blocks_active_article_and_wordpress_jobs(tmp_path):
    app = create_app(tmp_path / 'workspace.db')
    owner = login(app, 'room_owner')
    room = create_room(owner)
    headers = {'X-Folio-Newsroom': room['id']}
    article_id = create_article(owner, headers, run=True)
    target = '/api/articles/' + article_id
    tenant = app.state.newsroom_services.get(room['id']).store
    assert owner.delete(target, headers=headers).status_code == 409
    with tenant.atomic_change():
        tenant.state['articles'][0]['status'] = 'failed'
    tenant.live_activity[article_id] = None
    assert owner.delete(target, headers=headers).status_code == 409
    tenant.live_activity.clear()

    job = tenant.n5.enqueue(kind='wordpress', scope='wordpress:fixture', key='test-job',
                            payload={'articleId': article_id}, actor='room_owner')
    for state in ('awaiting_approval', 'queued', 'running', 'uncertain'):
        with tenant.connect() as db:
            current = tenant.n5._read_job(db, job['id'])
            tenant.n5._write_job(db, {**current, 'state': state})
        blocked = owner.delete(target, headers=headers)
        assert blocked.status_code == 409
        assert 'WordPress' in blocked.json()['error']
    assert owner.get(target, headers=headers).status_code == 200
    tenant.n5.transition(job['id'], {'uncertain'}, 'succeeded', actor='room_owner')
    assert owner.delete(target, headers=headers).status_code == 200
    assert tenant.n5.job(job['id'])['state'] == 'succeeded'


def test_deleting_calendar_article_preserves_schedule_history(tmp_path):
    app = create_app(tmp_path / 'workspace.db')
    owner = login(app, 'room_owner')
    room = create_room(owner)
    headers = {'X-Folio-Newsroom': room['id']}
    article_id = create_article(owner, headers)
    tenant = app.state.newsroom_services.get(room['id']).store
    with tenant.atomic_change():
        tenant.state['articles'][0]['calendarId'] = 'calendar'
        tenant.state['contentCalendars'] = [{
            'id': 'calendar', 'status': 'running', 'events': [], 'items': [
                {'articleId': article_id, 'status': 'draft', 'internalLinks': ['other']},
                {'articleId': 'other', 'status': 'review', 'internalLinks': [article_id]},
            ],
        }]
    assert owner.delete('/api/articles/' + article_id, headers=headers).status_code == 200
    [calendar] = tenant._load()['contentCalendars']
    assert calendar['status'] == 'completed'
    assert calendar['items'][0]['status'] == 'deleted'
    assert calendar['items'][1]['internalLinks'] == []
    assert [event['status'] for event in calendar['events']] == ['deleted', 'completed']


def test_archive_blocks_mutations_until_unarchived_and_allows_delete(tmp_path):
    app = create_app(tmp_path / 'workspace.db')
    owner = login(app, 'room_owner')
    room = create_room(owner)
    headers = {'X-Folio-Newsroom': room['id']}
    article_id = create_article(owner, headers)
    base = '/api/articles/' + article_id

    archived = owner.post(base + '/archive', headers=headers, json={})
    assert archived.status_code == 200, archived.text
    body = archived.json()
    assert body['archivedAt']
    assert body['archivedBy'] == 'room_owner'

    # Summary endpoint exposes archivedAt
    ws = owner.get('/api/workspace', headers=headers).json()
    assert ws['articles'][0]['archivedAt'] == body['archivedAt']

    # Read-only endpoints continue to work
    assert owner.get(base, headers=headers).status_code == 200
    assert owner.get(base + '/export', headers=headers).status_code == 200
    assert owner.get(base + '/revisions', headers=headers).status_code == 200

    # AI / edit / review / publish mutations are blocked until unarchived
    for action, payload in (
        ('run', {}),
        ('edit', {'title': 'Sửa khi đang lưu trữ', 'excerpt': '', 'content': []}),
        ('revise', {'kind': 'chat', 'note': 'Sửa đoạn đầu'}),
        ('recheck', {}),
        ('approve', {}),
        ('submit', {'revisionId': 'rev-1'}),
    ):
        resp = owner.post(f'{base}/{action}', headers=headers, json=payload)
        assert resp.status_code == 409, f'{action} should be blocked while archived: {resp.status_code} {resp.text}'
        assert 'kho lưu trữ' in resp.json()['error']

    # Unarchiving restores normal operations
    unarchived = owner.post(base + '/unarchive', headers=headers, json={})
    assert unarchived.status_code == 200, unarchived.text
    assert not unarchived.json().get('archivedAt')
    started = owner.post(base + '/run', headers=headers, json={})
    assert started.status_code == 200, started.text

    # Archiving an actively running article is rejected
    running_id = create_article(owner, headers, run=True)
    assert owner.post(f'/api/articles/{running_id}/archive', headers=headers, json={}).status_code == 409

    # Deleting an archived article directly is allowed
    deletable_id = create_article(owner, headers)
    assert owner.post(f'/api/articles/{deletable_id}/archive', headers=headers, json={}).status_code == 200
    assert owner.delete(f'/api/articles/{deletable_id}', headers=headers).status_code == 200
