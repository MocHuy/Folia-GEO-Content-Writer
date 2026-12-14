"""Admin-triggered evaluation of Bé Cám on the committed UC-05 fixtures."""

import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter
from uuid import uuid4

from ...agent.retrieval import POLICY
from ...api.errors import ApiError
from ...paths import EDITORIAL_EVAL_CASES, ROOT
from backend.contracts.llm_contracts import ProviderError
from ...shared.crypto_utils import digest, now
from .editor import RUBRIC_VERSION, review_article
from .validators import validate_article


def compare_editor_review(report, expected):
    seeded = {item['rule_id']: item['location'] for item in expected['seededFindings'] if item['method'] == 'llm'}
    checks = []
    for item in report['items']:
        if item['method'] != 'llm':
            continue
        rule = item['rule_id']
        checks.append({
            'ruleId': rule, 'passed': item['passed'], 'location': item['location'], 'message': item['message'],
            'suggestion': item['suggestion'], 'expectedPassed': expected['judgeChecks'][rule],
            'expectedLocation': seeded.get(rule),
        })
    return checks


def compare_seeded_findings(review, validation, expected):
    failures = ([('rule', item) for item in validation['issues']] +
                [('llm', item) for item in review['items'] if item['method'] == 'llm' and not item['passed']])
    checks = []
    for seed in expected['seededFindings']:
        reported = sorted({item['location'] for method, item in failures
                           if (method, item['rule_id']) == (seed['method'], seed['rule_id'])})
        checks.append({
            'ruleId': seed['rule_id'], 'method': seed['method'], 'expectedLocation': seed['location'],
            'reportedLocations': reported, 'matched': seed['location'] in reported,
        })
    return checks


def display_findings(validation, model_checks):
    return [
        {'ruleId': item['rule_id'], 'method': 'rule', 'location': item['location'],
         'message': item['message'], 'suggestion': item['suggestion']}
        for item in validation['issues']
    ] + [
        {'method': 'llm', **{key: item[key] for key in ('ruleId', 'location', 'message', 'suggestion')}}
        for item in model_checks if not item['passed']
    ]


def passed_rule_checks(article, validation):
    failed = {item['rule_id'] for item in validation['issues']}
    content = article.get('content', [])
    h2 = [index for index, section in enumerate(content) if section.get('level', 2) == 2]
    positions = {
        'seo-title': ['title'], 'seo-title-keyword': ['title'], 'seo-title-unique': ['title'],
        'seo-meta': ['metaDescription'], 'seo-meta-keyword': ['metaDescription'],
        'seo-h2-keyword': [f'content.{index}.heading' for index in h2[:1]],
        'seo-headings': [f'content.{index}.heading' for index in range(len(content))],
        'geo-answer-first': [f'content.{index}.paragraphs.0' for index in h2],
    }
    return [{'ruleId': item['rule_id'], 'locations': positions.get(item['rule_id']) or ['article']}
            for item in validation['checks'] if item['rule_id'] not in failed]


