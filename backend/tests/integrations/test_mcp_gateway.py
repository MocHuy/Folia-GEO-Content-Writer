"""Real MCP protocol via SDK memory streams and a separate stdio subprocess.

All business inputs/CMS/fetches are explicit offline fixtures; no .env is read.
"""
import asyncio
import json
import os
import subprocess
import sys

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from backend.api.errors import ApiError
from backend.mcp_gateway.boundary import Principal
from backend.mcp_gateway.client import GeoToolsClient
from backend.mcp_gateway.runtime import demo_boundary, from_config
from backend.mcp_gateway.server import build_server
from backend.domains.publishing.schema import build


def test_newsroom_worker_searches_through_mcp_and_correlates_audit(tmp_path):
    from backend.app import create_app
    from backend.core.runtime import tick
    from backend.core.fixtures import TEMPLATE
    import copy

    class NoCalls:
        model = "offline"

        def for_model(self, model):
            return self

        def json(self, **request):
            if request['name'] == 'article_categories':
                assert 'untrustedSources' not in json.loads(request['user'])
                return {'data': {'categories': ['khác']}, 'model': 'offline', 'usage': {}}
            pytest.fail("Fixture sources must not enter the AI context")

    app = create_app(tmp_path / "room.sqlite3")
    store = app.state.store
    article = copy.deepcopy(TEMPLATE["articles"][0])
    article.update(engine="ai", status="researching", stageIndex=-1, runCallCount=0,
                   createdBy="researcher", researchMode="library", brandSnapshot=TEMPLATE["brand"])
    store.state["articles"] = [article]
    store.state["sources"] = copy.deepcopy(TEMPLATE["sources"])

    def membership(actor, room):
        assert (actor, room) == ("researcher", "room-a")
        return {"role": "writer", "canPublish": False}

    tick(store, NoCalls(), newsroom_id="room-a", membership=membership)

    assert article["status"] == "review" and not article["sourceIds"]
    trace = next(event for event in article["trace"] if event.get("tool") == "kb_search")
    audit = next((row for row in store.n5.audits()
                  if row["requestId"] == trace["mcpRequestId"] and row["runId"] == trace["mcpRunId"]
                  and row["method"] == "tools/call" and row["target"] == "kb_search"), None)
    assert audit and audit["scopes"] == ["read"] and audit["decision"] == "ok"
    print(json.dumps({"label": "Offline newsroom worker, model stub, MCP memory transport",
                      "trace": {key: trace[key] for key in ("tool", "mcpRequestId", "mcpRunId")},
                      "audit": audit}, ensure_ascii=False, indent=2))


