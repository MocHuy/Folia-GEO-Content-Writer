"""Leases, limits and second tries of UC07: what happens when a worker, a tool or a receipt goes missing. Offline stubs."""
import json
import time

import pytest

from backend.api.errors import ApiError
from backend.api.visibility_jobs import VisibilityJobs
from backend.contracts.llm_contracts import ProviderError
from backend.domains.brand import visibility_report_agent as reader
from backend.tests.brand.test_visibility_analysis_agent import Analyst, start
from backend.tests.brand.test_visibility_jobs import Chat, poll
from backend.tests.brand.test_visibility_reports import Reporter, measured, write

BODY = {"confirm_provider": True, "request_id": "report-0001"}


def calls(saved):
    return [(call["stage"], call["status"]) for call in saved["trace"]["calls"]]


def test_reading_stops_before_the_call_that_would_pass_the_limit(tmp_path, monkeypatch):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    # Two turns of 500 tokens fit; a third would not, counting its whole reservation.
    worker.reports.create(job, BODY, user)
    worker.step()
    worker.step()
    with worker.store.connect() as db:
        data = json.loads(db.execute("SELECT data FROM visibility_reports").fetchone()[0])
    need = reader.reservation(*reader.request(data["agent"], data["facts"]))
    monkeypatch.setattr(reader, "MAX_TOKENS", 1000 + need - 1)
    for _ in range(4):
        worker.step()
    saved = worker.reports.list(job)["reports"][0]
    assert calls(saved) == [("read", "succeeded")] * 2 + [("write", "succeeded")]
    assert saved["trace"]["agent"]["stopped"] == "Bước đọc chạm trần token." and saved["state"] == "completed"
    monkeypatch.setattr(reader, "MAX_TOKENS", 1000 + need)
    assert calls(write(worker, job, user, clock, request_id="report-0002"))[:3] == [("read", "succeeded")] * 3


def test_a_call_without_a_receipt_costs_its_whole_reservation(tmp_path, monkeypatch):
    class Silent(Reporter):
        def json(self, system, user, schema, name, maxTokens):
            result = super().json(system, user, schema, name, maxTokens)
            return {**result, "usage": {"inputTokens": 400, "totalTokens": 0}} if name == "visibility_report_read" else result
    client = Silent()
    worker, clock, _, user, job = measured(tmp_path, client)
    first = write(worker, job, user, clock)
    reads = [call for call in first["trace"]["calls"] if call["stage"] == "read"]
    assert all(call["charged_tokens"] == call["reserved_tokens"] > 1000 for call in reads)
    assert first["trace"]["usage"]["output_tokens"] is None
    # The same receipts now fill the limit after the first turn.
    monkeypatch.setattr(reader, "MAX_TOKENS", reads[0]["reserved_tokens"] + 10)
    assert calls(write(worker, job, user, clock, request_id="report-0002")) == [("read", "succeeded"), ("write", "succeeded")]


def test_retries_count_against_the_reading_limit(tmp_path, monkeypatch):
    class Busy(Reporter):
        def json(self, system, user, schema, name, maxTokens):
            if name == "visibility_report_read":
                self.reads.append(1)
                raise ProviderError("rate_limit", "x", 429)
            return super().json(system, user, schema, name, maxTokens)
    client = Busy()
    worker, clock, _, user, job = measured(tmp_path, client)
    worker.reports.create(job, BODY, user)
    with worker.store.connect() as db:
        data = json.loads(db.execute("SELECT data FROM visibility_reports").fetchone()[0])
    monkeypatch.setattr(reader, "MAX_TOKENS", 2 * reader.reservation(*reader.request(data["agent"], data["facts"])))
    for _ in range(6):
        worker.step()
        clock.value += 20
    saved = worker.reports.list(job)["reports"][0]
    assert calls(saved) == [("read", "failed")] * 2 + [("write", "succeeded")] and len(client.reads) == 2


def test_report_worker_that_lost_its_lease_cannot_overwrite_the_new_one(tmp_path):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    other = VisibilityJobs(worker.store, client, clock=clock)
    worker.reports.create(job, BODY, user)
    answer = client.json

    def stalled(*args, **kwargs):
        client.json = answer
        clock.value += worker.lease_seconds + 1
        for _ in range(6):
            other.step()
        assert other.reports.list(job)["reports"][0]["state"] == "completed"
        return answer(*args, **kwargs)
    client.json = stalled
    worker.reports.step()
    saved = worker.reports.list(job)["reports"][0]
    assert saved["state"] == "completed" and calls(saved) == [("read", "interrupted")] + [("read", "succeeded")] * 3 + [("write", "succeeded")]


