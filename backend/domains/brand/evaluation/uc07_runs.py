"""Read-only UC07 evidence index for the admin acceptance page. Reads files and the workspace database only.

- Scenario runs: .local/scenario-uc07-* written by backend.domains.brand.evaluation.scenarios --suite uc07, and
  .local/brand-evaluation/uc07-runs/<id> started from the admin page.
- Before/after measurements: visibility_jobs in the global store and every newsroom store,
  opened read-only and projected with the same code as the newsroom page.
Never creates a client, never calls a model or search provider.
"""
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from backend.domains.brand.evaluation.acceptance import read_json as _read
from backend.paths import ROOT
from backend.domains.brand.evaluation.uc01_metrics import call_stats, check_summary
from backend.domains.brand.evaluation.uc01_runs import _iso

CASES = ('brand', 'alias', 'competitor-only', 'negative', 'restart-halfway', 'retry-429')
ANSWER_CASES = CASES[:4]
SHARED_SPACE = 'Không gian chung'


def run_directories(root=None):
    local = Path(root or ROOT) / '.local'
    found = [(f'trial-{path.name}', path) for path in sorted(local.glob('scenario-uc07-*'))]
    found += [(f'web-{path.name}', path) for path in sorted((local / 'brand-evaluation' / 'uc07-runs').glob('*')) if path.name.isdigit()]
    return [(run_id, path) for run_id, path in found if path.is_dir() and (path / 'budget.json').is_file()]


def _case_summary(case):
    return dict(check_summary(case), formal_mini_web=bool(case.get('formal_mini_web')),
                controlled_faults=bool(case.get('controlled_faults')))


