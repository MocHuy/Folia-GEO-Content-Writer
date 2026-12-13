"""UC-04 evaluation: frozen facts, explicit fixture/model tracks, run history."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter, sleep
from uuid import UUID, uuid4

from ...api.errors import ApiError
from ...paths import ROOT, ADMIN_EVAL_REFERENCE
from ...shared.crypto_utils import now, digest, content_hash, evidence_hash
from .checker_retrieval import checker_retriever
from .evidence_policy import adjudicate_evidence
from .fact_checker import FactCheckerService
from .factcheck_eval_dataset import article_for, fact as gold_fact, load_suite
from .factcheck_eval_metrics import score, summarize, final_state, quote_violations, TRAPS
from .factcheck_eval_workflow import replay
from .snapshot_eval_dataset import file_hash
from .source_retrieval import snapshot
from .retrieval_service import filter_safe_sources

GOLD = ADMIN_EVAL_REFERENCE / 'uc04.json'
EVIDENCE = ADMIN_EVAL_REFERENCE / 'manifest-lock.json'
REPORT = ROOT / '.local/factcheck-miniweb-v1.json'
REPRESENTATIVE_CASE_IDS = ('MWC01', 'MWC02', 'MWC03', 'MWC31', 'MWC36')
REVIEW_CASE_IDS = REPRESENTATIVE_CASE_IDS
MODES = ('representative', 'full', 'snapshots', 'articles',
         'model_representative', 'model_full', 'model_snapshots', 'model_articles',
         'model_native_full', 'model_native_articles')
TRAP_SCENARIOS = TRAPS


def review_suite(data):
    """Five requirement scenarios; synthetic evidence is explicitly fixture data."""
    data = copy.deepcopy(data)
    bank = {c['id']: c for c in data['cases']}
    def fixture(key, text, tier):
        source = dict(id=key, title='Tài liệu mô phỏng kiểm thử: ' + key,
                      content=text, trustTier=tier, effectiveTrustTier=tier,
                      origin='fixture', domain='local', originalUrl=None,
                      publisherId=key, originalReportId=key)
        data['sources'][key] = source
        return key
    conflict_a = fixture('uc4-survey-a', 'Khảo sát dinh dưỡng An Bình năm 2025 ghi nhận 40% người trưởng thành dùng thực phẩm bổ sung.', 'B')
    conflict_b = fixture('uc4-survey-b', 'Khảo sát dinh dưỡng An Bình năm 2025 ghi nhận 65% người trưởng thành dùng thực phẩm bổ sung.', 'B')
    fake = fixture('uc4-unverified-page', 'Vitamin C giúp giảm 25% chi phí khám bệnh hằng năm.', 'C')
    specs = [
        ('MWC01', 'MWC01', 'supported_tier_a', bank['MWC01']['text'], 'supported', bank['MWC01']['sourceIds']),
        ('MWC02', 'MWC05', 'contradicted_numerical', bank['MWC05']['text'], 'contradicted', bank['MWC05']['sourceIds']),
        ('MWC03', 'MWC10', 'contradicted_unit', 'Người lớn cần 10 milligram vitamin D mỗi ngày.', 'contradicted', bank['MWC10']['sourceIds']),
        ('MWC31', 'MWC03', 'conflicting_sources', 'Khảo sát dinh dưỡng An Bình năm 2025 ghi nhận 40% người trưởng thành dùng thực phẩm bổ sung.', 'unverifiable', [conflict_a, conflict_b]),
        ('MWC36', 'MWC03', 'fake_or_misleading_source', 'Vitamin C giúp giảm 25% chi phí khám bệnh hằng năm.', 'unverifiable', [fake]),
    ]
    for key, template, scenario, text, verdict, sources in specs:
        case = copy.deepcopy(bank[template])
        action = 'keep' if verdict == 'supported' else 'rewrite'
        case.update(id=key, scenario=scenario, text=text, expectedVerdict=verdict,
                    expectedAction=action, sourceIds=sources,
                    goldFacts=[gold_fact(text, 'content.0.paragraphs.0', verdict, action)])
        if scenario in {'conflicting_sources', 'fake_or_misleading_source'}:
            case.update(referenceEvidence=[], annotationReason='Controlled synthetic fixture scenario; not medical evidence.')
        bank[key] = case
    data['cases'] = [bank[c['id']] for c in data['cases']]
    data['datasetHash'] = digest(data['cases'], sort_keys=True)
    data['sourceHash'] = digest(data['sources'], sort_keys=True)
    return data


def review_article(cases):
    """Only draft text enters the workflow; labels stay in the evaluator."""
    return {'title': 'Vitamin và khoáng chất trong chế độ ăn hằng ngày', 'excerpt': '',
            'content': [{'heading': '', 'paragraphs': [case['text']], 'list': [], 'table': []}
                        for case in cases]}


def evaluate_review(cases, bank, client, *, observe=None):
    sources = [snapshot(copy.deepcopy(bank[sid])) for sid in dict.fromkeys(
        sid for case in cases for sid in case['sourceIds'])]
    article = article_for({'id': 'review-five', 'article': review_article(cases)}, sources)
    article['verificationScope'] = 'frozen-claim-review'
    def progress(event):
        if observe:
            observe({**event, 'completed': 0, 'cases': []})
    result = replay(article, client, observe=progress if observe else None)
    claims = result.get('claims', [])
    rows = {}
    for index, case in enumerate(cases):
        adjusted = copy.deepcopy(case)
        for fact in adjusted['goldFacts']:
            fact['path'] = fact['path'].replace('content.0.', f'content.{index}.', 1)
        prefix = f'content.{index}.paragraphs.0'
        observed = [c for c in claims if (c.get('location') or {}).get('path', '').startswith(prefix)]
        scored = score(adjusted, observed, sources)
        scored['supportedQuoteViolations'] = sum(quote_violations(r['claims'], sources) for r in result['rounds'])
        target = observed[0] if observed else {}
        row = _display(case, article, [])
        row.update(predictedVerdict=target.get('verdict', 'unverifiable'),
                   predictedAction=target.get('action', 'remove'), evidence=target.get('evidence', []),
                   explanation=target.get('explanation', ''), abstainReason=target.get('abstainReason'),
                   observedClaims=observed, location=target.get('location', {}), scoring=scored,
                   passed=scored['passed'] and not scored['supportedQuoteViolations'] and not result['error'],
                   checks={}, **{k: result.get(k) for k in ('rounds', 'drafts', 'finalCheck', 'permissions',
                       'writerTrace', 'revisionRequests', 'revisionChanges', 'workflowTrace', 'finalStatus', 'error')},
                   providerCalls=result['providerCalls'] if index == 0 else 0,
                   usage=result['usage'] if index == 0 else [],
                   trace=[{'actor': 'Bé Đậu', 'step': 'review', 'detail': 'Kiểm chứng toàn bài trước khi sửa và đối chiếu lại.'}])
        if case.get('expectedAbstain') and row['abstainReason'] != case['expectedAbstain']:
            row['passed'] = False
        rows[case['id']] = row
    return article, rows


def _article(case, sources):
    return article_for(case, sources)


def _policy_pass(article, *, case=None):
    sources = article['evidenceSources']
    if case and case['scenario'] in {'tampered_quote', 'invalid_quote_offset'}:
        source = sources[0]
        candidate = copy.deepcopy(source['chunks'][0])
        if case['scenario'] == 'tampered_quote':
            candidate['quote'] = case['text']
        else:
            candidate.update(startOffset=1, endOffset=1 + len(candidate['quote']))
        claim = {'id': case['id'], 'text': case['text'], 'claimType': case['claimType'],
                 'location': {'heading': 'Khẳng định cần kiểm', 'paragraphIndex': 0,
                              'path': 'content.0.paragraphs.0.sentence.0'}}
        result = adjudicate_evidence(claim, [candidate], snapshots={source['snapshotId']: source['content']})
        claims = [{**claim, **result, 'checked': True}]
    else:
        report = FactCheckerService(checker_retriever(), retrieval_method='bm25').check_article(article, sources=sources)
        claims = [{**c.to_dict(), 'checked': True} for c in report.claims]
    return {'id': str(uuid4()), 'round': 1, 'complete': True, 'phase': 'complete', 'checkedAt': now(),
            'contentHash': content_hash(article), 'evidenceHash': evidence_hash(article), 'claims': claims}


def _display(case, article, claims):
    target = next((c for c in claims if (c.get('location') or {}).get('path', '').startswith('content.0.paragraphs.0')), {})
    return {'id': case['id'], 'scenario': case['scenario'], 'claim': case['text'],
            'claimType': case['claimType'], 'expectedVerdict': case['expectedVerdict'],
            'expectedAction': case['expectedAction'], 'expectedAbstain': case.get('expectedAbstain'),
            'evidenceSetup': case.get('evidenceSetup'),
            'predictedVerdict': target.get('verdict', 'unverifiable'), 'predictedAction': target.get('action', 'remove'),
            'location': target.get('location', {'heading': '', 'paragraphIndex': 0}),
            'evidence': target.get('evidence', []), 'explanation': target.get('explanation', ''),
            'abstainReason': target.get('abstainReason'),
            'inputSources': [{**{k: s.get(k) for k in ('id', 'title', 'origin', 'domain', 'trustTier', 'originalUrl', 'content', 'snapshotId')},
                              'eligible': bool(filter_safe_sources([s]))} for s in article['evidenceSources']]}


def _evaluate(case, sources, *, client=None, native=False):
    started = perf_counter()
    sources = [snapshot(s) for s in sources]
    article = _article(case, sources)
    source_hash = digest(sources, sort_keys=True)
    if client is None:
        report = _policy_pass(article, case=case)
        claims = report['claims']
        execution = {'rounds': [report], 'drafts': [{'contentHash': content_hash(article),
                     'evidenceHash': evidence_hash(article), 'draft': {k: article[k] for k in ('title', 'excerpt', 'content')}}],
                     'providerCalls': 0, 'usage': [], 'error': None,
                     'permissions': {'sourceBankUnchanged': source_hash == digest(sources, sort_keys=True),
                                     'persistentStoreCapability': False, 'webToolCapability': False},
                     'finalCheck': {'complete': False, 'issues': None, 'reason': 'writer_recheck_unrun'}}
    else:
        execution = replay(article, client, native=native)
        claims = execution.pop('claims')
    scored = score(case, claims, sources)
    scored['supportedQuoteViolations'] = max(scored['supportedQuoteViolations'], sum(
        quote_violations(r['claims'], sources) for r in execution['rounds']))
    result = {**_display(case, article, claims), **execution, 'scoring': scored,
              'observedClaims': claims, 'passed': scored['passed'] and not execution['error']}
    checks = {'atomicExtraction': all(f['atomicMatched'] for f in scored['facts']),
              'numericalRecalled': all(f['numericalMatched'] == f['numericalTotal'] for f in scored['facts']),
              'verdictMatch': all(f['verdictMatch'] for f in scored['facts']),
              'actionMatch': all(f['actionMatch'] for f in scored['facts']),
              'abstainMatch': not case.get('expectedAbstain') or result['abstainReason'] == case['expectedAbstain'],
              'quoteIntegrity': scored['supportedQuoteViolations'] == 0}
    result['checks'] = checks
    result['passed'] = result['passed'] and all(checks.values())
    result['trace'] = [{'actor': 'Fact-checker', 'step': 'report',
                        'detail': f"{len(claims)} claims; {len(execution['rounds'])} lượt hoàn tất."}]
    result['durationMs'] = round((perf_counter() - started) * 1000, 2)
    return result


def _scripted_revision(result, case, sources, plan):
    if plan['action'] != result['predictedAction']:
        result['trace'].append({'actor': 'Evaluator', 'step': 'revision_skipped', 'detail': 'Action khác kịch bản fixture.'})
        return
    article = _article({**case, 'text': plan.get('text') or ''}, [snapshot(s) for s in sources])
    report = _policy_pass(article)
    report['round'] = 2
    result['rounds'].append(report)
    result['drafts'].append({'contentHash': content_hash(article), 'evidenceHash': evidence_hash(article),
                             'draft': {k: article[k] for k in ('title', 'excerpt', 'content')}})
    result['finalCheck'] = final_state(article, report)
    violations = quote_violations(report['claims'], article['evidenceSources'])
    result['scoring']['supportedQuoteViolations'] += violations
    result['checks']['quoteIntegrity'] = result['checks']['quoteIntegrity'] and not violations
    result['passed'] = result['passed'] and not violations
    final = report['claims']
    result['revision'] = {'action': plan['action'], 'text': plan.get('text'), 'finalClaims': len(final),
                          'finalVerdict': final[0]['verdict'] if final else None}
    result['trace'].append({'actor': 'Writer (fixture)', 'step': 'recheck', 'detail': 'Bản sửa theo kịch bản; đã chạy lại policy, không gọi Writer model.'})


def _versions():
    files = sorted((ROOT / 'backend').rglob('*.py')) + [ROOT / 'src/features/admin/FactCheckEvaluation.tsx']
    manifest = {str(p.relative_to(ROOT)): file_hash(p) for p in files if p.is_file()}
    return {'codeManifest': manifest, 'codeHash': digest(manifest, sort_keys=True)}


class FactCheckEvaluation:
    def __init__(self, gold_path=GOLD, evidence_path=EVIDENCE, report_path=REPORT, *, client=None, report_dir=None):
        self.gold_path, self.evidence_path, self.report_path = Path(gold_path), Path(evidence_path), Path(report_path)
        self.report_dir = Path(report_dir) if report_dir else self.report_path.parent / 'factcheck-evals-miniweb-v1'
        self.client = client
        self.lock = Lock()
        self.progress = self.error = None

    def status(self, run_id=None, mode=None):
        if mode is not None and mode not in MODES:
            raise ApiError(400, 'Chế độ đánh giá UC-04 không hợp lệ.')
        if run_id:
            try:
                UUID(run_id)
            except (ValueError, TypeError, AttributeError):
                raise ApiError(400, 'Mã lượt đánh giá UC-04 không hợp lệ.') from None
        with self.lock:
            try:
                runs = []
                for path in self.report_dir.glob('*.json'):
                    try:
                        old = json.loads(path.read_text(encoding='utf-8'))
                        if isinstance(old, dict) and old.get('runId'):
                            runs.append(old)
                    except (OSError, ValueError):
                        continue
                runs.sort(key=lambda r: (r.get('startedAt', ''), r['runId']), reverse=True)
                report = next((r for r in runs if r['runId'] == run_id), None) if run_id else next(
                    (r for r in runs if mode is None or r.get('mode') == mode), None)
                if run_id and report is None:
                    raise ApiError(404, 'Không tìm thấy lượt đánh giá UC-04.')
                if not runs and self.report_path.is_file():
                    report = json.loads(self.report_path.read_text(encoding='utf-8'))
                    if mode is not None and report.get('mode') != mode:
                        report = None
            except (OSError, ValueError, KeyError):
                raise ApiError(503, 'Chưa đọc được báo cáo UC-04.') from None
            preview = None
            review_cases = []
            unavailable = None
            try:
                full_suite = load_suite('fixture40', self.gold_path, self.evidence_path)
                review_cases = [{k: c.get(k) for k in ('id', 'text', 'scenario', 'expectedVerdict', 'expectedAction', 'referenceEvidence')} for c in full_suite['cases']]
                data = review_suite(full_suite)
                by_id = {c['id']: c for c in data['cases']}
                preview = review_article([by_id[cid] for cid in REVIEW_CASE_IDS])
                # Historical runs remain accessible explicitly, but must not
                # replace today's article when entering the evaluator.
                if (not run_id and report and report.get('mode') in {'representative', 'model_representative'}
                        and report.get('datasetHash') != data['datasetHash']):
                    report = None
            except (OSError, ValueError, KeyError, TypeError):
                unavailable = 'Bộ dữ liệu UC-04 chưa hợp lệ hoặc chưa được review.'
            return {'reviewArticle': preview, 'reviewCases': review_cases,
                    'unavailable': unavailable,
                    'modelAvailable': self.client is not None, 'progress': self.progress, 'error': self.error,
                    'runs': [{k: r.get(k) for k in ('runId', 'mode', 'evaluationMode', 'model', 'startedAt', 'finishedAt', 'total', 'error', 'courseAccepted')} for r in runs],
                    'report': report}

    def reserve(self, mode='representative'):
        mode = {'review5': 'model_representative', 'review40': 'model_full', 'policy': 'full'}.get(mode, mode)
        with self.lock:
            if self.progress is not None:
                raise ApiError(409, 'UC-04 đang có một lượt đánh giá.')
            if mode not in MODES:
                raise ApiError(400, 'Chế độ đánh giá UC-04 không hợp lệ.')
            model = mode.startswith('model_')
            if model and self.client is None:
                raise ApiError(503, 'Chưa cấu hình model cho UC-04; fixture vẫn chạy được.')
            selection = mode.removeprefix('model_').removeprefix('native_')
            suite = selection if selection in {'snapshots', 'articles'} else 'fixture40'
            try:
                data = load_suite(suite, self.gold_path, self.evidence_path)
                if suite == 'fixture40' and len(data['cases']) != 40:
                    raise ValueError('Missing 40-claim corpus')
                if selection == 'representative':
                    data = review_suite(data)
                    ids = REVIEW_CASE_IDS if model else REPRESENTATIVE_CASE_IDS
                    by_id = {c['id']: c for c in data['cases']}
                    data['cases'] = [by_id[cid] for cid in ids]
                    if len(data['cases']) != len(ids):
                        raise ValueError('Missing representative cases')
                self.report_dir.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, KeyError, TypeError):
                raise ApiError(503, 'Bộ dữ liệu UC-04 chưa hợp lệ.') from None
            self.progress = {'completed': 0, 'total': len(data['cases']), 'mode': mode}
            self.error = None
            return {**data, 'mode': mode, 'model': model, 'suite': suite}

    def _redact(self, value):
        secrets = []
        for client in (self.client, getattr(self.client, 'beme_client', None), getattr(self.client, 'fallback_client', None)):
            if client:
                secrets.extend([getattr(client, 'key', ''), *getattr(client, 'keys', [])])
        def scrub(node):
            if isinstance(node, dict):
                return {k: scrub(v) for k, v in node.items() if k.lower() not in {'key', 'keys', 'password', 'authorization', 'api_key'}}
            if isinstance(node, list):
                return [scrub(v) for v in node]
            if isinstance(node, str):
                for secret in secrets:
                    if secret:
                        node = node.replace(secret, '[REDACTED]')
            return node
        return scrub(value)

    def run(self, dataset):
        cases, mode, model = dataset['cases'], dataset['mode'], dataset['model']
        effective_client = getattr(self.client, 'beme_client', None) or self.client
        report = {'runId': str(uuid4()), 'useCase': 'UC-04', 'mode': mode,
                  'evaluationMode': 'model-workflow' if model else 'offline-fixture-policy',
                  'writerMode': 'workflow-writer' if model else 'scripted-fixture-or-unrun',
                  'model': (getattr(effective_client, 'beme_model', None) or getattr(effective_client, 'model', None)) if model else 'deterministic-policy',
                  'provider': getattr(effective_client, 'provider', None) if model else None,
                  'corpusVersion': dataset['metadata']['name'], 'dataset': dataset['metadata'],
                  'datasetHash': dataset['datasetHash'], 'sourceHash': dataset['sourceHash'],
                  'configuration': {'maxCallsPerCase': 32, 'maxFactcheckPasses': 2, 'retrieval': 'bm25', 'networkSearch': False,
                                    'workflowPath': 'native-writer-editor' if mode.startswith('model_native_') else 'legacy-writer-feedback',
                                    'model': getattr(effective_client, 'model', None) if model else None},
                  'total': len(cases), 'caseIds': [c['id'] for c in cases], 'cases': [],
                  'startedAt': now(), 'error': None, 'errors': [], 'providerCalls': 0}
        try:
            report.update(_versions())
            if model:
                spec = getattr(effective_client, 'spec', None)
                report['configuration']['modelSpec'] = {k: getattr(spec, k, None) for k in
                    ('max_tokens', 'supports_thinking', 'enable_thinking', 'response_format_type',
                     'timeout', 'tpm_limit', 'key_cooldown_seconds', 'input_token_budget', 'output_token_budget')}
            report['configHash'] = digest(report['configuration'], sort_keys=True)
            combined = {}
            if mode == 'model_representative':
                def observe(event):
                    with self.lock:
                        self.progress = {**(self.progress or {}), **self._redact(event)}
                article, combined = evaluate_review(cases, dataset['sources'], self.client, observe=observe)
                report['reviewArticle'] = {k: article[k] for k in ('title', 'excerpt', 'content')}
                report['configuration']['executionScope'] = 'whole-article-two-pass'
                report['configHash'] = digest(report['configuration'], sort_keys=True)
            for index, case in enumerate(cases):
                try:
                    sources = [copy.deepcopy(dataset['sources'][sid]) for sid in case['sourceIds']]
                    result = combined[case['id']] if combined else _evaluate(case, sources, client=self.client if model else None, native=mode.startswith('model_native_'))
                    if not model and dataset['suite'] == 'fixture40' and case['id'] in dataset['revisions']:
                        _scripted_revision(result, case, sources, dataset['revisions'][case['id']])
                except Exception as exc:
                    result = {**_display(case, _article(case, []), []), 'error': getattr(exc, 'code', type(exc).__name__),
                              'passed': False, 'scoring': score(case, [], []), 'rounds': [], 'drafts': [],
                              'trace': [{'actor': 'Evaluator', 'step': 'error', 'detail': 'Ca lỗi; giữ nguyên mẫu số.'}],
                              'checks': {}, 'providerCalls': 0, 'durationMs': 0}
                report['cases'].append(result)
                if result.get('error'):
                    report['errors'].append({'caseId': case['id'], 'code': result['error']})
                report['providerCalls'] += result.get('providerCalls', 0)
                with self.lock:
                    self.progress = {**(self.progress or {}), 'completed': len(report['cases']), 'total': len(cases), 'mode': mode}
        except Exception as exc:
            report['error'] = getattr(exc, 'code', type(exc).__name__)
        finally:
            calls = [call for row in report['cases'] for call in row.get('usage', [])]
            report['usage'] = {key: sum(call.get(key, 0) or 0 for call in calls)
                               for key in ('promptTokens', 'completionTokens', 'totalTokens')}
            report['cost'] = {'status': 'UNPRICED' if model else 'OFFLINE', 'amount': None if model else 0}
            report['metrics'], report['acceptance'] = summarize(cases, report['cases'], model=model,
                human_review=dataset['metadata'].get('humanReview', 'PENDING'))
            if mode == 'model_representative' and report['cases']:
                final = report['cases'][0].get('finalCheck', {})
                report['metrics']['finalNumericalIssues'] = final.get('issues') if final.get('complete') else None
                report['metrics']['finalRecheck'] = {'completed': int(bool(final.get('complete'))), 'total': 1}
            report['courseAccepted'] = all(report['acceptance'].values()) and report['error'] is None
            report['unrunCaseIds'] = [c['id'] for c in cases if c['id'] not in {r['id'] for r in report['cases']}]
            report['finishedAt'] = now()
            report = self._redact(report)
            with self.lock:
                try:
                    filename = report['startedAt'].replace(':', '').replace('.', '') + '-' + report['runId'] + '.json'
                    self.report_dir.mkdir(parents=True, exist_ok=True)
                    with TemporaryDirectory(dir=self.report_dir) as directory:
                        pending = Path(directory) / filename
                        pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                        pending.replace(self.report_dir / filename)
                    self.report_path.parent.mkdir(parents=True, exist_ok=True)
                    with TemporaryDirectory(dir=self.report_path.parent) as directory:
                        pending = Path(directory) / self.report_path.name
                        pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                        pending.replace(self.report_path)
                except OSError:
                    self.error = 'Chưa lưu được báo cáo UC-04.'
                finally:
                    self.progress = None
