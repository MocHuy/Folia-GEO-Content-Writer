"""FastAPI app factory; importing never reads .env or calls external services."""

import asyncio
import json
import os
import re
import time
from contextlib import asynccontextmanager, ExitStack
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.errors import ApiError, text
from backend.security.auth import Auth, COOKIE, authorize, register_auth_routes
from backend.security.web_security import WebSecurity
from .api.workspace import WorkspaceAPI
from .api.visibility_jobs import VisibilityJobs
from backend.core.runtime import ACTIVE, tick
from .storage.factory import get_workspace_store
from backend.api.web import markdown, register_web_routes
from backend.integrations.wordpress.connection import WordPressConnection, register_wordpress_routes
from .paths import ROOT
from pathlib import Path
from backend.domains.knowledge.research import ResearchService
from backend.api.publishing import N5API
from backend.api.brand_profiles import BrandProfilesAPI
from .api.routers import register_domain_routers
from .domains.editorial.brand_memory import purge_expired_notes
from .domains.editorial.content_calendar import queue_next
from .shared.crypto_utils import now
from .llm.client import Client
from .llm.fallback import FallbackClient
from .llm.usage_log import UsageLog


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


def create_app(data_file=".local/workspace.sqlite3", ai_client=None, tick_seconds=1.1, wordpress_config=None,
               wordpress_transport=None, research_client=None, brief_client=None, embedding_factory=None,
               initial_state=None, newsroom_id='default', operation_journal=None, *, usage_log=None, web_security=None,
               seed_default_accounts=True, ai_queue=None, run_embedded_worker=None, rate_limiter=None,
               system_metrics=None):
    store = get_workspace_store(data_file, initial_state=initial_state)
    store.newsroom_id = newsroom_id
    from backend.core.ai_queue import AIJobQueue
    from backend.core.system_metrics import SystemMetrics
    from backend.security.rate_limit import SlidingWindowRateLimiter, max_request_bytes
    shared_queue = ai_queue if ai_queue is not None else AIJobQueue(store)
    store.ai_queue = shared_queue
    metrics = system_metrics if system_metrics is not None else SystemMetrics()
    limiter = rate_limiter if rate_limiter is not None else SlidingWindowRateLimiter()
    embedded_worker = (
        run_embedded_worker
        if run_embedded_worker is not None
        else os.environ.get("FOLIA_RUN_EMBEDDED_WORKER", "true").strip().lower() != "false"
    )
    # Child apps reuse model clients and write to the same global admin log.
    if usage_log is None:
        usage_log = UsageLog(store)
        for client in (ai_client, brief_client):
            if isinstance(client, FallbackClient):
                for provider_client in client.clients:
                    provider_client.usage_observer = usage_log.record
            elif isinstance(client, Client):
                client.usage_observer = usage_log.record
    auth = Auth(store, seed_default_accounts=seed_default_accounts)
    store.research_client = research_client or ResearchService(store=store)
    if isinstance(store.research_client, ResearchService):
        if store.research_client.store is not None and store.research_client.store is not store:
            raise ValueError('ResearchService is already bound to another workspace.')
        store.research_client.client = ai_client
        from .domains.knowledge.domain_registry_migration import migrate_saved_source_domains
        migrate_saved_source_domains(store, store.research_client.base_policy)
    if not getattr(store.research_client, 'store', None):
        store.research_client.store = store
    if hasattr(store, 'source_repo') and hasattr(store.research_client, 'fetcher') and not getattr(store.research_client.fetcher, 'log_attempt', None):
        store.research_client.fetcher.log_attempt = store.source_repo.log_fetch_attempt
    if store.managed_schema and hasattr(store.research_client, 'fetcher'):
        store.research_client.fetcher.save_raw_html = store.save_raw_html
    elif hasattr(store.research_client, 'fetcher'):
        from .domains.knowledge.source_repository import save_raw_html
        def save_local_html(sid, body):
            with store.lock:
                store.require_open()
                return save_raw_html(sid, body, store.path.parent / (store.path.stem + '-raw'))

        store.research_client.fetcher.save_raw_html = save_local_html
    wordpress = WordPressConnection(wordpress_config, wordpress_transport, store=store)
    n5 = N5API(store, wordpress, ai_client)
    store.n5.recover()
    brand_profiles = BrandProfilesAPI(store, brief_client if brief_client is not None else ai_client)
    api_handlers = WorkspaceAPI(store, ai_client, store.research_client, n5, brand_profiles)
    from .api.prompt_dedup import PromptDedupAPI
    b04 = PromptDedupAPI(store, embedding_factory, ai_client)
    visibility = VisibilityJobs(store, ai_client)
    if initial_state is None and (store.managed_schema or str(data_file).endswith('.local/workspace.sqlite3')):
        _seed_b04_trial_if_empty(b04)

    from backend.core.operations import OperationJournal, ErrorLogView
    journal = operation_journal or OperationJournal(store)
    store.operations = journal
    error_log = ErrorLogView(journal)

    def record_workflow_error(failure):
        error_log.appendleft({"at": now(), "kind": "workflow", **failure})

    def record_api_error(request, status):
        if getattr(request.state, 'error_recorded', False):
            return
        request.state.error_recorded = True
        if request.url.path.startswith("/api/"):
            route = getattr(request.scope.get("route"), "path", "/api")
            error_log.appendleft({
                "at": now(), "kind": "api", "stage": f"{request.method} {route}",
                "code": f"http_{status}", "httpStatus": status,
                'newsroomId': (getattr(request.state, 'user', None) or {}).get('newsroomId'),
            })

    @asynccontextmanager
    async def lifespan(app):
        await asyncio.to_thread(newsroom_services.purge_pending)
        await asyncio.to_thread(newsroom_services.restore_running_calendars)

        async def worker():
            while True:
                await asyncio.sleep(tick_seconds)
                if shared_queue is not None:
                    try:
                        await asyncio.to_thread(shared_queue.reclaim_expired)
                    except Exception:
                        record_workflow_error({"code": "ai_queue_reclaim_failed"})
                await asyncio.to_thread(app.state.tick, non_blocking=True)
                for newsroom_id, tenant in newsroom_services.active_items():
                    try:
                        await asyncio.to_thread(newsroom_services.run_background, newsroom_id, tenant, tenant.tick,
                                                on_failure=record_workflow_error, newsroom_id=newsroom_id,
                                                membership=newsrooms.membership, non_blocking=True)
                    except Exception:
                        record_workflow_error({"code": "newsroom_worker_failed"})

        async def visibility_worker():
            while True:
                await asyncio.sleep(tick_seconds)
                for newsroom_id, tenant in newsroom_services.active_items():
                    try:
                        await asyncio.to_thread(newsroom_services.run_background, newsroom_id, tenant, tenant.visibility_jobs.step)
                    except Exception:
                        record_workflow_error({"code": "visibility_worker_failed"})

        async def journal_worker():
            ticks = 0
            metrics.sample_history()
            while True:
                await asyncio.sleep(2)
                await asyncio.to_thread(journal.flush)
                ticks += 1
                if ticks % 8 == 0:
                    metrics.sample_history()

        tasks = [asyncio.create_task(journal_worker())]
        if embedded_worker:
            tasks.append(asyncio.create_task(worker()))
            tasks.append(asyncio.create_task(visibility_worker()))
        try:
            yield
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.to_thread(journal.flush)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.web_security = web_security or WebSecurity()
    app.state.store = store
    app.state.auth = auth

    def workspace_tick(*, on_failure=record_workflow_error, newsroom_id=None, membership=None, non_blocking=False):
        purge_expired_notes(store)
        queue_next(store, api_handlers.articles, ai_client, ACTIVE)
        tick(store, ai_client, on_failure=on_failure, newsroom_id=newsroom_id, membership=membership, non_blocking=non_blocking)

    app.state.tick = workspace_tick
    app.state.ai_queue = shared_queue
    app.state.system_metrics = metrics
    app.state.rate_limiter = limiter
    app.state.error_log = error_log
    app.state.operations = journal
    app.state.usage_log = usage_log
    app.state.wordpress = wordpress
    app.state.n5 = n5
    app.state.brand_profiles = brand_profiles
    app.state.api_handlers = api_handlers
    app.state.b04 = b04
    app.state.visibility_jobs = visibility
    app.state.ai_client = ai_client
    # B03 plans (axis and item per slot) are not part of the saved prompt set; keep a local copy
    # next to the workspace file so a run can be reviewed afterwards.
    # With PostgreSQL the workspace is a URL, so the copy goes to the project's ignored .local.
    app.state.b03_plan_dir = (ROOT / '.local' / 'b03-plans' if '://' in str(data_file)
                              else Path(str(data_file)).resolve().parent / 'b03-plans')
    from .api.prompt_jobs import PromptJobs
    from .api.routers.brand import save_plan
    from backend.domains.newsroom.service import suggest_prompt_set_name
    app.state.prompt_jobs = PromptJobs(
        store, b04, brand_profiles, lambda: app.state.ai_client,
        save_plan=lambda *plan: save_plan(app.state.b03_plan_dir, *plan), suggest_name=suggest_prompt_set_name)
    from .domains.editorial.calendar_model_eval import CalendarModelEvaluation
    from .domains.editorial.evaluation import EditorialEvaluation
    app.state.editorial_evaluation = EditorialEvaluation(ai_client)
    from .domains.authoring.online_evaluation import RefreshOnlineEvaluation
    app.state.refresh_online_evaluation = RefreshOnlineEvaluation(ai_client, store)
    app.state.calendar_model_evaluation = CalendarModelEvaluation(ai_client)
    from backend.domains.brand.evaluation.runner import BrandModelEvaluation
    app.state.brand_model_evaluation = BrandModelEvaluation(ai_client, embedding_factory=embedding_factory)
    from .domains.knowledge.evaluation_job import KnowledgeEvaluationJob
    app.state.knowledge_evaluation = KnowledgeEvaluationJob()
    from .domains.knowledge.model_evaluation import KnowledgeEvaluation
    from .domains.knowledge.factcheck_evaluation import FactCheckEvaluation
    app.state.knowledge_model_evaluation = KnowledgeEvaluation(ai_client)
    app.state.factcheck_evaluation = FactCheckEvaluation(client=ai_client)


    @app.exception_handler(ApiError)
    async def api_error(request, error):
        retry = getattr(error, 'retry_after', None)
        return JSONResponse({'error': error.message, **({'retryAfter': retry} if retry else {})},
                            status_code=error.status, headers={'Retry-After': str(retry)} if retry else None)

    @app.exception_handler(Exception)
    async def unexpected(request, error):
        record_api_error(request, 500)
        return JSONResponse(
            {"error": "Có lỗi xử lý; không trả nội dung nội bộ."}, status_code=500
        )

    @app.middleware("http")
    async def boundaries(request, call_next):
        started = time.monotonic()

        def _record_http(resp):
            path = request.url.path
            if not path.startswith(("/api/", "/preview/")):
                return resp
            route_obj = request.scope.get("route")
            route_path = getattr(route_obj, "path", None)
            if not route_path:
                route_path = re.sub(r"/[0-9a-fA-F-]{8,}", "/{id}", path)
            elapsed_ms = (time.monotonic() - started) * 1000.0
            raw_len = resp.headers.get("content-length")
            if raw_len and raw_len.isdigit():
                resp_bytes = int(raw_len)
            else:
                resp_bytes = len(getattr(resp, "body", b"") or b"")
            metrics.record_request(f"{request.method} {route_path}", resp.status_code, elapsed_ms, resp_bytes)
            return resp

        try:
            app.state.web_security.check_mutation(request)
        except (ApiError, ValueError) as error:
            return _record_http(JSONResponse(
                {'error': error.message if isinstance(error, ApiError) else 'Tên miền không hợp lệ.'},
                status_code=403,
            ))

        if request.method in ("POST", "PUT", "PATCH"):
            raw_cl = request.headers.get("content-length", "").strip()
            if raw_cl.isdigit() and int(raw_cl) > max_request_bytes():
                return _record_http(JSONResponse(
                    {"error": "Dữ liệu gửi lên vượt quá giới hạn kích thước cho phép."},
                    status_code=413,
                ))

        with ExitStack() as scope:
            if request.url.path.startswith("/api/") and request.url.path not in (
                "/api/health", "/api/auth/login", "/api/auth/register", "/api/auth/me", "/api/auth/reset-password", "/api/auth/check", "/api/auth/otp", "/api/auth/invitation"
            ):
                user = await asyncio.to_thread(auth.user, request.cookies.get(COOKIE))
                if not user:
                    return _record_http(JSONResponse({"error": "Vui lòng đăng nhập."}, status_code=401))
                try:
                    user = await asyncio.to_thread(auth.request_user, user)
                    newsroom_id = request.headers.get("X-Folio-Newsroom")
                    if not newsroom_id and re.fullmatch(r"/api/articles/[^/]+/preview", request.url.path):
                        newsroom_id = request.query_params.get("newsroom")
                    if request.url.path in ("/api/wordpress/callback", "/api/wordpress/site-callback") and not newsroom_id:
                        newsroom_id = request.cookies.get("folio_oauth_newsroom")
                    if newsroom_id and not request.url.path.startswith(("/api/auth/", "/api/newsrooms", "/api/admin/", "/api/operations")):
                        membership = await asyncio.to_thread(newsrooms.membership, user["username"], newsroom_id)
                        request.state.services = await asyncio.to_thread(scope.enter_context, newsroom_services.use(newsroom_id))
                        newsroom_role = membership["role"]
                        role = newsroom_role
                        if newsroom_role == "editor_in_chief":
                            path = request.url.path[5:]
                            role = "owner" if path == "articles" or path.startswith(("articles/", "publication-jobs/")) else "writer"
                        user = {**user, "role": role, "newsroomRole": newsroom_role,
                                "canPublish": membership["canPublish"], "newsroomId": newsroom_id,
                                "newsroomOwner": membership["owner"]}
                    authorize(user, request.url.path[5:], request.method)
                except ApiError as error:
                    return _record_http(JSONResponse({"error": error.message}, status_code=error.status))
                request.state.user = user

            if request.url.path.startswith("/api/") and request.url.path != "/api/health":
                req_user = getattr(request.state, "user", None)
                if req_user and req_user.get("username"):
                    rl_key = f"u:{req_user['username']}"
                else:
                    client_host = request.client.host if request.client else "local"
                    rl_key = f"ip:{client_host}"
                category, limit = limiter.limit_for_request(request.method, request.url.path)
                allowed, retry_after = limiter.check(rl_key, category, limit)
                if not allowed:
                    return _record_http(JSONResponse(
                        {"error": "Bạn gửi yêu cầu quá nhanh. Vui lòng thử lại sau giây lát.", "retryAfter": retry_after},
                        status_code=429,
                        headers={"Retry-After": str(retry_after)},
                    ))

            try:
                response = await call_next(request)
            except Exception:
                # Record before releasing the tenant so delete cannot race this journal write.
                record_api_error(request, 500)
                metrics.record_request(f"{request.method} {request.url.path}", 500, (time.monotonic() - started) * 1000.0, 0)
                raise
            if response.status_code >= 500:
                record_api_error(request, response.status_code)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers["Cache-Control"] = "no-store"
        if app.state.web_security.secure_cookie(request):
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return _record_http(response)

    register_auth_routes(app, auth)
    from backend.domains.newsroom.service import NewsroomServices, register_newsroom_routes
    newsrooms = register_newsroom_routes(app, store)
    app.state.newsrooms = newsrooms
    auth.retire_legacy_defaults()
    newsroom_services = NewsroomServices(
        store, newsrooms, ai_client, brief_client, embedding_factory,
        wordpress_config, wordpress_transport, store.research_client, usage_log,
        seed_default_accounts=seed_default_accounts, ai_queue=shared_queue,
    )
    app.state.newsroom_services = newsroom_services
    register_wordpress_routes(app, app.state.wordpress)
    register_domain_routers(app)
    register_web_routes(app, store)
    return app
