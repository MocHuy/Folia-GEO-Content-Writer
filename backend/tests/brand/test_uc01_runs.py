import json

from backend.domains.brand.evaluation import uc01_runs


def write_run(path, cases, charged=500):
    path.mkdir(parents=True)
    for case_id, checks in cases.items():
        (path / f'uc01-{case_id}.json').write_text(json.dumps(dict(
            case_id=case_id, checks=checks, model='stub-model', assessment_version='uc01-v3')), encoding='utf-8')
    calls = [dict(name='brand_brief_extraction', usage=dict(totalTokens=charged, latencyMs=1500))]
    (path / 'budget.json').write_text(json.dumps(dict(limit=300000, charged=charged, calls=calls)), encoding='utf-8')


def test_lists_trial_and_web_runs_from_saved_files(tmp_path):
    local = tmp_path / '.local'
    write_run(local / 'scenario-uc01-20261207', {'full': dict(a=True), 'injection': dict(b=False)})
    write_run(local / 'brand-evaluation' / 'uc01-runs' / '1796530851789189856', {'full': dict(a=True)}, 900)
    (local / 'scenario-uc01-empty').mkdir()  # no budget.json: not a run
    (local / 'brand-evaluation' / 'uc01-runs' / 'notes').mkdir()  # not a campaign id
    runs = {run['id']: run for run in uc01_runs.list_runs(tmp_path)}
    assert set(runs) == {'trial-scenario-uc01-20261207', 'web-1796530851789189856'}
    trial = runs['trial-scenario-uc01-20261207']
    assert (trial['passed'], trial['total'], trial['tokens'], trial['model']) == (1, 2, 500, 'stub-model')
    assert trial['current_checks'] and trial['cost'] is None
    web = runs['web-1796530851789189856']
    assert web['source'] == 'web' and web['started_at'].startswith('2026-12-')


def test_detail_only_opens_listed_runs(tmp_path):
    write_run(tmp_path / '.local' / 'scenario-uc01-a', {'full': dict(schema_valid=True)})
    detail = uc01_runs.run_detail('trial-scenario-uc01-a', tmp_path)
    assert [case['id'] for case in detail['cases']] and set(detail) == {'cases'}
    full = next(case for case in detail['cases'] if case['id'] == 'full')
    assert full['available'] and full['artifact'] == 'uc01-full.json'
    assert uc01_runs.run_detail('trial-../../secrets', tmp_path) is None
    assert uc01_runs.run_detail('trial-scenario-uc01-missing', tmp_path) is None


def test_admin_endpoints_require_admin(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    monkeypatch.setattr(uc01_runs, 'ROOT', tmp_path)
    write_run(tmp_path / '.local' / 'scenario-uc01-a', {'full': dict(a=True)})
    app = create_app(tmp_path / 'workspace.sqlite3', ai_client=None, tick_seconds=3600)
    with TestClient(app, base_url='http://localhost') as client:
        assert client.get('/api/admin/evaluations/uc01/runs').status_code == 401
        client.post('/api/auth/login', json=dict(username='admin', password='123'))
        runs = client.get('/api/admin/evaluations/uc01/runs').json()['runs']
        assert [run['id'] for run in runs] == ['trial-scenario-uc01-a']
        assert client.get('/api/admin/evaluations/uc01/runs/trial-scenario-uc01-a').status_code == 200
        assert client.get('/api/admin/evaluations/uc01/runs/web-1').status_code == 404
