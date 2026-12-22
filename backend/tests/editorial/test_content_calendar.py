import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.domains.editorial import eval_calendar
from backend.domains.editorial.brand_memory import update_note
from backend.domains.editorial.calendar_model_eval import FIXTURE, draft_checks
from backend.tools.demos.n4_demo import FixtureClient, run_demo
from backend.contracts.llm_contracts import ProviderError
from backend.core.runtime import tick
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
    assert 'Vừa mở lại: Chưa có' in comparisons['Đoạn mở']['after']
    failed_case, = [case for case in report['cases'] if not case['passed']]
    assert failed_case['id'] == 'calendar-forgets'
    passed_checks = [check for check in failed_case['checks'] if check['passed']]
    assert len(passed_checks) == 2
    failed_check, = [check for check in failed_case['checks'] if not check['passed']]
    assert failed_check['label'] == 'Ghi nhớ nhận được sau khi xóa A và mở lại'
    assert failed_check['actual'].splitlines() == [
        'Gọi độc giả là bạn và dùng giọng văn trung tính.', failed_check['expected'],
    ]


def test_calendar_stays_in_its_newsroom_and_worker_restores_it(tmp_path, monkeypatch):
    from backend.api.routers import content_calendar as routes
    monkeypatch.setattr(routes, 'calendar_today', lambda: date(2026, 11, 23))
    path = tmp_path / 'workspace.sqlite3'
    app = create_app(path)
    client = TestClient(app, base_url='http://localhost')
    credentials = {'username': 'calendar_owner', 'password': 'Folia sample password 2026!'}
    client.app.state.auth.register(**credentials)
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

        for _ in range(35):
            restored[0].tick()
        finished = fresh.get(detail, headers=headers).json()
        assert finished['status'] == 'completed'
        for item in finished['items']:
            path = f"/api/articles/{item['articleId']}"
            article = fresh.get(path, headers=headers).json()
            links = article['calendarRelatedArticles']
            assert [link['articleId'] for link in links] == item['internalLinks']
            export = fresh.get(f'{path}/export', headers=headers).text
            assert 'Đọc thêm trong cùng lịch nội dung' in export
            for link in links:
                target = f"/api/articles/{link['articleId']}"
                assert fresh.get(target, headers=other_headers).status_code == 404
                assert fresh.get(target, headers=headers).json()['title'] == link['title']
                assert f"#newsrooms/{room}/articles/{link['articleId']}" in export

        first = finished['items'][0]
        removed = fresh.delete(f"/api/articles/{first['articleId']}", headers=headers)
        assert removed.status_code == 200
        for item in finished['items'][1:]:
            body = fresh.get(f"/api/articles/{item['articleId']}", headers=headers).json()
            assert first['articleId'] not in {link['articleId'] for link in body['calendarRelatedArticles']}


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


