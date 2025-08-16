"""
Paper Analysis Agent

Handles LLM-based analysis of papers and supports multi-turn discussions.
Uses the background_analysis.md prompt for structured intellectual genealogy analysis.
"""

from typing import Union

from google.adk.agents.llm_agent import LlmAgent
from google.adk.models import LiteLlm

from ..tools import (
    save_analysis_tool,
    read_file_tool,
    list_directory_tool,
    search_directory_tool,
)
from ..prompts import ANALYSIS_AGENT_INSTRUCTION

def create_analysis_agent(
    model: Union[str, LiteLlm] = "gemini-2.5-flash"
) -> LlmAgent:
    return LlmAgent(
        name="paper_analysis_agent",
        model=model,
        instruction=ANALYSIS_AGENT_INSTRUCTION,
        tools=[
            save_analysis_tool,
            read_file_tool,
            list_directory_tool,
            search_directory_tool,
        ],
    )
