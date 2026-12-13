"""Stable repository paths shared by runtime modules after file moves."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_REPORT = ROOT / ".local" / "eval-report.json"
EDITORIAL_EVAL_CASES = ROOT / "evals" / "editorial" / "uc-05" / "cases.json"

# Evaluator-only datasets derived from committed miniweb snapshots.
ADMIN_EVAL_REFERENCE = ROOT / 'evals/knowledge/miniweb'
UC02_EVAL_CASES = ADMIN_EVAL_REFERENCE / 'uc02.json'
UC02_EVAL_SOURCES = ROOT / 'data/mini-web-seed/snapshots/manifest.json'
UC02_WEB_EVAL_CASES = UC02_EVAL_CASES
UC02_WEB_EVAL_SOURCES = UC02_EVAL_SOURCES
UC02_SNAPSHOT_EVAL = ADMIN_EVAL_REFERENCE
UC02_SNAPSHOT_SOURCES = UC02_EVAL_SOURCES