def test_calendar_can_move_only_within_week_and_add_an_unused_prompt(tmp_path, monkeypatch):
    from backend.api.routers import content_calendar as routes
    monkeypatch.setattr(routes, 'calendar_today', lambda: date(2026, 12, 13))
    app = create_app(tmp_path / 'schedule.sqlite3', tick_seconds=600)
    credentials = {'username': 'schedule_owner', 'password': 'Folia sample password 2026!'}
    app.state.auth.register(**credentials)
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json=credentials).status_code == 200

    def room(name):
        return client.post('/api/newsrooms', json={'name': name, 'brand': {'name': name,
            'description': 'Tòa soạn kiểm tra lịch', 'audience': 'Độc giả mới', 'voice': 'Trung tính'}}).json()['id']

    headers = {'X-Folio-Newsroom': room('Lịch Trà')}
    other = {'X-Folio-Newsroom': room('Tòa soạn khác')}
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    source = client.post('/api/b04/inputs', headers=headers, json=prompt_input).json()
    past = client.post('/api/content-calendars', headers=headers,
                       json={'startDate': '2026-12-12', 'promptSetKey': source['key'], 'engine': 'demo'})
    assert past.status_code == 422 and 'ngày đã qua' in past.json()['error']
    plan = client.post('/api/content-calendars', headers=headers,
                       json={'startDate': '2026-12-14', 'promptSetKey': source['key'], 'engine': 'demo'}).json()
    assert [entry['plannedFor'] for entry in plan['items'][:2]] == ['2026-12-14', '2026-12-16']
    path = f"/api/content-calendars/{plan['id']}"
    first, second = plan['items'][:2]

    def patch(day, article_id=None, using=headers):
        payload = {'plannedFor': day, **({'articleId': article_id} if article_id else {})}
        return client.patch(path, headers=using, json=payload)

    assert patch('2026-12-21', first['articleId']).status_code == 422
    assert patch('2026-12-16', first['articleId']).status_code == 409
    past = patch('2026-12-12')
    assert past.status_code == 422 and 'ngày đã qua' in past.json()['error']
    assert client.patch(path, headers=headers, json={'startDate': '2026-12-12'}).status_code == 422
    assert patch('2026-12-13').status_code == 422
    assert patch('2026-12-18', first['articleId'], other).status_code == 404
    changed = patch('2026-12-18', first['articleId']).json()
    assert [entry['articleId'] for entry in changed['items'][:2]] == [second['articleId'], first['articleId']]
    added = patch('2026-12-22').json()
    assert len(added['items']) == 9
    new = next(entry for entry in added['items'] if entry['plannedFor'] == '2026-12-22')
    assert new['week'] == 2 and new['targetPrompt']['id'] not in {entry['targetPrompt']['id'] for entry in plan['items']}
    assert added['items'] == client.get(path, headers=headers).json()['items']
    rebased = client.patch(path, headers=headers, json={'startDate': '2026-12-15'}).json()
    assert (rebased['startDate'], rebased['endDate']) == ('2026-12-15', '2027-01-11')
    for previous, shifted in zip(added['items'], rebased['items'], strict=True):
        assert shifted['plannedFor'] == (date.fromisoformat(previous['plannedFor']) + timedelta(days=1)).isoformat()
        assert {k: v for k, v in shifted.items() if k != 'plannedFor'} == {
            k: v for k, v in previous.items() if k != 'plannedFor'}
    assert client.patch(path, headers=headers, json={'startDate': '9999-12-30'}).status_code == 422
    assert client.patch(path, headers=headers, json={'startDate': '2026-12-15', 'plannedFor': '2026-12-16'}).status_code == 422
    choices_response = client.get(f'{path}/topics', headers=headers)
    assert choices_response.status_code == 200
    used = {entry['targetPrompt']['id'] for entry in rebased['items']}
    replacement = next(topic for topic in choices_response.json() if topic['targetPrompt']['id'] not in used)
    chosen = rebased['items'][0]
    topic_path = f"{path}/items/{chosen['articleId']}/topic"
    assert client.get(f'{path}/topics', headers=other).status_code == 404
    assert client.patch(topic_path, headers=other, json={'promptId': replacement['targetPrompt']['id']}).status_code == 404
    assert client.patch(topic_path, headers=headers, json={'promptId': rebased['items'][1]['targetPrompt']['id']}).status_code == 409
    assert client.patch(topic_path, headers=headers, json={'promptId': 'nonexistent'}).status_code == 422
    changed = client.patch(topic_path, headers=headers, json={'promptId': replacement['targetPrompt']['id']}).json()
    actual = next(entry for entry in changed['items'] if entry['articleId'] == chosen['articleId'])
    assert actual['title'] == replacement['title'] and actual['keyword'] == replacement['keyword']
    assert actual['plannedFor'] == chosen['plannedFor'] and actual['week'] == chosen['week']
    assert client.get('/api/workspace', headers=headers).json()['articles'] == []
    monkeypatch.setattr(routes, 'calendar_today', lambda: date(2026, 12, 25))
    assert client.post(f'{path}/start', headers=headers).status_code == 422
    monkeypatch.setattr(routes, 'calendar_today', lambda: date(2026, 12, 13))
    assert client.post(f'{path}/start', headers=headers).status_code == 202
    assert patch('2026-12-23').status_code == 409
    assert client.patch(path, headers=headers, json={'startDate': '2026-12-17'}).status_code == 409
    assert client.patch(topic_path, headers=headers, json={'promptId': chosen['targetPrompt']['id']}).status_code == 409


