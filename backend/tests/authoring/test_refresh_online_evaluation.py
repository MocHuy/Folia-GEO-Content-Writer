import copy
import json
from types import SimpleNamespace
import pytest
from backend.api.errors import ApiError
from backend.domains.authoring.online_evaluation import RefreshOnlineEvaluation, score_proposal


class Stub:
    model = 'offline-stub-benchmark'
    def json(self, **request):
        payload = json.loads(request['user'])
        for forbidden in ('expected', 'mustChange', 'forbidden', 'requiredFacts', 'reviewStatus'):
            assert forbidden not in payload
        # Return unchanged data. The keep case should pass, all wrong-data cases fail.
        return {'data': {path: dict(text=text, reason='Stub giữ nguyên.', citations=[])
                         for path, text in payload['selected'].items()}}


def test_fixed_suite_scores_actual_output_and_persists_without_oracle_leak(tmp_path):
    job = RefreshOnlineEvaluation(Stub(), report_dir=tmp_path)
    run = job.reserve({}, 'admin')
    with pytest.raises(ApiError) as busy:
        job.reserve({}, 'other')
    assert busy.value.status == 409
    job.run(run)
    result = job.status()
    assert result['progress'] is None and not result['staleReport']
    report = result['report']
    assert report['passed'] == 10 and report['total'] == 13
    assert len({c['id'] for c in report['cases']}) == 13
    assert report['metrics']['logicPassed'] == report['metrics']['logicTotal'] == 9
    assert next(c for c in report['cases'] if c['id'] == 'uc08-keep')['passed']
    assert report['metrics']['completed'] == 4
    restored = RefreshOnlineEvaluation(Stub(), report_dir=tmp_path)
    assert restored.status()['report']['id'] == report['id']


def test_model_errors_fail_cases_and_release_lock(tmp_path):
    class Failing:
        model = 'stub'
        def json(self, **kwargs):
            raise RuntimeError('private service detail')
    job = RefreshOnlineEvaluation(Failing(), report_dir=tmp_path)
    job.run(job.reserve({}, 'admin'))
    report = job.status()['report']
    assert report['passed'] == 9 and len(report['cases']) == 13
    assert report['metrics']['onlinePassed'] == 0
    assert report['metrics']['failedCalls'] == 4
    assert 'private service detail' not in str(report)
    assert job.progress is None


def test_no_model_and_client_provided_answers_are_rejected(tmp_path):
    job = RefreshOnlineEvaluation(None, report_dir=tmp_path)
    with pytest.raises(ApiError) as unavailable:
        job.reserve({}, 'admin')
    assert unavailable.value.status == 503
    with pytest.raises(ApiError) as invalid:
        job.reserve({'expected': {}}, 'admin')
    assert invalid.value.status == 400


def test_rubric_rejects_correct_year_with_missing_citations_or_extra_changes():
    job = RefreshOnlineEvaluation(None)
    inputs, answers = job.dataset()
    case = inputs['cases'][0]
    article = dict(title='',excerpt='',content=[dict(heading='',paragraphs=case['paragraphs'])])
    proposal = dict(decision='rewrite',changes=[dict(location='content.0.paragraphs.0',after='Ngày 7 tháng 4 năm 1948.',citations=[])])
    result = score_proposal(article,proposal,case,answers['cases'][case['id']])
    assert not result['passed'] and not result['checks']['citations']
    proposal['changes'][0]['citations'] = [dict(sourceId='who-history-excerpt',chunkId='chunk')]
    assert score_proposal(article,proposal,case,answers['cases'][case['id']])['passed']
    proposal['changes'].append(dict(location='title',after='Đổi tiêu đề',citations=[{}]))
    result = score_proposal(article,proposal,case,answers['cases'][case['id']])
    assert not result['checks']['scope'] and not result['checks']['preserveCorrectParts']


def test_routes_require_admin_and_explicit_start(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.tests.authoring.test_authoring_refresh import _published_fixture, _login
    app = _published_fixture(tmp_path)
    job = app.state.refresh_online_evaluation
    job.directory = tmp_path / 'reports'
    job.client = Stub()
    calls = []
    monkeypatch.setattr(job,'run',lambda run:calls.append(run))
    with TestClient(app,base_url='http://localhost') as client:
        endpoint='/api/admin/evaluations/refresh-online'
        assert client.get(endpoint).status_code == 401
        _login(client,'user')
        assert client.post(endpoint,json={}).status_code == 403
        _login(client,'admin')
        assert len(client.get(endpoint).json()['cases']) == 13 and not calls
        assert client.post(endpoint,json={}).status_code == 202
        assert len(calls) == 1
        assert client.post(endpoint,json={}).status_code == 409


def test_logic_failure_is_not_automatically_marked_passed(tmp_path, monkeypatch):
    from backend.tools.evaluations import eval_authoring
    original = eval_authoring.evaluate_refresh
    def fail_one():
        report = original()
        next(c for c in report['cases'] if c['id'] == 'uc08-writer')['passed'] = False
        return report
    monkeypatch.setattr(eval_authoring, 'evaluate_refresh', fail_one)
    job = RefreshOnlineEvaluation(Stub(), report_dir=tmp_path)
    job.run(job.reserve({}, 'admin'))
    report = job.status()['report']
    assert report['metrics']['logicPassed'] == 8
    assert not next(c for c in report['cases'] if c['id'] == 'uc08-writer')['passed']
