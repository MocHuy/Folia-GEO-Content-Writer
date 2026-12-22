"""UC07 when the provider fails: one model per run, faults that pass are tried again, a refused key stops at once. Offline."""
import json

import httpx
import pytest

from backend.api.visibility_jobs import MAX_RETRIES, VisibilityJobs
from backend.contracts.llm_contracts import ProviderError
from backend.domains.brand.visibility import one_model
from backend.llm.client import Client
from backend.llm.fallback import FallbackClient
from backend.tests.brand.test_visibility_analysis_agent import Analyst, start
from backend.tests.brand.test_visibility_jobs import poll
from backend.tests.brand.test_visibility_reports import Reporter, measured, write


def fault(status=None):
    return ProviderError("provider_http" if status else "connection", "x", status)


class Scripted(Analyst):
    """Raises the scripted faults for one kind of call, then answers normally."""

    def __init__(self, *faults, on="visibility_answer"):
        super().__init__()
        self.faults, self.on, self.tried = list(faults), on, 0

    def json(self, system, user, schema, name, maxTokens):
        if name == self.on:
            self.tried += 1
            if self.faults:
                raise self.faults.pop(0)
        return super().json(system, user, schema, name, maxTokens)


def provider(name, hits, fails_after=None):
    """A real client over a mock transport, which answers 503 after its first calls."""
    stub = Analyst()

    def handle(request):
        body = json.loads(request.content)
        hits.append(name)
        if fails_after is not None and hits.count(name) > fails_after:
            return httpx.Response(503, json={})
        out = stub.json(body["messages"][0]["content"], body["messages"][1]["content"], None,
                        body["response_format"]["json_schema"]["name"], 0)
        return httpx.Response(200, json={
            "model": body["model"], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(out["data"])}}]})
    return Client("k", "model-" + name, f"https://{name}.example/v1", httpx.MockTransport(handle), provider="LLM")


def test_a_measurement_never_moves_to_the_fallback_model(tmp_path):
    hits = []
    client = FallbackClient([provider("a", hits, fails_after=4), provider("b", hits)])
    _, worker, clock, request, user = start(tmp_path, client)
    detail = poll(worker, worker.create(request, user)["id"], clock)
    assert set(hits) == {"a"} and detail["config"]["model"]["name"] == "model-a"
    # Every request the provider saw is in the ledger, and the outage is reported rather than hidden.
    assert detail["calls"] == len(hits) and detail["stop_reason"] == "task_errors" and detail["retry"]


def test_one_model_keeps_the_price_and_the_shared_client():
    client = FallbackClient([provider("a", []), provider("b", [])])
    client.unit_price = {"model": "model-a", "input": 1, "output": 2}
    alone = one_model(client)
    assert (alone.model, alone.unit_price) == ("model-a", client.unit_price) and not isinstance(alone, FallbackClient)
    # The other use cases hold the same fallback client; nothing on it changes.
    assert len(client.clients) == 2 and not hasattr(client.primary, "unit_price")
    stub = Analyst()
    assert one_model(stub) is stub and one_model(None) is None


@pytest.mark.parametrize("status", [429, 500, 503, None])
@pytest.mark.parametrize("stage", ["visibility_answer", "visibility_analysis"])
def test_a_fault_that_passes_is_tried_again(tmp_path, status, stage):
    _, worker, clock, request, user = start(tmp_path, Scripted(fault(status), on=stage))
    detail = poll(worker, worker.create(request, user)["id"], clock)
    assert detail["result"]["status"] == "completed" and detail["calls"] == 13 and detail["retry"] is None
    assert detail["analysis_agent"]["first_try"] == 6  # No repair round was spent on the outage.


def test_a_lasting_outage_ends_with_its_cause(tmp_path):
    client = Scripted(*[fault()] * 99)
    _, worker, clock, request, user = start(tmp_path, client)
    detail = poll(worker, worker.create(request, user)["id"], clock)
    assert client.tried == 6 * (1 + MAX_RETRIES) and detail["result"]["status"] == "failed"
    assert {error["message"] for task in detail["result"]["tasks"] for error in task["errors"]} == {
        "Không lấy được câu trả lời vì không kết nối được nhà cung cấp model."}


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize("stage", ["visibility_answer", "visibility_analysis"])
def test_a_refused_key_stops_the_run_and_the_run_can_go_on_later(tmp_path, status, stage):
    client = Scripted(fault(status), on=stage)
    _, worker, clock, request, user = start(tmp_path, client)
    job = worker.create(request, user)["id"]
    stopped = poll(worker, job, clock)
    assert client.tried == 1 and stopped["stop_reason"] == "provider_refused"
    assert stopped["result"]["status"] == "partial" and stopped["result"]["progress"]["failed"] == 0
    asked = len(client.requests)
    assert asked == (0 if stage == "visibility_answer" else 1)
    worker.resume(job, {})
    done = poll(worker, job, clock)
    assert done["result"]["status"] == "completed" and done["calls"] == stopped["calls"] + (12 if not asked else 11)
    assert len(client.requests) == 6 and done["result"]["tasks"][0]["attempts"] == 3


class Outage(Reporter):
    """Measures normally; the report calls named here fail with one status."""

    def __init__(self, status, on="visibility_report", times=99):
        super().__init__()
        self.status, self.on, self.left, self.tried = status, on, times, 0

    def json(self, system, user, schema, name, maxTokens):
        if name.startswith(self.on) and self.left:
            self.left, self.tried = self.left - 1, self.tried + 1
            raise fault(self.status)
        return super().json(system, user, schema, name, maxTokens)


def test_a_refused_key_ends_a_report_after_one_call(tmp_path):
    client = Outage(403)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert client.tried == 1 and saved["state"] == "failed"
    assert "từ chối yêu cầu (HTTP 403)" in saved["error"]


@pytest.mark.parametrize("status", [503, None])
def test_a_short_outage_does_not_cost_a_report_a_round(tmp_path, status):
    client = Outage(status, times=2)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert saved["state"] == "completed" and client.tried == 2
    assert [call["status"] for call in saved["trace"]["calls"]] == ["failed"] * 2 + ["succeeded"] * 4


def test_the_worker_of_the_app_uses_one_model_too(tmp_path):
    client = FallbackClient([provider("a", []), provider("b", [])])
    app, *_ = start(tmp_path, client)
    jobs = app.state.visibility_jobs
    assert isinstance(jobs, VisibilityJobs) and not isinstance(jobs.client, FallbackClient)
    assert jobs.engine.client is jobs.client
