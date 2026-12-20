"""Local login, session and JSON-to-SQLite migration contracts."""

import json
import sqlite3
from types import SimpleNamespace
import pytest

from fastapi.testclient import TestClient

from backend.api.routers import admin as admin_routes
from backend.app import create_app
from backend.security.auth import COOKIE
from backend.core.fixtures import TEMPLATE
from backend.tools.evaluations.offline import evaluate_editorial


def test_workspace_requires_login_and_logout_revokes_session(tmp_path):
    app = create_app(tmp_path / "workspace.sqlite3")
    client = TestClient(app, base_url="http://localhost")
    assert client.get("/api/workspace").status_code == 401
    assert client.post("/api/articles", json={}).status_code == 401
    assert client.get("/api/wordpress").status_code == 401
    assert client.post("/api/auth/login", json={"username": "user", "password": "wrong"}).status_code == 401
    response = client.post("/api/auth/login", json={"username": "user", "password": "123"})
    assert response.json() == {"username": "user", "role": "writer"}
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["role"] == "writer"
    assert client.get("/api/workspace").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/workspace").status_code == 401


def test_sessions_survive_restart_but_expiry_and_revocation_are_enforced(tmp_path):
    path = tmp_path / "workspace.sqlite3"
    app = create_app(path)
    client = TestClient(app, base_url="http://localhost")
    client.cookies.set(COOKIE, "forged-session", path="/api")
    assert client.get("/api/workspace").status_code == 401
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 200
    token = client.cookies.get(COOKIE)
    restarted = TestClient(create_app(path), base_url="http://localhost")
    restarted.cookies.set(COOKIE, token, path="/api")
    assert restarted.get("/api/workspace").status_code == 200
    assert restarted.post("/api/auth/logout").status_code == 200
    assert client.get("/api/workspace").status_code == 401
    client.post("/api/auth/login", json={"username": "user", "password": "123"})
    with app.state.store.connect() as db:
        db.execute("UPDATE sessions SET expires_at=0")
    assert client.get("/api/workspace").status_code == 401


def test_sqlite_import_preserves_json_and_survives_restart(tmp_path):
    legacy = tmp_path / "workspace.json"
    source = json.loads(json.dumps(TEMPLATE, ensure_ascii=False))
    source["brand"]["name"] = "Thương hiệu đã sửa"
    source["articles"][0]["title"] = "Bài viết hiện có"
    original = json.dumps(source, ensure_ascii=False)
    legacy.write_text(original, encoding="utf-8")
    app = create_app(tmp_path / "workspace.sqlite3")
    assert legacy.read_text(encoding="utf-8") == original
    assert app.state.store.state["brand"]["name"] == "Thương hiệu đã sửa"
    assert app.state.store.state["articles"][0]["title"] == "Bài viết hiện có"
    assert (tmp_path / "workspace.sqlite3").read_bytes().startswith(b"SQLite format 3")
    with sqlite3.connect(tmp_path / "workspace.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM articles").fetchone()[0] == len(source["articles"])
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 3
    restarted = create_app(tmp_path / "workspace.sqlite3")
    assert restarted.state.store.state["articles"][0]["title"] == "Bài viết hiện có"


