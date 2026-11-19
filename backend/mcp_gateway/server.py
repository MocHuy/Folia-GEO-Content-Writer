"""Official SDK v1 adapter, using stdio; no runtime startup on import."""
import asyncio
import json

import anyio
import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .boundary import DESCRIPTIONS, OUTPUT_SCHEMAS, SCHEMAS


class AuditedStream:
    """Record protocol metadata only, including initialize/ping and SDK errors."""
    def __init__(self, stream, boundary, direction):
        self.stream, self.boundary, self.direction = stream, boundary, direction

    async def record(self, message):
        root = getattr(getattr(message, "message", None), "root", None)
        known = {"initialize", "ping", "tools/list", "tools/call", "resources/list", "resources/read",
                 "notifications/initialized", "notifications/cancelled", "notifications/progress"}
        method = getattr(root, "method", "response")
        target = method if method in known else "response" if method == "response" else "unknown"
        request_id = getattr(root, "id", "notification")
        outcome = "error" if root is None or isinstance(root, types.JSONRPCError) else "received" if self.direction == "in" else "sent"
        await asyncio.to_thread(self.boundary.audit, "protocol/" + self.direction, target, request_id, outcome)

    async def receive(self):
        message = await self.stream.receive()
        await self.record(message)
        return message

    async def send(self, message):
        await self.record(message)
        await self.stream.send(message)

    async def aclose(self):
        await self.stream.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.aclose()

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return await self.receive()
        except anyio.EndOfStream:
            raise StopAsyncIteration


class AuditedServer(Server):
    def __init__(self, boundary):
        super().__init__("folia-geo-tools")
        self.boundary = boundary

    async def run(self, read_stream, write_stream, *args, **kwargs):
        return await super().run(AuditedStream(read_stream, self.boundary, "in"),
                                 AuditedStream(write_stream, self.boundary, "out"), *args, **kwargs)


def build_server(boundary):
    server = AuditedServer(boundary)

    def request_id():
        return server.request_context.request_id

    @server.list_tools()
    async def tools():
        await asyncio.to_thread(boundary.tools, request_id())
        return [types.Tool(name=name, description=DESCRIPTIONS[name], inputSchema=schema,
                           outputSchema=OUTPUT_SCHEMAS[name]) for name, schema in SCHEMAS.items()]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        result = await asyncio.to_thread(boundary.invoke, name, arguments or {}, request_id())
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
                                    structuredContent=result, isError=not result["ok"])

    @server.list_resources()
    async def resources():
        uris = await asyncio.to_thread(boundary.resources, request_id())
        return [types.Resource(uri=uri, name=uri.rsplit("/", 1)[-1], mimeType="application/json") for uri in uris]

    @server.read_resource()
    async def read(uri):
        from mcp.server.lowlevel.helper_types import ReadResourceContents
        value = await asyncio.to_thread(boundary.resource, str(uri), request_id())
        return [ReadResourceContents(content=json.dumps(value, ensure_ascii=False), mime_type="application/json")]

    return server


async def serve(boundary):
    server = build_server(boundary)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
