import json

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.domains.editorial import eval_calendar
from backend.domains.editorial.brand_memory import update_note
from backend.domains.editorial.calendar_model_eval import FIXTURE, draft_checks
from backend.n4_demo import FixtureClient, run_demo
from backend.provider import ProviderError
from backend.runtime import tick
from backend.storage.workspace import Store


def test_offline_eval_reports_the_exact_failed_check(monkeypatch):
    original = eval_calendar.update_note

    def ignore_delete(store, note_id, value=None, *, delete=False):
        if not delete:
            return original(store, note_id, value)

    monkeypatch.setattr(eval_calendar, 'update_note', ignore_delete)
    report = eval_calendar.evaluate_calendar()

    assert report['passed'] == 7 and report['total'] == 8
    assert report['providerCalls'] == 0
    process_case = next(case for case in report['cases'] if case['id'] == 'calendar-process-restart')
    comparisons = {row['label']: row for row in process_case['comparison']}
    assert comparisons['Tiến trình']['before'] != comparisons['Tiến trình']['after']
    assert 'Máy chủ đã khởi động lại.' in comparisons['Lịch sử tại mốc ngắt và mở lại']['after']
    assert 'Vừa mở lại · Chưa có' in comparisons['Đoạn mở']['after']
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
    article_path = f"/api/articles/{before['items'][2]['articleId']}"
    before_trace = client.get(article_path, headers=headers).json()['trace']
    assert not any(event['node'] == 'calendar-recovery' for event in before_trace)

    restarted = create_app(path, tick_seconds=600)
    with TestClient(restarted, base_url='http://localhost') as fresh:
        restored = restarted.state.newsroom_services.active()
        assert len(restored) == 1
        assert len(restored[0].store.state['articles']) == 3
        restored[0].tick()
        assert fresh.post('/api/auth/login', json=credentials).status_code == 200
        resumed_trace = fresh.get(article_path, headers=headers).json()['trace']
        assert resumed_trace[:len(before_trace)] == before_trace
        recovery, = [event for event in resumed_trace if event['node'] == 'calendar-recovery']
        assert 'kiểm chứng bản thảo đã lưu cho bài 3/8' in recovery['message']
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


def test_model_eval_checks_body_and_ignores_only_trailing_citations():
    data = json.loads(FIXTURE.read_text(encoding='utf-8'))
    article = {
        'title': 'Pha trà tại nhà', 'metaDescription': 'Hướng dẫn pha trà.',
        'excerpt': f'{data["opening"]["phrase"]} {data["closing"]["phrase"]} [1] [2]',
        'content': [{'heading': 'Chuẩn bị', 'paragraphs': ['Pha trà cực kỳ dễ.']}],
    }
    opening, closing, body = draft_checks(article, data, 'retained')
    assert opening['passed'] and closing['passed']
    assert not body['passed'] and body['actual'] == 'content.0.paragraphs.0'
    article['excerpt'] += ' Chọn cốc sạch.'
    assert not draft_checks(article, data, 'retained')[1]['passed']


def test_admin_calendar_model_eval_reopens_after_editing_and_deleting_memory(tmp_path):
    fixture = json.loads(FIXTURE.read_text(encoding='utf-8'))

    class RecordingClient(FixtureClient):
        def __init__(self):
            super().__init__()
            self.requests = []

        def for_model(self, model):
            return self

        def json(self, **request):
            self.requests.append((request['name'], json.loads(request['user'])))
            request_number = len(self.requests)
            if request_number in (3, 4):
                raise ProviderError('invalid_output', 'AI trả kết quả không đúng cấu trúc JSON yêu cầu.')
            response = super().json(**request)
            starts = (fixture['opening']['phrase'], fixture['editedOpening']['phrase'], 'Vệ sinh bình trước khi pha.')
            start = starts[min(request_number, 3) - 1]
            response['data']['excerpt']['text'] = f'{start} {fixture["closing"]["phrase"]}'
            source = self.data['sources'][0]
            response['data']['excerpt']['citations'] = [{'sourceId': source['id'], 'chunkId': source['chunks'][0]['id']}]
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
    assert report['total'] == 3 and report['providerCalls'] == 5
    assert [case['passed'] for case in report['cases']] == [True, True, True]
    assert all(case['paragraph'].endswith(' [1]') for case in report['cases'])
    assert [name for name, _ in provider.requests] == ['geo_draft'] * 5
    first, second, *after_delete = [payload for _, payload in provider.requests]
    assert all(payload['outline'] == first['outline'] and payload['current_draft'] is None
               for _, payload in provider.requests)
    assert first['newsroom_context']['editorialDecisions'] == [fixture['opening']['note'], fixture['closing']['note']]
    assert second['newsroom_context']['editorialDecisions'] == [fixture['editedOpening']['note'], fixture['closing']['note']]
    assert all(payload['newsroom_context']['editorialDecisions'] == [fixture['closing']['note']]
               for payload in after_delete)
    assert fixture['opening']['phrase'] not in json.dumps(second, ensure_ascii=False)
    assert all(fixture['editedOpening']['phrase'] not in json.dumps(payload, ensure_ascii=False)
               for payload in after_delete)
    assert app.state.store.state.get('brandMemory') is None
