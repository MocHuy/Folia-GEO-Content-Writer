import asyncio
from fastapi import APIRouter, Request
from ..errors import ApiError
from .dependencies import parse_body

router = APIRouter(prefix="/api", tags=["publications"])


@router.get("/wordpress/publication-config")
async def publication_config(request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    wordpress = getattr(request.state, "services", request.app.state).wordpress
    try:
        target = n5.posts.target()
        error = None
    except ApiError as issue:
        target, error = None, issue.message
    return {
        "site": target,
        "ready": target is not None,
        "error": error,
        "allowFixturePublish": wordpress.config.allow_fixture_publish,
        "embedJsonld": wordpress.config.embed_jsonld,
        "editorThreshold": 80,
        "humanConfirmation": ["publish", "update", "delete", "slug"],
    }


@router.get("/publication-jobs/{job_id}")
async def get_publication_job(job_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"publication-jobs/{job_id}", "GET", {}, user)


@router.post("/publication-jobs/{job_id}/{action}")
async def publication_job_action(job_id: str, action: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"publication-jobs/{job_id}/{action}", "POST", body, user)


@router.get("/articles/{article_id}/revisions")
async def list_article_revisions(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/revisions", "GET", {}, user)


@router.get("/articles/{article_id}/revisions/{revision_id}")
async def get_article_revision(article_id: str, revision_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/revisions/{revision_id}", "GET", {}, user)


@router.get("/articles/{article_id}/structure")
async def get_article_structure(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/structure", "GET", {}, user)


@router.post("/articles/{article_id}/structure")
async def update_article_structure(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/structure", "POST", body, user)


@router.get("/articles/{article_id}/schema")
async def get_article_schema(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/schema", "GET", {}, user)


@router.post("/articles/{article_id}/schema")
async def generate_article_schema(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/schema", "POST", body, user)


@router.get("/articles/{article_id}/submission")
async def get_article_submission(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/submission", "GET", {}, user)


@router.post("/articles/{article_id}/submit")
async def submit_article(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/submit", "POST", body, user)


@router.post("/articles/{article_id}/withdraw")
async def withdraw_article(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/withdraw", "POST", body, user)


@router.post("/articles/{article_id}/decide")
async def decide_article(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/decide", "POST", body, user)


@router.get("/articles/{article_id}/publication-state")
async def get_article_publication_state(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/publication-state", "GET", {}, user)


@router.get("/articles/{article_id}/publication-options")
async def wordpress_options(article_id: str, request: Request, image_id: str | None = None, page: int = 1):
    if not 1 <= page <= 100:
        raise ApiError(400, 'Trang chuyên mục/thẻ không hợp lệ.')
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.wordpress_options, article_id, user, image_id=image_id, page=page)


@router.get("/articles/{article_id}/publication")
async def get_article_publications(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/publication", "GET", {}, user)


@router.post("/articles/{article_id}/publication")
async def create_article_publication(article_id: str, request: Request):
    body = await parse_body(request)
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/publication", "POST", body, user)


@router.get("/articles/{article_id}/audit")
async def get_article_audit(article_id: str, request: Request):
    n5 = getattr(request.state, "services", request.app.state).n5
    user = getattr(request.state, "user", None)
    return await asyncio.to_thread(n5.dispatch, f"articles/{article_id}/audit", "GET", {}, user)
