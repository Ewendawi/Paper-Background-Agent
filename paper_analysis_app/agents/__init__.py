"""
Agent modules for the Paper Analysis System.

"""

from .discovery_agent import (
    create_discovery_agent,
)
from .extraction_agent import (
    create_extraction_agent,
)
from .analysis_agent import (
    create_analysis_agent,
)
from .reference_agent import (
    create_reference_agent,
)

__all__ = [
    "create_discovery_agent",
    "create_extraction_agent",
    "create_reference_agent",
    "create_analysis_agent",
]
