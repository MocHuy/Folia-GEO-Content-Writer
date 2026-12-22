"""Before/after trial of the UC07 report agent on one saved measurement. Calls the model; never part of offline eval.

    python -m backend.tools.trials.uc07_report_trial --enable-provider --job <mã lần đo> --repeats 3 --token-budget 200000

The measurement is read in a read-only session and copied to a scratch database, so the newsroom keeps
its own reports. "direct" gives the agent every figure in one prompt, as before 13/12/2026; "agent"
lets it read through its tools first. Both run the code the product runs.
"""
import argparse
import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from backend.domains.brand.evaluation.scenarios import BudgetClient, TokenLedger, save
from backend.paths import ROOT

MODES = {"direct": False, "agent": True}
TABLES = ("visibility_jobs", "visibility_tasks", "visibility_attempts")


class Scratch:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()


def copy_measurement(source, target, job_ids):
    """Copy the rows a report needs. The scratch tables already exist, so columns are matched by name."""
    marks = ",".join("?" * len(job_ids))
    with source.connect() as old, target.connect() as new:
        def copy(table, where, values):
            columns = [row[1] for row in new.execute(f"PRAGMA table_info({table})")]
            for row in old.execute(f"SELECT {','.join(columns)} FROM {table} WHERE {where}", values):
                new.execute(f"INSERT OR IGNORE INTO {table} ({','.join(columns)}) VALUES ({','.join('?' * len(columns))})", tuple(row))
        for table in TABLES:
            copy(table, f"{'id' if table == 'visibility_jobs' else 'job_id'} IN ({marks})", tuple(job_ids))
        copy("visibility_traces", f"attempt_id IN (SELECT id FROM visibility_attempts WHERE job_id IN ({marks}))", tuple(job_ids))


def find_source(job_prefix):
    """The store holding this measurement, opened read-only, and its full id."""
    from backend.domains.brand.evaluation.uc07_runs import _postgres_stores, _sqlite_stores
    dsn = os.environ.get("DATABASE_URL")
    for _, store in _postgres_stores(dsn) if dsn else _sqlite_stores(ROOT):
        try:
            with store.connect() as db:
                row = next((item for item in db.execute("SELECT id FROM visibility_jobs") if item[0].startswith(job_prefix)), None)
        except sqlite3.Error:
            continue
        if row:
            return store, row[0]
    raise SystemExit(f"Không tìm thấy lần đo {job_prefix}.")


def write_report(jobs, ledger, job_id, number, mode, compare_with=None):
    created = jobs.reports.create(job_id, {"confirm_provider": True, "request_id": f"trial-{number:04d}-{uuid4()}", "compare_with": compare_with},
                                  {"username": "trial"}, read_by_agent=MODES[mode])["id"]
    before = ledger.data["charged"]
    while True:
        jobs.reports.step()
        if ledger.data.get("refusals"):
            return dict(mode=mode, compared=bool(compare_with), state="budget", charged=ledger.data["charged"] - before)
        saved = next(item for item in jobs.reports.list(job_id)["reports"] if item["id"] == created)
        if saved["state"] != "pending":
            return dict(mode=mode, compared=bool(compare_with), state=saved["state"], charged=ledger.data["charged"] - before, usage=saved["trace"]["usage"],
                        first_draft_issues=len(saved["trace"]["rounds"][0]["issues"]) if saved["trace"]["rounds"] else None,
                        drafts=len(saved["trace"]["rounds"]), issues=[item["issues"] for item in saved["trace"]["rounds"]],
                        issues_left=len(saved["review"] or []), dropped=saved["dropped"], agent=saved["trace"]["agent"], output=saved["output"])


