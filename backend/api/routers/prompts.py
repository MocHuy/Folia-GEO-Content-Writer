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
    return await asyncio.to_thread(b04.dispatch, "b04/inputs", "GET", {}, user)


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
