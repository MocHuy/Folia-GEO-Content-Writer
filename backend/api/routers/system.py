import asyncio
import hashlib
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["system"])


def _workspace_etag(store, view_mode: str, user) -> str:
    live_parts = []
    for aid, act in sorted((getattr(store, "live_activity", None) or {}).items()):
        if isinstance(act, dict):
            live_parts.append(f"{aid}:{act.get('at','')}:{act.get('node','')}:{act.get('supervisorState','')}:{len(act.get('researchEvents') or [])}")
        else:
            live_parts.append(f"{aid}:pending")
    role = (user or {}).get("newsroomRole") or (user or {}).get("role") or ""
    can_pub = (user or {}).get("canPublish", False)
    raw = f"{getattr(store, 'generation', 0)}|{view_mode}|{getattr(store, 'newsroom_id', 'default')}|{role}|{can_pub}|{'|'.join(live_parts)}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f'W/"{digest}"'


@router.get("/health")
async def health(request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "health", "GET", {}, user)


@router.get("/workspace")
async def workspace(request: Request):
    services = getattr(request.state, "services", request.app.state)
    api_handlers = services.api_handlers
    user = getattr(request.state, "user", None)
    view_mode = (
        request.query_params.get("view")
        or request.headers.get("x-folio-view")
        or "full"
    ).strip().lower()
    if view_mode not in ("full", "summary"):
        view_mode = "full"
    etag = _workspace_etag(services.store, view_mode, user)
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "private, no-cache"})
    payload = await asyncio.to_thread(
        api_handlers.dispatch, "workspace", "GET", {"view": view_mode}, user
    )
    return JSONResponse(
        content=payload,
        headers={"ETag": etag, "Cache-Control": "private, no-cache"},
    )


@router.post("/ai/test")
async def ai_test(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "ai/test", "POST", body, user)


@router.post("/mascot-banter")
async def mascot_banter(request: Request):
    body = await parse_body(request)
    services = getattr(request.state, "services", request.app.state)
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(
        services.api_handlers.dispatch, "mascot-banter", "POST", body, user
    )
