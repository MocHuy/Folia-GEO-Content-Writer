import asyncio
from fastapi import APIRouter, Request
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["sources"])


@router.get('/research/manage/{action}')
@router.post('/research/manage/{action}')
async def source_management(action: str, request: Request):
    handlers = getattr(request.state, 'services', request.app.state).api_handlers
    body = await parse_body(request) if request.method == 'POST' else dict(request.query_params)
    return await asyncio.to_thread(handlers.dispatch, 'research/manage/' + action,
                                   request.method, body, request.state.user)


@router.get('/research/discovery')
@router.post('/research/discovery/search')
@router.post('/research/discovery/assess')
@router.post('/research/discovery/decide')
@router.post('/research/ingest')
async def source_discovery(request: Request):
    handlers = getattr(request.state, 'services', request.app.state).api_handlers
    body = await parse_body(request) if request.method == 'POST' else {}
    return await asyncio.to_thread(handlers.dispatch, request.url.path.split('/api/', 1)[1],
                                   request.method, body, request.state.user)


@router.delete('/sources/{source_id}/snapshots/{snapshot_id}')
async def delete_snapshot(source_id: str, snapshot_id: str, request: Request):
    handlers = getattr(request.state, 'services', request.app.state).api_handlers
    return await asyncio.to_thread(handlers.dispatch, f'sources/{source_id}/snapshots/{snapshot_id}',
                                   'DELETE', {}, request.state.user)


@router.get('/research/policy')
@router.put('/research/policy')
async def research_policy(request: Request):
    body = await parse_body(request) if request.method == 'PUT' else {}
    handlers = getattr(request.state, 'services', request.app.state).api_handlers
    return await asyncio.to_thread(handlers.dispatch, 'research/policy', request.method, body, request.state.user)


@router.get("/sources/{source_id}")
@router.delete("/sources/{source_id}")
async def get_source(source_id: str, request: Request):
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, f"sources/{source_id}", request.method, {}, user)


@router.post("/research/search")
@router.post("/research/website")
async def research_search(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    path = 'research/website' if request.url.path.endswith('/website') else 'research/search'
    return await asyncio.to_thread(api_handlers.dispatch, path, "POST", body, user)


@router.post("/research/fetch")
async def research_fetch(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "research/fetch", "POST", body, user)


@router.post("/research/answers")
@router.post("/research/query-and-answer")
async def research_answers(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "research/answers", "POST", body, user)
