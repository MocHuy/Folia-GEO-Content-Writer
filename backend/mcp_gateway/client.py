"""Reusable MCP client adapter for agent owners; no direct business-function calls."""
import json
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class GeoToolsClient:
    def __init__(self, session):
        self.session = session

    async def call(self, tool, **arguments):
        result = await self.session.call_tool(tool, arguments)
        value = result.structuredContent
        if value is None:
            try:
                value = json.loads(result.content[0].text)
            except (ValueError, IndexError, AttributeError):
                return {"ok": False, "requestId": "client", "data": None, "error": {"code": "protocol_error"}}
        return value

    async def read(self, uri):
        result = await self.session.read_resource(uri)
        return json.loads(result.contents[0].text)


@asynccontextmanager
async def connect(command, args, cwd=None):
    params = StdioServerParameters(command=command, args=args, cwd=cwd)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield GeoToolsClient(session)
