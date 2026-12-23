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
    assert client.post("/api/wordpress/connect", headers={"Origin": "http://localhost:5174"}).status_code == 400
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


def test_local_wpcom_redirect_matches_folia_dev_port(tmp_path):
    redirect_uri = "http://localhost:5174/api/wordpress/callback"

    def exchange(request):
        if request.url.path == "/oauth2/token":
            assert parse_qs(request.content.decode())["redirect_uri"] == [redirect_uri]
        return successful(request)

    config = WordPressConfig("123", "test-secret")
    app = create_app(tmp_path / "workspace.json", wordpress_config=config,
                     wordpress_transport=httpx.MockTransport(exchange))
    with TestClient(app, base_url="http://localhost:5174") as client:
        client.post("/api/auth/login", json={"username": "admin", "password": "123"})
        response = client.post("/api/wordpress/connect", headers={"Origin": "http://localhost:5174"})
        assert response.status_code == 200
        params = parse_qs(urlsplit(response.json()["authorizationUrl"]).query)
        assert params["redirect_uri"] == [redirect_uri]
        assert callback(client, params["state"][0]).headers["location"] == "http://localhost:5174/#brand"
        assert client.get("/api/wordpress").json()["connected"]


def test_https_production_redirect_uri_is_configured():
    assert WordPressConfig("123", "secret", "https://folia.pics/api/wordpress/callback").configured
    assert not WordPressConfig("123", "secret", "http://folia.pics/api/wordpress/callback").configured


def test_flexible_wpcom_oauth_allows_any_user_site_and_safe_return_hash(tmp_path):
    def custom_site(request):
        if request.url.path == "/oauth2/token":
            return httpx.Response(200, json={"access_token": STUB_TOKEN, "blog_id": 901})
        assert request.url.path == "/rest/v1.1/sites/901"
        return httpx.Response(200, json={
            "ID": 901, "name": "Blog Riêng Của Tôi", "URL": "https://my-own-tea.wordpress.com",
            "capabilities": {"edit_posts": True},
        })

    client, _ = client_for(
        tmp_path, custom_site,
        allow_any_site=True,
        publish_site_id="77",
        publish_site_url="https://locked.wordpress.com",
    )
    res = client.post("/api/wordpress/connect", json={"returnHash": "newsrooms/abc123/articles/a1"})
    assert res.status_code == 200
    parsed = urlsplit(res.json()["authorizationUrl"])
    params = parse_qs(parsed.query)
    assert "blog" not in params
    cb = callback(client, params["state"][0])
    assert cb.status_code == 303
    assert cb.headers["location"] == "http://localhost/#newsrooms/abc123/articles/a1"
    status = client.get("/api/wordpress").json()
    assert status["connected"] and status["allowAnySite"] and status["mode"] == "wpcom"
    assert status["site"]["url"] == "https://my-own-tea.wordpress.com"
    pub = client.get("/api/wordpress/publication-config").json()
    assert pub["ready"] and pub["site"] == {"id": "901", "url": "https://my-own-tea.wordpress.com"}


