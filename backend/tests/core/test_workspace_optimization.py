"""Offline tests for compact /api/workspace summary, ETag 304, /progress deltas, and pagination."""

from __future__ import annotations

import copy
import json

from fastapi.testclient import TestClient

from backend.app import create_app


def _login(client: TestClient, username: str = "user", password: str = "123") -> None:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200


def test_workspace_summary_shrinks_payload_and_supports_etag_304(tmp_path):
    app = create_app(str(tmp_path / "ws.sqlite3"))
    store = app.state.store
    # Inflate workspace with 25 realistic heavy articles (large content, claims, trace, evidenceSources)
    base_article = copy.deepcopy(store.state["articles"][0])
    big_para = "Nội dung chi tiết về hướng dẫn pha trà chuẩn GEO có dẫn chứng rõ ràng. " * 25
    heavy_articles = []
    for idx in range(25):
        art = copy.deepcopy(base_article)
        art["id"] = f"heavy-{idx}"
        art["title"] = f"Bài viết chuyên sâu số {idx}"
        art["content"] = [{"id": f"s-{j}", "heading": f"Mục {j}", "paragraphs": [big_para, big_para]} for j in range(6)]
        art["trace"] = [{"id": f"t-{idx}-{j}", "node": "writer", "kind": "info", "at": "2026-12-20T00:00:00Z", "message": "Bước xử lý " + "x" * 120} for j in range(40)]
        art["claims"] = [{"id": f"c-{idx}-{j}", "text": f"Khẳng định {j} " + "y" * 80, "checked": True, "verdict": "supported"} for j in range(25)]
        art["evidenceSources"] = copy.deepcopy(store.state["sources"])
        heavy_articles.append(art)
    store.state["articles"] = heavy_articles
    store.save()

    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        full_resp = client.get("/api/workspace")
        assert full_resp.status_code == 200
        summary_resp = client.get("/api/workspace", headers={"X-Folio-View": "summary"})
        assert summary_resp.status_code == 200
        cc = summary_resp.headers.get("cache-control", "")
        assert "no-store" in cc or "private" in cc
        etag = summary_resp.headers.get("etag")
        assert etag

        full_bytes = len(full_resp.content)
        summary_bytes = len(summary_resp.content)
        # Summary payload must be drastically smaller and strictly under 200 KB!
        assert summary_bytes < 200_000
        assert summary_bytes < full_bytes * 0.25

        body = summary_resp.json()
        assert body["view"] == "summary"
        assert len(body["articles"]) == 25
        first = body["articles"][0]
        assert first["summaryOnly"] is True
        assert first["content"] == []
        assert first["claims"] == []
        assert first["trace"] == []
        assert first["sectionCount"] == 6
        assert first["claimSummary"] == {"total": 25, "supported": 25, "accepted": 0, "unverifiable": 0, "contradicted": 0}
        assert first["traceCount"] == 40

        # Conditional GET with ETag returns 304 Not Modified (0 bytes)
        not_mod = client.get("/api/workspace", headers={"X-Folio-View": "summary", "If-None-Match": etag})
        assert not_mod.status_code == 304
        assert not_mod.content == b""

        # Updating live_activity busts ETag immediately
        store.live_activity["heavy-0"] = {"node": "supervisor", "supervisorState": "coordinating", "at": "2026-12-20T01:00:00Z", "message": "Đang điều phối."}
        changed = client.get("/api/workspace", headers={"X-Folio-View": "summary", "If-None-Match": etag})
        assert changed.status_code == 200
        assert changed.headers.get("etag") != etag


def test_get_article_does_not_mutate_generation_and_progress_returns_deltas(tmp_path):
    app = create_app(str(tmp_path / "ws2.sqlite3"))
    store = app.state.store
    art = store.state["articles"][0]
    art["trace"] = [
        {"id": "ev-1", "node": "outline", "kind": "info", "at": "2026-12-20T00:00:01Z", "message": "Xong dàn ý"},
        {"id": "ev-2", "node": "writer", "kind": "info", "at": "2026-12-20T00:00:02Z", "message": "Đang viết"},
        {"id": "ev-3", "node": "supervisor", "kind": "handoff", "at": "2026-12-20T00:00:03Z", "message": "Nhờ Bé Đậu kiểm chứng"},
    ]
    store.save()

    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        gen_before = store.generation
        detail = client.get(f"/api/articles/{art['id']}")
        assert detail.status_code == 200
        # Pure GET must NEVER trigger store.save()!
        assert store.generation == gen_before
        assert detail.json()["id"] == art["id"]
        assert not detail.json().get("summaryOnly")

        # Progress delta after ev-1 returns only ev-2 and ev-3
        prog = client.get(
            f"/api/articles/{art['id']}/progress",
            params={"afterTraceId": "ev-1", "contentVersion": art.get("contentVersion", 0)},
        )
        assert prog.status_code == 200
        pdata = prog.json()
        assert [e["id"] for e in pdata["traceDelta"]] == ["ev-2", "ev-3"]
        assert pdata["contentChanged"] is False
        assert pdata["traceTotal"] == 3

        # Detecting contentVersion change flags contentChanged=True
        prog2 = client.get(
            f"/api/articles/{art['id']}/progress",
            params={"afterTraceId": "ev-3", "contentVersion": (art.get("contentVersion", 0) + 99)},
        )
        assert prog2.status_code == 200
        assert prog2.json()["traceDelta"] == []
        assert prog2.json()["contentChanged"] is True

        # Paginated /api/articles endpoint works cleanly
        page = client.get("/api/articles", params={"limit": 2, "offset": 0})
        assert page.status_code == 200
        assert len(page.json()["items"]) <= 2
        assert page.json()["total"] == len(store.state["articles"])
        assert all(item["summaryOnly"] is True for item in page.json()["items"])
