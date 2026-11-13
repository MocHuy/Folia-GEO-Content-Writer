import asyncio
from fastapi import APIRouter, Request
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health(request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "health", "GET", {}, user)


@router.get("/workspace")
async def workspace(request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "workspace", "GET", {}, user)


@router.post("/ai/test")
async def ai_test(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "ai/test", "POST", body, user)
