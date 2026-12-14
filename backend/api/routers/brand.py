import asyncio
import json
from datetime import datetime, timezone
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..errors import ApiError
from ...domains.brand.prompt_generation import PromptGenerationError, generate_prompts
from backend.domains.newsroom.service import suggest_prompt_set_name
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["brand"])


@router.put("/brand")
async def update_brand(request: Request):
    body = await parse_body(request)
    api_handlers = getattr(request.state, "services", request.app.state).api_handlers
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(api_handlers.dispatch, "brand", "PUT", body, user)


@router.get("/brand/schema-profile")
async def get_schema_profile(request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, "brand/schema-profile", "GET", {}, user)


@router.put("/brand/schema-profile")
async def update_schema_profile(request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, "brand/schema-profile", "PUT", body, user)


@router.get("/brand-profiles")
async def list_brand_profiles(request: Request):
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, "brand-profiles", "GET", {}, user)


@router.post("/brand-profiles")
async def create_brand_profile(request: Request):
    body = await parse_body(request)
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, "brand-profiles", "POST", body, user)


@router.post("/brand-profiles/analyze")
async def analyze_brand_profile(request: Request):
    body = await parse_body(request)
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, "brand-profiles/analyze", "POST", body, user)


@router.api_route("/brand-profiles/from-workspace", methods=["GET", "POST"])
async def newsroom_brand_profile(request: Request):
    profiles = getattr(request.state, "services", request.app.state).brand_profiles
    body = await parse_body(request) if request.method == "POST" else {}
    return await asyncio.to_thread(profiles.dispatch, "brand-profiles/from-workspace",
                                  request.method, body, getattr(request.state, "user", None))


@router.get("/brand-profiles/{profile_id}/versions")
async def list_brand_profile_versions(profile_id: str, request: Request):
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, f"brand-profiles/{profile_id}/versions", "GET", {}, user)


@router.get("/brand-profiles/{profile_id}/versions/{version}")
async def get_brand_profile_version(profile_id: str, version: int, request: Request):
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, f"brand-profiles/{profile_id}/versions/{version}", "GET", {}, user)


@router.get("/brand-profiles/{profile_id}/versions/{version}/preview")
async def preview_brand_profile_version(profile_id: str, version: int, request: Request):
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, f"brand-profiles/{profile_id}/versions/{version}/preview", "GET", {}, user)


@router.post("/brand-profiles/{profile_id}/versions/{version}/prompts")
async def generate_brand_prompts(profile_id: str, version: int, request: Request):
    services = getattr(request.state, "services", request.app.state)
    user = getattr(request.state, "user", None)
    services.brand_profiles.admin(user)
    body = await parse_body(request)
    if set(body) != {"topics"}:
        raise ApiError(400, "Chỉ nhận danh sách chủ đề cho phiên bản hồ sơ đã lưu.")
    record = await asyncio.to_thread(services.brand_profiles.dispatch,
                                     f"brand-profiles/{profile_id}/versions/{version}", "GET", {}, user)
    try:
        # Same path as the UC01 acceptance trial: plan, intent review and quality review.
        result = await asyncio.to_thread(generate_prompts, record["profile"], body["topics"], services.ai_client,
                                         plan_with_model=True, review_quality=True)
    except PromptGenerationError as error:
        status = 503 if error.code == "client_unavailable" else 502 if error.attempts else 400
        failure = error.as_dict()
        save_plan(getattr(request.app.state, "b03_plan_dir", None), profile_id, version, body["topics"], failure)
        return JSONResponse(failure, status_code=status)
    save_plan(getattr(request.app.state, "b03_plan_dir", None), profile_id, version, body["topics"], result)
    brand_name = ((record["profile"].get("attributes") or {}).get("name") or "") if isinstance(record.get("profile"), dict) else ""
    set_name = await asyncio.to_thread(suggest_prompt_set_name, body["topics"], brand_name, services.ai_client)
    return {**result, "suggestedSetName": set_name}


@router.post("/brand-profiles/{profile_id}/versions/{version}/prompt-jobs", status_code=202)
async def start_prompt_job(profile_id: str, version: int, request: Request):
    """Generate, save and dedup on the server; the page only follows the job."""
    services = getattr(request.state, "services", request.app.state)
    user = getattr(request.state, "user", None)
    job = await asyncio.to_thread(services.prompt_jobs.start, profile_id, version, await parse_body(request), user)
    return {"job": job}


@router.get("/prompt-jobs/latest")
async def latest_prompt_job(request: Request):
    services = getattr(request.state, "services", request.app.state)
    return {"job": await asyncio.to_thread(services.prompt_jobs.latest)}


def save_plan(directory, profile_id, version, topics, result):
    """Local copy of the B03 plan beside the workspace file; a failed write never fails the request.
    A failed planning run keeps its last rejected plan and the issues of every attempt."""
    report = result.get("report") if isinstance(result, dict) else None
    plan = report.get("diversity_plan") if isinstance(report, dict) else None
    failed = (result.get("planning") or {}).get("rejected_plan") if isinstance(result, dict) else None
    if directory is None or not (plan or failed):
        return None
    stamp = datetime.now(timezone.utc)
    prompts = (result.get("prompt_set") or result.get("candidate_prompt_set") or {}).get("prompts", [])
    record = dict(saved_at=stamp.isoformat(), profile_id=profile_id, version=version, topics=topics,
                  origin=result.get("origin"), plan=plan or failed,
                  prompts=[{k: row.get(k) for k in ("id", "text", "intent", "topic", "persona")} for row in prompts])
    if failed:
        record.update(status="planning_failed", error=result.get("error"), trace=result.get("trace"))
    elif result.get("error"):
        record.update(status="generation_failed", error=result.get("error"), trace=result.get("trace"),
                      quality_review=(report or {}).get("quality_review"))
    else:
        record["warnings"] = (result.get("planning") or {}).get("warnings", [])
    try:
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{stamp.strftime('%Y%m%dT%H%M%S%fZ')}-{profile_id}-v{version}.json"
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return target
    except OSError:
        return None


@router.post("/brand-profiles/{profile_id}/versions/{version}/website")
async def enrich_brand_from_website(profile_id: str, version: int, request: Request):
    services = getattr(request.state, "services", request.app.state)
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(services.brand_profiles.website, profile_id, version,
                                   await parse_body(request), user)


@router.post("/brand-profiles/{profile_id}/versions/{version}/edit")
async def edit_brand_profile_version(profile_id: str, version: int, request: Request):
    profiles = getattr(request.state, "services", request.app.state).brand_profiles
    return await asyncio.to_thread(profiles.dispatch, f"brand-profiles/{profile_id}/versions/{version}/edit",
                                   "POST", await parse_body(request), getattr(request.state, "user", None))


@router.post("/brand-profiles/{profile_id}/versions/{version}/activate")
async def activate_brand_profile_version(profile_id: str, version: int, request: Request):
    body = await parse_body(request)
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, f"brand-profiles/{profile_id}/versions/{version}/activate", "POST", body, user)
