"""Read-only UC07 evidence index for the admin acceptance page. Reads files and SQLite only.

- Scenario runs: .local/scenario-uc07-* written by backend.brand_scenario_trial --suite uc07.
- Before/after measurements: visibility_jobs in the global store and every newsroom store,
  opened read-only and projected with the same code as the newsroom page.
Never creates a client, never calls a model or search provider.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .brand_acceptance import read_json as _read
from .paths import ROOT
from .uc01_metrics import call_stats, check_summary
from .uc01_runs import _iso

CASES = ('brand', 'alias', 'competitor-only', 'negative', 'restart-halfway', 'retry-429')
ANSWER_CASES = CASES[:4]


def run_directories(root=None):
    local = Path(root or ROOT) / '.local'
    return [(f'trial-{path.name}', path) for path in sorted(local.glob('scenario-uc07-*'))
            if path.is_dir() and (path / 'budget.json').is_file()]


def _case_summary(case):
    return dict(check_summary(case), formal_mini_web=bool(case.get('formal_mini_web')),
                controlled_faults=bool(case.get('controlled_faults')))


def summarize_run(run_id, path):
    stamps = [item.stat().st_mtime for item in path.iterdir() if item.is_file()]
    base = dict(id=run_id, name=path.name, started_at=_iso(min(stamps)), updated_at=_iso(max(stamps)))
    try:
        raw = {case: _read(path / f'uc07-{case}.json') for case in CASES if (path / f'uc07-{case}.json').is_file()}
        cases = [_case_summary(value) for value in raw.values()]
        budget = _read(path / 'budget.json')
    except (OSError, ValueError, KeyError, TypeError):
        return dict(base, readable=False)
    _, _, stats = call_stats(budget.get('calls', []))
    models = {raw[case].get('model') for case in ANSWER_CASES if case in raw}
    models.discard(None)
    return dict(base, **stats, readable=True, cases=cases, passed=sum(case['passed'] for case in cases), total=len(cases),
                formal_mini_web=any(case['formal_mini_web'] for case in cases),
                model=sorted(models)[0] if len(models) == 1 else None,
                tokens=budget.get('charged'), token_limit=budget.get('limit'))


def list_scenario_runs(root=None):
    runs = [summarize_run(*item) for item in run_directories(root)]
    return sorted(runs, key=lambda run: run['started_at'], reverse=True)


def _answer_case(case):
    responses = []
    for row in case.get('responses', []):
        answer = row.get('answer') or {}
        analysis = answer.get('analysis') or {}
        responses.append(dict(
            repeat=row.get('repeat'), text=(answer.get('response') or {}).get('text', ''),
            mentions=[dict(entity=m['entity'], start=m['start'], end=m['end'], quote=m.get('quote', ''),
                           sentiment=m.get('sentiment')) for m in analysis.get('mentions', [])],
            citations=[dict(title=c.get('title'), url=c.get('url'), quote=c.get('quote', ''),
                            brand_domain=bool(c.get('brand_domain'))) for c in analysis.get('citations', [])],
            metrics=analysis.get('metrics') or {}, competitor_mentions=analysis.get('competitor_mentions'),
            tokens=(row.get('usage') or {}).get('totalTokens')))
    return dict(question=case.get('question'), corpus_origin=case.get('corpus_origin'), responses=responses)


def _state_case(case):
    detail = case.get('result') or {}
    result = detail.get('result') or {}
    midpoint = ((case.get('midpoint') or {}).get('result') or {}).get('progress')
    attempts = detail.get('attempt_log') or []
    statuses = {}
    for entry in attempts:
        statuses[entry.get('status')] = statuses.get(entry.get('status'), 0) + 1
    tasks = result.get('tasks') or []
    return dict(midpoint=midpoint, progress=result.get('progress'), attempts=len(attempts), attempt_statuses=statuses,
                provider_calls=(result.get('usage') or {}).get('provider_calls'),
                cache_hits=sum((task.get('usage') or {}).get('cache_hits') or 0 for task in tasks),
                max_attempts=max((task.get('attempts') or 0 for task in tasks), default=0),
                backoff_seconds=case.get('scheduled_backoff_seconds') or [],
                errors=sorted({entry.get('error') for entry in attempts if entry.get('error')}),
                input_origin=case.get('input_origin'))


def run_detail(run_id, root=None):
    match = next((item for item in run_directories(root) if item[0] == run_id), None)
    if match is None:
        return None
    _, path = match
    cases = []
    for case_id in CASES:
        file = path / f'uc07-{case_id}.json'
        if not file.is_file():
            cases.append(dict(case_id=case_id, available=False))
            continue
        case = _read(file)
        body = _answer_case(case) if case_id in ANSWER_CASES else _state_case(case)
        cases.append(dict(_case_summary(case), available=True, **body))
    return dict(cases=cases)


class _ReadOnlyStore:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(f'file:{self.path.as_posix()}?mode=ro', uri=True, timeout=5)
        try:
            yield db
        finally:
            db.close()


def _newsroom_names(global_db):
    try:
        with _ReadOnlyStore(global_db).connect() as db:
            return dict(db.execute('SELECT id,name FROM newsrooms'))
    except sqlite3.Error:
        return {}


def _stat(value):
    value = value or {}
    return dict(n=value.get('n'), missing=value.get('missing'), mean=value.get('mean'), std=value.get('std'))


def summarize_job(detail, newsroom):
    from .domains.brand.visibility import METRICS, PHASES
    config, result = detail['config'], detail['result']
    manifest = detail.get('corpus_manifest') or {}
    origins = {}
    for item in manifest.get('before', []):
        origins[item.get('origin')] = origins.get(item.get('origin'), 0) + 1
    repeat = detail.get('repeat_metrics') or {}
    return dict(
        id=result['id'], newsroom=newsroom, created_at=result.get('created_at'), status=result.get('status'),
        article_title=detail.get('article_title'), brand_name=detail.get('brand_name'), topics=detail.get('topics'),
        prompts=len(config.get('prompt_ids', [])), repeats=config.get('repeats'), progress=result.get('progress'),
        model=(config.get('model') or {}).get('name'), mode=config.get('mode'),
        retrieval_version=((config.get('retrieval') or {}).get('implementation') or {}).get('version'),
        before_origins=origins, calls=detail.get('calls'), charged_tokens=detail.get('charged_tokens'),
        stop_reason=detail.get('stop_reason'), limits=detail.get('limits'),
        repeat_metrics={phase: {key: _stat((repeat.get(phase) or {}).get(key)) for key in METRICS} for phase in PHASES},
        delta_metrics={key: _stat((detail.get('delta_metrics') or {}).get(key)) for key in METRICS},
        article_use=detail.get('article_use'))


def list_measurements(root=None):
    from .api.visibility_jobs import VisibilityJobs
    local = Path(root or ROOT) / '.local'
    global_db = local / 'workspace.sqlite3'
    names = _newsroom_names(global_db) if global_db.is_file() else {}
    stores = ([(None, global_db)] if global_db.is_file() else []) + \
        [(path.stem, path) for path in sorted((local / 'newsrooms').glob('*.sqlite3'))]
    jobs, unreadable = [], 0
    for room, path in stores:
        reader = VisibilityJobs.__new__(VisibilityJobs)
        reader.store = _ReadOnlyStore(path)
        try:
            with reader.store.connect() as db:
                ids = [row[0] for row in db.execute('SELECT id FROM visibility_jobs ORDER BY created_at DESC')]
        except sqlite3.Error:
            continue
        for job_id in ids:
            try:
                jobs.append(summarize_job(reader.detail(job_id), names.get(room) if room else 'Không gian chung'))
            except Exception:  # one broken job must not hide the others
                unreadable += 1
    jobs.sort(key=lambda job: job.get('created_at') or '', reverse=True)
    return dict(jobs=jobs, unreadable=unreadable)
