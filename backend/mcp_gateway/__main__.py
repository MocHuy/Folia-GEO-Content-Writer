"""Run a local MCP server over stdio. Stdout is reserved for protocol messages."""
import argparse
import asyncio
import sys
import tempfile
from pathlib import Path

from .runtime import demo_boundary, from_config
from .server import serve


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", help="Trusted host grant JSON; keep in ignored .local")
    source.add_argument("--demo", action="store_true", help="Offline fixtures and MockTransport only")
    parser.add_argument("--scope", choices=("read", "research", "cms_draft"), default="read", help="Demo only")
    parser.add_argument("--agent", choices=("assistant", "fact-checker", "editor"), default="assistant", help="Demo only")
    args = parser.parse_args()
    try:
        if args.demo:
            root = Path(".local/mcp-demo")
            root.mkdir(parents=True, exist_ok=True)
            scopes = {"read"} | ({"research"} if args.scope in {"research", "cms_draft"} else set()) | ({"cms_draft"} if args.scope == "cms_draft" else set())
            boundary = demo_boundary(tempfile.mkdtemp(dir=root), frozenset(scopes), args.agent)
            print("Offline fixture MCP server; no real network calls.", file=sys.stderr)
        else:
            boundary = from_config(args.config)
        asyncio.run(serve(boundary))
    except Exception:
        print("MCP server could not start; check host grant, membership and dependencies.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
