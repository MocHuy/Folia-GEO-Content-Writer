import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..errors import ApiError
from ...domains.brand.prompt_generation import PromptGenerationError, generate_prompts
from ...newsrooms import suggest_prompt_set_name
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
        generated = await asyncio.to_thread(generate_prompts, record["profile"], body["topics"], services.ai_client,
                                            plan_with_model=True, review_quality=True)
        brand_name = ((record["profile"].get("attributes") or {}).get("name") or "") if isinstance(record.get("profile"), dict) else ""
        set_name = await asyncio.to_thread(suggest_prompt_set_name, body["topics"], brand_name, services.ai_client)
        return {**generated, "suggestedSetName": set_name}
    except PromptGenerationError as error:
        status = 503 if error.code == "client_unavailable" else 502 if error.attempts else 400
        return JSONResponse(error.as_dict(), status_code=status)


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
