"""Explicit host wiring. No .env loading; no secrets in tool parameters."""
import copy
import json
from pathlib import Path

from jsonschema import validate

from .boundary import Boundary, Principal


def from_config(path):
    from ..app import create_app
    config_path = Path(path).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate(config, {"type": "object", "additionalProperties": False,
        "required": ["database", "actor", "newsroom", "client", "scopes", "agent"],
        "properties": {**{key: {"type": "string", "minLength": 1} for key in
                            ("database", "actor", "newsroom", "client", "agent")},
                       "scopes": {"type": "array", "uniqueItems": True, "items": {"enum": ["read", "research", "cms_draft"]}}}})
    database = (config_path.parent / config["database"]).resolve()
    if not database.is_file() or database.suffix not in {".sqlite3", ".db"}:
        raise ValueError("Host must bind an existing SQLite database")
    principal = Principal(config["actor"], config["newsroom"], config["client"], frozenset(config["scopes"]), config["agent"])
    app = create_app(database)

    def resolve_user():
        with app.state.store.connect() as db:
            found = db.execute("SELECT role FROM users WHERE username=? AND role!='retired'", (principal.actor,)).fetchone()
        if not found:
            raise ValueError("Account unavailable")
        membership = app.state.newsrooms.membership(principal.actor, principal.newsroom)
        return {"username": principal.actor, "newsroomId": principal.newsroom, **membership}

    user = resolve_user()
    services = app.state.newsroom_services.get(principal.newsroom, user["name"])
    return Boundary(services, principal, resolve_user)


def demo_boundary(directory, scopes=frozenset({"read"}), agent="assistant"):
    """Labelled fixture sandbox only. Never used by from_config or production."""
    import httpx
    from backend.tests.publishing.test_n5_publication import prepare, approve_content
    from backend.domains.knowledge.research import ResearchService
    from backend.domains.knowledge.research_fetch import PageFetcher

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    app, client, remote, revision = prepare(directory, website_domains=("offline-brand.example",))
    approve_content(client, revision)
    client.close()

    app.state.store.state['sources'].append({
        'id': 'mcp-demo-brand-tea', 'origin': 'web', 'fixture': True, 'title': 'Hướng dẫn pha trà mẫu',
        'domain': 'offline-brand.example', 'originalUrl': 'https://offline-brand.example/tea',
        'content': 'Tài liệu thương hiệu giả lập: tráng ấm bằng nước ấm rồi cho trà vào ấm. '
                   'Để riêng từng loại trà trong hộp kín để giữ hương vị.',
    })

    def fetch(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "https://blocked.example/page"})
        return httpx.Response(200, headers={"Content-Type": "text/html"},
            text="<html><title>Offline tea fixture</title><article><h1>Tea</h1><p>" +
                 "Offline fixture about tea preparation and storage. " * 20 + "</p></article></html>")

    app.state.store.research_client = ResearchService(store=app.state.store,
        fetcher=PageFetcher(domains=("en.wikipedia.org",), transport=httpx.MockTransport(fetch),
                            resolver=lambda host: ["93.184.216.34"]))
    # Explicit offline fixture policy: no network or real safety-provider call.
    from types import SimpleNamespace
    app.state.store.state['sourceDomains'] = [{'domain': 'en.wikipedia.org',
        'policyStatus': 'allowlist', 'trustTier': 'B', 'categories': ['khác']}]
    app.state.store.research_client.safety = SimpleNamespace(check=lambda url: {'matches': []})
    principal = Principal("mcp-demo-owner", "offline-demo", "stdio-demo", scopes, agent)
    user = {"username": principal.actor, "newsroomId": principal.newsroom, "role": "owner", "canPublish": True}
    boundary = Boundary(app.state, principal, lambda: copy.deepcopy(user))
    boundary.demo_remote = remote
    boundary.demo_revision = revision
    return boundary
