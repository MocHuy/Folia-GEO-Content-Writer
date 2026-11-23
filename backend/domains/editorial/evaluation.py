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
from ...provider import ProviderError
from ...shared.crypto_utils import digest, now
from .editor import RUBRIC_VERSION, review_article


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


class EditorialEvaluation:
    def __init__(self, client, cases_path=EDITORIAL_EVAL_CASES, report_dir=ROOT / '.local' / 'editorial-model-evals'):
        self.client = client
        self.cases_path = cases_path
        self.report_dir = report_dir
        self._lock = Lock()
        self._progress = None
        self._save_failed = False

    def status(self):
        with self._lock:
            progress, save_failed = self._progress, self._save_failed
            try:
                latest = max(self.report_dir.glob('*.json'), default=None)
                report = json.loads(latest.read_text(encoding='utf-8')) if latest else None
            except (OSError, ValueError):
                raise ApiError(503, 'Chưa đọc được báo cáo đánh giá với Bé Cám.') from None
        unavailable = ('Chưa cấu hình model cho Bé Cám.' if not self.client else
                       'Chưa có bộ bài mẫu UC-05 trên máy chủ.' if not self.cases_path.is_file() else None)
        error = 'Chưa lưu được báo cáo của lượt đánh giá vừa chạy.' if save_failed else None
        return {'unavailable': unavailable, 'progress': progress, 'report': report, 'error': error}

    def reserve(self):
        with self._lock:
            if self._progress is not None:
                raise ApiError(409, 'Bé Cám đang chấm một lượt đánh giá.')
            if self.client is None:
                raise ApiError(503, 'Chưa cấu hình model cho Bé Cám.')
            try:
                dataset = json.loads(self.cases_path.read_text(encoding='utf-8'))
                cases = dataset['cases']
                if not isinstance(cases, list) or not cases or dataset['useCase'] != 'UC-05':
                    raise ValueError('Invalid dataset')
                self.report_dir.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, KeyError, TypeError):
                raise ApiError(503, 'Chưa mở được bộ bài mẫu hoặc thư mục báo cáo UC-05.') from None
            self._save_failed = False
            self._progress = {'completed': 0, 'total': len(cases)}
        return dataset

    def run(self, dataset):
        report = {
            'runId': str(uuid4()), 'startedAt': now(), 'model': self.client.model, 'rubricVersion': RUBRIC_VERSION,
            'datasetVersion': digest(dataset, sort_keys=True), 'labelStatus': dataset.get('labelStatus'),
            'total': len(dataset['cases']), 'cases': [], 'providerCalls': 0, 'error': None,
        }

        def reserve_call():
            if report['providerCalls'] >= report['total'] + 2:
                raise ProviderError('eval_budget', 'Đã hết lượt gọi dành cho bộ đánh giá.')
            report['providerCalls'] += 1

        try:
            client = self.client.with_budget(reserve_call)
            for case in dataset['cases']:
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
                    review, _ = review_article(case['article'], call, case['relatedArticles'])
                except ProviderError as error:
                    trace['error'] = error.code
                    report['error'] = f'Model dừng ở bài {case["id"]} ({error.code}).'
                    break
                result.update(score=review['score'], verdict=review['verdict'],
                              expectedVerdict=case['expected']['verdict'], checks=compare_editor_review(review, case['expected']))
                with self._lock:
                    self._progress = {'completed': len(report['cases']), 'total': report['total']}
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
                report['finishedAt'] = now()
                with TemporaryDirectory(dir=self.report_dir) as directory:
                    pending = Path(directory) / 'report.json'
                    pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                    pending.replace(self.report_dir / f'{report["startedAt"].replace(":", "-")}-{report["runId"]}.json')
            except (OSError, TypeError, ValueError):
                logging.getLogger(__name__).exception('Could not save UC-05 report')
                save_failed = True
            finally:
                with self._lock:
                    self._save_failed = save_failed
                    self._progress = None