@pytest.mark.parametrize("stage", ["measure", "report"])
def test_a_live_call_keeps_its_lease_past_the_lease_time(tmp_path, stage):
    """Real clock: the call lasts three leases, and another worker never gets in."""
    client = Reporter()
    if stage == "report":
        worker, _, _, user, job = measured(tmp_path, client)
        worker.reports.create(job, BODY, user)
        table = "visibility_reports"
    else:
        _, worker, _, request, user = start(tmp_path, client)
        worker.create(request, user)
        table = "visibility_jobs"
    worker.clock = time.time
    worker.lease_seconds, worker.heartbeat_seconds = 1, 0.2
    other, answer, seen = VisibilityJobs(worker.store, client), client.json, []

    def slow(*args, **kwargs):
        client.json = answer
        for _ in range(6):
            time.sleep(0.5)
            with worker.store.connect() as db:
                seen.append(db.execute(f"SELECT MAX(lease_until) FROM {table}").fetchone()[0] > time.time())
            other.step()
        assert not client.reads and not client.requests[6 if stage == "report" else 0:]
        return answer(*args, **kwargs)
    client.json = slow
    worker.step()
    assert seen == [True] * 6 and len(client.reads if stage == "report" else client.requests) == 1


def test_only_failed_answers_are_asked_again(tmp_path):
    client = Analyst()
    app, worker, clock, request, user = start(tmp_path, client)
    answer, broken = client.json, [True]

    def flaky(system, user, schema, name, maxTokens):
        # The second question task is refused until the model is repaired.
        if broken and name == "visibility_answer" and len(client.requests) == 1:
            raise ProviderError("provider_http", "hỏng", 400)
        return answer(system, user, schema, name, maxTokens)
    client.json = flaky
    job = worker.create(request, user)["id"]
    failed = poll(worker, job, clock)
    assert failed["stop_reason"] == "task_errors" and failed["retry"]["answers"] > 0 and failed["retry"]["analyses"] == 0
    kept = {item["position"]: item["attempt_id"] for item in failed["attempt_log"] if item["status"] == "succeeded"}
    good = {json.dumps(task["response"]) for task in failed["result"]["tasks"] if task["response"]}
    asked, count = len(client.requests), failed["retry"]["answers"]
    broken.clear()
    assert worker.resume(job, {}) == {"id": job} == worker.resume(job, {})  # A double click starts nothing twice.
    done = poll(worker, job, clock)
    assert done["result"]["status"] == "completed" and done["retry"] is None and done["limits"] == failed["limits"]
    assert len(client.requests) - asked == count and good <= {json.dumps(task["response"]) for task in done["result"]["tasks"]}
    assert set(kept.values()) <= {item["attempt_id"] for item in done["attempt_log"]}
    retried = [task for task in done["result"]["tasks"] if task["attempts"] > 2]
    assert len(retried) == count and all(not task["errors"] for task in done["result"]["tasks"])
    with pytest.raises(ApiError):
        worker.resume(job, {})


def test_an_unread_answer_only_gets_its_analysis_again(tmp_path):
    client = Analyst([ProviderError("invalid_json", "hỏng")] * 3)
    _, worker, clock, request, user = start(tmp_path, client)
    job = worker.create(request, user)["id"]
    first = poll(worker, job, clock)
    assert first["result"]["status"] == "completed" and first["analysis_agent"]["unavailable"] == 1 and first["retry"] == {"answers": 0, "analyses": 1}
    answers, analyses = len(client.requests), len(client.analyses)
    worker.resume(job, {})
    done = poll(worker, job, clock)
    assert (len(client.requests), len(client.analyses)) == (answers, analyses + 1)
    assert done["analysis_agent"]["unavailable"] == 0 and done["analysis_agent"]["verified"] == 6 and done["retry"] is None
    assert [task["response"] for task in done["result"]["tasks"]] == [task["response"] for task in first["result"]["tasks"]]


