"""Read-only MCP calls for the newsroom worker using its existing storage."""
import asyncio
from datetime import timedelta
from types import SimpleNamespace

from mcp.shared.memory import create_connected_server_and_client_session

from ..agent.retrieval import retrieve
from backend.contracts.llm_contracts import ProviderError
from .boundary import Boundary, Principal
from .client import GeoToolsClient
from .server import build_server


def newsroom_search(store, newsroom_id, actor, membership):
    def search(sources, query, brand):
        if not actor:
            raise ProviderError("mcp_identity_missing", "Bài viết chưa có tài khoản để tra nguồn qua MCP.")

        def resolve_user():
            grant = membership(actor, newsroom_id)
            return {**grant, "username": actor, "newsroomId": newsroom_id}

        principal = Principal(actor, newsroom_id, "folio-workflow", frozenset({"read"}), "researcher")
        # This snapshot is selected by the worker, never supplied by the MCP client.
        boundary = Boundary(SimpleNamespace(store=store), principal, resolve_user,
                            knowledge_search=lambda text: retrieve(sources, text, brand, top_k=16, max_sources=4))

        async def call():
            async with create_connected_server_and_client_session(
                build_server(boundary), read_timeout_seconds=timedelta(seconds=15)
            ) as session:
                return await GeoToolsClient(session).call("kb_search", query=query)

        result = asyncio.run(call())
        if not result["ok"]:
            raise ProviderError("mcp_kb_search_failed", "MCP từ chối hoặc không thể tra nguồn của tòa soạn.")
        return result["data"], result["requestId"], boundary.run_id

    return search