def test_ai_calendar_defaults_to_web_and_does_not_start_without_search(tmp_path):
    from types import SimpleNamespace

    import pytest

    from backend.api.articles import ArticleAPI
    from backend.api.errors import ApiError
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.domains.editorial.content_calendar import queue_next, save_calendar, start_calendar
    from backend.core.runtime import ACTIVE

    store = Store(tmp_path / 'calendar-web.sqlite3', initial_state={**eval_calendar.TEMPLATE, 'articles': [], 'sources': []})
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    key = PromptDedupAPI(store).import_input(prompt_input)['key']
    provider = SimpleNamespace(model='fixture-model', models=['fixture-model'])
    calendar = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-14', 'engine': 'ai'}, 'writer')

    with pytest.raises(ApiError, match='Tìm kiếm web chưa khả dụng') as error:
        start_calendar(store, calendar['id'], 'writer', provider)
    assert error.value.status == 503
    assert store.state['contentCalendars'][0]['status'] == 'planned'
    assert not store.state['articles']

    store.research_client = SimpleNamespace(status=lambda: {'configured': True})
    start_calendar(store, calendar['id'], 'writer', provider)
    queue_next(store, ArticleAPI(store, provider), provider, ACTIVE)

    by_id = {article['id']: article for article in store.state['articles']}
    assert set(by_id) == {item['articleId'] for item in calendar['items'][:3]}
    assert all(article['researchMode'] == 'web' and article['status'] == 'researching' for article in by_id.values())


def test_ai_calendar_runs_three_distinct_articles_concurrently_and_keeps_checkpoints(tmp_path, monkeypatch):
    from threading import Barrier
    from types import SimpleNamespace

    from backend.core import runtime
    from backend.api.articles import ArticleAPI
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.domains.editorial.content_calendar import queue_next, start_calendar, save_calendar

    path = tmp_path / 'concurrent-calendar.sqlite3'
    store = Store(path, initial_state={**eval_calendar.TEMPLATE, 'articles': [], 'sources': []})
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    key = PromptDedupAPI(store).import_input(prompt_input)['key']
    provider = SimpleNamespace(model='fixture-model', models=['fixture-model'])
    store.research_client = SimpleNamespace(status=lambda: {'configured': True})
    plan = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-14', 'engine': 'ai'}, 'writer')
    start_calendar(store, plan['id'], 'writer', provider)
    queue_next(store, ArticleAPI(store, provider), provider, runtime.ACTIVE)
    queue_next(store, ArticleAPI(store, provider), provider, runtime.ACTIVE)
    expected_ids = [item['articleId'] for item in plan['items'][:3]]
    assert {a['id'] for a in store.state['articles']} == set(expected_ids)

    barrier = Barrier(3)

    def advance(article, *_args, observe, **_kwargs):
        observe({'node': 'writer'})
        barrier.wait(timeout=4)
        article.update(status='writing', stageIndex=1, content=[{'heading': 'Đã lưu'}])

    monkeypatch.setattr(runtime, 'advance', advance)
    runtime.tick(store, provider)
    stored = Store(path)
    resumed = stored.state['contentCalendars'][0]
    assert [item['articleId'] for item in resumed['items'][:3]] == expected_ids
    assert [item['checkpoint']['stageIndex'] for item in resumed['items'][:3]] == [1, 1, 1]
    assert [item['status'] for item in resumed['items'][:4]] == ['drafting', 'drafting', 'drafting', 'todo']
    assert all(article['content'] == [{'heading': 'Đã lưu'}] for article in stored.state['articles'])

    # When one job completes, the remaining jobs keep their IDs and the next date fills its slot.
    with stored.atomic_change():
        article = next(a for a in stored.state['articles'] if a['id'] == expected_ids[0])
        article['status'] = 'review'
        from backend.domains.editorial.content_calendar import checkpoint
        checkpoint(stored.state, article, runtime.ACTIVE)
    stored.research_client = store.research_client
    queue_next(stored, ArticleAPI(stored, provider), provider, runtime.ACTIVE)
    assert [item['status'] for item in resumed['items'][:5]] == ['review', 'drafting', 'drafting', 'researching', 'todo']


