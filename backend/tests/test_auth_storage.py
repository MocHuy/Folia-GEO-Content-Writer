"""Local login, session and JSON-to-SQLite migration contracts."""

import json
import sqlite3
import pytest

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.auth import COOKIE
from backend.demo import TEMPLATE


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
    app.state.newsrooms.add_member("writer", room["id"], "user")
    restarted = create_app(path)
    client = TestClient(restarted, base_url="http://localhost")
    assert restarted.state.auth.user(token) is None
    assert client.post("/api/auth/login", json={"username": "writer", "password": "123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "user", "password": "123"}).status_code == 200
    assert client.get("/api/newsrooms").json() == [{**room, "owner": "user"}]
    assert client.get(f"/api/newsrooms/{room['id']}/overview").json()["description"] == "Thương hiệu trà thảo mộc"
    assert restarted.state.auth.request_user({"username": "user", "role": "writer"})["previousUsername"] == "writer"
