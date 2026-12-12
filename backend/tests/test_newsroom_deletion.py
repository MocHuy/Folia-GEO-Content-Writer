from threading import Event, Thread

import pytest
from fastapi.testclient import TestClient

from backend.api.errors import ApiError
from backend.app import create_app
from backend.tests.test_newsrooms import invite_collaborator, room_payload


PASSWORD = "password123"


def login(app, username):
    client = TestClient(app, base_url="http://localhost")
    credentials = {"username": username, "password": PASSWORD}
    assert client.post("/api/auth/register", json=credentials).status_code == 201
    assert client.post("/api/auth/login", json=credentials).status_code == 200
    return client


def create_room(client, name="Tòa soạn cần xóa"):
    response = client.post("/api/newsrooms", json=room_payload(name))
    assert response.status_code == 201, response.text
    return response.json()


def endpoint(room):
    return f"/api/newsrooms/{room['id']}"


def remove(client, room, **overrides):
    body = {"confirmName": room["name"], "password": PASSWORD, **overrides}
    return client.request("DELETE", endpoint(room), json=body)


def test_deletion_checks_both_owner_fields_and_confirmation(tmp_path):
    app = create_app(tmp_path / "workspace.db")
    owner = login(app, "room_owner")
    member = login(app, "room_writer")
    room = create_room(owner)
    preview = endpoint(room) + "/deletion"
    assert TestClient(app, base_url="http://localhost").get(preview).status_code == 401
    assert member.get(preview).status_code == remove(member, room).status_code == 404
    invite_collaborator(owner, member, room["id"], "room_writer")
    assert member.get(preview).status_code == remove(member, room).status_code == 403
    with app.state.store.connect() as db:
        db.execute("UPDATE newsroom_members SET role='owner' WHERE newsroom_id=? AND username='room_writer'", (room["id"],))
        db.execute("UPDATE newsroom_members SET role='writer' WHERE newsroom_id=? AND username='room_owner'", (room["id"],))
    for client in (owner, member):
        assert client.get(preview).status_code == remove(client, room).status_code == 403
    with app.state.store.connect() as db:
        db.execute("UPDATE newsroom_members SET role='owner' WHERE newsroom_id=? AND username='room_owner'", (room["id"],))
    assert remove(owner, room, confirmName=room["name"] + " ").status_code == 400
    assert remove(owner, room, confirmName=None).status_code == 400
    assert remove(owner, room, password=None).status_code == 400
    wrong = remove(owner, room, password="wrong")
    assert wrong.status_code == 403 and wrong.json() == {"error": "Mật khẩu không đúng."}
    assert owner.get("/api/auth/me").json()["username"] == "room_owner"
    assert owner.get(preview).json()["members"] == 1


def test_deletion_purges_only_room_data(tmp_path):
    app = create_app(tmp_path / "workspace.db")
    owner = login(app, "room_owner")
    guest = login(app, "room_guest")
    room = create_room(owner)
    other = create_room(owner, "Tòa soạn còn lại")
    room_id = room["id"]
    headers = {"X-Folio-Newsroom": room_id}
    assert owner.post(endpoint(room) + "/invitations", json={"username": "room_guest"}).status_code == 201
    article = owner.post("/api/articles", headers=headers, json={
        "title": "Bài kiểm tra xóa", "keyword": "kiểm tra", "engine": "demo", "run": False,
    })
    assert article.status_code == 201, article.text
    assert owner.get(endpoint(room) + "/deletion").json() == {
        "name": room["name"], "articles": 1, "sources": 0, "calendars": 0, "measurements": 0,
        "members": 0, "invitations": 1, "blockers": [],
    }
    services = app.state.newsroom_services
    tenant = services.get(room_id, room["name"])
    other_store = services.get(other["id"], other["name"]).store
    path = tenant.store.path
    saved = tenant.store.research_client.fetcher.save_raw_html("sha256:fixture", b"<p>Fixture</p>")
    raw = path.parent / (path.stem + "-raw")
    assert saved["sidecarPath"] and raw.is_dir()
    sidecars = [path.with_name(path.name + suffix) for suffix in ("-journal", "-wal", "-shm")]
    for sidecar in sidecars:
        sidecar.touch()
    journal = app.state.operations
    for scope in (room_id, other["id"]):
        journal.error({"newsroomId": scope, "code": "fixture"})
    journal.flush()
    journal.error({"newsroomId": room_id, "code": "unflushed"})
    journal.import_article(article.json(), room_id)
    tenant.wordpress._token = "fixture-token"
    app.state.usage_log.record(dict(provider="fixture", model="stub", operation="test", status="success",
                                    errorCode=None, httpStatus=200, inputTokens=1, outputTokens=1, totalTokens=2,
                                    requestCount=1, latencyMs=1))

    deleted = remove(owner, room)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"storagePending": False}
    assert tenant.wordpress._token is None
    assert room_id not in services.services
    assert all(not p.exists() for p in [path, raw, *sidecars])
    assert other_store.path.is_file()
    assert owner.get("/api/newsrooms").json() == [other]
    assert guest.get("/api/newsrooms/invitations").json() == []
    assert owner.get("/api/workspace", headers=headers).status_code == 404
    assert remove(owner, room).status_code == 404
    with pytest.raises(ApiError, match="Không tìm thấy tòa soạn"):
        services.get(room_id, room["name"])
    with pytest.raises(ApiError):
        tenant.store.save()
    with pytest.raises(ApiError):
        tenant.store.research_client.fetcher.save_raw_html("sha256:fixture", b"stale")
    services.run_background(room_id, tenant, lambda: pytest.fail("Stale worker ran"))
    journal.flush()
    assert not any(room_id in key for key in journal.imported)
    with app.state.store.connect() as db:
        for table in ("newsroom_members", "newsroom_invitations", "newsroom_initial_brands", "operation_runs", "newsroom_purges"):
            assert db.execute(f"SELECT 1 FROM {table} WHERE newsroom_id=?", (room_id,)).fetchone() is None
        assert db.execute("SELECT 1 FROM operation_runs WHERE newsroom_id=?", (other["id"],)).fetchone()
        assert db.execute("SELECT 1 FROM operation_events WHERE run_id LIKE ?", (f"%{room_id}%",)).fetchone() is None
        assert db.execute("SELECT COUNT(*) FROM llm_calls WHERE operation='test'").fetchone()[0] == 1
    assert not path.exists() and not raw.exists()


