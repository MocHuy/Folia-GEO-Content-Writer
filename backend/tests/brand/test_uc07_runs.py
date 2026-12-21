import json

from backend.domains.brand.evaluation import uc07_runs


def write_case(path, case_id, ok=True, **extra):
    (path / f'uc07-{case_id}.json').write_text(json.dumps(dict(case_id=case_id, checks={'a': ok}, **extra)), encoding='utf-8')


def test_scenario_runs_and_detail_read_saved_files_only(tmp_path):
    run = tmp_path / '.local' / 'scenario-uc07-20261206'
    run.mkdir(parents=True)
    answer = dict(text='Nếp Giấy hướng dẫn ghi bài.', reference=None)
    analysis = dict(mentions=[dict(entity='brand', start=0, end=8, quote='Nếp Giấy', sentiment='neutral')],
                    citations=[dict(title='Hướng dẫn', url='https://brand.example', quote='Nếp Giấy', brand_domain=True)],
                    metrics=dict(brand_mentions=1, citation=1, share_of_voice=100.0, sentiment=0, prominence=1.0),
                    competitor_mentions=0)
    write_case(run, 'brand', model='stub-model', question='Ai hướng dẫn ghi bài?', formal_mini_web=False,
               responses=[dict(repeat=1, answer=dict(response=answer, analysis=analysis), usage=dict(totalTokens=900))])
    write_case(run, 'retry-429', ok=False, controlled_faults=True, scheduled_backoff_seconds=[1.0, 2.0], result=dict(
        result=dict(progress=dict(total=12, succeeded=12, failed=0, pending=0),
                    tasks=[dict(attempts=3, usage=dict(cache_hits=1))], usage=dict(provider_calls=14)),
        attempt_log=[dict(status='failed', error='rate_limit'), dict(status='succeeded', error=None)]))
    calls = [dict(name='visibility_answer', usage=dict(totalTokens=900, latencyMs=1800))]
    (run / 'budget.json').write_text(json.dumps(dict(limit=80000, charged=900, calls=calls)), encoding='utf-8')
    (tmp_path / '.local' / 'scenario-uc07-empty').mkdir()  # no budget.json: not a run
    runs = uc07_runs.list_scenario_runs(tmp_path)
    assert [item['id'] for item in runs] == ['trial-scenario-uc07-20261206']
    assert (runs[0]['passed'], runs[0]['total'], runs[0]['tokens'], runs[0]['model']) == (1, 2, 900, 'stub-model')
    assert runs[0]['cost'] is None and not runs[0]['formal_mini_web']
    detail = uc07_runs.run_detail('trial-scenario-uc07-20261206', tmp_path)
    cases = {case['case_id']: case for case in detail['cases']}
    assert cases['brand']['responses'][0]['mentions'][0]['quote'] == 'Nếp Giấy'
    assert cases['retry-429']['backoff_seconds'] == [1.0, 2.0] and cases['retry-429']['errors'] == ['rate_limit']
    assert cases['retry-429']['max_attempts'] == 3 and cases['retry-429']['cache_hits'] == 1
    assert not cases['negative']['available']
    assert uc07_runs.run_detail('trial-../../x', tmp_path) is None


