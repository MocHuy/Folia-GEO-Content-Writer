"""UC07 resume after the worker process is really killed in the middle of a model call. Offline stub."""
import json
import subprocess
import sys
import time

import pytest

from backend.api.visibility_jobs import VisibilityJobs
from backend.app import create_app
from backend.paths import ROOT
from backend.tests.brand.test_b04_workspace import Vectors
from backend.tests.brand.test_visibility_analysis_agent import Analyst
from backend.tests.brand.test_visibility_jobs import poll, seed

# The child process measures for real, logs each call before answering, and hangs inside the chosen one.
CHILD = '''
import sys, time
from backend.api.visibility_jobs import VisibilityJobs
from backend.app import create_app
from backend.tests.brand.test_visibility_analysis_agent import Analyst
database, log, hang_at = sys.argv[1], sys.argv[2], int(sys.argv[3])
class Logged(Analyst):
    count = 0
    def json(self, system, user, schema, name, maxTokens):
        self.count += 1
        with open(log, "a", encoding="utf-8") as file:
            file.write(name + "\\n")
        if self.count == hang_at:
            time.sleep(600)
        return super().json(system, user, schema, name, maxTokens)
client = Logged()
worker = VisibilityJobs(create_app(database, ai_client=client).state.store, client, clock=lambda: 1000)
while True:
    worker.step()
'''


def lines(path):
    return path.read_text(encoding="utf-8").split() if path.exists() else []


@pytest.mark.parametrize("hang_at,stage", [(7, "answer"), (8, "analysis")])
def test_killed_process_resumes_without_asking_finished_calls_again(tmp_path, hang_at, stage):
    database, log = tmp_path / "kill.sqlite3", tmp_path / "calls.log"
    client = Analyst()
    client.label = "Sau khi chạy lại, lượt"  # Otherwise equal answers would reuse the saved analysis.
    app = create_app(database, ai_client=client, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, client, clock=lambda: 1000)
    job = worker.create({**request, "prompt_ids": request["prompt_ids"][:1], "analysis": "agent"}, user)["id"]

    child = subprocess.Popen([sys.executable, "-c", CHILD, str(database), str(log), str(hang_at)], cwd=ROOT,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while len(lines(log)) < hang_at:
            assert child.poll() is None, child.stderr.read().decode("utf-8", "replace")[-2000:]
            assert time.monotonic() < deadline, "the child never reached the call"
            time.sleep(0.05)
    finally:
        child.kill()
        child.communicate()

    stopped = worker.detail(job)
    assert [item["status"] for item in stopped["attempt_log"]].count("in_flight") == 1
    assert stopped["attempt_log"][-1]["stage"] == stage and stopped["result"]["progress"]["succeeded"] == 3
    saved = {(item["prompt_id"], item["phase"], item["repeat"]): json.dumps(item["response"]) for item in stopped["result"]["tasks"]}

    worker.step()  # The dead worker's lease still holds, so nobody else may call the model yet.
    assert not client.requests and not client.analyses

    class Later:
        value = 1000 + worker.lease_seconds + 1

        def __call__(self):
            return self.value
    clock = Later()
    resumed = VisibilityJobs(create_app(database, ai_client=client).state.store, client, clock=clock)
    detail = poll(resumed, job, clock)
    assert detail["result"]["status"] == "completed" and detail["result"]["progress"]["succeeded"] == 6
    statuses = [item["status"] for item in detail["attempt_log"]]
    assert statuses.count("interrupted") == 1 and statuses.count("succeeded") == 12
    # Six answers and six analyses in total: finished ones stay with the child, only the cut call is repeated.
    assert len(lines(log)) - 1 + len(client.requests) + len(client.analyses) == 12
    after = {(item["prompt_id"], item["phase"], item["repeat"]): json.dumps(item["response"]) for item in detail["result"]["tasks"]}
    assert all(after[key] == value for key, value in saved.items())


def test_killed_report_worker_resumes_from_the_saved_reads(tmp_path):
    from backend.domains.brand import visibility_report_agent as reader
    from backend.tests.brand.test_visibility_reports import Reporter, measured
    log = tmp_path / "calls.log"
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    worker.reports.create(job, {"confirm_provider": True, "request_id": "report-0001"}, user)
    started = clock.value
    script = REPORT_CHILD.replace("CLOCK", str(started))
    child = subprocess.Popen([sys.executable, "-c", script, str(tmp_path / "agent.sqlite3"), str(log), "3"], cwd=ROOT,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 60
        while len(lines(log)) < 3:
            assert child.poll() is None, child.stderr.read().decode("utf-8", "replace")[-2000:]
            assert time.monotonic() < deadline, "the child never reached the call"
            time.sleep(0.05)
    finally:
        child.kill()
        child.communicate()
    worker.reports.step()
    assert client.reads == []  # The dead worker's lease still holds.
    clock.value = started + worker.lease_seconds + 1
    for _ in range(6):
        worker.step()
        clock.value += 8
    saved = worker.reports.list(job)["reports"][0]
    assert saved["state"] == "completed"
    assert [call["status"] for call in saved["trace"]["calls"]] == ["succeeded", "succeeded", "interrupted", "succeeded", "succeeded"]
    # Two turns were saved by the dead process; only the cut one is asked again, and no tool runs twice.
    assert len(client.reads) == 1 and len(client.prompts) == 1
    tools = [step["tool"] for step in saved["trace"]["agent"]["steps"]]
    assert len(tools) == len(set(tools)) and tools[-1] == reader.FINISH


REPORT_CHILD = '''
import sys, time
from backend.api.visibility_jobs import VisibilityJobs
from backend.app import create_app
from backend.tests.brand.test_visibility_reports import Reporter
database, log, hang_at = sys.argv[1], sys.argv[2], int(sys.argv[3])
class Logged(Reporter):
    count = 0
    def json(self, system, user, schema, name, maxTokens):
        self.count += 1
        with open(log, "a", encoding="utf-8") as file:
            file.write(name + "\\n")
        if self.count == hang_at:
            time.sleep(600)
        return super().json(system, user, schema, name, maxTokens)
client = Logged()
worker = VisibilityJobs(create_app(database, ai_client=client).state.store, client, clock=lambda: CLOCK)
while True:
    worker.step()
'''