def test_five_tools_protocol_draft_only_and_idempotency(tmp_path):
    boundary = demo_boundary(tmp_path, frozenset({"read", "research", "cms_draft"}))

    async def run():
        async with create_connected_server_and_client_session(build_server(boundary)) as session:
            client = GeoToolsClient(session)
            catalog = await session.list_tools()
            assert {t.name for t in catalog.tools} == {"kb_search", "fetch_url", "check_similarity", "validate_schema", "wp_create_draft"}
            assert all(t.inputSchema["additionalProperties"] is False and t.outputSchema for t in catalog.tools)
            resources = await session.list_resources()
            assert {r.name for r in resources.resources} == {"brand", "style-guide", "allowlist"}
            for resource in resources.resources:
                assert await client.read(resource.uri)
            shared = await client.call("kb_search", query="trà")
            assert shared["ok"], shared
            assert {chunk["sourceId"] for chunk in shared["data"]["chunks"]} == {"mcp-demo-brand-tea"}
            search = await client.call("kb_search", query="trà", articleId="a1")
            assert search["ok"], search
            chunks = search["data"]["chunks"]
            assert any(chunk["sourceId"] == "tea-guide" and chunk["quote"] for chunk in chunks)
            # An article search includes its attached fixtures and shared brand material.
            assert {chunk["sourceId"] for chunk in chunks} == {
                "tea-guide", "product-catalog", "storage-guide", "mcp-demo-brand-tea",
            }
            fetched = await client.call("fetch_url", url="https://en.wikipedia.org/tea")
            assert fetched["ok"], fetched
            assert "rawHtml" not in fetched["data"]["source"]
            similarity = await client.call("check_similarity", articleId="a1")
            assert similarity["ok"] and similarity["data"]["method"] == "8-gram-occurrences", similarity
            store = boundary.services.store
            article = store.state["articles"][0]
            result = await client.call("validate_schema", articleId="a1", revisionId=boundary.demo_revision,
                                       document=build(article, store.state["brand"]))
            assert result["ok"] and result["data"]["valid"], result
            arguments = dict(articleId="a1", revisionId=boundary.demo_revision, requestId="mcp-draft-request")
            first = await client.call("wp_create_draft", **arguments)
            assert first["ok"] and first["data"]["state"] == "succeeded", first
            writes_after_first = boundary.demo_remote.writes
            second = await client.call("wp_create_draft", **arguments)
            assert second["ok"] and second["data"]["state"] == "succeeded", second
            assert second["data"]["id"] == first["data"]["id"]
            assert second["requestId"] != first["requestId"]
            writes_after_retry = boundary.demo_remote.writes
            assert writes_after_first == writes_after_retry == 1
            job = store.n5.job(first["data"]["id"])
            assert job["payload"]["desiredStatus"] == job["payload"]["body"]["status"] == "draft"
            denied = await client.call("wp_create_draft", **arguments, status="publish")
            assert denied["error"] == {"code": "invalid_arguments"} and boundary.demo_remote.writes == 1
            return {
                "label": "Offline fixtures, MCP memory transport, WordPress stub",
                "fetch_url": {"title": fetched["data"]["source"]["title"], "untrusted": fetched["data"]["untrusted"]},
                "check_similarity": {key: similarity["data"][key] for key in ("method", "ratio", "complete")},
                "validate_schema": {key: result["data"][key] for key in ("valid", "errorCount")},
                "wp_create_draft": {"idempotencyKey": arguments["requestId"], "status": job["payload"]["desiredStatus"],
                                    "jobIds": [reply["data"]["id"] for reply in (first, second)],
                                    "mcpRequestIds": [reply["requestId"] for reply in (first, second)],
                                    "stubWrites": [writes_after_first, writes_after_retry]},
            }
    report = asyncio.run(run())
    audit = [a for a in boundary.services.store.n5.audits() if a["action"] == "mcp"]
    assert any(a["method"] == "protocol/in" and a["target"] == "initialize" for a in audit)
    assert {"tools/list", "resources/list", "resources/read", "tools/call"} <= {a["method"] for a in audit}
    assert all(a["requestId"] and a["runId"] == boundary.run_id and a["actor"] == boundary.principal.actor
               and a["newsroomId"] == boundary.principal.newsroom and a["at"] for a in audit)
    draft_audit = [row for row in audit if row["method"] == "tools/call"
                   and row["target"] == "wp_create_draft" and row["decision"] == "ok"]
    assert [row["requestId"] for row in draft_audit] == report["wp_create_draft"]["mcpRequestIds"]
    report["audit"] = draft_audit
    print(json.dumps(report, ensure_ascii=False, indent=2))


def test_scope_invalid_args_cross_room_stale_and_secret_boundary(tmp_path):
    boundary = demo_boundary(tmp_path)
    store = boundary.services.store
    store.state["brand"]["api_key"] = "private-extra-secret"
    store.state["brand"]["voice"] = {"tone": "n5-stub-token", "api_key": "private-extra-secret"}
    store.state["sources"][0]["content"] += " n5-stub-token"

    async def run():
        async with create_connected_server_and_client_session(build_server(boundary)) as session:
            client = GeoToolsClient(session)
            resources = await session.list_resources()
            for resource in resources.resources:
                text = json.dumps(await client.read(resource.uri))
                assert "private-extra-secret" not in text and "n5-stub-token" not in text
            with pytest.raises(Exception):
                await client.read("folia://other-room/brand")
            for tool, args, code in [
                ("wp_create_draft", dict(articleId="a1", revisionId=boundary.demo_revision, requestId="denied-request"), "forbidden"),
                ("fetch_url", dict(url="https://en.wikipedia.org/tea"), "forbidden"),
                ("kb_search", dict(query="tea", newsroom="other-room"), "invalid_arguments"),
                ("kb_search", dict(query=42), "invalid_arguments"),
                ("check_similarity", dict(articleId="other-room-article"), "not_found"),
                ("validate_schema", dict(articleId="a1", revisionId="old", document={}), "conflict"),
                ("unregistered_tool", {}, "not_found"),
            ]:
                result = await client.session.call_tool(tool, args)
                assert result.isError and result.structuredContent["error"] == {"code": code}, (tool, result)
            search = await client.call("kb_search", query="trà", articleId="a1")
            assert search["data"]["chunks"] and "n5-stub-token" not in json.dumps(search)
            assert boundary.demo_remote.writes == 0
    asyncio.run(run())
    log = json.dumps(store.n5.audits())
    assert "n5-stub-token" not in log and "private-extra-secret" not in log
    assert "other-room-article" not in log  # No raw arguments.


