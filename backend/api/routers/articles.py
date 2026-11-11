import asyncio
from fastapi import APIRouter, Request
from ..errors import ApiError
from .dependencies import parse_body

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.post("")
async def create_article(request: Request):
    body = await parse_body(request)
    api_handlers = request.app.state.api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "articles", "POST", body, user)


@router.get("/{article_id}")
async def get_article(article_id: str, request: Request):
    api_handlers = request.app.state.api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}", "GET", {}, user)


@router.get("/{article_id}/export")
async def export_article(article_id: str, request: Request):
    api_handlers = request.app.state.api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}/export", "GET", {}, user)


@router.post("/{article_id}/{action}")
async def article_action(article_id: str, action: str, request: Request):
    if action not in ("run", "edit", "recheck", "editor", "validate", "approve", "reject"):
        raise ApiError(404, "Không tìm thấy thao tác bài viết.")
    body = await parse_body(request)
    api_handlers = request.app.state.api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}/{action}", "POST", body, user)
