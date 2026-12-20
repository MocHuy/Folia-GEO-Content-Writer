"""Tests for sliding-window rate limiting, upload size guard, and admin system telemetry."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.security.rate_limit import SlidingWindowRateLimiter


def _login(client: TestClient, username: str = "admin", password: str = "123") -> None:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text


def test_sliding_window_rate_limiter_buckets_and_recovery():
    limiter = SlidingWindowRateLimiter(enabled=True, api_rpm=3, ai_rpm=1, auth_rpm=2, window_seconds=10.0)

    # Category routing
    assert limiter.limit_for_request("POST", "/api/auth/login") == ("auth", 2)
    assert limiter.limit_for_request("POST", "/api/articles") == ("ai", 1)
    assert limiter.limit_for_request("POST", "/api/articles/a1/recheck") == ("ai", 1)
    assert limiter.limit_for_request("GET", "/api/workspace") == ("api", 3)

    # API bucket allows 3 then blocks 4th with Retry-After >= 1
    assert limiter.check("u:alice", "api", 3, now_ts=100.0) == (True, 0)
    assert limiter.check("u:alice", "api", 3, now_ts=101.0) == (True, 0)
    assert limiter.check("u:alice", "api", 3, now_ts=102.0) == (True, 0)
    allowed, retry = limiter.check("u:alice", "api", 3, now_ts=103.0)
    assert allowed is False
    assert retry >= 1

    # Different category or user is isolated
    assert limiter.check("u:alice", "ai", 1, now_ts=103.0) == (True, 0)
    assert limiter.check("u:bob", "api", 3, now_ts=103.0) == (True, 0)

    # Window expiry restores quota
    assert limiter.check("u:alice", "api", 3, now_ts=111.0) == (True, 0)
    st = limiter.stats()
    assert st["enabled"] is True
    assert st["blockedTotal"] == 1
    assert st["allowedTotal"] == 6


def test_admin_system_metrics_access_control_and_telemetry(tmp_path):
    app = create_app(data_file=str(tmp_path / "metrics.sqlite3"), run_embedded_worker=False)
    with TestClient(app, base_url="http://localhost") as client:
        # Unauthenticated -> 401
        assert client.get("/api/admin/system-metrics").status_code == 401

        # Non-admin -> 403
        _login(client, "user", "123")
        assert client.get("/api/admin/system-metrics").status_code == 403

        # Admin -> 200 with full structure + live endpoint tracking
        _login(client, "admin", "123")
        ws1 = client.get("/api/workspace", headers={"X-Folio-View": "summary"})
        assert ws1.status_code == 200
        etag = ws1.headers.get("etag")
        assert etag
        ws2 = client.get("/api/workspace", headers={"X-Folio-View": "summary", "If-None-Match": etag})
        assert ws2.status_code == 304

        resp = client.get("/api/admin/system-metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert data["uptimeSeconds"] >= 0
        assert data["cpu"]["cores"] >= 1
        assert isinstance(data["cpu"]["processCpuPct"], (int, float))
        assert data["memory"]["processRssMb"] >= 0
        assert data["http"]["totalRequests"] >= 4
        assert "pgPool" in data and "maxSize" in data["pgPool"]
        assert "aiQueue" in data and "maxConcurrent" in data["aiQueue"]
        assert "rateLimit" in data and "enabled" in data["rateLimit"]
        assert "embeddingCache" in data and "provider" in data["embeddingCache"]
        assert isinstance(data["history"], list) and len(data["history"]) >= 1

        ws_routes = [r for r in data["http"]["topEndpoints"] if r["route"] == "GET /api/workspace"]
        assert len(ws_routes) == 1
        assert ws_routes[0]["requests"] >= 2
        assert ws_routes[0]["notModified304"] >= 1


def test_middleware_enforces_429_rate_limit_and_413_upload_guard(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIA_MAX_REQUEST_BYTES", str(64 * 1024))
    limiter = SlidingWindowRateLimiter(enabled=True, api_rpm=2, ai_rpm=1, auth_rpm=5, window_seconds=60.0)
    app = create_app(
        data_file=str(tmp_path / "rl.sqlite3"),
        run_embedded_worker=False,
        rate_limiter=limiter,
    )
    with TestClient(app, base_url="http://localhost") as client:
        # 413 oversized payload guard rejects immediately based on Content-Length
        oversized = client.post(
            "/api/auth/login",
            content=b"x" * (65 * 1024),
            headers={"Content-Type": "application/json"},
        )
        assert oversized.status_code == 413

        _login(client, "admin", "123")

        # API limit = 2 per window
        assert client.get("/api/workspace", headers={"X-Folio-View": "summary"}).status_code == 200
        assert client.get("/api/workspace", headers={"X-Folio-View": "summary"}).status_code == 200
        blocked = client.get("/api/workspace", headers={"X-Folio-View": "summary"})
        assert blocked.status_code == 429
        assert int(blocked.headers.get("Retry-After", "0")) >= 1
        assert blocked.json().get("retryAfter", 0) >= 1

        # /api/health is never rate-limited
        assert client.get("/api/health").status_code == 200
        assert limiter.stats()["blockedTotal"] >= 1
