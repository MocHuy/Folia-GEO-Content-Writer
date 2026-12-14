import json

from backend.domains.brand.evaluation.uc01_metrics import run_metrics, set_stats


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


def test_set_stats_separate_direct_and_waived_reviews(tmp_path):
    judgments = [dict(id='p1'), dict(id='p2', waived=['intent', 'grounded_presuppositions'])]
    generation = dict(prompt_set=dict(prompts=[]), repairs=2, planning=dict(repairs=1), trace=[dict(event='rescue')],
                      quality_review=dict(judgments=judgments))
    (tmp_path / 'uc01-full.json').write_text(json.dumps(dict(case_id='full', generation=generation,
        dedup=dict(report=dict(generator_calls=1)))), encoding='utf-8')
    # A case that stopped in B03 has no set to review, but its tokens still count.
    (tmp_path / 'uc01-injection.json').write_text(json.dumps(dict(case_id='injection', failure={})), encoding='utf-8')
    used = dict(inputTokens=1000, outputTokens=100)
    names = ['brand_brief_routing', 'brand_prompt_plan', 'brand_prompt_plan', 'brand_brief_routing', 'brand_prompt_plan']
    (tmp_path / 'budget.json').write_text(json.dumps(dict(calls=[dict(name=name, usage=used) for name in names])), encoding='utf-8')
    stats = set_stats([tmp_path], dict(input=1, output=2))
    assert (stats['sets'], stats['accepted_directly'], stats['waived']) == (1, 1, 1)
    assert stats['waived_criteria'] == dict(intent=1, grounded_presuppositions=1)
    assert (stats['plan_repairs_mean'], stats['question_repairs_mean'], stats['rescued_sets'], stats['refilled_sets']) == (1, 2, 1, 1)
    assert (stats['started_sets'], stats['tokens_mean'], stats['cost_mean_usd']) == (2, 1650, 0.0018)
    assert set_stats([tmp_path])['cost_mean_usd'] is None
