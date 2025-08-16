"""
Paper Reference Agent - Import references from paper sections.
"""

from typing import Union

from google.adk.agents.llm_agent import LlmAgent
from google.adk.models import LiteLlm

from ..tools import import_references_tool
from ..prompts import REFERENCE_AGENT_INSTRUCTION


def create_reference_agent(
    model: Union[str, LiteLlm] = "gemini-2.5-flash"
) -> LlmAgent:
    """Create the Paper Reference Agent.

    Args:
        model: The model to use - can be a string (for Gemini) or LiteLlm wrapper
               (for other providers like OpenAI, Anthropic, Ollama, etc.)

    Returns:
        Configured LlmAgent for importing references from paper sections
    """
    return LlmAgent(
        name="paper_reference_agent",
        model=model,
        instruction=REFERENCE_AGENT_INSTRUCTION,
        tools=[import_references_tool],
    )
