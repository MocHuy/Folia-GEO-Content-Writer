"""Section 6.2 metrics for saved UC01 scenario runs. Reads files only; never calls a model.

Usage: python -m backend.uc01_metrics <run_dir> [<run_dir> ...]
A run directory is the output of backend.brand_scenario_trial (uc01-*.json, budget.json).
Cost is not computed: model unit prices are not configured in this project.
"""
import json
import sys
from pathlib import Path

from .brand_acceptance import read_json
from .contracts.brand_visibility import ContractError, validate_contract

CASES = ('full', 'missing-products', 'unverified-claim', 'narrow-industry', 'injection')


def schema_valid(kind, value, **related):
    if not value:
        return None
    try:
        validate_contract(kind, value, **related)
        return True
    except ContractError:
        return False


def check_summary(case):
    """Pass state of one saved scenario case, shared by the UC01 and UC07 pages."""
    checks = case.get('checks') or {}
    return dict(case_id=case['case_id'], passed=bool(checks) and all(checks.values()), checks=checks,
                failed_checks=sorted(name for name, ok in checks.items() if not ok))


def call_stats(calls):
    """Token-ledger calls with usage: count and mean latency. Cost needs unit prices we do not have."""
    calls = [call for call in calls if call.get('usage')]
    latencies = [call['usage'].get('latencyMs') or 0 for call in calls]
    return calls, latencies, dict(calls=len(calls),
                                  latency_ms_mean=round(sum(latencies) / len(latencies)) if latencies else None,
                                  cost=None, cost_reason='model_unit_prices_not_configured')


def case_metrics(case):
    extraction = case.get('extraction') or {}
    generation = case.get('generation') or {}
    planning = generation.get('planning') or {}
    profile = extraction.get('profile')
    final = (case.get('dedup') or {}).get('prompt_set') or generation.get('prompt_set')
    return dict(
        check_summary(case),
        profile_schema=schema_valid('BrandProfile', profile),
        prompt_set_schema=schema_valid('PromptSet', final, brand=profile) if final and profile else None,
        prompts=len(final['prompts']) if final else None,
        extraction_repairs=extraction.get('repairs'),
        planning_repairs=planning.get('repairs'),
        generation_repairs=generation.get('repairs'),
        dedup_rounds=len(case.get('dedup_attempts') or []) or None,
        error_code=case.get('error_code'),
        dedup_status=(case.get('dedup') or {}).get('status'),
        model=case.get('model'),
        assessment_version=case.get('assessment_version'),
    )


def run_metrics(run_dir):
    run_dir = Path(run_dir)
    cases = []
    for case_id in CASES:
        path = run_dir / f'uc01-{case_id}.json'
        if path.exists():
            cases.append(case_metrics(read_json(path)))
    budget = read_json(run_dir / 'budget.json')
    calls, latencies, stats = call_stats(budget['calls'])
    stages = {}
    for call in calls:
        stage = stages.setdefault(call['name'], dict(calls=0, tokens=0, latency_ms=0))
        stage['calls'] += 1
        stage['tokens'] += call['usage'].get('totalTokens') or 0
        stage['latency_ms'] += call['usage'].get('latencyMs') or 0
    checked = [value for case in cases for value in (case['profile_schema'], case['prompt_set_schema'])
               if value is not None]
    repairs = [case[key] for case in cases for key in ('extraction_repairs', 'planning_repairs', 'generation_repairs')
               if case[key] is not None]
    return dict(
        stats,
        run=run_dir.name,
        passed=sum(case['passed'] for case in cases), total=len(cases),
        schema_valid=sum(checked), schema_checked=len(checked),
        repairs_total=sum(repairs), repair_steps=len(repairs),
        tokens=budget.get('charged'), token_limit=budget.get('limit'),
        latency_ms_total=sum(latencies), latency_ms_max=max(latencies, default=None),
        cases=cases, stages=stages,
    )


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    print(json.dumps([run_metrics(path) for path in argv], ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