def test_self_hosted_wordpress_connect_and_publish_lifecycle(tmp_path):
    import base64
    import json
    from backend.agent.content import content_hash
    from backend.domains.publishing.contracts import attach_editor_review
    from backend.domains.publishing.schema import generate

    posts = {}
    writes = 0
    expected_auth = "Basic " + base64.b64encode(b"editor:abcd1234efgh5678").decode("ascii")

    def fake_wp_org(request):
        nonlocal writes
        assert request.url.host == "blog.example.com"
        if request.url.path == "/wp-json":
            return httpx.Response(200, json={"name": "Blog Tự Host", "url": "https://blog.example.com"})
        assert request.headers.get("authorization") == expected_auth
        if request.url.path == "/wp-json/wp/v2/users/me":
            return httpx.Response(200, json={"id": 4, "name": "Editor", "capabilities": {"edit_posts": True}})
        if request.url.path == "/wp-json/wp/v2/media/9":
            assert request.method == "GET"
            return httpx.Response(200, json={"id": 9, "mime_type": "image/webp", "alt_text": "Bìa bài",
                                            "source_url": "https://blog.example.com/image.webp"})
        if request.url.path == "/wp-json/wp/v2/categories":
            assert request.method == "GET"
            return httpx.Response(200, json=[{"id": 2, "name": "Hướng dẫn"}])
        if request.url.path == "/wp-json/wp/v2/tags":
            assert request.method == "GET"
            return httpx.Response(403, json={})
        if request.url.path == "/wp-json/wp/v2/posts":
            if request.method == "GET":
                slug = request.url.params.get("slug")
                matched = [p for p in posts.values() if p["slug"] == slug]
                return httpx.Response(200, json=matched)
            writes += 1
            body = json.loads(request.content.decode())
            pid = len(posts) + 50
            post = {
                "id": pid,
                "link": f"https://blog.example.com/{body['slug']}/",
                "status": body["status"],
                "modified_gmt": f"2026-12-22T12:00:0{writes}",
                "slug": body["slug"],
                "title": {"raw": body["title"], "rendered": body["title"]},
                "content": {"raw": body["content"], "rendered": '<p>Preview formatting differs from raw content</p>'},
                "featured_media": body["featured_media"],
                "categories": body["categories"],
            }
            posts[str(pid)] = post
            return httpx.Response(201, json=post)
        if request.url.path.startswith("/wp-json/wp/v2/posts/"):
            pid = request.url.path.rsplit("/", 1)[-1]
            if request.method == "GET":
                return httpx.Response(200, json=posts[pid]) if pid in posts else httpx.Response(404, json={})
            writes += 1
            if request.method == "DELETE":
                posts[pid]["status"] = "trash"
                posts[pid]["modified_gmt"] = f"2026-12-22T12:00:0{writes}"
                return httpx.Response(200, json=posts[pid])
            body = json.loads(request.content.decode())
            posts[pid].update(
                status=body["status"],
                slug=body["slug"],
                modified_gmt=f"2026-12-22T12:00:0{writes}",
                title={"raw": body["title"], "rendered": body["title"]},
                content={"raw": body["content"], "rendered": body["content"]},
            )
            return httpx.Response(200, json=posts[pid])
        return httpx.Response(404, json={})

    config = WordPressConfig(
        allow_any_site=True,
        allow_fixture_publish=True,
        credential_key="test-master-key",
        persist_credentials=True,
    )
    app = create_app(
        tmp_path / "workspace.sqlite3",
        wordpress_config=config,
        wordpress_transport=httpx.MockTransport(fake_wp_org),
    )
    client = TestClient(app, base_url="http://localhost")
    client.post("/api/auth/login", json={"username": "admin", "password": "123"})

    # Reject HTTP and /wp-admin paths cleanly.
    assert client.post("/api/wordpress/connect-site", json={
        "siteUrl": "http://blog.example.com", "username": "editor", "appPassword": "abcd 1234 efgh 5678",
    }).status_code == 400
    assert client.post("/api/wordpress/connect-site", json={
        "siteUrl": "https://blog.example.com/wp-admin", "username": "editor", "appPassword": "abcd 1234 efgh 5678",
    }).status_code == 400

    connected = client.post("/api/wordpress/connect-site", json={
        "siteUrl": "https://blog.example.com/", "username": "editor", "appPassword": "abcd 1234 efgh 5678",
    })
    assert connected.status_code == 200, connected.text
    status = connected.json()
    assert status["connected"] and status["mode"] == "self_hosted" and status["sessionOnly"] is False
    assert status["site"]["name"] == "Blog Tự Host" and status["site"]["url"] == "https://blog.example.com"
    # Plaintext password must never appear in status or SQLite file bytes.
    raw_db = (tmp_path / "workspace.sqlite3").read_bytes()
    assert b"abcd1234efgh5678" not in raw_db
    assert "abcd1234efgh5678" not in str(status)

    # Restart app and verify encrypted credentials reload automatically.
    restarted = create_app(
        tmp_path / "workspace.sqlite3",
        wordpress_config=config,
        wordpress_transport=httpx.MockTransport(fake_wp_org),
    )
    rclient = TestClient(restarted, base_url="http://localhost")
    rclient.post("/api/auth/login", json={"username": "user", "password": "123"})
    rstatus = rclient.get("/api/wordpress").json()
    assert rstatus["connected"] and rstatus["site"]["url"] == "https://blog.example.com"

    # End-to-end approved publish to self-hosted WP REST v2.
    store = restarted.state.store
    store.state["brand"]["schemaProfile"] = {
        "author": {"@type": "Person", "name": "Ban biên tập"},
        "publisher": {"@type": "Organization", "name": store.state["brand"]["name"]},
    }
    article = store.state["articles"][0]
    article["createdBy"] = "user"
    store.save()
    revision = restarted.state.n5.current(article)
    attach_editor_review(store, article["id"], {
        "id": "ed-self-hosted", "revisionId": revision, "contentHash": content_hash(article),
        "score": 92, "verdict": "pass", "compliance": True,
        "rubricVersion": "n5-test-only", "method": "fixture", "issues": [],
    })
    sub = rclient.post("/api/articles/a1/submit", json={"revisionId": revision}).json()
    rclient.post("/api/auth/login", json={"username": "user2", "password": "123"})
    assert rclient.post("/api/articles/a1/decide", json={
        "revisionId": revision, "submissionId": sub["submissionId"],
        "decision": "approve", "reason": "Đồng ý nội dung tự host",
    }).status_code == 200
    rclient.post("/api/auth/login", json={"username": "user", "password": "123"})
    article = store.state["articles"][0]
    article["schemaResult"] = generate(article, store.state["brand"], revision)
    store.save()
    site_target = rclient.get("/api/wordpress/publication-config").json()["site"]
    rclient.post("/api/auth/login", json={"username": "user2", "password": "123"})
    options = rclient.get("/api/articles/a1/publication-options").json()
    assert options['site'] == site_target and options['categories'][0]['id'] == 2
    assert not options['tags'] and 'tags' in options['errors']
    rclient.post("/api/auth/login", json={"username": "user", "password": "123"})
    job = rclient.post("/api/articles/a1/publication", json={
        "revisionId": revision, "site": site_target, "action": "publish", "requestId": "self-host-pub-1",
        "metadata": {"imageId": 9, "categories": [2]},
    }).json()
    assert job["state"] == "awaiting_approval"
    rclient.post("/api/auth/login", json={"username": "user2", "password": "123"})
    confirmed = rclient.post(f"/api/publication-jobs/{job['id']}/confirm", json={
        "payloadHash": job["payloadHash"], "reason": "Xác nhận đăng blog tự host",
    }).json()
    assert confirmed["state"] == "queued"
    executed = rclient.post(f"/api/publication-jobs/{job['id']}/execute", json={}).json()
    assert executed["state"] == "succeeded"
    assert executed["result"]["remoteId"] == "50"
    assert executed["result"]["status"] == "publish"
    assert writes == 1

    # Disconnect deletes persisted credentials across restarts too.
    rclient.post("/api/auth/login", json={"username": "admin", "password": "123"})
    assert rclient.post("/api/wordpress/disconnect").json()["connected"] is False
    restarted2 = create_app(tmp_path / "workspace.sqlite3", wordpress_config=config)
    c2 = TestClient(restarted2, base_url="http://localhost")
    c2.post("/api/auth/login", json={"username": "admin", "password": "123"})
    assert c2.get("/api/wordpress").json()["connected"] is False


