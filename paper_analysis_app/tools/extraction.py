"""
Extraction Tools - Extract metadata and content from papers.

This module contains tools for extracting paper metadata, structured content,
and reading extracted content for analysis.
"""

import logging
from pathlib import Path
from typing import Optional

from ._common import (
    PaperImportManager,
    ToolContext,
    sanitize_title,
    extract_paper_content,
    logger,
)
from .._paths import project_path

logger = logging.getLogger(__name__)


# ============================================================================
# Public Extraction Tools
# ============================================================================

def get_paper_metadata_tool(
    filename: str,
    tool_context: ToolContext,
) -> str:
    """Get metadata for a paper in the library.

    Args:
        filename: The paper filename or title to look up

    Returns:
        Detailed metadata about the paper including title, authors, abstract, etc.
    """
    try:
        manager = PaperImportManager.get_instance()
        paper_info = manager.lookup_by_filename(filename)

        if not paper_info:
            return f"Paper not found: {filename}"

        metadata = paper_info.get("metadata")
        if not metadata:
            return f"Metadata not available for: {filename}"

        output = [f"## Paper Metadata: {filename}\n"]
        output.append(f"**Title:** {metadata.title}")
        if metadata.authors:
            output.append(f"**Authors:** {', '.join(metadata.authors)}")
        if metadata.year:
            output.append(f"**Year:** {metadata.year}")
        if metadata.doi:
            output.append(f"**DOI:** {metadata.doi}")
        if metadata.arxiv_id:
            output.append(f"**arXiv:** {metadata.arxiv_id}")
        if metadata.abstract:
            output.append(f"**Abstract:** {metadata.abstract}")
        if paper_info.get("bibliography_count"):
            output.append(f"**References:** {paper_info['bibliography_count']} entries")

        output.append(f"\n**Files:**")
        output.append(f"  - PDF: {paper_info['pdf_path']}")
        if paper_info.get('tei_path'):
            output.append(f"  - TEI XML: {paper_info['tei_path']}")

        return "\n".join(output)

    except Exception as e:
        logger.error(f"Error getting paper metadata: {e}")
        return f"Error getting paper metadata: {str(e)}"


def extract_paper_content_tool(
    filename: str,
    tool_context: ToolContext,
    sections: str = "Introduction,Related Work",
) -> str:
    """Extract structured content from a paper including references.

    Extracts specified sections from the main paper and includes Introduction
    sections from all referenced papers within those sections.

    Args:
        filename: The paper filename or title to extract from
        sections: Comma-separated list of section keywords (default: "Introduction,Related Work")

    Returns:
        Success message with path to extracted content file.
    """
    try:
        output_dir = tool_context.state.get(
            "output_directory", str(project_path("data", "extractions"))
        )
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        section_keywords = [s.strip() for s in sections.split(",")]
        output_path = str(Path(output_dir) / f"{sanitize_title(filename)}_extracted.md")

        success, message = extract_paper_content(
            file_path=filename,
            section_keywords=section_keywords,
            output_path=output_path,
            source_dir=None
        )

        if success:
            # Store extraction path in session state
            tool_context.state["active_paper_id"] = filename
            return f"{message}\nOutput saved to: {output_path}"
        else:
            return f"Extraction failed: {message}"

    except Exception as e:
        logger.error(f"Error extracting paper content: {e}")
        return f"Error extracting paper content: {str(e)}"

def _load_background_analysis_prompt() -> str:
    """Load the background analysis prompt from prompts/background_analysis.md.

    Returns:
        The content of the background analysis prompt file.
    """
    # Resolve relative to repo root (MCP stdio server cwd is not guaranteed).
    prompt_path = project_path("prompts", "background_analysis.md")
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        logger.error(f"Background analysis prompt not found: {prompt_path}")
        raise FileNotFoundError(
            f"Background analysis prompt file not found: {prompt_path}. "
            "Please ensure prompts/background_analysis.md exists."
        )

def combine_extraction_analysis_tool(
    tool_context: ToolContext,
    filename: str,
) -> str:
    """Combine background analysis prompt with extracted paper content.

    Returns an input bundle containing:
    1. Background analysis framework (from prompts/background_analysis.md)
    2. Extracted paper content (content + reference sections)

    This prepares everything needed for analysis in a single call.

    Args:
        filename: The paper filename or title to combine for analysis.

    Returns:
        Combined markdown document with analysis prompt and extraction content.
    """
    try:
        # Load background analysis prompt
        try:
            background_prompt = _load_background_analysis_prompt()
        except FileNotFoundError as e:
            return str(e)

        # Determine extraction content
        extraction_content = ""
        source_path = None
        output_dir = tool_context.state.get(
            "output_directory", str(project_path("data", "extractions"))
        )

        manager = PaperImportManager.get_instance()
        local_matches = manager.fuzzy_find_by_filename(filename)

        if local_matches:
            best_match = local_matches[0]
            source_path = Path(f'{output_dir}/{best_match}_extracted.md')

        # Check if we found an extraction file
        if not source_path or not source_path.exists():
            return (
                f"No extracted content found for {filename}. Please extract content from a paper first "
                "using extract_paper_content_tool.\n"
                f"Expected location: {Path(output_dir) / '<paper>_extracted.md'}"
            )

        # Read extraction content
        try:
            with open(source_path, 'r', encoding='utf-8') as f:
                extraction_content = f.read()
        except Exception as e:
            logger.error(f"Error reading extraction file {source_path}: {e}")
            return f"Error reading extraction file {source_path}: {str(e)}"

        combined = (
            "# Background Analysis Framework\n\n"
            f"{background_prompt}"
            "# Extracted Paper Content\n\n"
            f"{extraction_content}"
        )

        return combined

    except Exception as e:
        logger.error(f"Error combining extraction and analysis: {e}")
        return f"Error combining extraction and analysis: {str(e)}"

__all__ = [
    "get_paper_metadata_tool",
    "extract_paper_content_tool",
    "combine_extraction_analysis_tool",
]
