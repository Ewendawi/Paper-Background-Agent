"""A2A server wrapper for paper_analysis_app.

This exposes the existing ADK-based chat/orchestrator via the A2A protocol using
the /a2aproject/a2a-python SDK (imported as `a2a`).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from paper_analysis_app.agent import create_paper_analysis_session, chat, get_runner

logger = logging.getLogger(__name__)


def _extract_text_from_a2a_message(message: object) -> str:
    """Best-effort extraction of user text from an A2A Message.

    We keep this defensive because Part/Message unions can vary between SDK
    versions; for now we only support text parts.
    """
    if message is None:
        return ""

    parts = getattr(message, "parts", None) or []
    texts: list[str] = []
    for part in parts:
        root = getattr(part, "root", None)
        if root is None:
            continue
        text = getattr(root, "text", None)
        if isinstance(text, str) and text:
            texts.append(text)

    return "\n".join(texts).strip()


@dataclass(frozen=True)
class _ChatSession:
    runner: object
    user_id: str
    adk_session_id: str
    provider: Optional[str]
    model: Optional[str]


class PaperBgA2AExecutor:
    """A2A AgentExecutor implementation that routes requests to the ADK orchestrator."""

    def __init__(
        self,
        *,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        user_id: str = "a2a_user",
    ) -> None:
        self._provider = provider
        self._model = model
        self._user_id = user_id
        self._sessions: dict[str, _ChatSession] = {}

    async def _get_or_create_session(self, context_id: str) -> _ChatSession:
        existing = self._sessions.get(context_id)
        if existing is not None:
            return existing

        runner = get_runner(provider=self._provider, model=self._model, enable_debug_plugin=False)
        runner, session = await create_paper_analysis_session(
            user_id=self._user_id,
            provider=self._provider,
            model=self._model,
            runner=runner,
        )
        adk_session_id = getattr(session, "id", None) or getattr(session, "session_id", None)
        if not adk_session_id:
            raise RuntimeError("Failed to create ADK session (missing session id).")

        created = _ChatSession(
            runner=runner,
            user_id=self._user_id,
            adk_session_id=adk_session_id,
            provider=self._provider,
            model=self._model,
        )
        self._sessions[context_id] = created
        return created

    async def execute(self, context: object, event_queue: object) -> None:
        """Handle a message/task and stream status via the A2A EventQueue.

        Signature matches `a2a.server.agent_execution.AgentExecutor.execute()`.
        """
        # Lazy imports so the rest of the project can run without A2A installed.
        from a2a.server.tasks import TaskUpdater
        from a2a.utils import new_agent_text_message, new_task

        context_id = getattr(context, "context_id", None) or "default"
        message = getattr(context, "message", None)
        task = getattr(context, "task", None)

        if task is None and message is not None:
            task = new_task(request=message)

        if task is None:
            raise ValueError("A2A RequestContext missing task/message.")

        updater = TaskUpdater(event_queue, task)

        try:
            user_text = _extract_text_from_a2a_message(message)
            if not user_text:
                response_text = "No text message provided."
            else:
                sess = await self._get_or_create_session(context_id)
                response_text = await chat(
                    sess.runner,
                    sess.user_id,
                    sess.adk_session_id,
                    user_text,
                )

            response_message = new_agent_text_message(response_text, context_id, task.id)
            await updater.complete(response_message)
        except Exception as e:
            logger.exception("A2A execute failed")
            response_message = new_agent_text_message(f"Error: {e}", context_id, task.id)
            await updater.failed(response_message)

    async def cancel(self, context: object, event_queue: object) -> None:
        from a2a.server.tasks import TaskUpdater

        task = getattr(context, "task", None)
        if not task:
            return
        updater = TaskUpdater(event_queue, task)
        await updater.cancel()


def _create_agent_card(*, base_url: str) -> object:
    from a2a.types import AgentCapabilities, AgentCard, AgentSkill

    return AgentCard(
        name="paper-bg-agent",
        description="Paper analysis agent (import/search/extract/analyze academic papers).",
        url=base_url,
        version="0.1.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        capabilities=AgentCapabilities(
            streaming=False,
            push_notifications=False,
        ),
        skills=[
            AgentSkill(
                id="paper.discovery",
                name="Discover papers",
                description="Search and import papers into the local library.",
                tags=["search", "import", "discovery"],
                examples=["Find papers on diffusion models and import the best one."],
            ),
            AgentSkill(
                id="paper.extraction",
                name="Extract content",
                description="Extract sections (intro/related work) from a paper PDF.",
                tags=["extract", "content", "pdf"],
                examples=["Extract Introduction and Related Work for the active paper."],
            ),
            AgentSkill(
                id="paper.analysis",
                name="Analyze paper",
                description="Analyze a paper and explain motivations, gaps, and context.",
                tags=["analyze", "summary", "research"],
                examples=["Analyze this paper and summarize its contributions."],
            ),
        ],
    )


def build_fastapi_app(
    *,
    host: str,
    port: int,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    mount_path: str = "/a2a/v1",
):
    """Return a FastAPI app that serves the A2A protocol endpoints."""
    from fastapi import FastAPI

    from a2a.server.agent_execution import AgentExecutor
    from a2a.server.apps import A2AFastAPIApplication
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.server.tasks import InMemoryTaskStore

    base_url = f"http://{host}:{port}{mount_path}"
    agent_card = _create_agent_card(base_url=base_url)

    task_store = InMemoryTaskStore()

    # Ensure we use the framework’s AgentExecutor base class.
    class _Executor(AgentExecutor):
        def __init__(self) -> None:
            super().__init__()
            self._impl = PaperBgA2AExecutor(provider=provider, model=model)

        async def execute(self, context, event_queue) -> None:
            await self._impl.execute(context, event_queue)

        async def cancel(self, context, event_queue) -> None:
            await self._impl.cancel(context, event_queue)

    executor = _Executor()
    handler = DefaultRequestHandler(executor, task_store)

    # Build the protocol app, then mount under the requested base path.
    inner_app = A2AFastAPIApplication(agent_card, handler).build()
    outer_app = FastAPI()
    outer_app.mount(mount_path, inner_app)
    # Expose helpful handles for testing/introspection.
    outer_app.state.a2a_agent_card = agent_card
    outer_app.state.a2a_executor = executor
    return outer_app


def run_a2a_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8072,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> None:
    """Run an A2A server (FastAPI + uvicorn)."""
    import uvicorn

    app = build_fastapi_app(host=host, port=port, provider=provider, model=model)
    uvicorn.run(app, host=host, port=port)


__all__ = [
    "run_a2a_server",
    "build_fastapi_app",
    "PaperBgA2AExecutor",
]
