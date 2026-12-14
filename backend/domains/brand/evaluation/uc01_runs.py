"""Read-only index of saved UC01 scenario runs for the admin evaluation page.

Lists terminal trial runs (.local/scenario-uc01-*) and web campaigns
(.local/brand-evaluation/uc01-runs/<id>). Reads files only; never calls a model.
"""
from datetime import datetime, timezone
from pathlib import Path

from backend.paths import ROOT
from backend.domains.brand.evaluation.uc01_metrics import run_metrics


def run_directories(root=None):
    local = Path(root or ROOT) / '.local'
    found = [('trial', path) for path in local.glob('scenario-uc01-*') if path.is_dir()]
    found += [('web', path) for path in (local / 'brand-evaluation' / 'uc01-runs').glob('*')
              if path.is_dir() and path.name.isdigit()]
    return [(f'{source}-{path.name}', source, path) for source, path in found
            if (path / 'budget.json').is_file()]


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def _times(source, path):
    stamps = [item.stat().st_mtime for item in path.iterdir() if item.is_file()]
    started = int(path.name) / 1e9 if source == 'web' else min(stamps, default=path.stat().st_mtime)
    return _iso(started), _iso(max(stamps, default=started))


def summarize(run_id, source, path):
    started, updated = _times(source, path)
    base = dict(id=run_id, source=source, name=path.name, started_at=started, updated_at=updated)
    try:
        metrics = run_metrics(path)
    except (OSError, ValueError, KeyError, TypeError):
        return dict(base, readable=False)
    metrics.pop('run', None)
    models = sorted({case['model'] for case in metrics['cases'] if case.get('model')})
    versions = sorted({case['assessment_version'] for case in metrics['cases'] if case.get('assessment_version')})
    return dict(base, readable=True, model=models[0] if len(models) == 1 else None,
                assessment_version=versions[-1] if versions else None,
                current_checks=versions == ['uc01-v3'], **metrics)


def list_runs(root=None):
    runs = [summarize(*item) for item in run_directories(root)]
    return sorted(runs, key=lambda run: run['started_at'], reverse=True)


def run_detail(run_id, root=None):
    from backend.domains.brand.evaluation.scenario_details import run_case_details
    match = next((item for item in run_directories(root) if item[0] == run_id), None)
    if match is None:
        return None
    # The page already has the run summary from the list; the detail only adds the cases.
    return dict(cases=run_case_details(match[2], match[2]))
