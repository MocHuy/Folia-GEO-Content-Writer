"""Registration and email invitations use a local mailbox in these tests."""
import re

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tests.test_newsrooms import room_payload


def test_availability_is_public_from_docker_frontend(tmp_path):
    app = create_app(tmp_path / "availability.db")
    client = TestClient(app, base_url="http://localhost:5174")
    headers = {"Origin": "http://localhost:5174"}
    for payload in ({"email": "availability@example.org"}, {"username": "MocHuy"}):
        response = client.post("/api/auth/check", json=payload, headers=headers)
        assert response.status_code == 200, response.text
        assert response.json() == {"available": True}
    app.state.auth.register("MocHuy", "Folia sample password 2026!")
    assert client.post("/api/auth/check", json={"username": "mochuy"}, headers=headers).json() == {"available": False}


def test_invitation_is_bound_to_verified_email_not_suggested_handle(tmp_path):
    app = create_app(tmp_path / "accounts.db")
    messages = []
    app.state.auth.send_mail = lambda *message: messages.append(message)
    owner = TestClient(app, base_url="http://localhost")
    guest = TestClient(app, base_url="http://localhost")
    app.state.auth.register("owner_test", "Folia sample password 2026!")
    assert owner.post("/api/auth/login", json={"username": "owner_test", "password": "Folia sample password 2026!"}).is_success
    first, second = [owner.post("/api/newsrooms", json=room_payload(name)).json()["id"]
                     for name in ("Tòa soạn A", "Tòa soạn B")]
    email = "Huy@example.org"
    path = f"/api/newsrooms/{first}/invitations"
    invitation = {"username": "@MocHuy", "email": email, "role": "reviewer"}
    assert owner.post(path, json=invitation).status_code == 201
    assert owner.post(path, json=invitation).status_code == 409
    assert messages[0][0] == email.lower()
    token = messages[0][2].split("http://localhost:5174/#register/")[1].splitlines()[0]
    preview = guest.post("/api/auth/invitation", json={"token": token}).json()
    assert preview["username"] == "MocHuy" and preview["email"] == email.lower()
    app.state.auth.register("MocHuy", "Folia sample password 2026!")
    assert not app.state.newsrooms.pending_invitations("MocHuy")
    assert not guest.post("/api/auth/check", json={"username": "mochuy"}).json()["available"]
    assert guest.post("/api/auth/otp", json={"email": email}).is_success
    assert guest.post("/api/auth/otp", json={"email": email}).status_code == 429
    otp = re.search(r"\d{6}", messages[-1][2])[0]
    body = dict(username="MocHuy2", displayName="Mộc Huy", password="Folia sample password 2026!",
                email=email, invitation=token, otp=otp)
    assert guest.post("/api/auth/register", json={**body, "email": "other@example.org"}).status_code == 403
    assert guest.post("/api/auth/register", json={**body, "otp": "xxxxxx"}).status_code == 400
    assert guest.post("/api/auth/register", json=body).status_code == 201
    assert guest.post("/api/auth/invitation", json={"token": token}).status_code == 410
    assert not guest.post("/api/auth/check", json={"email": email.lower()}).json()["available"]
    for login in (email.upper(), "@mochuy2", "MocHuy2"):
        response = guest.post("/api/auth/login", json={"username": login, "password": body["password"]})
        assert response.json()["displayName"] == "Mộc Huy"
    assert guest.get("/api/newsrooms").json() == []
    pending = guest.get("/api/newsrooms/invitations").json()
    assert len(pending) == 1 and pending[0]["role"] == "reviewer"
    respond = "/api/newsrooms/invitations/" + pending[0]["id"] + "/respond"
    assert owner.post(respond, json={"decision": "accept"}).status_code == 404
    result = guest.post(respond, json={"decision": "accept"}).json()["newsroom"]
    assert result["id"] == first and result["role"] == "reviewer"
    assert guest.post(path, json={"username": "friend@example.org"}).status_code == 403
    response = owner.post(f"/api/newsrooms/{second}/invitations", json={"username": email})
    assert response.json()["username"] == "MocHuy2"
    assert guest.get("/api/newsrooms/invitations").json()[0]["newsroomName"] == "Tòa soạn B"


def test_registration_requires_code_and_limits_attempts(tmp_path):
    app = create_app(tmp_path / "limits.db")
    guest = TestClient(app, base_url="http://localhost")
    account = dict(username="Brand", password="Folia sample password 2026!")
    assert guest.post("/api/auth/register", json=account).status_code == 400
    email = "brand@example.org"
    assert guest.post("/api/auth/otp", json={"email": email}).status_code == 503
    mailbox = []
    app.state.auth.send_mail = lambda *message: mailbox.append(message)
    assert guest.post("/api/auth/otp", json={"email": email}).is_success
    account.update(email=email, displayName="Thương hiệu", otp="xxxxxx")
    for _ in range(5):
        assert guest.post("/api/auth/register", json=account).status_code == 400
    account["otp"] = re.search(r"\d{6}", mailbox[0][2])[0]
    assert guest.post("/api/auth/register", json=account).status_code == 400


def test_invites_by_email_survive_restart_and_expire(tmp_path):
    database = tmp_path / "invites.db"
    app = create_app(database)
    messages = []
    app.state.auth.send_mail = lambda *message: messages.append(message)
    owner = TestClient(app, base_url="http://localhost")
    assert owner.post("/api/auth/login", json={"username": "user", "password": "123"}).is_success
    address = "friend@example.org"
    for name in ("Một", "Hai"):
        room = owner.post("/api/newsrooms", json=room_payload(name)).json()["id"]
        response = owner.post(f"/api/newsrooms/{room}/invitations", json={"username": address})
        assert response.status_code == 201
    token = messages[-1][2].split("#register/")[1].splitlines()[0]
    with app.state.store.connect() as db:
        db.execute("UPDATE email_invitations SET expires_at=0 WHERE newsroom_id=?", (room,))
    restarted = create_app(database)
    restarted.state.auth.send_mail = lambda *message: messages.append(message)
    guest = TestClient(restarted, base_url="http://localhost")
    assert guest.post("/api/auth/invitation", json={"token": token}).status_code == 410
    assert guest.post("/api/auth/otp", json={"email": address}).is_success
    otp = re.search(r"\d{6}", messages[-1][2])[0]
    account = dict(username="Friend", password="Folia sample password 2026!", displayName="Công ty Bạn", email=address, otp=otp)
    assert guest.post("/api/auth/register", json=account).status_code == 201
    assert guest.post("/api/auth/login", json={"username": address, "password": "Folia sample password 2026!"}).is_success
    invitations = guest.get("/api/newsrooms/invitations").json()
    assert [item["newsroomName"] for item in invitations] == ["Một"]
    assert guest.post("/api/newsrooms/invitations/" + invitations[0]["id"] + "/respond",
                      json={"decision": "decline"}).is_success
    assert guest.get("/api/newsrooms").json() == []