def summary(rows):
    """Means per mode over finished reports."""
    result = {}
    for mode in MODES:
        done = [row for row in rows if row["mode"] == mode and row["state"] == "completed" and not row["compared"]]
        if not done:
            continue

        def mean(values):
            known = [value for value in values if value is not None]
            return round(sum(known) / len(known), 4) if len(known) == len(values) else None
        result[mode] = dict(reports=len(done), clean_first_draft=sum(row["first_draft_issues"] == 0 for row in done),
                            clean_at_the_end=sum(row["issues_left"] == 0 for row in done), drafts=mean([row["drafts"] for row in done]),
                            calls=mean([row["usage"]["calls"] for row in done]), seconds=mean([row["usage"]["seconds"] for row in done]),
                            tokens=mean([None if row["usage"]["input_tokens"] is None else row["usage"]["input_tokens"] + row["usage"]["output_tokens"] for row in done]),
                            cost_usd=mean([row["usage"]["cost"] for row in done]))
        if MODES[mode]:
            result[mode]["read_everything_itself"] = sum(not any(step["by"] == "code" for step in row["agent"]["steps"]) for row in done)
            result[mode]["right_skill"] = sum(next(item["passed"] for item in row["agent"]["checks"] if item["code"] == "skill") for row in done)
    return result


def run(jobs, job_id, *, repeats, budget, compare_with=None, modes=tuple(MODES), keep=lambda rows: None):
    """Alternate the two ways so a slow minute at the provider hits both.

    Every call reserves its upper bound first and is refused when that would pass the budget. A call
    without a receipt keeps its whole reservation. No report starts unless the largest one so far still fits.
    """
    plan = [(mode, None) for _ in range(repeats) for mode in modes]
    if compare_with:
        plan.append(("agent", compare_with))
    rows, client = [], jobs.client
    with TemporaryDirectory(prefix="uc07-ledger-") as directory:
        ledger = TokenLedger(Path(directory) / "budget.json", budget)
        jobs.client = BudgetClient(client, ledger, Path(directory) / "calls")
        jobs.client.unit_price = getattr(client, "unit_price", None)
        try:
            for number, (mode, other) in enumerate(plan, 1):
                if max((row["charged"] for row in rows), default=1) > budget - ledger.data["charged"]:
                    break
                rows.append(write_report(jobs, ledger, job_id, number, mode, other))
                keep(rows)
                if rows[-1]["state"] == "budget":
                    break
        finally:
            jobs.client = client
        return dict(job=job_id, model=client.model, planned=len(plan), tokens=ledger.data["charged"], budget=budget, summary=summary(rows), reports=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--enable-provider", action="store_true")
    parser.add_argument("--job", required=True, help="Mã lần đo, hoặc vài ký tự đầu.")
    parser.add_argument("--compare-with", help="Viết thêm một báo cáo có so với lần đo này.")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--modes", choices=(*MODES, "both"), default="both")
    parser.add_argument("--token-budget", type=int, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / ".local/uc07-report-trial.json")
    args = parser.parse_args(argv)
    if not args.enable_provider or not 1 <= args.token_budget <= 300_000 or not 1 <= args.repeats <= 10:
        parser.error("Cần --enable-provider, ngân sách 1 đến 300000 token và 1 đến 10 lần lặp.")
    if not args.output.resolve().is_relative_to((ROOT / ".local").resolve()):
        parser.error("Kết quả phải nằm trong .local của repo.")
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.llm.provider import configured_client
    client = configured_client(os.environ)
    if not client:
        parser.error("Chưa cấu hình client trong môi trường tiến trình.")
    source, job_id = find_source(args.job)
    other = find_source(args.compare_with)[1] if args.compare_with else None
    with TemporaryDirectory(dir=ROOT / ".local", prefix="uc07-report-") as directory:
        scratch = Scratch(Path(directory) / "trial.sqlite3")
        jobs = VisibilityJobs(scratch, client)
        copy_measurement(source, scratch, [job_id, *([other] if other else [])])
        result = run(jobs, job_id, repeats=args.repeats, budget=args.token_budget, compare_with=other,
                     modes=tuple(MODES) if args.modes == "both" else (args.modes,), keep=lambda rows: save(args.output, dict(reports=rows)))
    save(args.output, result)
    json.dump(dict(tokens=result["tokens"], planned=result["planned"], summary=result["summary"]), sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