def test_cancel_calendar_preserves_completed_work_and_never_queues_another_article(tmp_path):
    from backend.api.articles import ArticleAPI
    from backend.domains.editorial.content_calendar import cancel_calendar, queue_next
    from backend.core.runtime import ACTIVE

    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    store, calendar_id = eval_calendar.fixture_store(tmp_path, '2026-12-14', prompt_input)
    for _ in range(5):
        eval_calendar.run_tick(store)
    before = {a['id']: json.loads(json.dumps(a)) for a in store.state['articles']}
    assert len(before) == 2
    stopped = cancel_calendar(store, calendar_id, ACTIVE)
    assert stopped['status'] == 'cancelled'
    assert [item['status'] for item in stopped['items']][:3] == ['review', 'cancelled', 'cancelled']
    queue_next(store, ArticleAPI(store, None), None, ACTIVE)
    after = {article['id']: article for article in Store(store.path).state['articles']}
    assert after.keys() == before.keys()
    done, active = [item['articleId'] for item in stopped['items'][:2]]
    assert after[done] == before[done]
    assert after[active]['content'] == before[active]['content']
    assert after[active]['lastFailure']['code'] == 'user_stopped'


def test_create_new_calendar_same_start_date_after_previous_calendar_deleted(tmp_path):
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.domains.editorial.content_calendar import (
        mark_article_deleted,
        save_calendar,
        shift_calendar_window,
        start_calendar,
    )
    from datetime import date

    path = tmp_path / 'recreate-calendar.sqlite3'
    store = Store(path, initial_state={**eval_calendar.TEMPLATE, 'articles': [], 'sources': []})
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    key = PromptDedupAPI(store).import_input(prompt_input)['key']

    first = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-22', 'engine': 'demo'}, 'writer')
    start_calendar(store, first['id'], 'writer', None)
    with store.atomic_change():
        for item in first['items']:
            mark_article_deleted(store.state, {'id': item['articleId'], 'calendarId': first['id']})
    finished = store.state['contentCalendars'][0]
    assert finished['status'] == 'completed'
    assert all(i['status'] == 'deleted' for i in finished['items'])

    # Creating a new calendar on the exact same startDate must return a fresh planned calendar, NOT the old deleted one!
    second = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-22', 'engine': 'demo'}, 'writer')
    assert second['id'] != first['id']
    assert second['status'] == 'planned'
    assert all(i['status'] == 'todo' for i in second['items'])

    # Shifting another draft onto 2026-12-22 must only conflict with active (planned/running) plans, not finished ones.
    third = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-29', 'engine': 'demo'}, 'writer')
    with store.atomic_change():
        second_plan = next(p for p in store.state['contentCalendars'] if p['id'] == second['id'])
        second_plan['status'] = 'cancelled'
        third_plan = next(p for p in store.state['contentCalendars'] if p['id'] == third['id'])
        shift_calendar_window(store.state, third_plan, date(2026, 12, 22))
    assert third_plan['startDate'] == '2026-12-22'


