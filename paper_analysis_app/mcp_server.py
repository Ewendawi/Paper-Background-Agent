"""MCP stdio server for paper_analysis_app.

Exposes:
- paper_bg_chat: session-aware conversational interface to the orchestrator
- paper_bg_combine_extraction_analysis: wraps combine_extraction_analysis_tool
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import Optional

from mcp.server.fastmcp import FastMCP 
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

from paper_analysis_app._paths import project_path
from paper_analysis_app.agent import create_paper_analysis_session, chat, get_runner
from paper_analysis_app.tools.extraction import combine_extraction_analysis_tool

logger = logging.getLogger(__name__)

mcp = FastMCP("paper_bg_mcp")


class _ToolContextShim:
    """Minimal ToolContext compatible object (tools only require .state)."""

    def __init__(self, state: Optional[dict] = None):
        self._state = state or {}

    @property
    def state(self) -> dict:
        return self._state


@dataclass(frozen=True)
class _ChatSession:
    runner: object
    user_id: str
    adk_session_id: str
    provider: Optional[str]
    model: Optional[str]


_MCP_USER_ID = "mcp_user"
_sessions: dict[str, _ChatSession] = {}


async def _get_or_create_chat_session(
    session_id: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> _ChatSession:

    if session_id is not None:
        existing = _sessions.get(session_id)
        if existing is not None:
            # If the caller tries to change model/provider for an existing in-memory session,
            # force them to pick a new session_id to avoid confusing behavior.
            if (provider and provider != existing.provider) or (model and model != existing.model):
                raise ValueError(
                    f"Session '{session_id}' already exists with provider={existing.provider!r}, "
                    f"model={existing.model!r}. Use a new session_id to change provider/model."
                )
            return existing

    runner = get_runner(provider=provider, model=model, enable_debug_plugin=False)
    runner, session = await create_paper_analysis_session(
        user_id=_MCP_USER_ID,
        provider=provider,
        model=model,
        runner=runner,
    )

    adk_session_id = getattr(session, "id", None) or getattr(session, "session_id", None)
    if not adk_session_id:
        raise RuntimeError("Failed to create ADK session (missing session id).")

    created = _ChatSession(
        runner=runner,
        user_id=_MCP_USER_ID,
        adk_session_id=adk_session_id,
        provider=provider,
        model=model,
    )
    _sessions[adk_session_id] = created
    return created


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request):
    return JSONResponse({"status": "healthy", "service": "paper-bg-mcp-server"})

@mcp.tool(
    name="paper_bg_chat",
    annotations=ToolAnnotations(
        title="Paper BG Chat",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=True,
    )
)
async def paper_bg_chat(
    message: str,
    session_id: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> dict[str, str]:
    """Chat with the paper analysis orchestrator (session-aware).

    Args:
        message: User message to send to the orchestrator
        session_id: In-memory MCP session key. If not provided, a new session is created.
        provider: Optional model provider override (applies only when creating a new session_id)
        model: Optional model override (applies only when creating a new session_id)
    Returns:
        session_id: The MCP session ID to use for subsequent calls
        response: The orchestrator's response to the message
    """
    try:
        logger.info("paper_bg_chat called with session_id=%r", session_id)
        sess = await _get_or_create_chat_session(session_id, provider, model)
        res = await chat(sess.runner, sess.user_id, sess.adk_session_id, message)
        return {"session_id": sess.adk_session_id, "response": res}
    except Exception as e:
        logger.exception("paper_bg_chat failed")
        return {"session_id": session_id or "", "response": f"Error: {e}"}


@mcp.tool(
    name="paper_bg_combine_extraction_analysis",
    annotations=ToolAnnotations(
        title="Combine Extraction + Analysis Prompt",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
)
def paper_bg_combine_extraction_analysis(filename: str) -> str:
    """Return a single markdown bundle: analysis framework + extracted paper content."""
    try:
        ctx = _ToolContextShim(
            state={
                "output_directory": str(project_path("data", "extractions")),
            }
        )
        return combine_extraction_analysis_tool(ctx, filename)
    except Exception as e:
        logger.exception("paper_bg_combine_extraction_analysis failed")
        return f"Error: {e}"


def run_server(
    transport: str = "stdio",
    *,
    host: str = "127.0.0.1",
    port: int = 8071,
) -> None:
    """Run the MCP server.

    Supported transports:
    - stdio (default): client spawns subprocess and talks over stdin/stdout
    - streamable-http: long-lived server clients connect to over HTTP
    """
    if transport not in {"stdio", "streamable-http"}:
        raise ValueError("transport must be 'stdio' or 'streamable-http'.")

    # Ensure logs never go to stdout (stdio transport uses stdout for protocol).
    if not logging.getLogger().handlers:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO)

    if transport == "streamable-http":
        # Local-only by default.
        mcp.settings.host = host
        mcp.settings.port = port

    # FastMCP.run() manages its own event loop via anyio.run().
    mcp.run(transport=transport)


__all__ = ["mcp", "run_server"]
