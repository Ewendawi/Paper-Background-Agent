"""
Paper Extraction Agent

Handles content extraction from papers including sections and reference introductions.
"""

from typing import Union

from google.adk.agents.llm_agent import LlmAgent
from google.adk.models import LiteLlm

from ..tools import (
    extract_paper_content_tool,
    get_paper_metadata_tool,
    list_directory_tool,
    search_directory_tool,
    read_file_tool,
)
from ..prompts import EXTRACTION_AGENT_INSTRUCTION


def create_extraction_agent(
    model: Union[str, LiteLlm] = "gemini-2.5-flash"
) -> LlmAgent:
    """Create the Paper Extraction Agent.

    Args:
        model: The model to use - can be a string (for Gemini) or LiteLlm wrapper
               (for other providers like OpenAI, Anthropic, Ollama, etc.)

    Returns:
        Configured LlmAgent for paper extraction
    """
    return LlmAgent(
        name="paper_extraction_agent",
        model=model,
        instruction=EXTRACTION_AGENT_INSTRUCTION,
        tools=[
            extract_paper_content_tool,
            get_paper_metadata_tool,
            list_directory_tool,
            search_directory_tool,
            read_file_tool,
        ],
    )