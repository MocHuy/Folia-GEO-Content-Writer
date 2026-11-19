"""Stable repository paths shared by runtime modules after file moves."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_REPORT = ROOT / ".local" / "eval-report.json"
EDITORIAL_EVAL_CASES = ROOT / "evals" / "editorial" / "uc-05" / "cases.json"
