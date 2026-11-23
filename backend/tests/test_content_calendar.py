import json

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.domains.editorial import eval_calendar
from backend.domains.editorial.brand_memory import update_note
from backend.n4_demo import FixtureClient, run_demo
from backend.runtime import tick
from backend.storage.workspace import Store


def test_offline_eval_reports_the_exact_failed_check(monkeypatch):
    original = eval_calendar.update_note

    def ignore_delete(store, note_id, value=None, *, delete=False):
        if not delete:
            return original(store, note_id, value)

    monkeypatch.setattr(eval_calendar, 'update_note', ignore_delete)
    report = eval_calendar.evaluate_calendar()

    assert report['passed'] == 5 and report['total'] == 6
    assert report['providerCalls'] == 0
    failed_case, = [case for case in report['cases'] if not case['passed']]
    assert failed_case['id'] == 'calendar-forgets'
    passed_checks = [check for check in failed_case['checks'] if check['passed']]
    assert len(passed_checks) == 2
    failed_check, = [check for check in failed_case['checks'] if not check['passed']]
    assert failed_check['label'] == 'Ghi nhớ nhận được sau khi xóa A và mở lại'
    assert failed_check['actual'].splitlines() == [
        'Gọi độc giả là bạn và dùng giọng văn trung tính.', failed_check['expected'],
    ]


def test_calendar_stays_in_its_newsroom_and_worker_restores_it(tmp_path):
    path = tmp_path / 'workspace.sqlite3'
    app = create_app(path)
    client = TestClient(app, base_url='http://localhost')
    credentials = {'username': 'calendar-owner', 'password': 'passphrase-test'}
    assert client.post('/api/auth/register', json=credentials).status_code == 201
    assert client.post('/api/auth/login', json=credentials).status_code == 200

    def create_room(name):
        response = client.post('/api/newsrooms', json={'name': name, 'brand': {
            'name': name, 'description': 'Hồ sơ thương hiệu cho lịch bài mẫu',
            'audience': 'Độc giả mới', 'voice': 'Gần gũi rõ ràng',
        }})
        assert response.status_code == 201
        return response.json()['id']

    room = create_room('Mộc Trà')
    headers = {'X-Folio-Newsroom': room}
    other_headers = {'X-Folio-Newsroom': create_room('Tòa soạn khác')}
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    source = client.post('/api/b04/inputs', headers=headers, json=prompt_input)
    assert source.status_code < 300
    body = {'promptSetKey': source.json()['key'], 'startDate': '2026-11-23', 'engine': 'demo'}
    assert client.post('/api/content-calendars', json=body).status_code == 400
    assert client.post('/api/content-calendars', headers=other_headers, json=body).status_code == 404
    response = client.post('/api/content-calendars', headers=headers, json=body)
    assert response.status_code == 201
    plan = response.json()
    detail = f"/api/content-calendars/{plan['id']}"
    assert client.get(detail, headers=other_headers).status_code == 404
    assert client.get('/api/workspace', headers=headers).json()['articles'] == []
    assert client.post('/api/content-calendars', headers=headers, json=body).json()['id'] == plan['id']
    assert client.post(f'{detail}/start', headers=headers).status_code == 202
    tenant = app.state.newsroom_services.get(room, 'Mộc Trà')
    for _ in range(10):
        tenant.tick()
    before = client.get(detail, headers=headers).json()
    assert before['items'][2]['checkpoint']['stageIndex'] == 1

    restarted = create_app(path, tick_seconds=600)
    with TestClient(restarted, base_url='http://localhost') as fresh:
        restored = restarted.state.newsroom_services.active()
        assert len(restored) == 1
        assert len(restored[0].store.state['articles']) == 3
        restored[0].tick()
        assert fresh.post('/api/auth/login', json=credentials).status_code == 200
        after = fresh.get(detail, headers=headers).json()
        assert after['items'][:2] == before['items'][:2]
        assert after['items'][2]['articleId'] == before['items'][2]['articleId']
        assert after['items'][2]['checkpoint']['stageIndex'] == 2
        note = fresh.post('/api/brand-memory', headers=headers, json={'text': 'Gọi độc giả là bạn.'})
        assert note.status_code == 201
        note_path = f"/api/brand-memory/{note.json()['id']}"
        assert fresh.get('/api/brand-memory', headers=other_headers).json() == []
        assert fresh.put(note_path, headers=headers, json={'text': 'Dùng giọng văn trung tính.'}).status_code == 200
        assert fresh.delete(note_path, headers=headers).status_code == 204
        assert fresh.get('/api/brand-memory', headers=headers).json() == []


