"""Absolute-path stdio launcher for external MCP clients."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    os.chdir(ROOT)
    from backend.mcp_gateway.__main__ import main
    raise SystemExit(main())
