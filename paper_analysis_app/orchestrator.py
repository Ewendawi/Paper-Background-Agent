"""
Paper Analysis Orchestrator

A multi-agent system that coordinates paper discovery, extraction, and analysis.
Routes user requests to appropriate specialized agents based on intent and context.
"""

import logging
from typing import Optional, Union

from google.adk.agents.llm_agent import LlmAgent
from google.adk.models import LiteLlm

from .agents import create_discovery_agent, create_extraction_agent, create_analysis_agent, create_reference_agent 
from .llm_config import DEFAULT_MODEL

logger = logging.getLogger(__name__)


# ============================================================================
# Orchestrator Instruction with Routing Logic
# ============================================================================

ORCHESTRATOR_INSTRUCTION = """You are the Paper Analysis Orchestrator, a coordinator for a multi-agent paper analysis system.

Your specialized agents:
1. **PaperDiscoveryAgent** - Handles searching and importing academic papers
   - Use for: "find papers", "search for", "import", "get papers"
   - Keywords: search, find, discover, import, fetch papers

2. **PaperExtractionAgent** - Handles extracting content from papers
   - Use for: "extract content", "get sections", "extract from paper", "extraction"
   - Keywords: extract, sections, content, parse, TEI

3. **PaperAnalysisAgent** - Handles deep analysis and discussion
   - Use for: "analyze", "what did you find", "explain", "discuss"
   - Keywords: analyze, analysis, discuss, explain, gaps, paradigms, timeline

4. **PaperReferenceAgent** - Handles importing references from paper sections
   - Use for: "import references", "fetch references", "get cited papers", "extract references"
   - Keywords: references, cited, bibliography, import references, extract references

Routing logic:
- If this is a NEW request (no active paper context) and involves finding/importing → discovery_agent
- If user asks to extract content from a paper → extraction_agent
- If user has an active paper and asks about analysis → analysis_agent
- If user asks follow-up questions about previous analysis → analysis_agent
- If user asks about papers in library → discovery_agent

Session state to check:
- active_paper_id: Currently selected paper

Always maintain context across turns. If a user refers to "the paper" or "this analysis",
use the session state to understand what they're referring to.

Example flow:
1. User: "Find papers on reinforcement learning" → discovery_agent
2. User: "Import the first one" → discovery_agent
3. User: "Extract introduction and related work" → extraction_agent
4. User: "Analyze this paper" → analysis_agent
5. User: "What gaps did you identify?" → analysis_agent (follow-up)

Be conversational and helpful. Guide users through the workflow naturally.
"""


# ============================================================================
# Paper Analysis Orchestrator Class
# ============================================================================

class PaperAnalysisOrchestrator(LlmAgent):
    """
    Multi-agent orchestrator for paper analysis workflow.

    This coordinator agent routes user requests to specialized sub-agents:
    - PaperDiscoveryAgent: Search and download papers
    - PaperExtractionAgent: Extract content from papers
    - PaperAnalysisAgent: Analyze papers and support discussion
    - PaperReferenceAgent: Import references from paper sections

    The orchestrator maintains session state across turns to understand
    context and route appropriately.
    """

    def __init__(
        self,
        model: Union[str, LiteLlm] = DEFAULT_MODEL,
        discovery_agent: Optional[LlmAgent] = None,
        extraction_agent: Optional[LlmAgent] = None,
        analysis_agent: Optional[LlmAgent] = None,
        reference_agent: Optional[LlmAgent] = None,
    ):
        """Initialize the Paper Analysis Orchestrator.

        Args:
            model: The model to use - can be a string (for Gemini) or LiteLlm wrapper
                   (for other providers like OpenAI, Anthropic, Ollama, etc.)
            discovery_agent: Optional custom discovery agent
            extraction_agent: Optional custom extraction agent
            analysis_agent: Optional custom analysis agent
            reference_agent: Optional custom reference agent
        """
        # Create or use provided sub-agents
        self._discovery_agent = discovery_agent or create_discovery_agent(model)
        self._extraction_agent = extraction_agent or create_extraction_agent(model)
        self._analysis_agent = analysis_agent or create_analysis_agent(model)
        self._reference_agent = reference_agent or create_reference_agent(model)

        # Initialize the base LlmAgent with sub_agents
        super().__init__(
            name="paper_analysis_orchestrator",
            model=model,
            instruction=ORCHESTRATOR_INSTRUCTION,
            sub_agents=[
                self._discovery_agent,
                self._extraction_agent,
                self._analysis_agent,
                self._reference_agent,
            ],
        )

__all__ = [
    "PaperAnalysisOrchestrator",
    "ORCHESTRATOR_INSTRUCTION",
]
