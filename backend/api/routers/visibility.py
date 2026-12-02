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


@router.get("/visibility/options")
def options(request: Request, input_key: str | None = None, profile_id: str | None = None,
            profile_version: int | None = None):
    return request.state.services.visibility_jobs.options(input_key, profile_id, profile_version)


@router.get("/visibility/jobs")
def history(request: Request):
    return request.state.services.visibility_jobs.list_jobs()


@router.post("/visibility/jobs", status_code=202)
async def start_job(request: Request):
    body = await parse_body(request)
    return await asyncio.to_thread(request.state.services.visibility_jobs.create, body, request.state.user)


@router.get("/visibility/jobs/{job_id}")
def detail(request: Request, job_id: str):
    return request.state.services.visibility_jobs.detail(job_id)


@router.post("/visibility/jobs/{job_id}/resume", status_code=202)
async def resume(request: Request, job_id: str):
    body = await parse_body(request)
    return await asyncio.to_thread(request.state.services.visibility_jobs.resume, job_id, body)
