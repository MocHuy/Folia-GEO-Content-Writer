"""FastAPI app factory; importing never reads .env or calls external services."""

import asyncio
import json
import re
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.errors import ApiError, text
from .auth import Auth, COOKIE, authorize, register_auth_routes
from .api.workspace import WorkspaceAPI
from .runtime import ACTIVE, tick
from .store import Store
from .web import markdown, register_web_routes
from .wordpress import WordPressConnection, register_wordpress_routes
from .paths import ROOT
from .research import ResearchService
from .n5_api import N5API
from .brand_profiles import BrandProfilesAPI


def _seed_b04_trial_if_empty(b04):
    brand_file = ROOT / "data/runtime/b04-trial-brand.json"
    prompts_file = ROOT / "data/runtime/b04-trial-prompts.json"
    if brand_file.exists() and prompts_file.exists():
        with b04.store.connect() as db:
            count = db.execute("SELECT count(*) FROM b04_inputs").fetchone()[0]
        if count == 0:
            try:
                brand = json.loads(brand_file.read_text(encoding="utf-8"))
                ps = json.loads(prompts_file.read_text(encoding="utf-8"))
                b04.import_input({"brand": brand, "prompt_set": ps, "origin": "authored_fixture"})
            except Exception:
                pass


def create_app(data_file=".local/workspace.sqlite3", ai_client=None, tick_seconds=1.1, wordpress_config=None, wordpress_transport=None, research_client=None, brief_client=None, embedding_factory=None):
    store = Store(data_file)
    auth = Auth(store)
    store.research_client = research_client or ResearchService(store=store)
    if not getattr(store.research_client, 'store', None):
        store.research_client.store = store
    if hasattr(store, 'source_repo') and hasattr(store.research_client, 'fetcher') and not getattr(store.research_client.fetcher, 'log_attempt', None):
        store.research_client.fetcher.log_attempt = store.source_repo.log_fetch_attempt
    wordpress = WordPressConnection(wordpress_config, wordpress_transport)
    n5 = N5API(store, wordpress, ai_client)
    store.n5.recover()
    brand_profiles = BrandProfilesAPI(store, brief_client if brief_client is not None else ai_client)
    api_handlers = WorkspaceAPI(store, ai_client, store.research_client, n5, brand_profiles)
    from .api.prompt_dedup import PromptDedupAPI
    b04 = PromptDedupAPI(store, embedding_factory, ai_client)
    if str(data_file).endswith('.local/workspace.sqlite3'):
        _seed_b04_trial_if_empty(b04)

    @asynccontextmanager
    async def lifespan(app):
        async def worker():
            while True:
                await asyncio.sleep(tick_seconds)
                await asyncio.to_thread(tick, store, ai_client)

        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.store = store
    app.state.auth = auth
    app.state.tick = lambda: tick(store, ai_client)
    app.state.wordpress = wordpress
    app.state.n5 = n5
    app.state.brand_profiles = brand_profiles

    @app.exception_handler(ApiError)
    async def api_error(request, error):
        return JSONResponse({"error": error.message}, status_code=error.status)

    @app.exception_handler(Exception)
    async def unexpected(request, error):
        return JSONResponse(
            {"error": "Có lỗi xử lý; không trả nội dung nội bộ."}, status_code=500
        )

    @app.middleware("http")
    async def boundaries(request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            host = request.headers.get("host", "")
            if not re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", host):
                return JSONResponse(
                    {"error": "Demo chỉ nhận localhost."}, status_code=403
                )
            if origin:
                try:
                    parsed = urlparse(origin)
                    allowed = (
                        parsed.hostname in ("localhost", "127.0.0.1")
                        and parsed.port in (5173, 3001, request.url.port)
                    )
                except ValueError:
                    allowed = False
                if not allowed:
                    return JSONResponse(
                        {"error": "Nguồn gửi không được phép."}, status_code=403
                    )
        if request.url.path.startswith("/api/") and request.url.path not in (
            "/api/health", "/api/auth/login", "/api/auth/me"
        ):
            user = auth.user(request.cookies.get(COOKIE))
            if not user:
                return JSONResponse({"error": "Vui lòng đăng nhập."}, status_code=401)
            try:
                authorize(user, request.url.path[5:], request.method)
            except ApiError as error:
                return JSONResponse({"error": error.message}, status_code=error.status)
            request.state.user = user
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers["Cache-Control"] = "no-store"
        return response

    register_auth_routes(app, auth)
    register_wordpress_routes(app, app.state.wordpress)

    @app.get("/api/admin/users")
    async def users():
        return auth.users()

    @app.get('/api/wordpress/publication-config')
    async def publication_config():
        try:
            target = n5.posts.target()
            error = None
        except ApiError as issue:
            target, error = None, issue.message
        return {'site': target, 'ready': target is not None, 'error': error,
                'allowFixturePublish': wordpress.config.allow_fixture_publish,
                'editorThreshold': 80, 'humanConfirmation': ['publish', 'update', 'delete', 'slug']}

    @app.api_route(
        "/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
    )
    async def api(path, request: Request):
        body = {}
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            parts = []
            size = 0
            async for part in request.stream():
                size += len(part)
                if size > 65536:
                    raise ApiError(413, "Nội dung yêu cầu quá lớn.")
                parts.append(part)
            try:
                body = json.loads(b"".join(parts) or b"{}")
            except (ValueError, UnicodeError):
                raise ApiError(400, "Dữ liệu JSON không hợp lệ.") from None
            if not isinstance(body, dict):
                raise ApiError(400, "Đầu vào phải là JSON object.")
        if path.startswith('b04/'):
            return await asyncio.to_thread(b04.dispatch,path,request.method,body,getattr(request.state,'user',None))
        return await asyncio.to_thread(
            api_handlers.dispatch, path, request.method, body, getattr(request.state, "user", None)
        )

    register_web_routes(app, store)
    return app