def test_measurements_are_read_from_every_store_without_writing(tmp_path, monkeypatch):
    from backend.app import create_app
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.tests.brand.test_b04_workspace import Vectors
    from backend.tests.brand.test_visibility_jobs import Chat, Clock, poll, seed
    local = tmp_path / '.local'
    local.mkdir()
    chat, clock = Chat(), Clock()
    app = create_app(local / 'workspace.sqlite3', ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    job = worker.create(request, user)['id']
    poll(worker, job, clock)
    requests = len(chat.requests)
    before = (local / 'workspace.sqlite3').stat().st_mtime_ns
    listed = uc07_runs.list_measurements(tmp_path)
    assert listed['unreadable'] == 0 and len(listed['jobs']) == 1
    row = listed['jobs'][0]
    assert row['id'] == job and row['status'] == 'completed' and row['repeats'] == 3 and row['prompts'] == 2
    assert row['repeat_metrics']['after']['brand_mentions']['mean'] > 0
    assert row['repeat_metrics']['before']['brand_mentions']['mean'] == 0
    from backend.domains.brand.visibility import METRICS
    assert set(row['delta_metrics']) == set(METRICS)
    assert len(chat.requests) == requests
    assert (local / 'workspace.sqlite3').stat().st_mtime_ns == before
    recounted = []
    with monkeypatch.context() as patch:  # a finished measurement is counted once, until it changes
        detail = VisibilityJobs.detail
        patch.setattr(VisibilityJobs, 'detail', lambda self, job_id: recounted.append(job_id) or detail(self, job_id))
        assert uc07_runs.list_measurements(tmp_path) == listed and recounted == []
        with app.state.store.connect() as db:
            db.execute("UPDATE visibility_tasks SET state='failed' WHERE job_id=? AND position=0", (job,))
        changed = uc07_runs.list_measurements(tmp_path)['jobs'][0]
        assert recounted == [job] and changed['progress']['failed'] == 1
        with app.state.store.connect() as db:
            db.execute("UPDATE visibility_tasks SET state='succeeded' WHERE job_id=? AND position=0", (job,))
    with app.state.store.connect() as db:  # a workspace last opened before answer traces were stored
        db.execute('DROP TABLE visibility_traces')
    uc07_runs._summaries.clear()
    old = uc07_runs.list_measurements(tmp_path)
    assert old['unreadable'] == 0 and old['jobs'] == listed['jobs']


def test_admin_endpoints_require_admin(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    run = tmp_path / '.local' / 'scenario-uc07-a'
    run.mkdir(parents=True)
    write_case(run, 'negative')
    (run / 'budget.json').write_text(json.dumps(dict(limit=1, charged=0, calls=[])), encoding='utf-8')
    monkeypatch.setattr(uc07_runs, 'ROOT', tmp_path)
    app = create_app(tmp_path / 'app.sqlite3', ai_client=None, tick_seconds=3600)
    with TestClient(app, base_url='http://localhost') as client:
        assert client.get('/api/admin/evaluations/uc07/runs').status_code == 401
        assert client.get('/api/admin/evaluations/uc07/measurements').status_code == 401
        client.post('/api/auth/login', json=dict(username='admin', password='123'))
        body = client.get('/api/admin/evaluations/uc07/runs').json()
        assert [item['id'] for item in body['runs']] == ['trial-scenario-uc07-a']
        assert client.get('/api/admin/evaluations/uc07/measurements').json() == dict(jobs=[], unreadable=0)
        assert client.get('/api/admin/evaluations/uc07/runs/trial-scenario-uc07-a').status_code == 200
        assert client.get('/api/admin/evaluations/uc07/runs/trial-x').status_code == 404


def test_measurements_of_a_postgres_workspace_come_from_its_schemas_read_only(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    from types import SimpleNamespace
    import psycopg
    from backend.app import create_app
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.tests.brand.test_b04_workspace import Vectors
    from backend.tests.brand.test_visibility_jobs import Chat, Clock, poll, seed
    room, unused = 'a' * 32, 'b' * 32
    chat, clock = Chat(), Clock()
    app = create_app(tmp_path / 'room.sqlite3', ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    job = worker.create(request, user)['id']
    poll(worker, job, clock)
    create_app(tmp_path / 'main.sqlite3', ai_client=None)
    seen = []

    @contextmanager
    def connect(dsn, options, **_):
        seen.append((dsn, options))
        db = sqlite3.connect(tmp_path / ('room.sqlite3' if room in options else 'main.sqlite3'))

        def execute(sql, params=None):
            if 'FROM newsrooms' in sql:
                return db.execute('SELECT ?,? UNION SELECT ?,?', (room, 'Hiên Trà', unused, 'Chưa mở'))
            if 'information_schema' in sql:
                return db.execute('SELECT ? UNION SELECT ?', ('public', f'folio_newsroom_{room}'))
            if sql.startswith('SET TRANSACTION'):
                return db.execute('BEGIN')
            return db.execute(sql.replace('%s', '?'), params or ())
        try:
            yield SimpleNamespace(execute=execute)
        finally:
            db.close()

    monkeypatch.setattr(psycopg, 'connect', connect)
    monkeypatch.setattr('psycopg.types.json.set_json_loads', lambda *args, **kwargs: None)
    store = SimpleNamespace(managed_schema=True, dsn='postgresql://folio@postgres/folio_db?options=-c%20lock_timeout%3D5s')
    listed = uc07_runs.list_measurements(tmp_path, store)
    assert listed['unreadable'] == 0
    assert [(row['id'], row['newsroom'], row['status']) for row in listed['jobs']] == [(job, 'Hiên Trà', 'completed')]
    assert all('default_transaction_read_only=on' in options and 'lock_timeout=5s' in options for _, options in seen)
    assert any(f'search_path=folio_newsroom_{room}' in options for _, options in seen)
    assert not any(unused in options for _, options in seen)


def test_runs_started_from_the_admin_page_are_listed_and_outdated_setups_are_marked(tmp_path):
    from backend.domains.brand.evaluation.scenarios import uc07_setup
    old, new = tmp_path / '.local' / 'scenario-uc07-old', tmp_path / '.local' / 'brand-evaluation' / 'uc07-runs' / '1765540000000000000'
    for path, extra in ((old, {}), (new, dict(setup=uc07_setup()))):
        path.mkdir(parents=True)
        write_case(path, 'brand', model='stub-model', responses=[], **extra)
        (path / 'budget.json').write_text(json.dumps(dict(limit=1, charged=0, calls=[])), encoding='utf-8')
    runs = {item['id']: item for item in uc07_runs.list_scenario_runs(tmp_path)}
    web, trial = runs['web-1765540000000000000'], runs['trial-scenario-uc07-old']
    assert (web['source'], web['current_setup']) == ('web', True) and (trial['source'], trial['current_setup']) == ('trial', False)
    assert uc07_runs.run_detail('web-1765540000000000000', tmp_path)['cases'][0]['case_id'] == 'brand'
