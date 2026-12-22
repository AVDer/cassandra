"""Client for the MoM search MCP server (vector_mcp/server.py, the `mom-mcp` compose service)."""
import os
from typing import Any

import httpx2
from mcp import Client

MCP_URL = os.getenv("MCP_URL", "http://localhost:8001/mcp")
# sync_moms embeds every MoM, which takes a while on a local embedding model.
READ_TIMEOUT = 600


class ToolError(Exception):
    """The tool ran but failed, e.g. the embedding model or Qdrant returned an error."""


class McpUnavailable(Exception):
    """The MCP server could not be reached."""


async def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict:
    """Call a tool and return its structured result. Opens one MCP session per call."""
    try:
        async with Client(MCP_URL, read_timeout_seconds=READ_TIMEOUT) as client:
            result = await client.call_tool(name, arguments or {})
    except* (httpx2.TransportError, OSError) as group:
        # The SDK runs the transport in a task group, so connection errors arrive grouped.
        e = group.exceptions[0]
        raise McpUnavailable(f"{type(e).__name__}: {e}") from e
    if result.is_error:
        raise ToolError(" ".join(c.text for c in result.content if getattr(c, "text", None)) or "unknown error")
    return result.structured_content or {}