def test_one_click_site_authorize_routes_wpcom_to_free_oauth_and_handles_self_hosted_callback(tmp_path):
    def fake_wp(request):
        if request.url.host == "blog.example.org" and request.url.path == "/wp-json":
            return httpx.Response(200, json={
                "name": "Blog 1-Click",
                "url": "https://blog.example.org",
                "authentication": {
                    "application-passwords": {
                        "endpoints": {
                            "authorization": "https://blog.example.org/wp-admin/authorize-application.php",
                        }
                    }
                },
            })
        if request.url.host == "blog.example.org" and request.url.path == "/wp-json/wp/v2/users/me":
            return httpx.Response(200, json={"id": 9, "name": "Huy", "capabilities": {"edit_posts": True}})
        return httpx.Response(404, json={})

    config = WordPressConfig(
        client_id="123",
        client_secret="test-secret",
        redirect_uri="http://localhost/api/wordpress/callback",
        allow_any_site=True,
    )
    app = create_app(
        tmp_path / "workspace.sqlite3",
        wordpress_config=config,
        wordpress_transport=httpx.MockTransport(fake_wp),
    )
    client = TestClient(app, base_url="http://localhost")
    client.post("/api/auth/login", json={"username": "admin", "password": "123"})

    # Typing a *.wordpress.com site auto-routes to FREE WordPress.com OAuth instead of paid Application Passwords.
    wpcom_res = client.post("/api/wordpress/connect-site-authorize", json={
        "siteUrl": "https://hientrablog.wordpress.com",
        "returnHash": "newsrooms/abc/articles/a1",
    })
    assert wpcom_res.status_code == 200, wpcom_res.text
    assert wpcom_res.json()["mode"] == "wpcom"
    wpcom_url = urlsplit(wpcom_res.json()["authorizationUrl"])
    assert wpcom_url.netloc == "public-api.wordpress.com"
    assert parse_qs(wpcom_url.query)["blog"] == ["hientrablog.wordpress.com"]

    # Self-hosted WordPress 5.6+ opens authorize-application.php directly and completes on callback.
    self_res = client.post("/api/wordpress/connect-site-authorize", json={
        "siteUrl": "https://blog.example.org",
        "returnHash": "newsrooms/abc/articles/a1",
    })
    assert self_res.status_code == 200, self_res.text
    assert self_res.json()["mode"] == "self_hosted"
    auth_url = urlsplit(self_res.json()["authorizationUrl"])
    assert auth_url.netloc == "blog.example.org"
    assert auth_url.path == "/wp-admin/authorize-application.php"
    q = parse_qs(auth_url.query)
    assert q["app_name"] == ["Folia"]
    state = parse_qs(urlsplit(q["success_url"][0]).query)["state"][0]

    cb = client.get("/api/wordpress/site-callback", params={
        "state": state,
        "site_url": "https://blog.example.org",
        "user_login": "huy",
        "password": "xxxx yyyy zzzz 1111",
    }, follow_redirects=False)
    assert cb.status_code == 303
    assert cb.headers["location"] == "http://localhost/#newsrooms/abc/articles/a1"
    status = client.get("/api/wordpress").json()
    assert status["connected"] and status["mode"] == "self_hosted"
    assert status["site"]["name"] == "Blog 1-Click" and status["site"]["username"] == "huy"
