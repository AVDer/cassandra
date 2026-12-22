"""MCP server for semantic search over MoMs stored in Qdrant.

Tools:
    search_moms  find the MoMs closest in meaning to a query (optionally within one account)
    sync_moms    re-index every MoM from the SQLite DB into Qdrant

Runs over Streamable HTTP at http://<MCP_HOST>:<MCP_PORT>/mcp. From the repo root:
    .venv/Scripts/python -m vector_mcp.server
In docker compose it is the `mom-mcp` service.
"""
import os
import sys
from pathlib import Path

import anyio
import openai
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

sys.path.append(str(Path(__file__).resolve().parent.parent))
from manager.db_manager import DbManager  # noqa: E402
from manager.vector_store import VectorStore  # noqa: E402

MAX_LIMIT = 20

vector_store = VectorStore()
db = DbManager()

server = MCPServer(
    name="cassandra-moms",
    instructions=(
        "Search sales meeting minutes (MoMs). Each MoM belongs to one customer account and has a "
        "title, a meeting date, the minutes text and action items. Use search_moms to find MoMs "
        "by meaning; call sync_moms first if search finds nothing or MoMs were added recently."
    ),
)


class SearchHit(BaseModel):
    note_id: int = Field(description="Id of the MoM in the database")
    score: float = Field(description="Cosine similarity to the query, higher is closer")
    account: str
    title: str
    meeting_date: str = Field(description="ISO date of the meeting")
    chunk: str = Field(description="The part of the MoM (text and action items) that matches best")
    chunk_count: int = Field(description="Number of parts the MoM was split into; 1 means `chunk` is the whole MoM")


class SearchResult(BaseModel):
    hits: list[SearchHit] = Field(description="At most one hit per MoM, best first")


class SyncResult(BaseModel):
    moms: int = Field(description="Number of MoMs indexed")
    chunks: int = Field(description="Number of chunks stored in Qdrant")


def _backend_error(e: Exception) -> ToolError:
    if isinstance(e, openai.OpenAIError):
        return ToolError(f"Embedding request failed: {e}")
    return ToolError(f"Qdrant request failed: {e}")


BACKEND_ERRORS = (openai.OpenAIError, UnexpectedResponse, ResponseHandlingException)


@server.tool()
async def search_moms(query: str, account: str | None = None, limit: int = 5) -> SearchResult:
    """Find the meeting minutes closest in meaning to `query`, best first.

    Args:
        query: What to look for, in natural language, e.g. "firmware problems with the head unit".
        account: Only search MoMs of this customer account (exact name, e.g. "Saturn"). Omit to search all.
        limit: Maximum number of MoMs to return (1-20).
    """
    query = query.strip()
    if not query:
        raise ToolError("Search query is empty")
    limit = max(1, min(limit, MAX_LIMIT))
    try:
        points = await anyio.to_thread.run_sync(
            lambda: vector_store.search(query, limit=limit, account=account or None)
        )
    except BACKEND_ERRORS as e:
        raise _backend_error(e) from e
    return SearchResult(hits=[
        SearchHit(
            note_id=p.payload["note_id"],
            score=p.score,
            account=p.payload["account"],
            title=p.payload["title"],
            meeting_date=p.payload["meeting_date"],
            chunk=p.payload["text"],
            chunk_count=p.payload["chunk_count"],
        )
        for p in points
    ])


@server.tool()
async def sync_moms() -> SyncResult:
    """Re-index all saved MoMs from the database into the search index.

    Replaces the indexed chunks of every MoM and drops MoMs that were deleted. Embeds every MoM,
    so it can take a while.
    """
    try:
        result = await anyio.to_thread.run_sync(lambda: vector_store.sync(db.list_moms()))
    except BACKEND_ERRORS as e:
        raise _backend_error(e) from e
    return SyncResult(**result)


def main():
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8001"))
    # Only these Host headers are accepted, which blocks DNS rebinding from a browser.
    # Inside compose, other containers reach the server as mom-mcp.
    security = TransportSecuritySettings(
        allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*", "mom-mcp:*"],
        allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*", "http://0.0.0.0:*"],
    )
    server.run("streamable-http", host=host, port=port, transport_security=security)


if __name__ == "__main__":
    main()
