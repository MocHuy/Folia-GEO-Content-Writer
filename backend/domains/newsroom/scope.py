"""Source scope shared by article research and source APIs."""
from backend.api.errors import ApiError

DEFAULT_NEWSROOM = "default"


def newsroom_id(value):
    if not isinstance(value, str) or not value or len(value) > 80 or not all(c.isalnum() or c in "_-" for c in value):
        raise ApiError(400, "Mã tòa soạn không hợp lệ.")
    return value


def source_newsroom(source):
    return source.get("newsroomId") or DEFAULT_NEWSROOM


def scoped_sources(sources, scope):
    return [s for s in sources if source_newsroom(s) == newsroom_id(scope)]


def scoped_source(sources, scope, source_id):
    scope = newsroom_id(scope)
    return next((s for s in scoped_sources(sources, scope) if s["id"] == source_id or s["id"] == f"{scope}:{source_id}"), None)


def assign_source(source, scope):
    scope = newsroom_id(scope)
    item = {**source, "newsroomId": scope}
    if scope != DEFAULT_NEWSROOM and not source['id'].startswith(scope + ':'):
        item["id"] = f"{scope}:{source['id']}"
        item.pop("snapshotId", None)
        item.pop('chunks', None)
        if source.get('chunks') is not None:
            from backend.domains.knowledge.source_retrieval import snapshot
            item.update(snapshot(item))
    return item