@pytest.mark.parametrize("username,role", [("user", "writer"), ("user2", "reviewer"), ("admin", "admin")])
def test_role_accounts_and_server_permissions(tmp_path, username, role):
    app = create_app(tmp_path / "roles.sqlite3")
    client = TestClient(app, base_url="http://localhost")
    assert client.post("/api/auth/login", json={"username": username, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": username, "password": "123", "role": "admin"}).json() == {"username": username, "role": role}
    assert client.get("/api/auth/me").json()["role"] == role
    assert client.get("/api/workspace").status_code == 200
    assert client.get("/api/admin/users").status_code == (200 if role == "admin" else 403)
    brand = client.get("/api/workspace").json()["brand"]
    assert client.put("/api/brand", json=brand).status_code == (200 if role == "admin" else 403)
    assert client.post("/api/wordpress/disconnect").status_code == (200 if role == "admin" else 403)
    if role != "writer":
        for path in ("articles", "articles/a1/run", "articles/a1/edit", "articles/a1/recheck"):
            assert client.post("/api/" + path, json={"title": "Không được tạo bài"}).status_code == 403
    else:
        created = client.post("/api/articles", json={"title": "Bản nháp của writer", "run": False, "author": "admin"})
        assert created.status_code == 201
        assert created.json()["author"] == "user"
        assert created.json()["createdBy"] == "user"
    if role != "reviewer":
        for action in ("approve", "reject"):
            assert client.post("/api/articles/a1/" + action, json={"reason": "Không được duyệt"}).status_code == 403
    if role == "reviewer":
        assert client.post("/api/research/fetch", json={"url": "https://example.org"}).status_code == 403
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/workspace").status_code == 401


def test_admin_user_list_is_redacted_and_seeding_preserves_accounts(tmp_path):
    path = tmp_path / "roles.sqlite3"
    app = create_app(path)
    client = TestClient(app, base_url="http://localhost")
    client.post("/api/auth/login", json={"username": "admin", "password": "123"})
    users = client.get("/api/admin/users").json()
    assert {u["username"] for u in users} == {"user", "user2", "admin"}
    assert all(set(u) == {"username", "role"} for u in users)
    with app.state.store.connect() as db:
        # A restart must not reset an existing credential or role.
        db.execute("UPDATE users SET password_hash=?, role=? WHERE username='user'", (b"changed", "reviewer"))
    restarted = TestClient(create_app(path), base_url="http://localhost")
    assert restarted.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 401
    with app.state.store.connect() as db:
        db.execute("UPDATE users SET role='writer' WHERE username='admin'")
    assert client.get("/api/admin/users").status_code == 403


def test_admin_workspace_protects_reports_and_can_revoke_user_sessions(tmp_path, monkeypatch):
    report = tmp_path / "eval-report.json"
    monkeypatch.setattr(admin_routes, "EVAL_REPORT", report)
    app = create_app(tmp_path / "admin.sqlite3")
    with TestClient(app, base_url="http://localhost") as admin, TestClient(app, base_url="http://localhost") as writer:
        assert admin.get("/api/admin/evaluations").status_code == 401
        assert admin.get("/api/admin/agents").status_code == 401
        assert admin.post("/api/auth/login", json={"username": "admin", "password": "123"}).status_code == 200
        assert writer.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 200
        for endpoint in ("users", "agents", "errors", "evaluations"):
            assert writer.get(f"/api/admin/{endpoint}").status_code == 403
        assert writer.post("/api/admin/users/admin/revoke-sessions").status_code == 403
        initial = admin.get("/api/admin/evaluations").json()
        assert initial['report'] is None
        reference = initial['publishingReference']
        assert reference['recordedAt']
        assert {name: len(suite['cases']) for name, suite in reference['suites'].items()} == {
            'schema': 9, 'wordpress': 3, 'mcp': 4,
        }
        assert all(row['passed'] for suite in reference['suites'].values() for row in suite['cases'])

        assert admin.get("/api/admin/agents").json()["defaultModel"] is None
        app.state.ai_client = SimpleNamespace(model="model-fixture", provider="Provider giả lập", key="private")
        with app.state.store.lock:
            app.state.store.live_activity["internal-article"] = {"node": "editor", "subject": "private article"}
        app.state.error_log.appendleft({"kind": "workflow", "stage": "fact-check", "code": "timeout"})
        assert admin.get("/api/admin/agents").json() == {
            "defaultModel": "model-fixture", "models": ["model-fixture"], "provider": "Provider giả lập",
            "webSearchConfigured": False, "runningByNode": {"editor": 1}, "failuresByNode": {"fact-check": 1},
        }

        payload = {
            "providerCalls": 0, "retrieval": {"cases": [{"id": "r1", "hit": True, "private": "ignored"}]},
            "claims": {"cases": []}, "writer": {"cases": []}, "injection": {"cases": [], "publishToolDenied": True},
        }
        report.write_text(json.dumps(payload), encoding="utf-8")
        result = admin.get("/api/admin/evaluations").json()["report"]
        assert result["retrieval"]["cases"] == [{"id": "r1", "hit": True}]
        assert "editorial" not in result
        assert 'schema' not in result
        assert admin.get('/api/admin/evaluations').json()['publishingReference'] == reference

        suite = evaluate_editorial()
        assert suite["passed"] == suite["total"] == 11
        suite["cases"][1]["seededFindings"][0]["private"] = "ignored"
        legacy_case = {"id": "old", "title": "Lần trước", "passed": True}
        check = {"label": "Checkpoint", "expected": "2", "actual": "1", "passed": False}
        comparison = {"label": "Đoạn mở", "before": "Đoạn chưa lưu", "after": "Chưa có"}
        calendar_case = {"id": "resume", "title": "Tiếp tục lịch", "passed": False, "scenario": "Mở lại SQLite"}
        calendar = {"cases": [legacy_case, {**calendar_case,
                    "private": "ignored", "checks": [{**check, "private": "ignored"}],
                    "comparison": [{**comparison, "private": "ignored"}]}]}
        report.write_text(json.dumps({**payload, "editorial": suite, "calendar": calendar}), encoding="utf-8")
        assert writer.get("/api/admin/evaluations").status_code == 403
        result = admin.get("/api/admin/evaluations").json()["report"]
        assert result["calendar"]["cases"] == [legacy_case, {
            **calendar_case, "checks": [check], "comparison": [comparison]}]
        returned = result["editorial"]["cases"]
        assert len(returned) == 11
        assert returned[0]["foundRules"] == []
        finding = returned[1]["seededFindings"][0]
        assert (finding["rule_id"], finding["location"], finding["method"]) == ("geo-direct-answer", "content.0.paragraphs.0", "llm")
        assert "private" not in finding

        publishing_case = {"id": "test", "title": "Ca mẫu", "expected": "Từ chối", "actual": "Từ chối", "passed": True}
        publishing = {name: {"cases": [{**publishing_case, "private": "ignored"}]}
                      for name in ("schema", "wordpress", "mcp")}
        from backend.domains.brand.eval_prompt_generation import evaluate_prompt_generation
        from backend.paths import ROOT
        prompts = evaluate_prompt_generation()
        recorded = json.loads((ROOT / "evals/brand/uc-01-b03-ben-gom-uit.json").read_text(encoding="utf-8"))
        combined = {**payload, **publishing, "promptGeneration": prompts,
                    "promptGenerationRecorded": {"cases": [recorded]}}
        report.write_text(json.dumps(combined), encoding="utf-8")
        result = admin.get("/api/admin/evaluations").json()["report"]
        assert all(result[name] == {"cases": [publishing_case]} for name in publishing)
        assert result["promptGeneration"]["cases"] == prompts["cases"]
        assert result["promptGenerationRecorded"]["cases"] == [recorded]
        assert result["brandAcceptance"]["uc01"]["total"] == 40
        assert result["brandAcceptance"]["uc07"]["total"] == 50
        publishing['wordpress']['cases'][0]['passed'] = False
        report.write_text(json.dumps({**payload, **publishing}), encoding='utf-8')
        latest = admin.get('/api/admin/evaluations').json()
        assert latest['report']['wordpress']['cases'][0]['passed'] is False
        assert latest['publishingReference'] == reference
        publishing["mcp"]["cases"][0]["passed"] = "true"
        report.write_text(json.dumps({**payload, **publishing}), encoding="utf-8")
        assert admin.get("/api/admin/evaluations").status_code == 503

        report.write_text("not JSON", encoding="utf-8")
        assert admin.get("/api/admin/evaluations").status_code == 503
        entry = admin.get("/api/admin/errors").json()[0]
        assert entry.pop("at")
        assert {key: entry[key] for key in ('kind', 'stage', 'code', 'httpStatus')} == {
            "kind": "api", "stage": "GET /api/admin/evaluations", "code": "http_503", "httpStatus": 503,
        }

        assert admin.post("/api/admin/users/admin/revoke-sessions").status_code == 403
        assert admin.post("/api/admin/users/user/revoke-sessions").json() == {"revoked": 1}
        assert writer.get("/api/auth/me").status_code == 401
        assert admin.get("/api/auth/me").status_code == 200


def test_reviewer_identity_is_recorded_and_quality_gate_stays_active(tmp_path):
    app = create_app(tmp_path / "roles.sqlite3")
    client = TestClient(app, base_url="http://localhost")
    client.post("/api/auth/login", json={"username": "user2", "password": "123"})
    assert client.post("/api/articles/a2/approve").status_code == 409
    approved = client.post("/api/articles/a1/approve")
    assert approved.status_code == 200
    assert approved.json()["approval"]["actor"] == "user2"



def test_retiring_default_writer_keeps_newsroom_and_existing_article_access(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    app = create_app(path)
    auth = app.state.auth
    salt = b"old-writer-salt"
    with app.state.store.connect() as db:
        db.execute("INSERT INTO users VALUES (?, ?, ?, ?)", ("writer", salt, auth._hash("123", salt), "writer"))
    token, _ = auth.login("writer", "123")
    room = app.state.newsrooms.create("writer", "Tòa soạn cũ", {
        "name": "Hiên Trà", "description": "Thương hiệu trà thảo mộc",
        "audience": "Người thích pha trà", "voice": "Gần gũi",
    })
    with app.state.store.connect() as db:
        db.execute("INSERT INTO newsroom_members (newsroom_id, username, role) VALUES (?, 'user', 'writer')",
                   (room["id"],))
    restarted = create_app(path)
    client = TestClient(restarted, base_url="http://localhost")
    assert restarted.state.auth.user(token) is None
    assert client.post("/api/auth/login", json={"username": "writer", "password": "123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 200
    assert client.get("/api/newsrooms").json() == [{**room, "owner": "user"}]
    assert client.get(f"/api/newsrooms/{room['id']}/overview").json()["description"] == "Thương hiệu trà thảo mộc"
    assert restarted.state.auth.request_user({"username": "user", "role": "writer"})["previousUsername"] == "writer"
