import asyncio
from fastapi import APIRouter, Request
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


@router.post("/brand-profiles/{profile_id}/versions/{version}/activate")
async def activate_brand_profile_version(profile_id: str, version: int, request: Request):
    body = await parse_body(request)
    brand_profiles = getattr(request.state, "services", request.app.state).brand_profiles
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(brand_profiles.dispatch, f"brand-profiles/{profile_id}/versions/{version}/activate", "POST", body, user)