@pytest.mark.parametrize("stamped", [True, False])
def test_a_report_written_before_a_retry_says_its_figures_are_old(tmp_path, monkeypatch, stamped):
    client = Reporter()
    _, worker, clock, request, user = start(tmp_path, client, analysis=None)
    answer, broken = client.json, [True]

    def flaky(system, user, schema, name, maxTokens):
        if broken and name == "visibility_answer" and len(client.requests) == 1:
            raise ProviderError("provider_http", "hỏng", 400)
        return answer(system, user, schema, name, maxTokens)
    client.json = flaky
    job = worker.create(request, user)["id"]
    progress = poll(worker, job, clock)["result"]["progress"]
    old = write(worker, job, user, clock)
    assert "Kết quả tạm tính" in old["output"]["conclusion"] and old["outdated"] is None
    pages = []
    monkeypatch.setattr("backend.domains.brand.visibility_report_pdf.render", lambda blocks: pages.append(blocks) or b"%PDF")
    worker.reports.pdf(job, old["id"])

    broken.clear()
    worker.resume(job, {})
    if not stamped:  # A run resumed before the stamp existed is still caught by its later calls.
        with worker.store.connect() as db:
            data = json.loads(db.execute("SELECT data FROM visibility_jobs WHERE id=?", (job,)).fetchone()[0])
            del data["resumed_at"]
            db.execute("UPDATE visibility_jobs SET data=? WHERE id=?", (json.dumps(data), job))
    assert poll(worker, job, clock)["result"]["status"] == "completed"
    new = write(worker, job, user, clock, request_id="report-0002")
    saved = {item["id"]: item for item in worker.reports.list(job)["reports"]}
    note = saved[old["id"]]["outdated"]
    assert f"lúc mới xong {progress['succeeded']}/{progress['total']} lượt" in note and "viết lại" in note
    assert new["outdated"] is None and "Kết quả tạm tính" not in new["output"]["conclusion"]
    assert saved[old["id"]]["output"] == old["output"]  # Marked, never rewritten.
    worker.reports.pdf(job, old["id"])
    worker.reports.pdf(job, new["id"])
    assert [[text for kind, *text in blocks if kind == "warning"] for blocks in pages] == [[], [[note]], []]


def test_a_comparison_is_marked_when_the_other_run_goes_on(tmp_path):
    client = Reporter()
    worker, clock, request, user, first = measured(tmp_path, client)
    second = worker.create({**request, "request_id": "uc07-second"}, user)["id"]
    poll(worker, second, clock)
    assert write(worker, second, user, clock, compare_with=first)["outdated"] is None
    with worker.store.connect() as db:
        data = json.loads(db.execute("SELECT data FROM visibility_jobs WHERE id=?", (first,)).fetchone()[0])
        db.execute("UPDATE visibility_jobs SET data=? WHERE id=?", (json.dumps({**data, "resumed_at": "2999-01-01T00:00:00.000Z"}), first))
    assert "dùng để so sánh" in worker.reports.list(second)["reports"][0]["outdated"]


def test_retry_is_not_offered_under_another_model(tmp_path):
    client = Chat([ProviderError("provider_http", "hỏng", 400)])
    _, worker, clock, request, user = start(tmp_path, client, analysis=None)
    job = worker.create({**request, "request_id": "uc07-again"}, user)["id"]
    assert poll(worker, job, clock)["retry"]["answers"] == 1
    client.model = "another"
    assert worker.detail(job)["retry"] is None
    with pytest.raises(ApiError) as refused:
        worker.resume(job, {})
    assert refused.value.status == 409


@pytest.mark.parametrize("tool, state", [("find_examples", "completed"), ("get_metrics", "failed")])
def test_a_report_says_which_evidence_it_never_got(tmp_path, monkeypatch, tool, state):
    def broken(*_, **__):
        raise OSError("mất kết nối")
    monkeypatch.setattr(reader.TOOLS[tool], "run", broken)
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    worker.reports.tool_limits = {"pause": lambda _: None}
    saved = write(worker, job, user, clock)
    agent = saved["trace"]["agent"]
    assert saved["state"] == state and not next(row["passed"] for row in agent["checks"] or [{"code": "evidence", "passed": False}] if row["code"] == "evidence")
    if state == "failed":
        assert "Chưa đọc được 5 chỉ số" in saved["error"] and client.prompts == []
    else:
        # One honest draft: the checker does not send the writer back for examples it never received.
        assert [item["code"] for item in saved["review"]] == ["missing_evidence"] and len(client.prompts) == 1
        assert "ví dụ improved" in saved["review"][0]["message"]
        assert worker.reports.pdf(job, saved["id"]).startswith(b"%PDF")