class EditorialEvaluation:
    def __init__(self, client, cases_path=EDITORIAL_EVAL_CASES, report_dir=ROOT / '.local' / 'editorial-model-evals'):
        self.client = client
        self.cases_path = cases_path
        self.report_dir = report_dir
        self._lock = Lock()
        self._progress = None
        self._save_failed = False

    def _load_dataset(self):
        try:
            dataset = json.loads(self.cases_path.read_text(encoding='utf-8'))
            cases = dataset['cases']
            if not isinstance(cases, list) or not cases or dataset['useCase'] != 'UC-05':
                raise ValueError('Invalid dataset')
            return dataset
        except (OSError, ValueError, KeyError, TypeError):
            raise ApiError(503, 'Chưa mở được bộ bài mẫu UC-05.') from None

    def _case(self, dataset, case_id):
        case = next((case for case in dataset['cases'] if case['id'] == case_id), None)
        if case is None:
            raise ApiError(404, 'Không tìm thấy bài mẫu UC-05.')
        return case

    def _read_report(self, path):
        try:
            return json.loads(path.read_text(encoding='utf-8')) if path else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise ApiError(503, 'Chưa đọc được báo cáo đánh giá với Bé Cám.') from None

    def status(self):
        with self._lock:
            progress, save_failed = self._progress, self._save_failed
            report = self._read_report(max(self.report_dir.glob('*.json'), default=None))
        unavailable = ('Chưa cấu hình model cho Bé Cám.' if not self.client else
                       'Chưa có bộ bài mẫu UC-05 trên máy chủ.' if not self.cases_path.is_file() else None)
        error = 'Chưa lưu được báo cáo của lượt đánh giá vừa chạy.' if save_failed else None
        return {'unavailable': unavailable, 'progress': progress, 'report': report, 'error': error}

    def case_list(self):
        return [{'id': case['id'], 'title': case['article']['title']}
                for case in self._load_dataset()['cases']]

    def inspect_case(self, case_id):
        dataset = self._load_dataset()
        case = self._case(dataset, case_id)
        article = case['article']
        expected = case['expected']
        version = digest(dataset, sort_keys=True)
        with self._lock:
            progress = self._progress
            reports = (
                ('suite', self._read_report(max(self.report_dir.glob('*.json'), default=None))),
                ('single', self._read_report(self.report_dir / 'individual' / f'{case_id}.json')),
            )
            save_failed = self._save_failed
        available = [
            (kind, report, result) for kind, report in reports if report and report.get('datasetVersion') == version
            for result in report['cases'] if result['id'] == case_id
        ]
        latest = max(available, key=lambda entry: (entry[1]['finishedAt'], entry[0] == 'single'), default=None)
        review = None
        if latest:
            kind, report, result = latest
            model_checks = result.get('checks')
            findings = result.get('findings')
            rule_passes = result.get('passedRules')
            recomputed_rules = model_checks is not None and (findings is None or rule_passes is None)
            if recomputed_rules:
                validation = validate_article(article, case['relatedArticles'])
                if findings is None:
                    findings = display_findings(validation, model_checks)
                if rule_passes is None:
                    rule_passes = passed_rule_checks(article, validation)
            review = {
                'model': report['model'], 'finishedAt': report['finishedAt'], 'source': kind,
                'score': result.get('score'), 'verdict': result.get('verdict'), 'findings': findings or [],
                'checks': model_checks or [],
                'passedRules': rule_passes or [],
                'recomputedRules': recomputed_rules,
                'error': report.get('error') if model_checks is None else None,
            }
        return {
            'article': {key: article[key] for key in ('title', 'excerpt', 'metaDescription', 'keyword', 'content', 'targetPrompts')},
            'expectedVerdict': expected['verdict'],
            'expectedFindings': [{'ruleId': item['rule_id'], 'method': item['method'],
                                  'location': item['location'], 'reason': item['reason']}
                                 for item in expected['seededFindings']],
            'review': review, 'progress': progress,
            'unavailable': 'Chưa cấu hình model cho Bé Cám.' if not self.client else None,
            'error': 'Chưa lưu được báo cáo của lượt đánh giá vừa chạy.' if save_failed else None,
        }

    def reserve(self, case_id=None):
        with self._lock:
            if self._progress is not None:
                raise ApiError(409, 'Bé Cám đang chấm một lượt đánh giá.')
            if self.client is None:
                raise ApiError(503, 'Chưa cấu hình model cho Bé Cám.')
            dataset = self._load_dataset()
            if case_id is not None:
                self._case(dataset, case_id)
            directory = self.report_dir / 'individual' if case_id is not None else self.report_dir
            try:
                directory.mkdir(parents=True, exist_ok=True)
            except OSError:
                raise ApiError(503, 'Chưa mở được thư mục báo cáo UC-05.') from None
            self._save_failed = False
            self._progress = ({'completed': 0, 'total': 1, 'caseId': case_id} if case_id is not None else
                              {'completed': 0, 'total': len(dataset['cases'])})
        return dataset

    def run(self, dataset, case_id=None):
        cases = [self._case(dataset, case_id)] if case_id is not None else dataset['cases']
        report = {
            'runId': str(uuid4()), 'startedAt': now(), 'model': self.client.model, 'rubricVersion': RUBRIC_VERSION,
            'datasetVersion': digest(dataset, sort_keys=True), 'labelStatus': dataset.get('labelStatus'),
            'total': len(cases), 'cases': [], 'providerCalls': 0, 'error': None,
        }

        def reserve_call():
            if report['providerCalls'] >= report['total'] + 2:
                raise ProviderError('eval_budget', 'Đã hết lượt gọi dành cho bộ đánh giá.')
            report['providerCalls'] += 1

        try:
            client = self.client.with_budget(reserve_call)
            for case in cases:
                trace = {'caseId': case['id'], 'sequence': len(report['cases']) + 1, 'startedAt': now()}
                result = {'id': case['id'], 'title': case['article']['title'], 'trace': trace}
                report['cases'].append(result)

                def call(node, system, payload, schema, name, max_tokens, validate_output):
                    started = perf_counter()
                    before = report['providerCalls']
                    trace.update(node=node, schema=name, promptVersion=digest(POLICY + system),
                                 inputHash=digest(payload, sort_keys=True))
                    try:
                        response = client.json(system=system, user=json.dumps(payload, ensure_ascii=False),
                                               schema=schema, name=name, maxTokens=max_tokens)
                        trace.update(model=response['model'], usage=response['usage'])
                        validate_output(response['data'])
                        return response['data']
                    finally:
                        trace.update(durationMs=round((perf_counter() - started) * 1000),
                                     providerCalls=report['providerCalls'] - before)

                try:
                    review, validation = review_article(case['article'], call, case['relatedArticles'])
                except ProviderError as error:
                    trace['error'] = error.code
                    report['error'] = f'Model dừng ở bài {case["id"]} ({error.code}).'
                    break
                checks = compare_editor_review(review, case['expected'])
                result.update(score=review['score'], verdict=review['verdict'],
                              expectedVerdict=case['expected']['verdict'],
                              checks=checks, findings=display_findings(validation, checks),
                              passedRules=passed_rule_checks(case['article'], validation),
                              seededChecks=compare_seeded_findings(review, validation, case['expected']))
                with self._lock:
                    self._progress = {**self._progress, 'completed': len(report['cases'])}
        except Exception:
            logging.getLogger(__name__).exception('UC-05 evaluation failed')
            report['error'] = 'Đánh giá với Bé Cám dừng do lỗi xử lý.'
        finally:
            save_failed = False
            try:
                checks = [check for case in report['cases'] for check in case.get('checks', [])]
                seeded = [check for check in checks if check['expectedLocation'] is not None]
                report['agreement'] = {
                    'matched': sum(check['passed'] == check['expectedPassed'] for check in checks), 'total': len(checks),
                }
                report['detected'] = {
                    'matched': sum(not check['passed'] and check['location'] == check['expectedLocation'] for check in seeded),
                    'total': len(seeded),
                }
                localized = [check for case in report['cases'] for check in case.get('seededChecks', [])
                             if check['expectedLocation'] != 'article']
                report['localizedDetection'] = {
                    'matched': sum(check['matched'] for check in localized), 'total': len(localized),
                }
                report['finishedAt'] = now()
                filename = f'{report["startedAt"].replace(":", "-")}-{report["runId"]}.json'
                target = (self.report_dir / 'individual' / f'{case_id}.json' if case_id is not None else
                          self.report_dir / filename)
                with TemporaryDirectory(dir=target.parent) as directory:
                    pending = Path(directory) / 'report.json'
                    pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                    pending.replace(target)
            except (OSError, TypeError, ValueError):
                logging.getLogger(__name__).exception('Could not save UC-05 report')
                save_failed = True
            finally:
                with self._lock:
                    self._save_failed = save_failed
                    self._progress = None
