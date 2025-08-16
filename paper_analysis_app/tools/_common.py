"""
Common imports and utilities for paper analysis tools.

This module centralizes all shared imports used across the tool modules
to avoid duplication and maintain consistency.
"""

import logging
import json
import sys
from pathlib import Path
from typing import Optional

from google.adk.tools.tool_context import ToolContext

# Add parent directories to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import core modules
from modules.paper_import import PaperImportManager
from modules.utils import load_config, sanitize_title, download_pdf_file
import modules.search_paper as search_paper
from modules.input_detector import (
    detect_input_type,
    InputType,
    extract_arxiv_id,
    extract_doi,
    is_pdf_file,
)

# Import tool wrappers
from tools.download_pdfs import download_paper_pdfs
from tools.extract_content import extract_paper_content
from tools.extract_references import extract_section_references

logger = logging.getLogger(__name__)


__all__ = [
    # Core classes
    "PaperImportManager",
    "ToolContext",
    "InputType",
    "search_paper",
    # Utilities
    "load_config",
    "sanitize_title",
    "download_pdf_file",
    "detect_input_type",
    "extract_arxiv_id",
    "extract_doi",
    "is_pdf_file",
    "download_paper_pdfs",
    "extract_paper_content",
    "extract_section_references",
    "logger",
]
