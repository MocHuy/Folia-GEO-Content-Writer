"""A separate SDK client process exercising the offline stdio server."""
import asyncio
import json
import sys

from .client import connect


async def run():
    async with connect(sys.executable, ["-m", "backend.mcp_gateway", "--demo", "--scope", "read"]) as client:
        tools = await client.session.list_tools()
        resources = await client.session.list_resources()
        brand = await client.read(str(resources.resources[0].uri))
        # Without articleId kb_search reads only shared brand material (c7cf8a2, 05/12/2026);
        # the fixture's sources belong to article a1, so the demo searches that article.
        search = await client.call("kb_search", query="trà", articleId="a1")
        blocked = await client.call("wp_create_draft", articleId="a1", revisionId="old", requestId="demo-denied")
        return {"label": "Offline fixtures over actual MCP stdio; not model/CMS acceptance",
                "tools": [t.name for t in tools.tools], "resources": [str(r.uri) for r in resources.resources],
                "brand": brand, "readScopeDraftBlocked": not blocked["ok"] and blocked.get("error", {}).get("code") == "forbidden",
                "searchSucceeded": search["ok"] and bool(search["data"]["chunks"])}


def main():
    report = asyncio.run(run())
    assert report["searchSucceeded"] and report["readScopeDraftBlocked"]
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
