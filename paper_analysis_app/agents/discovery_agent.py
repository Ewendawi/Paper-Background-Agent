"""
Paper Discovery Agent

Handles paper search and download operations using academic APIs.
"""

from typing import Union

from google.adk.agents.llm_agent import LlmAgent
from google.adk.models import LiteLlm

from ..tools import (
    import_paper_tool,
    import_url_tool,
    import_artifact_tool,
    search_online_tool,
    smart_search_tool,
    list_library_tool,
    search_local_tool,
)
from ..prompts import DISCOVERY_AGENT_INSTRUCTION


def create_discovery_agent(
    model: Union[str, LiteLlm] = "gemini-2.5-flash"
) -> LlmAgent:
    """Create the Paper Discovery Agent.

    Args:
        model: The model to use - can be a string (for Gemini) or LiteLlm wrapper
               (for other providers like OpenAI, Anthropic, Ollama, etc.)

    Returns:
        Configured LlmAgent for paper discovery
    """
    return LlmAgent(
        name="paper_discovery_agent",
        model=model,
        instruction=DISCOVERY_AGENT_INSTRUCTION,
        tools=[
            import_paper_tool,
            import_url_tool,
            import_artifact_tool,
            search_online_tool,
            smart_search_tool,
            list_library_tool,
            search_local_tool,
        ],
    )
