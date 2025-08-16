from __future__ import annotations

import logging
import os
from typing import Optional

from paper_analysis_app._paths import project_path

# Some environments set SSLKEYLOGFILE to a path that isn't writable inside sandboxed
# executions, which can crash aiohttp/ssl context initialization during imports.
_ssl_keylog = os.getenv("SSLKEYLOGFILE")
if _ssl_keylog:
    try:
        keylog_path = project_path("data", "sslkeylog.log")
        keylog_path.parent.mkdir(parents=True, exist_ok=True)
        os.environ["SSLKEYLOGFILE"] = str(keylog_path)
    except Exception:
        os.environ.pop("SSLKEYLOGFILE", None)

from google.adk.apps import App
from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.adk.models.llm_request import LlmRequest
from google.adk.runners import InMemoryRunner
from google.genai import types

from paper_analysis_app.orchestrator import PaperAnalysisOrchestrator
from paper_analysis_app.llm_config import get_model

logger = logging.getLogger(__name__)

_orchestrator_cache: dict[tuple[str, Optional[str]], PaperAnalysisOrchestrator] = {}
_app_cache: dict[tuple[str, Optional[str]], App] = {}
_runner_cache: dict[tuple[str, Optional[str]], InMemoryRunner] = {}

class CountInvocationPlugin(BasePlugin):
  """A custom plugin that counts agent and tool invocations."""

  def __init__(self) -> None:
    """Initialize the plugin with counters."""
    super().__init__(name='count_invocation')
    self.agent_count: int = 0
    self.tool_count: int = 0
    self.llm_request_count: int = 0

  async def before_agent_callback(self, *, agent: BaseAgent, callback_context: CallbackContext) -> None:
    """Count agent runs."""
    self.agent_count += 1
    # Never print to stdout (breaks MCP stdio). Logging goes to stderr by default.
    logger.info("[Plugin] Agent run count: %s", self.agent_count)

  async def before_model_callback(self, *, callback_context: CallbackContext, llm_request: LlmRequest) -> None:
    """Count LLM requests."""
    self.llm_request_count += 1
    logger.info("[Plugin] LLM request count: %s", self.llm_request_count)


def get_orchestrator(provider: Optional[str] = None, model: Optional[str] = None,) -> PaperAnalysisOrchestrator:
    key = (provider, model)
    cached = _orchestrator_cache.get(key)
    if cached is not None:
        return cached

    model_config = get_model(provider, model)
    orchestrator = PaperAnalysisOrchestrator(model=model_config)
    _orchestrator_cache[key] = orchestrator
    return orchestrator

def get_app(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    root_agent: Optional[BaseAgent] = None,
    enable_debug_plugin: bool = True,
) -> App:
    key = (provider, model)
    cached = _app_cache.get(key)
    if cached is not None:
        return cached

    root_agent = root_agent or get_orchestrator(provider=provider, model=model)
    plugins = [SaveFilesAsArtifactsPlugin()]
    if enable_debug_plugin:
        plugins.insert(0, CountInvocationPlugin())

    app = App(
        name="paper_analysis_app",
        root_agent=root_agent,
        plugins=plugins,
    )
    _app_cache[key] = app
    return app

def get_runner(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    *,
    enable_debug_plugin: bool = True,
) -> InMemoryRunner:
    key = (provider, model)
    cached = _runner_cache.get(key)
    if cached is not None:
        return cached

    app = get_app(provider=provider, model=model, enable_debug_plugin=enable_debug_plugin)
    runner = InMemoryRunner(app=app)
    _runner_cache[key] = runner
    return runner


async def create_paper_analysis_session(
    user_id: str = "default_user",
    provider: Optional[str] = None,
    model: Optional[str] = None,
    runner: Optional[InMemoryRunner] = None,
) -> tuple[InMemoryRunner, object]:
    runner = get_runner(provider=provider, model=model) if runner is None else runner
    app = get_app(provider=provider, model=model)

    session = await runner.session_service.create_session(
        app_name=app.name, user_id=user_id
    )

    return runner, session


async def chat(
    runner: InMemoryRunner,
    user_id: str,
    session_id: str,
    message: str,
) -> str:
    # Run the agent using the async iterator API
    response_parts = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=types.UserContent(parts=[types.Part(text=message)])
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    response_parts.append(part.text)

    return ''.join(response_parts) if response_parts else "No response generated."


# for build-in runtime 
root_agent = get_orchestrator(
    provider=None,
    model=None,
)