def test_busy_room_is_not_deleted_or_cancelled(tmp_path):
    app = create_app(tmp_path / "workspace.db")
    owner = login(app, "room_owner")
    room = create_room(owner)
    services = app.state.newsroom_services
    tenant = services.get(room["id"], room["name"])
    preview = endpoint(room) + "/deletion"
    tenant.store.live_activity["article"] = {"node": "writer"}
    assert owner.get(preview).json()["blockers"] == ["Bài viết đang xử lý"]
    assert remove(owner, room).status_code == 409
    assert "article" in tenant.store.live_activity
    tenant.store.live_activity.clear()
    tenant.store.state["contentCalendars"] = [{"status": "running"}]
    assert remove(owner, room).status_code == 409
    tenant.store.state["contentCalendars"].clear()
    with tenant.store.connect() as db:
        db.execute("INSERT INTO visibility_jobs (id, owner, request_id, state, created_at, data) VALUES (?, ?, ?, ?, ?, ?)",
                   ("measure", "room_owner", "test-request", "pending", "2026-01-01", "{}"))
    assert owner.get(preview).json()["blockers"] == ["Lần đo độ hiện diện đang chờ hoặc đang chạy"]
    assert remove(owner, room).status_code == 409
    with tenant.store.connect() as db:
        assert db.execute("SELECT state FROM visibility_jobs WHERE id='measure'").fetchone()[0] == "pending"
        db.execute("UPDATE visibility_jobs SET state='succeeded' WHERE id='measure'")
        db.execute("INSERT INTO n5_jobs (id, kind, scope, state, data) VALUES (?, ?, ?, ?, ?)",
                   ("wp", "wordpress", "fixture", "running", "{}"))
    assert owner.get(preview).json()["blockers"] == ["Tác vụ xuất bản đang chạy"]
    assert remove(owner, room).status_code == 409
    with tenant.store.connect() as db:
        db.execute("UPDATE n5_jobs SET state='succeeded' WHERE id='wp'")
    started, release = Event(), Event()

    def work():
        with tenant.store.lock:
            started.set()
            release.wait(10)

    thread = Thread(target=services.run_background, args=(room["id"], tenant, work))
    thread.start()
    try:
        assert started.wait(5)
        assert remove(owner, room).status_code == 409
    finally:
        release.set()
        thread.join(10)
    assert not thread.is_alive()
    assert remove(owner, room).status_code == 200


def test_worker_continues_after_a_tenant_tick_fails(tmp_path, monkeypatch):
    app = create_app(tmp_path / "workspace.db", tick_seconds=0.02)
    services = app.state.newsroom_services
    failed, ran = Event(), Event()
    for name, tick in (("Tòa soạn lỗi", failed), ("Tòa soạn khác", ran)):
        room = app.state.newsrooms.create("user", name, room_payload(name)["brand"])
        tenant = services.get(room["id"])

        def step(*, marker=tick, **_):
            marker.set()
            if marker is failed:
                raise RuntimeError("fixture failure")

        monkeypatch.setattr(tenant, "tick", step)
    with TestClient(app, base_url="http://localhost"):
        assert ran.wait(5) and failed.is_set()


def test_purge_pending_retries_on_startup(tmp_path, monkeypatch):
    db_path = tmp_path / "workspace.db"
    app = create_app(db_path)
    owner = login(app, "room_owner")
    room = create_room(owner)
    services = app.state.newsroom_services
    path = services.get(room["id"], room["name"]).store.path

    def inaccessible(_):
        raise PermissionError("Fixture storage is temporarily locked")

    monkeypatch.setattr(services, "_purge_sqlite", inaccessible)
    response = remove(owner, room)
    assert response.status_code == 200, response.text
    assert response.json() == {"storagePending": True}
    assert path.exists()
    assert owner.get("/api/workspace", headers={"X-Folio-Newsroom": room["id"]}).status_code == 404
    restarted = create_app(db_path)
    with TestClient(restarted, base_url="http://localhost"):
        assert not path.exists()
        assert not restarted.state.newsroom_services.services
        with restarted.state.store.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM newsroom_purges").fetchone()[0] == 0
