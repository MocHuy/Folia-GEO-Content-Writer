import json

from backend import uc07_runs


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


def test_measurements_are_read_from_every_store_without_writing(tmp_path):
    from backend.app import create_app
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.tests.test_b04_workspace import Vectors
    from backend.tests.test_visibility_jobs import Chat, Clock, poll, seed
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
        client.post('/api/auth/login', json=dict(username='admin', password='123'))
        body = client.get('/api/admin/evaluations/uc07/runs').json()
        assert [item['id'] for item in body['runs']] == ['trial-scenario-uc07-a'] and body['measurements']['jobs'] == []
        assert client.get('/api/admin/evaluations/uc07/runs/trial-scenario-uc07-a').status_code == 200
        assert client.get('/api/admin/evaluations/uc07/runs/trial-x').status_code == 404