def test_default_publish_time_plus_5h_today_and_midnight_later(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.domains.editorial.content_calendar import (
        default_planned_time,
        save_calendar,
        schedule_article,
    )

    tz = ZoneInfo('Asia/Ho_Chi_Minh')
    now_13 = datetime(2026, 12, 22, 13, 0, tzinfo=tz)
    assert default_planned_time(date(2026, 12, 22), now_13) == '18:00'
    assert default_planned_time(date(2026, 12, 23), now_13) == '00:00'
    now_late = datetime(2026, 12, 22, 20, 30, tzinfo=tz)
    assert default_planned_time(date(2026, 12, 22), now_late) == '23:59'

    path = tmp_path / 'publish-time.sqlite3'
    store = Store(path, initial_state={**eval_calendar.TEMPLATE, 'sources': []})
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    key = PromptDedupAPI(store).import_input(prompt_input)['key']

    plan = save_calendar(
        store,
        {'promptSetKey': key, 'startDate': '2026-12-22', 'engine': 'demo'},
        'writer',
        not_before=date(2026, 12, 22),
        now_local=now_13,
    )
    assert plan['items'][0]['plannedFor'] == '2026-12-22'
    assert plan['items'][0]['plannedTime'] == '18:00'
    assert all(item['plannedTime'] == '00:00' for item in plan['items'][1:])

    first_article = store.state['articles'][0]['id']
    second_article = store.state['articles'][1]['id']
    created = schedule_article(
        store,
        first_article,
        {'mode': 'new', 'plannedFor': '2026-12-22'},
        'writer',
        {'researching', 'writing', 'checking'},
        not_before=date(2026, 12, 22),
        now_local=now_13,
    )
    assert created['article']['scheduledPublish']['plannedFor'] == '2026-12-22'
    assert created['article']['scheduledPublish']['plannedTime'] == '18:00'
    manual_cal_id = created['calendar']['id']
    assert created['calendar']['origin'] == 'manual'

    attached = schedule_article(
        store,
        second_article,
        {'mode': 'existing', 'calendarId': manual_cal_id, 'plannedFor': '2026-12-24'},
        'writer',
        {'researching', 'writing', 'checking'},
        not_before=date(2026, 12, 22),
        now_local=now_13,
    )
    assert attached['article']['scheduledPublish']['plannedTime'] == '00:00'
    assert len(attached['calendar']['items']) == 2

    cleared = schedule_article(
        store,
        second_article,
        {'mode': 'clear'},
        'writer',
        {'researching', 'writing', 'checking'},
        not_before=date(2026, 12, 22),
        now_local=now_13,
    )
    assert 'scheduledPublish' not in cleared['article']


def test_stop_all_and_delete_calendar_guardrail(tmp_path):
    from backend.api.errors import ApiError
    from backend.api.prompt_dedup import PromptDedupAPI
    from backend.domains.editorial.content_calendar import (
        delete_calendar,
        queue_next,
        save_calendar,
        start_calendar,
        stop_calendar,
    )
    from backend.api.articles import ArticleAPI
    from backend.core.runtime import ACTIVE
    import pytest

    path = tmp_path / 'stop-delete-calendar.sqlite3'
    store = Store(path, initial_state={**eval_calendar.TEMPLATE, 'articles': [], 'sources': []})
    prompt_input = json.loads((eval_calendar.FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    key = PromptDedupAPI(store).import_input(prompt_input)['key']
    plan = save_calendar(store, {'promptSetKey': key, 'startDate': '2026-12-23', 'engine': 'demo'}, 'writer')
    start_calendar(store, plan['id'], 'writer', None)
    queue_next(store, ArticleAPI(store, None), None, ACTIVE)
    assert len(store.state['articles']) == 1

    # Cannot delete while calendar is still running / has queued items
    with pytest.raises(ApiError) as err:
        delete_calendar(store, plan['id'], ACTIVE)
    assert err.value.status == 409

    # Stop all articles in the calendar
    stopped = stop_calendar(store, plan['id'], ACTIVE)
    assert stopped['status'] == 'cancelled'
    assert all(item['status'] == 'cancelled' for item in stopped['items'])
    assert store.state['articles'][0]['status'] == 'failed'

    # Now delete succeeds and detaches calendar references from existing articles
    deleted = delete_calendar(store, plan['id'], ACTIVE)
    assert deleted == {'ok': True, 'deletedId': plan['id']}
    assert store.state['contentCalendars'] == []
    assert 'calendarId' not in store.state['articles'][0]
    assert 'scheduledPublish' not in store.state['articles'][0]
