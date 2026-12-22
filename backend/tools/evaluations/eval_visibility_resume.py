"""Resume rate of UC07 inside the offline eval: stop at every model call, reopen from disk, go on.

One small measurement and its report are first run without a stop. Then the run is repeated once per model
call, stopped inside that call: nothing after it is saved, as when the program is closed. A new
application reads the same file and finishes. The answers come from a stub, so this measures the saved
state, not a model. `test_visibility_process_kill.py` kills a real process at three of these points.
"""
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

STEPS = 60


class Stopped(BaseException):
    """Not an Exception on purpose: the product may not catch it, the way it cannot catch being closed."""


def stopping(client, calls, stop_at=None, label="Lượt"):
    """Log every call before it is answered, and stop inside the chosen one."""
    answer = client.json
    client.label = label  # Each process words its answers its own way, so no saved analysis is reused by accident.

    def json_call(system, user, schema, name, maxTokens):
        calls.append(name)
        if len(calls) == stop_at:
            raise Stopped
        return answer(system, user, schema, name, maxTokens)
    client.json = json_call
    return client


def play(path, client, clock, ids, user):
    """Go on with whatever the file holds until the measurement and its report are done."""
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.app import create_app
    worker = VisibilityJobs(create_app(path, ai_client=client).state.store, client, clock=clock)
    for _ in range(STEPS):
        detail = worker.detail(ids["job"])
        if detail["result"]["status"] not in ("pending", "running"):
            worker.reports.create(ids["job"], {"confirm_provider": True, "request_id": "resume-report"}, user)
            saved = worker.reports.list(ids["job"])["reports"][0]
            if saved["state"] != "pending":
                return detail, saved
        worker.step()
        clock.value += 8
    return worker.detail(ids["job"]), None


def outcome(detail, saved):
    """What must be the same whether or not the program was closed on the way."""
    tasks = [[item["prompt_id"], item["phase"], item["repeat"], item["status"]] for item in detail["result"]["tasks"]]
    steps = [[item["tool"], item["arguments"]] for item in saved["trace"]["agent"]["steps"]] if saved else None
    return json.dumps([detail["result"]["status"], tasks, detail["repeat_metrics"], saved and [saved["state"], saved["output"]], steps], sort_keys=True)


def evaluate_visibility_resume(scratch, points=None):
    """points picks the calls to stop at; without it every call is one."""
    from backend.api.visibility_jobs import LEASE_SECONDS
    from backend.tests.brand.test_visibility_analysis_agent import start
    from backend.tests.brand.test_visibility_jobs import Clock
    from backend.tests.brand.test_visibility_reports import Reporter
    with TemporaryDirectory(dir=scratch, prefix="uc07-resume-", ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        (root / "base").mkdir()
        _, worker, _, request, user = start(root / "base", Reporter())
        ids = {"job": worker.create(request, user)["id"]}

        def run(name, stop_at=None):
            folder, calls, clock = root / name, [], Clock()
            shutil.copytree(root / "base", folder)
            path = folder / "agent.sqlite3"
            try:
                detail, saved = play(path, stopping(Reporter(), calls, stop_at), clock, ids, user)
            except Stopped:
                clock.value += LEASE_SECONDS + 1
                detail, saved = play(path, stopping(Reporter(), calls, label="Sau khi mở lại, lượt"), clock, ids, user)
            return calls, detail, saved
        calls, *whole = run("whole")
        rows = []
        for number, name in enumerate(calls, 1):
            if points and number not in points:
                continue
            made, *finished = run(f"stop-{number}", number)
            # The cut call is asked again; one more than that would be a finished call paid for twice.
            rows.append(dict(call=number, stage=name, resumed=outcome(*finished) == outcome(*whole), repeatedFinishedCalls=len(made) - len(calls) - 1))
    return dict(mode="stub-model", note="Ngắt ở mọi lời gọi model của một lần đo nhỏ và báo cáo của nó, rồi mở lại từ tệp. Không đo chất lượng model.", providerCalls=0,
                passed=sum(row["resumed"] and row["repeatedFinishedCalls"] == 0 for row in rows), total=len(rows),
                repeatedFinishedCalls=sum(row["repeatedFinishedCalls"] for row in rows), cases=rows)
