"""The UC08 evaluator reports real checks, including failures, without providers."""
import json

import pytest

from backend.tools.evaluations import eval_authoring
from backend.api.errors import ApiError
from backend.api.routers import admin


def test_refresh_eval_reports_fixture_scope_and_all_scenarios():
    report = eval_authoring.evaluate_refresh()
    assert report['mode'] == 'offline-fixture-contracts'
    assert report['providerCalls'] == 0
    assert report['passed'] == report['total'] == 13
    assert len({case['id'] for case in report['cases']}) == 13


def test_refresh_eval_records_generation_failure_without_hiding_other_results(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError('simulated generation failure')
    monkeypatch.setattr(eval_authoring, 'generate_refresh', broken)
    report = eval_authoring.evaluate_refresh()
    by_id = {case['id']: case for case in report['cases']}
    assert not by_id['uc08-selected']['passed']
    assert by_id['uc08-selected']['actual'] == 'Lỗi kiểm thử: RuntimeError'
    assert by_id['uc08-stale']['passed']
    assert report['passed'] < report['total'] == 13


def test_admin_report_exposes_refresh_cases_and_validates_them(tmp_path, monkeypatch):
    from backend.domains.brand.evaluation import acceptance as brand_acceptance
    monkeypatch.setattr(brand_acceptance, 'saved_report', lambda: {})
    target = tmp_path / 'eval-report.json'
    monkeypatch.setattr(admin, 'EVAL_REPORT', target)
    case = dict(id='uc08-fixture', title='Ca mẫu', expected='Giữ bài', actual='Giữ bài', passed=True)
    report = dict(providerCalls=0, retrieval={'cases': []}, claims={'cases': []},
                  writer={'cases': []}, injection={'cases': [], 'publishToolDenied': True})
    target.write_text(json.dumps(report), encoding='utf-8')
    assert 'refresh' not in admin.evaluations()['report']
    report['refresh'] = {'cases': [{**case, 'private': 'not for UI'}]}
    target.write_text(json.dumps(report), encoding='utf-8')
    assert admin.evaluations()['report']['refresh'] == {'cases': [case]}
    report['refresh']['cases'][0]['passed'] = 'true'
    target.write_text(json.dumps(report), encoding='utf-8')
    with pytest.raises(ApiError) as error:
        admin.evaluations()
    assert error.value.status == 503
