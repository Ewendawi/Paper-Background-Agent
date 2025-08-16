"""
Analysis Tools - Save and manage analysis results.

This module contains tools for saving analysis results and listing
saved analysis files.
"""

import logging
from pathlib import Path
from typing import Optional
from datetime import datetime

from ._common import (
    ToolContext,
    sanitize_title,
    logger,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Public Analysis Tools
# ============================================================================

def save_analysis_tool(
    analysis: str,
    tool_context: ToolContext,
    filename: Optional[str] = None,
) -> str:
    """Save analysis results to a markdown file.

    Args:
        analysis: The analysis content to save
        filename: Optional filename for the output. If not provided, generates
                   a name based on the active paper and timestamp.

    Returns:
        Confirmation message with the saved file path.
    """
    try:
        output_dir = tool_context.state.get("output_directory", "data/analysis")
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        if filename is None:
            paper_id = tool_context.state.get("active_paper_id", "analysis")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{sanitize_title(paper_id)}_analysis_{timestamp}.md"

        output_path = Path(output_dir) / filename

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(analysis)

        # Track analyses
        analyses = tool_context.state.get("analyses", [])
        analyses.append({
            "filename": filename,
            "path": str(output_path),
            "timestamp": timestamp,
            "paper_id": tool_context.state.get("active_paper_id")
        })
        tool_context.state["analyses"] = analyses

        return f"Analysis saved to: {output_path}"

    except Exception as e:
        logger.error(f"Error saving analysis: {e}")
        return f"Error saving analysis: {str(e)}"

__all__ = [
    "save_analysis_tool",
]