def test_writer_receives_current_memory_without_storing_it_in_input_trace(tmp_path):
    class RecordingClient(FixtureClient):
        seen = []

        def for_model(self, model):
            return self

        def json(self, **request):
            self.seen.append(json.loads(request['user']).get('newsroom_context'))
            return super().json(**request)

    client = RecordingClient()
    store = Store(tmp_path / 'memory.sqlite3')
    note = update_note(store, None, 'Gọi độc giả là bạn.')
    article = run_demo()
    article.update(stageIndex=0, status='writing', engine='ai', runCallCount=0, writerTrace=[])
    with store.atomic_change():
        store.state['articles'] = [article]
    tick(store, client)
    assert article['stageIndex'] == 1
    assert client.seen == [{'editorialDecisions': [note['text']]}]
    assert all('newsroom_context' not in event['input'] for event in article['writerTrace'])

    update_note(store, note['id'], delete=True)
    prepared = run_demo()
    prepared.update(stageIndex=0, status='writing', engine='ai', runCallCount=0, writerTrace=[])
    with store.atomic_change():
        store.state['articles'] = [prepared]
    tick(store, client)
    assert prepared['stageIndex'] == 1 and client.seen[-1] is None


def test_admin_calendar_model_eval_writes_again_after_deleting_memory(tmp_path):
    class RecordingClient(FixtureClient):
        def __init__(self):
            super().__init__()
            self.requests = []

        def for_model(self, model):
            return self

        def json(self, **request):
            self.requests.append((request['name'], json.loads(request['user'])))
            response = super().json(**request)
            response['data']['excerpt']['text'] = (
                'Hẹn nhau bên ấm trà. Vệ sinh bình trước khi pha. Hãy thử với dụng cụ sẵn có.'
                if len(self.requests) == 1 else
                'Vệ sinh bình trước khi pha. Hãy thử với dụng cụ sẵn có.'
            )
            return response

    provider = RecordingClient()
    app = create_app(tmp_path / 'workspace.sqlite3', ai_client=provider)
    job = app.state.calendar_model_evaluation
    job.report_path = tmp_path / 'calendar-model-eval.json'
    endpoint = '/api/admin/evaluations/calendar-model'
    with TestClient(app, base_url='http://localhost') as admin, TestClient(app, base_url='http://localhost') as writer:
        assert admin.post('/api/auth/login', json={'username': 'admin', 'password': '123'}).status_code == 200
        assert writer.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        assert writer.post(endpoint).status_code == 403
        assert writer.get(endpoint).status_code == 403
        assert admin.get(endpoint).json()['report'] is None
        assert provider.requests == []
        job.reserve()
        assert admin.post(endpoint).status_code == 409
        job.progress = None
        assert admin.post(endpoint).status_code == 202
        status = admin.get(endpoint).json()

    assert status['progress'] is None
    report = status['report']
    assert report['error'] is None
    assert report['providerCalls'] == 2
    assert [case['passed'] for case in report['cases']] == [True, True]
    assert [name for name, _ in provider.requests] == ['geo_draft', 'geo_draft']
    first, second = [payload for _, payload in provider.requests]
    assert first['outline'] == second['outline']
    assert first['current_draft'] is second['current_draft'] is None
    assert second['newsroom_context']['editorialDecisions'] == first['newsroom_context']['editorialDecisions'][1:]
    assert 'Hẹn nhau bên ấm trà.' not in json.dumps(second, ensure_ascii=False)
    assert app.state.store.state.get('brandMemory') is None
