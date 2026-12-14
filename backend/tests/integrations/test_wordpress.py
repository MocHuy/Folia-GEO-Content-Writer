"""OAuth contract checks with transport stubs; no .env or provider calls."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.integrations.wordpress.connection import COOKIE, WordPressConfig


STUB_TOKEN = "stub-token$opaque"


def client_for(tmp_path, handler=None, configured=True, **target):
    config = WordPressConfig("123", "test-secret", "http://localhost/api/wordpress/callback", **target) if configured else None
    app = create_app(tmp_path / "workspace.json", wordpress_config=config,
                     wordpress_transport=httpx.MockTransport(handler or successful))
    client = TestClient(app, base_url="http://localhost")
    client.post("/api/auth/login", json={"username": "admin", "password": "123"})
    return client, app


def successful(request):
    if request.url.path == "/oauth2/token":
        assert parse_qs(request.content.decode())["grant_type"] == ["authorization_code"]
        return httpx.Response(200, json={"access_token": STUB_TOKEN, "blog_id": 77})
    assert request.url.path == "/rest/v1.1/sites/77"
    assert request.headers["authorization"] == f"Bearer {STUB_TOKEN}"
    return httpx.Response(200, json={"ID": 77, "name": "Hiên &amp; Trà", "URL": "https://example.wordpress.com", "capabilities": {"edit_posts": True}})


def begin(client, blog=None):
    response = client.post("/api/wordpress/connect")
    assert response.status_code == 200
    url = urlsplit(response.json()["authorizationUrl"])
    assert url.netloc == "public-api.wordpress.com"
    params = parse_qs(url.query)
    assert "scope" not in params
    assert params.get("blog") == ([blog] if blog else None)
    assert "test-secret" not in response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    return params["state"][0]


def callback(client, state, **params):
    return client.get("/api/wordpress/callback", params={"state": state, "code": "stub-code", **params}, follow_redirects=False)


def test_connect_and_disconnect_keep_credentials_out_of_workspace(tmp_path):
    client, app = client_for(tmp_path)
    state = begin(client)
    response = callback(client, state)
    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost/#brand"
    assert response.headers["referrer-policy"] == "no-referrer"
    status = client.get("/api/wordpress").json()
    assert status["connected"] and status["site"]["name"] == "Hiên & Trà"
    assert status["sessionOnly"]
    for secret in ("stub-token", "test-secret", "stub-code"):
        assert secret not in str(status)
        assert secret.encode() not in (tmp_path / "workspace.sqlite3").read_bytes()
    assert client.post("/api/wordpress/disconnect").json()["connected"] is False
    assert app.state.wordpress._token is None


@pytest.mark.parametrize("attack", ["wrong-state", "missing-cookie", "expired", "cancelled", "replay"])
def test_invalid_oauth_sessions_never_call_provider(tmp_path, attack):
    calls = []
    def handler(request):
        calls.append(request)
        return successful(request)
    client, app = client_for(tmp_path, handler)
    state = begin(client)
    if attack == "wrong-state":
        state = "wrong"
    elif attack == "missing-cookie":
        client.cookies.clear()
    elif attack == "expired":
        nonce, _, generation = app.state.wordpress._pending[state]
        app.state.wordpress._pending[state] = (nonce, 0, generation)
    elif attack == "replay":
        callback(client, state)
        calls.clear()
    callback(client, state, **({"error": "access_denied"} if attack == "cancelled" else {}))
    assert not calls
    assert client.get("/api/wordpress").json()["error"]


@pytest.mark.parametrize("kind", ["token-error", "invalid-json", "wrong-site", "no-permission", "network"])
def test_provider_errors_are_safe_and_leave_disconnected(tmp_path, kind):
    def handler(request):
        if kind == "network":
            raise httpx.ConnectError("secret-remote-detail", request=request)
        if request.url.path == "/oauth2/token":
            if kind == "token-error":
                return httpx.Response(401, text="secret-remote-detail")
            if kind == "invalid-json":
                return httpx.Response(200, text="secret-remote-detail")
            return successful(request)
        return httpx.Response(200, json={"ID": 999 if kind == "wrong-site" else 77, "URL": "https://example.wordpress.com", "capabilities": {"edit_posts": kind != "no-permission"}})
    client, _ = client_for(tmp_path, handler)
    callback(client, begin(client))
    response = client.get("/api/wordpress")
    assert not response.json()["connected"]
    assert response.json()["error"]
    assert "secret-remote-detail" not in response.text


def test_configuration_and_origin_required(tmp_path):
    client, _ = client_for(tmp_path, configured=False)
    assert not client.get("/api/wordpress").json()["configured"]
    assert client.post("/api/wordpress/connect").status_code == 503
    client, _ = client_for(tmp_path)
    assert client.post("/api/wordpress/connect", headers={"Origin": "http://localhost:5173"}).status_code == 400
    assert client.post("/api/wordpress/connect", headers={"Origin": "https://evil.example"}).status_code == 403
    assert not WordPressConfig("123", "secret", "http://[invalid").configured


def test_disconnect_invalidates_pending_authorization(tmp_path):
    client, app = client_for(tmp_path)
    state = begin(client)
    nonce = client.cookies.get(COOKIE)
    client.post("/api/wordpress/disconnect")
    client.cookies.set(COOKIE, nonce, path="/api/wordpress")
    callback(client, state)
    assert app.state.wordpress._token is None


@pytest.mark.parametrize("site_id,url,expected", [
    ("77", "https://example.wordpress.com/", True),
    ("", "https://example.wordpress.com", True),
    ("88", "https://example.wordpress.com", False),
    ("77", "https://other.wordpress.com", False),
])
def test_oauth_pins_site_and_rechecks_returned_id_and_origin(tmp_path, site_id, url, expected):
    client, app = client_for(tmp_path, publish_site_id=site_id, publish_site_url=url)
    callback(client, begin(client, urlsplit(url).hostname))
    status = client.get("/api/wordpress").json()
    assert status["connected"] is expected
    assert (app.state.wordpress._token is not None) is expected
    config = client.get("/api/wordpress/publication-config").json()
    assert config["ready"] is (expected and bool(site_id))
