"""Offline B02 evaluator. Answer expectations stay here/evals, never in service inputs.

Reads recorded outputs, never generates them. No provider/env/network operations.
Rule checks are partial diagnostics; human semantic rubric is required separately.
"""

from backend.paths import ROOT
import argparse
import json
from pathlib import Path

from backend.contracts.brand_visibility import ContractError, validate_contract

DATASET = ROOT / 'evals/brief-analysis/cases.json'


def pointer(document, path):
    value = document
    for key in path.lstrip('/').split('/'):
        key = key.replace('~1', '/').replace('~0', '~')
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def evaluate(dataset, submissions):
    if submissions.get('measurement_kind') not in ('stub', 'recorded_outputs'):
        raise ValueError('measurement_kind phải là stub hoặc recorded_outputs; không suy ra chất lượng model.')
    records = submissions['records']
    if not isinstance(records, list):
        raise ValueError('records phải là danh sách.')
    ids = [row['case_id'] for row in records]
    allowed = {c['id'] for c in dataset['cases']}
    if len(set(ids)) != len(ids) or not set(ids) <= allowed:
        raise ValueError('Case ID trùng hoặc không thuộc dataset.')
    by_id = {r['case_id']: r for r in records}
    results = []
    for case in dataset['cases']:
        row = by_id.get(case['id'])
        if row is None:
            results.append(dict(case_id=case['id'], status='not_submitted'))
            continue
        result = row.get('result', {})
        profile = result.get('profile') if isinstance(result, dict) else None
        if profile is None:
            results.append(dict(case_id=case['id'], status='no_profile', semantic_review='pending'))
            continue
        try:
            validate_contract('BrandProfile', profile)
        except ContractError:
            results.append(dict(case_id=case['id'], status='invalid_contract', semantic_review='pending'))
            continue
        checks = []

        def check(name, passed):
            checks.append(dict(check=name, passed=bool(passed)))

        check('source_binding', profile['sources'] == [dict(id='brief-1',kind='brief',reference='user:brief',text=case['brief'])])
        exp = case['expected']
        for path, expected in exp['required_values'].items():
            try:
                actual = pointer(profile, path)
                passed = actual == expected
            except (KeyError, IndexError, ValueError, TypeError):
                passed = False
            check('required:' + path, passed)
        for field in exp['empty_fields']:
            check('empty:' + field, profile['attributes'][field] in (None, []))
        for field in exp['missing_fields']:
            check('missing:' + field, field in profile['missing_info'])
        check('confirmed_absent_exact', sorted(profile['confirmed_absent']) == sorted(exp['absent_fields']))
        for field in exp['questions_for']:
            check('question_field:' + field, field in {q['field'] for q in profile['clarification_questions']})
        for path, forbidden in exp['forbidden_values'].items():
            try:
                actual = pointer(profile, path)
            except (KeyError, IndexError, TypeError, ValueError):
                actual = None
            check('forbidden:' + path, not any(v in actual if isinstance(actual, list) else v == actual for v in forbidden))
        check('claims_unverified', all(c['status'] == 'unverified' and c['evidence_refs'] == [] for c in profile['attributes']['claims']))
        review = row.get('review')
        if review is not None:
            if not isinstance(review, dict) or not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip():
                raise ValueError('Review cần reviewer và scores theo rubric.')
            scores = review.get('scores')
            if not isinstance(scores, dict) or set(scores) != set(dataset['rubric']) or any(
                v is not None and (type(v) is not int or v not in (0, 1, 2)) for v in scores.values()
            ):
                raise ValueError('Scores phải đủ rubric; mỗi điểm 0/1/2 hoặc null nếu chưa chấm.')
        results.append(dict(case_id=case['id'], status='checked', rule_checks=checks,
                            semantic_review=review or 'pending'))
    return dict(dataset_version=dataset['dataset_version'], measurement_kind=submissions['measurement_kind'],
                model_accuracy=None, note='Partial rule checks and optional human reviews; no model accuracy is inferred.',
                cases=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description='B02 evaluator offline; không gọi model.')
    parser.add_argument('--predictions', type=Path, help='JSON output đã ghi nhận; không phải input cho generator.')
    args = parser.parse_args(argv)
    dataset = json.loads(DATASET.read_text(encoding='utf-8'))
    if args.predictions is None:
        report = dict(dataset_version=dataset['dataset_version'], cases=len(dataset['cases']),
                      categories=sorted({c['category'] for c in dataset['cases']}),
                      provider_calls=0, model_accuracy=None, rubric=dataset['rubric'],
                      note='Chưa chấm output. Dùng --predictions để kiểm output đã lưu; semantic review riêng.')
    else:
        try:
            report = evaluate(dataset, json.loads(args.predictions.read_text(encoding='utf-8')))
        except (ValueError, OSError, KeyError, TypeError):
            parser.error('File predictions không đúng định dạng B02; xem hướng dẫn evals/brief-analysis/README.md.')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
