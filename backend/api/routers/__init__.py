from fastapi import APIRouter
from ..errors import ApiError
from .system import router as system_router
from .sources import router as sources_router
from .visibility import router as visibility_router
from .brand import router as brand_router
from .prompts import router as prompts_router
from .publications import router as publications_router
from .articles import router as articles_router
from .admin import router as admin_router
from .content_calendar import router as calendar_router
from .operations import router as operations_router

fallback_router = APIRouter(prefix="/api")


@fallback_router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def fallback_catchall(path: str):
    raise ApiError(404, "Không tìm thấy đường dẫn.")


def register_domain_routers(app):
    app.include_router(system_router)
    app.include_router(sources_router)
    app.include_router(visibility_router)
    app.include_router(brand_router)
    app.include_router(prompts_router)
    app.include_router(publications_router)
    app.include_router(articles_router)
    app.include_router(admin_router)
    app.include_router(calendar_router)
    app.include_router(operations_router)
    app.include_router(fallback_router)
