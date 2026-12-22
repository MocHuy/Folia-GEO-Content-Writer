"""Exercise both Folia origins with two newsroom owners and a stub WordPress.com."""
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.integrations.wordpress.connection import WordPressConfig
from backend.security.web_security import WebSecurity


@pytest.mark.parametrize("origin", ["http://localhost:5174", "https://folia.pics"])
def test_each_owner_chooses_a_site_and_returns_to_their_newsroom(tmp_path, origin):
    callback = origin + "/api/wordpress/callback"
    config = WordPressConfig("123", "stub-secret", callback, allow_any_site=True,
                             publish_site_id="999", publish_site_url="https://locked.wordpress.com",
                             persist_credentials=True)
    security = WebSecurity(public_origin=origin if origin.startswith("https:") else "")

    def provider(request):
        assert request.url.host == "public-api.wordpress.com"
        if request.url.path == "/oauth2/token":
            form = parse_qs(request.content.decode())
            assert form["redirect_uri"] == [callback]
            site_id = form["code"][0]
            return httpx.Response(200, json={"access_token": f"stub-{site_id}", "blog_id": site_id})
        site_id = request.url.path.split("/")[-1]
        assert request.url.path == f"/rest/v1.1/sites/{site_id}"
        assert request.headers["authorization"] == f"Bearer stub-{site_id}"
        return httpx.Response(200, json={"ID": int(site_id), "name": "Blog " + site_id,
                                         "URL": f"https://blog{site_id}.wordpress.com",
                                         "capabilities": {"edit_posts": True}})

    def build():
        return create_app(tmp_path / "global.sqlite3", wordpress_config=config,
                          wordpress_transport=httpx.MockTransport(provider), web_security=security,
                          run_embedded_worker=False)

    app = build()
    owners = []
    for site in ("301", "302"):
        client = TestClient(app, base_url=origin, headers={"Origin": origin})
        login = {"username": "owner_" + site, "password": "Offline demo password 2026!"}
        app.state.auth.register(login["username"], login["password"])
        assert client.post("/api/auth/login", json=login).status_code == 200
        name = "Tòa soạn " + site
        created = client.post("/api/newsrooms", json={"name": name, "brand": {
            "name": name, "description": "Hồ sơ thương hiệu của nhóm", "audience": "Bạn đọc", "voice": "Gần gũi"}})
        assert created.status_code == 201
        room = created.json()["id"]
        headers = {"X-Folio-Newsroom": room}
        response = client.post("/api/wordpress/connect", headers=headers)
        assert response.status_code == 200
        url = urlsplit(response.json()["authorizationUrl"])
        assert url.netloc == "public-api.wordpress.com"
        params = parse_qs(url.query)
        assert "blog" not in params and "scope" not in params
        assert params["redirect_uri"] == [callback]
        assert ("; Secure" in response.headers["set-cookie"]) == origin.startswith("https:")
        owners.append((client, login, site, room, params["state"][0]))

    for client, _, site, room, state in reversed(owners):
        response = client.get(callback, params={"code": site, "state": state}, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == origin + f"/#newsrooms/{room}/wordpress"
        assert client.get("/api/wordpress", headers={"X-Folio-Newsroom": room}).json()["connected"]

    restarted = build()
    for _, login, site, room, _ in owners:
        client = TestClient(restarted, base_url=origin, headers={"Origin": origin})
        assert client.post("/api/auth/login", json=login).status_code == 200
        headers = {"X-Folio-Newsroom": room}
        response = client.get("/api/wordpress/publication-config", headers=headers)
        assert response.json()["site"] == {"id": site, "url": f"https://blog{site}.wordpress.com"}
        assert "stub-" not in response.text
        other = next(item[3] for item in owners if item[3] != room)
        assert client.get("/api/wordpress", headers={"X-Folio-Newsroom": other}).status_code in (403, 404)
