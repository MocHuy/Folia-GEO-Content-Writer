"""Registration and email invitations use a local mailbox in these tests."""
import re

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.tests.newsroom.test_newsrooms import room_payload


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


def test_account_change_keeps_memberships_and_uses_verified_email_otp(tmp_path):
    app = create_app(tmp_path / "account-settings.db")
    mailbox = []
    app.state.auth.send_mail = lambda *args: mailbox.append(args)
    user = TestClient(app, base_url="http://localhost")
    prior_session = TestClient(app, base_url="http://localhost")
    address = "account@example.org"
    credentials = {"username": "FirstCode", "password": "Old-password123!"}
    assert user.get("/api/auth/account").status_code == 401
    assert user.post("/api/auth/account/password/otp").status_code == 401
    assert user.post("/api/auth/otp", json={"email": address}).is_success
    register_otp = re.search(r"\d{6}", mailbox[-1][2])[0]
    assert user.post("/api/auth/register", json={**credentials, "email": address, "displayName": "Tên đầu", "otp": register_otp}).is_success
    assert user.post("/api/auth/login", json=credentials).is_success
    assert prior_session.post("/api/auth/login", json=credentials).is_success
    room = user.post("/api/newsrooms", json=room_payload("Tòa soạn xác thực")).json()["id"]
    profile_url = "/api/auth/account"
    assert user.get(profile_url).json()["verifiedEmail"] == address
    changes = {"displayName": "Tên mới", "accountCode": "New.Code"}
    assert user.patch(profile_url, json=changes).status_code == 400
    assert user.patch(profile_url, json={**changes, "currentPassword": "wrong"}).status_code == 403
    valid = {**changes, "currentPassword": credentials["password"]}
    assert user.patch(profile_url, json={**valid, "accountCode": "ADMIN"}).status_code == 409
    assert user.patch(profile_url, json=valid, headers={"X-Folio-Newsroom": "unused"}).json() == {
        "username": "FirstCode", "role": "member", "accountCode": "New.Code", "displayName": "Tên mới",
    }
    assert user.get("/api/newsrooms").json()[0]["id"] == room
    assert user.get(f"/api/newsrooms/{room}/members").json()[0]["accountCode"] == "New.Code"
    stranger = TestClient(app, base_url="http://localhost")
    assert stranger.post("/api/auth/login", json=credentials).status_code == 401
    assert not stranger.post("/api/auth/check", json={"username": "firstcode"}).json()["available"]
    assert stranger.post("/api/auth/check", json={"username": "firstcode", "purpose": "invite"}).json()["available"]
    assert not stranger.post("/api/auth/check", json={"username": "new.code", "purpose": "invite"}).json()["available"]
    route = "/api/auth/account/password"
    assert user.post(route + "/otp", json={}).status_code == 403
    assert user.post(route + "/verify", json={"currentPassword": "wrong"}).status_code == 403
    verified = user.post(route + "/verify", json={"currentPassword": credentials["password"]})
    assert verified.is_success
    proof = verified.json()["proof"]
    assert prior_session.post(route + "/otp", json={"proof": proof}).status_code == 403
    assert user.post(route + "/otp", json={"proof": proof, "email": "not-the-user@example.org"}).is_success
    assert mailbox[-1][0] == address
    code = re.search(r"\d{6}", mailbox[-1][2])[0]
    wrong = "000000" if code != "000000" else "111111"
    assert user.post(route + "/otp", json={"proof": proof}).status_code == 429
    assert user.post(route, json={"otp": wrong, "password": "New-password123!", "proof": proof}).status_code == 400
    assert prior_session.get("/api/auth/me").is_success
    assert user.post(route, json={"otp": code, "password": "New-password123!", "proof": proof}).is_success
    assert user.get("/api/auth/me").is_success
    assert prior_session.get("/api/auth/me").status_code == 401
    assert user.post(route, json={"otp": code, "password": "New-password456!", "proof": proof}).status_code == 403
    assert stranger.post("/api/auth/login", json={"username": "new.code", "password": credentials["password"]}).status_code == 401
    assert stranger.post("/api/auth/login", json={"username": "new.code", "password": "New-password123!"}).is_success
    assert stranger.post("/api/auth/login", json={"username": address, "password": "New-password123!"}).is_success


def test_password_change_code_expires_and_limits_attempts(tmp_path):
    app = create_app(tmp_path / "password-code.db")
    client = TestClient(app, base_url="http://localhost")
    mailbox = []
    app.state.auth.send_mail = lambda *args: mailbox.append(args)
    address = "expiry@example.org"
    assert client.post("/api/auth/login", json={"username": "user", "password": "123"}).is_success
    route = "/api/auth/account/password"
    assert client.post(route + "/verify", json={"currentPassword": "123"}).status_code == 409
    assert not mailbox
    assert client.post("/api/auth/otp", json={"email": address}).is_success
    code = re.search(r"\d{6}", mailbox[-1][2])[0]
    user = {"username": "expiring", "password": "Old-password!", "email": address, "displayName": "Thử mã", "otp": code}
    assert client.post("/api/auth/register", json=user).is_success
    assert client.post("/api/auth/login", json=user).is_success
    for _ in range(5):
        assert client.post(route + "/verify", json={"currentPassword": "wrong"}).status_code == 403
    assert client.post(route + "/verify", json={"currentPassword": user["password"]}).status_code == 429
    with app.state.store.connect() as db:
        db.execute("UPDATE password_change_attempts SET window_start=0")
    proof = client.post(route + "/verify", json={"currentPassword": user["password"]}).json()["proof"]
    assert client.post(route + "/otp", json={"proof": proof}).is_success
    code = re.search(r"\d{6}", mailbox[-1][2])[0]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post(route, json={"otp": wrong, "password": "New-password!", "proof": proof}).status_code == 400
    assert client.post(route, json={"otp": code, "password": "New-password!", "proof": proof}).status_code == 400
    with app.state.store.connect() as db:
        db.execute("UPDATE password_change_codes SET sent_at=0")
    assert client.post(route + "/otp", json={"proof": proof}).is_success
    code = re.search(r"\d{6}", mailbox[-1][2])[0]
    with app.state.store.connect() as db:
        db.execute("UPDATE password_change_codes SET sent_at=0")
    assert client.post(route, json={"otp": code, "password": "New-password!", "proof": proof}).status_code == 400
