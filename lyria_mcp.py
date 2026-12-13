"""Root entrypoint shim for the Google Lyria & Godot 4 MCP stdio server."""

from __future__ import annotations

from ai_audio_pipeline.mcp_server import MCP_TOOL_NAMES, create_mcp_server, main

__all__ = ["MCP_TOOL_NAMES", "create_mcp_server", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
