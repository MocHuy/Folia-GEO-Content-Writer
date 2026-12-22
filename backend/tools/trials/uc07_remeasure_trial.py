"""Measure a saved UC07 run again with the current code. Calls the model; never part of offline eval.

    python -m backend.tools.trials.uc07_remeasure_trial --enable-provider --job 130d1a3e --token-budget 1500000

Questions, article revision and the mini-web pages are those of the saved run, so what differs is the
code. The newsroom is only read. The new run lives in its own database under --directory: after an
interruption the same command goes on from the saved calls instead of starting over.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from backend.domains.brand.evaluation.scenarios import save
from backend.domains.brand.evaluation.uc07_runs import summarize_job
from backend.paths import ROOT

USER = {"username": "trial"}


def copy_inputs(source, target, saved):
    """The question set, its check result and the article revision the saved run used."""
    with source.connect() as old, target.connect() as new:
        def copy(table, key, value):
            columns = [row[1] for row in new.execute(f"PRAGMA table_info({table})")]
            row = old.execute(f"SELECT {','.join(columns)} FROM {table} WHERE {key}=?", (value,)).fetchone()
            if not row:
                raise SystemExit(f"Lần đo cũ không còn dữ liệu {table}.")
            new.execute(f"INSERT OR IGNORE INTO {table} ({','.join(columns)}) VALUES ({','.join('?' * len(columns))})", tuple(item if item is None or isinstance(item, (str, int)) else str(item) for item in row))
            return json.loads(row[columns.index("data")])
        run = copy("b04_runs", "id", saved["run_id"])
        copy("b04_inputs", "key", run["output_key"])
        copy("n5_revisions", "id", saved["article_revision"])


def follow(jobs, job_id, *, pause=time.sleep, say=lambda line: None):
    """Run the job to its end the way the web worker does, one saved call at a time."""
    told = -1
    while True:
        jobs.measure_step()
        with jobs.store.connect() as db:
            state = db.execute("SELECT state FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()[0]
            left = db.execute("SELECT COUNT(*) FROM visibility_tasks WHERE job_id=? AND state='pending'", (job_id,)).fetchone()[0]
        if left // 10 != told:
            told = left // 10
            say(f"Còn {left} câu trả lời")
        if state not in ("pending", "running"):
            return jobs.detail(job_id)
        pause(0.2)


def figures(detail):
    """What one run says and what it cost, short enough to lay beside another."""
    spent = [(datetime.fromisoformat(row["finished_at"]) - datetime.fromisoformat(row["started_at"])).total_seconds()
             for row in detail["attempt_log"] if row["finished_at"]]
    return dict(summarize_job(detail, None), analysis_agent=detail["analysis_agent"], analysis_revision=detail["analysis_revision"], question_groups=detail["question_groups"],
                system_prompt=detail["config"]["system_prompt"]["reference"]["version"], cost_usd=(detail["pricing"] or {}).get("cost"),
                failed_calls=[row["error"] for row in detail["attempt_log"] if row["status"] != "succeeded"],
                seconds=round(sum(spent), 1), seconds_per_call=round(sum(spent) / len(spent), 2) if spent else None)


def read_saved(source, client, job_id):
    """The saved run as its page shows it now, read without creating tables in its newsroom."""
    from backend.api.visibility_jobs import VisibilityJobs
    reader = VisibilityJobs.__new__(VisibilityJobs)
    reader.store, reader.client = source, client
    return reader.detail(job_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--enable-provider", action="store_true")
    parser.add_argument("--job", required=True, help="Mã lần đo cũ, hoặc vài ký tự đầu.")
    parser.add_argument("--token-budget", type=int, required=True)
    parser.add_argument("--max-calls", type=int, default=450)
    parser.add_argument("--directory", type=Path, default=ROOT / ".local/uc07-do-lai")
    args = parser.parse_args(argv)
    if not args.enable_provider or not 1 <= args.token_budget <= 2_000_000:
        parser.error("Cần --enable-provider và ngân sách 1 đến 2000000 token.")
    directory = args.directory.resolve()
    if not directory.is_relative_to((ROOT / ".local").resolve()):
        parser.error("Kết quả phải nằm trong .local của repo.")
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.app import create_app
    from backend.llm.provider import configured_client
    from backend.tools.trials.uc07_report_trial import find_source
    client = configured_client(os.environ)
    if not client:
        parser.error("Chưa cấu hình client trong môi trường tiến trình.")
    source, saved_id = find_source(args.job)
    with source.connect() as db:
        saved = json.loads(db.execute("SELECT data FROM visibility_jobs WHERE id=?", (saved_id,)).fetchone()[0])
    if saved.get("corpus_kind") != "mini_web":
        parser.error("Chỉ đo lại được lần đo trên mini-web.")
    directory.mkdir(parents=True, exist_ok=True)
    store = create_app(directory / "measure.sqlite3", ai_client=client).state.store
    copy_inputs(source, store, saved)
    jobs = VisibilityJobs(store, client)
    job_id = jobs.create({"confirm_provider": True, "request_id": f"remeasure-{saved_id}", "run_id": saved["run_id"], "revision_id": saved["article_revision"],
                          "prompt_ids": saved["config"]["prompt_ids"], "corpus": "mini_web", "analysis": "agent",
                          "max_calls": args.max_calls, "max_tokens": args.token_budget}, USER)["id"]
    with store.connect() as db:
        fresh = json.loads(db.execute("SELECT data FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()[0])
    same = all(fresh["config"]["corpora"][phase]["content_sha256"] == saved["config"]["corpora"][phase]["content_sha256"] for phase in ("before", "after"))
    print(json.dumps(dict(job=job_id, of=saved_id, same_corpora=same), ensure_ascii=False), flush=True)
    detail = follow(jobs, job_id, say=lambda line: print(line, flush=True))
    result = dict(saved_run=saved_id, new_run=job_id, model=client.model, same_corpora=same, new=figures(detail), old=figures(read_saved(source, client, saved_id)))
    save(directory / "result.json", result)
    keys = ("status", "progress", "repeat_metrics", "analysis_agent", "calls", "charged_tokens", "seconds")
    json.dump({side: {key: result[side][key] for key in keys} for side in ("old", "new")}, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
