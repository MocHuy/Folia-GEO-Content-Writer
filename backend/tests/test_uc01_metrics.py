import json

from backend.uc01_metrics import run_metrics


def test_metrics_read_saved_files_only(tmp_path):
    case = dict(case_id='missing-products', checks=dict(a=True, b=False),
                extraction=dict(repairs=1, profile=None))
    (tmp_path / 'uc01-missing-products.json').write_text(json.dumps(case), encoding='utf-8')
    calls = [dict(name='brand_brief_routing', usage=dict(totalTokens=100, latencyMs=2000)),
             dict(name='brand_brief_extraction', usage=dict(totalTokens=300, latencyMs=4000)),
             dict(name='embedding', status='rejected')]
    (tmp_path / 'budget.json').write_text(json.dumps(dict(limit=1000, charged=400, calls=calls)), encoding='utf-8')
    metrics = run_metrics(tmp_path)
    assert (metrics['passed'], metrics['total'], metrics['calls'], metrics['tokens']) == (0, 1, 2, 400)
    assert (metrics['latency_ms_mean'], metrics['latency_ms_max'], metrics['repairs_total']) == (3000, 4000, 1)
    assert metrics['cases'][0]['failed_checks'] == ['b']
    assert metrics['schema_checked'] == 0 and metrics['cost'] is None
