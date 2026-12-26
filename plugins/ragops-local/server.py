"""Local MCP server for the ragops-local plugin. Runs over stdio and makes no network calls."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "server"))

from ragops.mcp_app.server import run  # noqa: E402

if __name__ == "__main__":
    run("stdio")
