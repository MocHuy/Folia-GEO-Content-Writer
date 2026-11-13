import asyncio
from fastapi import APIRouter, Request
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["sources"])


@router.get("/sources/{source_id}")
async def get_source(source_id: str, request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"sources/{source_id}", "GET", {}, user)


@router.post("/research/search")
async def research_search(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "research/search", "POST", body, user)


@router.post("/research/fetch")
async def research_fetch(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "research/fetch", "POST", body, user)