@pytest.mark.parametrize("changed,told", [("count", "Cách đếm lượt nhắc"), ("reading", "quy tắc đọc các chỉ số"), ("unrated", "theo từng sắc thái"),
                                          ("evidence", "làm bằng chứng"), ("label", None)])
def test_a_report_says_when_the_counting_or_reading_rules_changed_after_it(tmp_path, monkeypatch, changed, told):
    """The page recounts saved answers with the current rules; the report keeps the figures it was written from."""
    worker, clock, _, user, job = measured(tmp_path, Reporter())
    old = write(worker, job, user, clock)
    assert old["outdated"] is None
    current = worker.detail

    def detail(job_id):
        value = current(job_id)
        if changed == "count":
            value["repeat_metrics"]["after"]["brand_mentions"]["mean"] += 1
        elif changed == "reading":
            value["signals"]["found"] = [{"id": "runs_disagree", "label": "x", "tension": False}]
        elif changed == "unrated":
            value["signals"]["tone"]["after"]["unrated"] += 1
        elif changed == "evidence":
            monkeypatch.setattr("backend.domains.brand.visibility_report.tone_evidence", lambda _: [{"prompt_id": "q", "repeat": 1, "corpus": "after"}])
        else:  # A label reworded in code is not another finding.
            value["signals"]["found"] = [{**row, "label": "viết khác"} for row in value["signals"]["found"]]
        return value
    monkeypatch.setattr(worker, "detail", detail)
    worker.reports.recounted.clear()  # New rules arrive with a restart.
    pages, calls = [], len(worker.client.requests)
    monkeypatch.setattr("backend.domains.brand.visibility_report_pdf.render", lambda blocks: pages.append(blocks) or b"%PDF")
    saved = worker.reports.list(job)["reports"][0]
    assert saved["output"] == old["output"] and len(worker.client.requests) == calls
    if told is None:
        assert saved["outdated"] is None
        return
    assert told in saved["outdated"]
    worker.reports.pdf(job, old["id"])
    assert [text for kind, *text in pages[0] if kind == "warning"] == [[saved["outdated"]]]
    assert len(worker.client.requests) == calls


def test_a_report_saved_before_signals_existed_is_still_read(tmp_path):
    from backend.domains.brand import visibility_report as report
    worker, clock, _, user, job = measured(tmp_path, Reporter())
    write(worker, job, user, clock)
    current = report.facts(worker.detail(job), worker.article_text(job), None)
    old = {key: value for key, value in current.items() if key not in ("signals", "tone_evidence", "analysis_agent")}
    assert report.recounted_note(current, current) is None and report.recounted_note(old, current) is None
    assert "đếm" in report.recounted_note({**old, "metrics": [dict(current["metrics"][0], after="9"), *current["metrics"][1:]]}, current)


@pytest.mark.parametrize("name,allowed", [("Mộc Trà", True), ("moc tra", True), ("Trà quán Mộc Trà", True), ("Công ty TNHH Mộc Trà", True), ("Mộc Trà Shop", True),
                                          (None, True), ("Cà phê Gió Núi", False), ("Mộc Trà Studio", False), ("Trà", False), ("Lá Xanh", False)])
def test_a_measurement_needs_an_article_and_questions_of_one_brand(tmp_path, name, allowed):
    _, worker, _, request, user = start(tmp_path, Reporter(), analysis=None)
    with worker.store.connect() as db:
        row = json.loads(db.execute("SELECT data FROM n5_revisions WHERE id=?", (request["revision_id"],)).fetchone()[0])
        row["brand"] = {"name": name} if name else None
        # Revisions never change, so the other brand comes as a revision of its own.
        db.execute("INSERT INTO n5_revisions (id,article_id,version,created_at,data) VALUES (?,?,?,?,?)",
                   ("rev-other", row["id"], 99, "2026-12-20T00:00:00Z", json.dumps(row, ensure_ascii=False)))
    request = {**request, "revision_id": "rev-other"}
    if allowed:
        assert worker.create(request, user)["id"]
    else:
        def saved():
            with worker.store.connect() as db:
                return [db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("visibility_jobs", "visibility_tasks", "visibility_attempts")]
        before = saved()
        with pytest.raises(ApiError) as refused:
            worker.create(request, user)
        assert refused.value.status == 409 and name in str(refused.value)
        assert saved() == before and worker.client.requests == []
