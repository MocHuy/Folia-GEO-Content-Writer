"""Section 6.2 metrics for saved UC01 scenario runs. Reads files only; never calls a model.

Usage: python -m backend.domains.brand.evaluation.uc01_metrics <run_dir> [<run_dir> ...]
       python -m backend.domains.brand.evaluation.uc01_metrics --sets <run_dir> [<run_dir> ...]
A run directory is the output of backend.domains.brand.evaluation.scenarios (uc01-*.json, budget.json).
--sets sums up the question sets of the runs: direct and waived reviews, repairs, refills, tokens and, when
MODEL_PRICE_INPUT and MODEL_PRICE_OUTPUT (USD per million tokens) are set, cost.
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

from backend.domains.brand.evaluation.acceptance import read_json
from backend.contracts.brand_visibility import ContractError, validate_contract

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


def set_calls(calls):
    """Ledger calls of each question set, in order: from its first plan call to the next brief. Runs go
    through their cases one after another; cases that only read a brief have no set."""
    sets, current = [], None
    for call in calls:
        if call['name'].startswith('brand_brief'):
            current = None
        elif call['name'] == 'brand_prompt_plan' and current is None:
            sets.append(current := [])
        if current is not None:
            current.append(call)
    return sets


def set_stats(run_dirs, price=None):
    """Question sets from saved files only. Reviews and repairs cover sets that passed B03; tokens cover every
    set that was started, so a failed one is not hidden."""
    rows, tokens = [], []
    for run_dir in map(Path, run_dirs):
        for path in sorted(run_dir.glob('uc01-*.json')):
            case = read_json(path)
            generation, dedup = case.get('generation') or {}, (case.get('dedup') or {}).get('report') or {}
            if generation.get('quality_review') and generation.get('prompt_set'):
                rows.append((generation, dedup))
        for calls in set_calls(read_json(run_dir / 'budget.json')['calls']):
            used = [call['usage'] for call in calls if call.get('usage')]
            tokens.append([sum(item.get(key) or 0 for item in used) for key in ('inputTokens', 'outputTokens')])
    judgments = [row for generation, _ in rows for row in generation['quality_review']['judgments']]
    waived = [row for row in judgments if row.get('waived')]

    def mean(values, digits=2):
        return round(sum(values) / len(values), digits) if values else None
    return dict(sets=len(rows), questions=len(judgments), accepted_directly=len(judgments) - len(waived), waived=len(waived),
                waived_criteria=dict(Counter(key for row in waived for key in row['waived'])),
                plan_repairs_mean=mean([generation['planning']['repairs'] for generation, _ in rows]),
                question_repairs_mean=mean([generation['repairs'] for generation, _ in rows]),
                rescued_sets=sum(any(step['event'] == 'rescue' for step in generation['trace']) for generation, _ in rows),
                refilled_sets=sum(bool(dedup.get('generator_calls')) for _, dedup in rows),
                started_sets=len(tokens), tokens_mean=mean([sum(pair) for pair in tokens], 0),
                cost_mean_usd=mean([(pair[0] * price['input'] + pair[1] * price['output']) / 1e6 for pair in tokens], 4) if price else None)


def main(argv):
    if not argv or argv == ['--sets']:
        print(__doc__)
        return 2
    if argv[0] == '--sets':
        try:
            price = dict(input=float(os.environ['MODEL_PRICE_INPUT']), output=float(os.environ['MODEL_PRICE_OUTPUT']))
        except (KeyError, ValueError):
            price = None
        print(json.dumps(set_stats(argv[1:], price), ensure_ascii=False, indent=2))
        return 0
    print(json.dumps([run_metrics(path) for path in argv], ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