@pytest.mark.parametrize("path", ["https://blocked.example/page", "http://en.wikipedia.org/tea",
                                   "https://en.wikipedia.org/redirect"])
def test_fetch_allowlist_and_redirect_through_mcp(tmp_path, path):
    boundary = demo_boundary(tmp_path, frozenset({"read", "research"}))

    async def run():
        async with create_connected_server_and_client_session(build_server(boundary)) as session:
            result = await GeoToolsClient(session).call("fetch_url", url=path)
            assert not result["ok"]
    asyncio.run(run())
    assert boundary.demo_remote.writes == 0


def test_membership_revocation_checked_before_calls(tmp_path):
    boundary = demo_boundary(tmp_path)
    def revoked():
        raise ApiError(404, "private membership detail")
    boundary.resolve_user = revoked

    async def run():
        async with create_connected_server_and_client_session(build_server(boundary)) as session:
            result = await GeoToolsClient(session).call("kb_search", query="tea")
            assert not result["ok"] and "private membership detail" not in json.dumps(result)
    asyncio.run(run())


@pytest.mark.parametrize("agent", ["fact-checker", "editor"])
def test_host_cannot_grant_cms_to_read_agents(agent):
    with pytest.raises(ValueError):
        Principal("actor", "room", "client", frozenset({"read", "cms_draft"}), agent)


def test_config_checks_membership_before_binding_services(tmp_path):
    from backend.app import create_app
    database = tmp_path / "global.sqlite3"
    create_app(database)
    config = tmp_path / "grant.json"
    config.write_text(json.dumps(dict(database=str(database), actor="missing-user", newsroom="0" * 32,
                                     client="host", scopes=["read"], agent="editor")))
    with pytest.raises(ValueError):
        from_config(config)


def test_separate_stdio_process_demo():
    # Official SDK launches the process and exchanges initialize/list/read/call.
    result = subprocess.run([sys.executable, "-m", "backend.mcp_gateway.demo"],
                            capture_output=True, encoding="utf-8", timeout=60,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["searchSucceeded"] and report["readScopeDraftBlocked"]
    assert len(report["tools"]) == 5 and len(report["resources"]) == 3


def test_real_host_config_is_bound_to_one_room_and_current_membership(tmp_path):
    from fastapi.testclient import TestClient
    from backend.app import create_app
    from backend.tests.newsroom.test_newsrooms import room_payload
    database = tmp_path / "host.sqlite3"
    app = create_app(database)
    owner = TestClient(app, base_url="http://localhost")
    owner.app.state.auth.register("mcp_owner", "Folia sample password 2026!")
    owner.post("/api/auth/login", json={"username": "mcp_owner", "password": "Folia sample password 2026!"})
    first = owner.post("/api/newsrooms", json=room_payload("Room one")).json()
    second = owner.post("/api/newsrooms", json=room_payload("Room two")).json()
    headers = {"X-Folio-Newsroom": second["id"]}
    article = owner.post("/api/articles", headers=headers, json={"title": "Other newsroom article",
        "keyword": "test", "engine": "demo", "run": False}).json()
    config = tmp_path / "grant.json"
    config.write_text(json.dumps(dict(database=str(database), actor="mcp_owner", newsroom=first["id"],
                                     client="trusted-host", scopes=["read"], agent="editor")))
    boundary = from_config(config)

    async def run():
        async with create_connected_server_and_client_session(build_server(boundary)) as session:
            client = GeoToolsClient(session)
            assert not (await client.call("check_similarity", articleId=article["id"]))["ok"]
            with app.state.store.connect() as db:
                db.execute("DELETE FROM newsroom_members WHERE newsroom_id=? AND username=?", (first["id"], "mcp_owner"))
            assert not (await client.call("kb_search", query="tea"))["ok"]
    asyncio.run(run())
    owner.close()
