import os
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.llm.client import Client
from backend.llm.fallback import FallbackClient
from backend.llm.usage_log import UsageLog
from backend.contracts.llm_contracts import ProviderError


SCHEMA = {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}
KEY = "secret-stub-provider-key"


def reply(usage=None, content='{"message":"private stub response"}'):
    body = {"choices": [{"message": {"content": content}}]}
    if usage is not None:
        body["usage"] = usage
    return httpx.Response(200, json=body)


def ask(client, *, name="writer", **kwargs):
    return client.json("private system prompt", "private user prompt", SCHEMA, name, **kwargs)


def test_usage_summary_persists_and_admin_only(tmp_path):
    def respond(request):
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        return reply({"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20})

    path = tmp_path / "workspace.db"
    client = Client(KEY, model="stub", models=["stub", "stub-other"], transport=httpx.MockTransport(respond))
    app = create_app(path, ai_client=client)
    model = client.for_model("stub-other").with_budget(lambda: None)
    assert ask(model)["usage"]["totalTokens"] == 20
    assert ask(client, name="editor")["usage"]["totalTokens"] == 20
    log = app.state.usage_log
    log.clock = lambda: 1000
    ask(client, name="outside-window")

    reopened = create_app(path)
    path_bytes = path.read_bytes()
    for sensitive in (KEY, "private system prompt", "private user prompt", "private stub response"):
        assert sensitive.encode() not in path_bytes

    endpoint = "/api/admin/usage"
    calls = f"{endpoint}/calls"
    with TestClient(reopened, base_url="http://localhost") as browser:
        for route in (endpoint, calls):
            assert browser.get(route).status_code == 401
        assert browser.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 200
        for route in (endpoint, calls):
            assert browser.get(route).status_code == 403
        assert browser.post("/api/auth/login", json={"username": "admin", "password": "123"}).status_code == 200
        for route in (endpoint, calls):
            for params in ({"range": "99d"}, *({"tz": tz} for tz in ("", "abc", "1.5", "0_1", -721, 841))):
                assert browser.get(route, params=params).status_code == 400
            for tz in (-720, 840):
                assert browser.get(route, params={"tz": tz}).status_code == 200
        for params in ({"status": "done"}, {"before": ""}, {"before": "10:20:bad"}, {"q": "x" * 101}, {"q": "\x00"}):
            assert browser.get(calls, params=params).status_code == 400
        response = browser.get(endpoint)
        assert response.status_code == 200
        report = response.json()
        assert report["summary"] == dict(calls=2, requests=2, errors=0, blocked=0, missingUsage=0,
                                        inputTokens=24, outputTokens=16, totalTokens=40,
                                        medianLatencyMs=report["summary"]["medianLatencyMs"],
                                        p95LatencyMs=report["summary"]["p95LatencyMs"])
        assert report["summary"]["p95LatencyMs"] >= report["summary"]["medianLatencyMs"] >= 0
        assert sum(row["requests"] for row in report["byTime"]) == 2
        assert {row["model"] for row in report["byModel"]} == {"stub", "stub-other"}
        assert {row["operation"] for row in report["byOperation"]} == {"writer", "editor"}
        assert len(report["recent"]) == 2
        assert all(row["httpStatus"] == 200 for row in report["recent"])
        assert "status" not in report
        assert browser.get(calls, params={"status": "error"}).json() == {"calls": [], "nextCursor": None}
        page = browser.get(calls, params={"q": "  STUB-OTHER ", "status": "success", "tz": 420}).json()
        row, = page["calls"]
        assert row["operation"] == "writer" and row["at"].endswith("+07:00")
        assert set(row) == {"id", "at", "provider", "model", "operation", "status", "errorCode", "httpStatus",
                            "inputTokens", "outputTokens", "totalTokens", "requestCount", "latencyMs"}
        for sensitive in (KEY, "private system prompt", "private user prompt", "private stub response"):
            assert sensitive not in str(report) and sensitive not in str(page)


def test_retries_and_fallback_are_logged_without_double_counting(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.llm.client.time.sleep", lambda _: None)
    transport_calls = []

    def respond(request):
        host = urlsplit(str(request.url)).hostname
        transport_calls.append(host)
        if host == "primary.test":
            return httpx.Response(429, json={"error": {"message": "private error payload"}})
        return reply({"prompt_tokens": 0, "completion_tokens": -3, "total_tokens": True})

    transport = httpx.MockTransport(respond)
    primary = Client(KEY, model="stub-primary", base_url="https://primary.test/v1", transport=transport)
    fallback = Client(KEY, model="stub-secondary", base_url="https://secondary.test/v1", transport=transport)
    app = create_app(tmp_path / "workspace.db", ai_client=FallbackClient([primary, fallback]))
    ask(app.state.ai_client, max_attempts=2)
    assert transport_calls == ["primary.test", "primary.test", "secondary.test"]
    report = app.state.usage_log.report("24h")
    assert report["summary"]["calls"] == 2
    assert report["summary"]["requests"] == 3
    assert report["summary"]["errors"] == 1
    assert report["summary"]["missingUsage"] == 2
    assert report["summary"]["inputTokens"] == 0
    assert report["summary"]["outputTokens"] is None
    assert report["summary"]["totalTokens"] is None
    only_errors = app.state.usage_log.calls("24h", status="error")
    error, = only_errors["calls"]
    assert (error["status"], error["errorCode"], error["httpStatus"], error["requestCount"]) == ("error", "provider_http", 429, 2)
    assert "private error payload" not in str(only_errors)


def test_blocked_and_invalid_output_do_not_hide_known_usage(tmp_path):
    seen = []

    def respond(request):
        seen.append(request)
        return reply({"prompt_tokens": 2, "completion_tokens": 4, "total_tokens": 6}, "invalid JSON")

    client = Client(KEY, provider="uit", transport=httpx.MockTransport(respond))
    app = create_app(tmp_path / "workspace.db", ai_client=client)
    with pytest.raises(ProviderError) as invalid:
        ask(client)
    assert invalid.value.code == "invalid_json"
    with pytest.raises(ProviderError) as blocked:
        client.json("", "x" * 80_000, SCHEMA, "too_large")
    assert blocked.value.code == "context_length_exceeded"
    assert len(seen) == 1
    report = app.state.usage_log.report("24h")
    for status in ("error", "blocked"):
        selected = app.state.usage_log.calls("24h", status=status)
        assert [row["status"] for row in selected["calls"]] == [status]
    assert report["summary"]["requests"] == report["summary"]["errors"] == report["summary"]["blocked"] == 1
    rows = {row["status"]: row for row in report["recent"]}
    assert rows["error"]["totalTokens"] == 6
    assert rows["blocked"]["requestCount"] == 0
    assert rows["blocked"]["httpStatus"] is None


def test_newsroom_and_brief_calls_use_one_global_log(tmp_path):
    transport = httpx.MockTransport(lambda _: reply())
    client = Client(KEY, model="stub", transport=transport)
    brief = Client(KEY, model="stub-brief", transport=transport)
    app = create_app(tmp_path / "workspace.db", ai_client=client, brief_client=brief)
    ask(client, name="global")
    from backend.tests.newsroom.test_newsrooms import room_payload

    name = "Tòa soạn thử nghiệm"
    room = app.state.newsrooms.create("user", name, room_payload(name)["brand"])
    tenant = app.state.newsroom_services.get(room["id"], name)
    ask(tenant.ai_client, name="tenant")
    ask(brief, name="brief")
    report = app.state.usage_log.report("24h")
    assert tenant.usage_log is app.state.usage_log
    assert report["summary"]["calls"] == 3
    assert report["summary"]["missingUsage"] == 3
    assert {row["operation"] for row in report["recent"]} == {"global", "tenant", "brief"}
    assert all("newsroom" not in key.lower() for row in report["recent"] for key in row)


def test_observer_failure_preserves_result_and_provider_error():
    def broken_observer(event):
        raise OSError("private storage error")

    for status in (200, 429):
        def respond(request):
            return reply() if status == 200 else httpx.Response(status)

        client = Client(KEY, usage_observer=broken_observer, transport=httpx.MockTransport(respond))
        if status == 200:
            assert ask(client)["data"] == {"message": "private stub response"}
        else:
            with pytest.raises(ProviderError) as error:
                ask(client, max_attempts=1)
            assert error.value.http_status == status


def test_log_limit_does_not_limit_totals(tmp_path):
    app = create_app(tmp_path / "workspace.db")
    log = UsageLog(app.state.store, clock=lambda: 2_000_000)
    event = dict(provider="stub", model="stub", operation="stub", status="success", errorCode=None, httpStatus=200,
                 inputTokens=None, outputTokens=None, totalTokens=None, requestCount=1, latencyMs=5)
    for i in range(102):
        log.record({**event, "latencyMs": i})
    report = log.report("7d")
    assert report["summary"]["requests"] == 102
    assert report["summary"]["medianLatencyMs"] == 50.5
    assert report["summary"]["p95LatencyMs"] == 96
    assert len(report["recent"]) == report["recentLimit"] == 8
    for statement in ("UPDATE llm_calls SET latency_ms=0", "DELETE FROM llm_calls"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"), app.state.store.connect() as db:
            db.execute(statement)


EVENT = dict(provider="stub", model="stub", operation="writer", status="success", errorCode=None,
             httpStatus=200, inputTokens=8, outputTokens=0, totalTokens=8, requestCount=1, latencyMs=5)


@pytest.mark.parametrize("offset,at,day,hour", [
    (330, "2026-08-02T18:35:00+00:00", "2026-08-03", 0),
    (-210, "2026-08-03T03:25:00+00:00", "2026-08-02", 23),
])
def test_report_groups_in_local_time(tmp_path, offset, at, day, hour):
    now = datetime.fromisoformat(at).timestamp()
    log = UsageLog(create_app(tmp_path / "workspace.db").state.store, clock=lambda: now)
    log.record(EVENT)
    short = log.report("24h", offset)
    active, = [bucket for bucket in short["byTime"] if bucket["calls"]]
    assert active["at"].startswith(f"{day}T{hour:02d}:00:00")
    for window in ("7d", "30d"):
        report = log.report(window, offset)
        active, = [bucket for bucket in report["byTime"] if bucket["calls"]]
        assert active["at"].startswith(f"{day}T00:00:00")
        assert [row["hour"] for row in report["byHourOfDay"]] == list(range(24))
        assert [row["calls"] for row in report["byHourOfDay"]] == [int(i == hour) for i in range(24)]
        assert active["inputTokens"] == 8 and active["outputTokens"] == 0
        assert all(row["totalTokens"] is None for row in report["byTime"] if not row["calls"])


def test_call_search_matches_metadata_and_literal_wildcards(usage_app):
    log = usage_app.state.usage_log
    log.record({**EVENT, "operation": "Soát_50%!", "model": "Model-A", "status": "error", "errorCode": "provider_http"})
    log.record({**EVENT, "operation": "SoátX500", "model": "Model-B"})
    for term in ("SOÁT_", "50%", "%!", "MODEL-A", "PROVIDER_HTTP"):
        row, = log.calls("24h", q=term)["calls"]
        assert row["operation"] == "Soát_50%!"
    assert log.calls("24h", q="_", status="success")["calls"] == []


@pytest.fixture(params=["sqlite", "postgres"])
def usage_app(request, tmp_path):
    if request.param == "sqlite":
        yield create_app(tmp_path / "workspace.db")
        return
    dsn = os.environ.get("FOLIO_TEST_POSTGRES_URL")
    if not dsn:
        pytest.skip("PostgreSQL test URL not supplied")
    import psycopg
    from psycopg import sql

    schema_name = "folio_usage_test_" + uuid4().hex
    schema = sql.Identifier(schema_name)
    parts = urlsplit(dsn)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["options"] = f"-c search_path={schema_name}"
    isolated_dsn = urlunsplit(parts._replace(query=urlencode(query, quote_via=quote)))
    with psycopg.connect(dsn) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
    try:
        yield create_app(isolated_dsn)
    finally:
        with psycopg.connect(dsn) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def test_call_pagination_keeps_time_bounds_and_uuid_order(usage_app):
    app = usage_app
    log = app.state.usage_log
    end = datetime(2026, 8, 3, tzinfo=timezone.utc).timestamp()
    log.clock = lambda: end - 86_400
    log.record({**EVENT, "operation": "oldest"})
    log.clock = lambda: end
    for _ in range(100):
        log.record(EVENT)
    all_rows = log.calls("24h", limit=101)["calls"]
    assert [row["id"] for row in all_rows[:100]] == sorted((row["id"] for row in all_rows[:100]), reverse=True)

    with TestClient(app, base_url="http://localhost") as browser:
        assert browser.post("/api/auth/login", json={"username": "admin", "password": "123"}).status_code == 200
        endpoint = "/api/admin/usage/calls"
        first = browser.get(endpoint).json()
        log.clock = lambda: end + 60
        log.record({**EVENT, "operation": "new arrival"})
        second = browser.get(endpoint, params={"before": first["nextCursor"]}).json()
        third = browser.get(endpoint, params={"before": second["nextCursor"]}).json()
        assert [len(page["calls"]) for page in (first, second, third)] == [50, 50, 1]
        assert first["calls"] + second["calls"] + third["calls"] == all_rows
        assert third["nextCursor"] is None
        assert third["calls"][0]["operation"] == "oldest"
