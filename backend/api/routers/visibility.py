import asyncio
from fastapi import APIRouter, Request
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["visibility"])


@router.post("/visibility")
async def measure_visibility(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "visibility", "POST", body, user)
