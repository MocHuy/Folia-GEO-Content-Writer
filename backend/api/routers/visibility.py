import asyncio
from fastapi import APIRouter, Request, Response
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


@router.get("/visibility/jobs/{job_id}/reports")
def reports(request: Request, job_id: str):
    return request.state.services.visibility_jobs.reports.list(job_id)


@router.post("/visibility/jobs/{job_id}/reports", status_code=202)
async def start_report(request: Request, job_id: str):
    body = await parse_body(request)
    return await asyncio.to_thread(request.state.services.visibility_jobs.reports.create, job_id, body, request.state.user)


@router.get("/visibility/jobs/{job_id}/reports/{report_id}/pdf")
def report_pdf(request: Request, job_id: str, report_id: str):
    content = request.state.services.visibility_jobs.reports.pdf(job_id, report_id)
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="bao-cao-do-hien-dien-{report_id[:8]}.pdf"'})


@router.post("/visibility/jobs/{job_id}/resume", status_code=202)
async def resume(request: Request, job_id: str):
    body = await parse_body(request)
    return await asyncio.to_thread(request.state.services.visibility_jobs.resume, job_id, body)


@router.post("/visibility/jobs/{job_id}/hidden")
async def hide(request: Request, job_id: str):
    body = await parse_body(request)
    return await asyncio.to_thread(request.state.services.visibility_jobs.set_hidden, job_id, body)