def summarize_run(run_id, path):
    from backend.domains.brand.evaluation.scenarios import uc07_setup
    stamps = [item.stat().st_mtime for item in path.iterdir() if item.is_file()]
    web = run_id.startswith('web-')
    base = dict(id=run_id, source='web' if web else 'trial', name=path.name,
                started_at=_iso(int(path.name) / 1e9 if web else min(stamps)), updated_at=_iso(max(stamps)))
    try:
        raw = {case: _read(path / f'uc07-{case}.json') for case in CASES if (path / f'uc07-{case}.json').is_file()}
        cases = [_case_summary(value) for value in raw.values()]
        budget = _read(path / 'budget.json')
    except (OSError, ValueError, KeyError, TypeError):
        return dict(base, readable=False)
    _, latencies, stats = call_stats(budget.get('calls', []))
    models = {raw[case].get('model') for case in ANSWER_CASES if case in raw}
    models.discard(None)
    # Runs saved before the setup was recorded count as made with an older one.
    setups = [raw[case].get('setup') for case in ANSWER_CASES if case in raw]
    return dict(base, **stats, latency_ms_total=sum(latencies), readable=True, current_setup=bool(setups) and all(setup == uc07_setup() for setup in setups), cases=cases, passed=sum(case['passed'] for case in cases), total=len(cases),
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
        self.key = str(self.path.resolve())

    @contextmanager
    def connect(self):
        db = sqlite3.connect(f'file:{self.path.as_posix()}?mode=ro', uri=True, timeout=5)
        try:
            yield db
        finally:
            db.close()


class _ReadOnlySchema:
    """One PostgreSQL schema, in sessions the server itself refuses to write from."""

    def __init__(self, dsn, schema=None):
        self.dsn, self.schema = dsn, schema
        self.key = (dsn, schema)

    def options(self):
        from psycopg.conninfo import conninfo_to_dict
        parts = [conninfo_to_dict(self.dsn).get('options') or '', '-c default_transaction_read_only=on']
        if self.schema:
            parts.append(f'-c search_path={self.schema}')
        return ' '.join(part for part in parts if part)

    @contextmanager
    def connect(self):
        import psycopg
        from psycopg.types.json import set_json_loads
        from backend.storage.postgres_schema import PostgresConnection
        with psycopg.connect(self.dsn, connect_timeout=5, options=self.options()) as connection:
            set_json_loads(lambda value: value.decode('utf-8'), context=connection)
            yield PostgresConnection(connection)


def _postgres_stores(dsn):
    """Global schema, then every newsroom schema that already holds measurements."""
    main = _ReadOnlySchema(dsn)
    with main.connect() as db:
        names = dict(db.execute('SELECT id,name FROM newsrooms').fetchall())
        schemas = {row[0] for row in db.execute(
            "SELECT table_schema FROM information_schema.tables WHERE table_name='visibility_jobs'").fetchall()}
    rooms = [(name, _ReadOnlySchema(dsn, f'folio_newsroom_{room}')) for room, name in names.items()
             if re.fullmatch(r'[0-9a-f]{32}', room) and f'folio_newsroom_{room}' in schemas]
    return [(SHARED_SPACE, main), *rooms]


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
    from backend.domains.brand.visibility import METRICS, PHASES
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


def _sqlite_stores(root):
    local = Path(root or ROOT) / '.local'
    global_db = local / 'workspace.sqlite3'
    names = _newsroom_names(global_db) if global_db.is_file() else {}
    return ([(SHARED_SPACE, _ReadOnlyStore(global_db))] if global_db.is_file() else []) + \
        [(names.get(path.stem), _ReadOnlyStore(path)) for path in sorted((local / 'newsrooms').glob('*.sqlite3'))]


# Recounting one finished measurement reads every saved answer again, about 0.3 seconds each. The summary
# is kept until the measurement changes: a rerun adds attempts or moves a task to another state.
FINISHED = ('completed', 'partial', 'failed')
_summaries = {}
JOB_STAMP = """SELECT j.id,j.state,
    (SELECT COUNT(*) FROM visibility_attempts a WHERE a.job_id=j.id),
    (SELECT MAX(a.finished_at) FROM visibility_attempts a WHERE a.job_id=j.id),
    (SELECT COUNT(*) FROM visibility_tasks t WHERE t.job_id=j.id AND t.state='succeeded'),
    (SELECT COUNT(*) FROM visibility_tasks t WHERE t.job_id=j.id AND t.state='failed')
    FROM visibility_jobs j ORDER BY j.created_at DESC"""


def _summary(reader, source, stamp):
    """Summary of one measurement without its newsroom name, which can change on its own."""
    job_id, state = stamp[0], stamp[1]
    saved = _summaries.get((source.key, job_id))
    if saved and saved[0] == stamp:
        return saved[1]
    value = summarize_job(reader.detail(job_id), None)
    if state in FINISHED:
        _summaries[source.key, job_id] = (stamp, value)
    return value


def list_measurements(root=None, store=None):
    """Measurements of the running app: its PostgreSQL schemas when it uses them, else the SQLite files."""
    from backend.api.visibility_jobs import VisibilityJobs
    stores = _postgres_stores(store.dsn) if getattr(store, 'managed_schema', False) else _sqlite_stores(root)
    jobs, unreadable = [], 0
    for newsroom, source in stores:
        reader = VisibilityJobs.__new__(VisibilityJobs)
        reader.store, reader.client = source, None
        try:
            with source.connect() as db:
                stamps = [tuple(row) for row in db.execute(JOB_STAMP)]
        except sqlite3.Error:  # an older file without measurements
            continue
        try:
            with source.connect() as db:
                db.execute('SELECT 1 FROM visibility_traces LIMIT 1').fetchone()
        except Exception:  # a newsroom not opened since traces were added; this reader may not create the table
            reader.has_traces = False
        for stamp in stamps:
            try:
                jobs.append(dict(_summary(reader, source, stamp), newsroom=newsroom))
            except Exception:  # one broken job must not hide the others
                unreadable += 1
    jobs.sort(key=lambda job: job.get('created_at') or '', reverse=True)
    return dict(jobs=jobs, unreadable=unreadable)
