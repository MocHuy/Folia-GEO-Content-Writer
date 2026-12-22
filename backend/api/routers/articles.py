import asyncio
from fastapi import APIRouter, Request
from ..errors import ApiError
from .dependencies import parse_body

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.get("")
async def list_articles(request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    params = dict(request.query_params)
    return await asyncio.to_thread(api_handlers.dispatch, "articles", "GET", params, user)


@router.post("")
async def create_article(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "articles", "POST", body, user)


@router.get("/{article_id}/progress")
async def get_article_progress(article_id: str, request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    params = dict(request.query_params)
    return await asyncio.to_thread(
        api_handlers.dispatch, f"articles/{article_id}/progress", "GET", params, user
    )


@router.get("/{article_id}")
async def get_article(article_id: str, request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}", "GET", {}, user)


@router.delete("/{article_id}")
async def delete_article(article_id: str, request: Request):
    services = getattr(request.state, "services", request.app.state)
    return await asyncio.to_thread(services.api_handlers.dispatch,
                                   f"articles/{article_id}", "DELETE", {}, request.state.user)


@router.get("/{article_id}/export")
async def export_article(article_id: str, request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}/export", "GET", {}, user)


@router.get("/{article_id}/refresh-sources")
async def refresh_sources(article_id: str, request: Request):
    services = getattr(request.state, "services", request.app.state)
    return await asyncio.to_thread(services.api_handlers.dispatch,
                                   f"articles/{article_id}/refresh-sources", "GET", {}, request.state.user)


@router.get("/{article_id}/preview")
async def preview_article(article_id: str, request: Request):
    from backend.api.web import render_preview
    store = getattr(request.state, "services", request.app.state).store
    return await asyncio.to_thread(render_preview, store, article_id)


@router.post("/{article_id}/{action}")
async def article_action(article_id: str, action: str, request: Request):
    if action not in ("claim-preview", "claim-save", "run", "edit", "revise", "passage-note", "recheck", "editor", "validate", "approve", "reject", "refresh", "refresh-approve", "refresh-reject", "refresh-restore", "archive", "unarchive", "schedule"):
        raise ApiError(404, "Không tìm thấy thao tác bài viết.")
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"articles/{article_id}/{action}", "POST", body, user)
