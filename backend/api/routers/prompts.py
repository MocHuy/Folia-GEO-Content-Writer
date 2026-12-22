import asyncio
from fastapi import APIRouter, Request
from .dependencies import parse_body

router = APIRouter(prefix="/api/b04", tags=["prompts"])


@router.get("/config")
async def b04_config(request: Request):
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/config", "GET", {}, user)


@router.get("/inputs")
async def list_b04_inputs(request: Request):
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    view = request.query_params.get("view")
    params = {"view": view} if view else {}
    return await asyncio.to_thread(b04.dispatch, "b04/inputs", "GET", params, user)


@router.post("/inputs")
async def create_b04_input(request: Request):
    body = await parse_body(request)
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/inputs", "POST", body, user)


@router.get("/runs")
async def list_b04_runs(request: Request):
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/runs", "GET", {}, user)


@router.post("/runs")
async def execute_b04_run(request: Request):
    body = await parse_body(request)
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/runs", "POST", body, user)


@router.patch("/sets/{set_id}")
async def rename_b04_set(set_id: str, request: Request):
    body = await parse_body(request)
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/sets/" + set_id, "PATCH", body, user)


@router.delete("/sets/{set_id}")
async def delete_b04_set(set_id: str, request: Request):
    b04 = getattr(request.state, "services", request.app.state).b04
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(b04.dispatch, "b04/sets/" + set_id, "DELETE", {}, user)
