#!/usr/bin/env python3
"""
Input Type Detection Module

Detects and classifies various input types for paper imports:
- URL (arXiv, DOI resolver, publisher pages)
- DOI (direct DOI identifier)
- arXiv ID (arXiv identifier)
- Title (paper title for search)
- PDF file (local file path)
"""

import re
import logging
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple, Dict, Any
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)

class InputType(Enum):
    """Types of input for paper import."""
    URL = "url"
    DOI = "doi"
    ARXIV_ID = "arxiv_id"
    TITLE = "title"
    PDF_FILE = "pdf_file"
    UNKNOWN = "unknown"


# ============================================================================
# Detection Patterns
# ============================================================================

# DOI pattern (simplified - matches 10.1234/...)
DOI_PATTERN = re.compile(
    r'^(?:doi:)?(10\.\d{4,9}/[-._;()/:A-Z0-9]+)$',
    re.IGNORECASE
)

# arXiv ID pattern (matches 2301.12345, cs/2301.12345, etc.)
ARXIV_ID_PATTERN = re.compile(
    r'^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)$',
    re.IGNORECASE
)

# Old arXiv ID pattern (e.g., cs/2301.12345)
ARXIV_OLD_ID_PATTERN = re.compile(
    r'^(?:arxiv:)?([a-z-]+/\d{4}\.\d{4,5}(?:v\d+)?)$',
    re.IGNORECASE
)

# URL patterns
ARXIV_URL_PATTERN = re.compile(
    r'^https?://(?:arxiv\.org|export\.arxiv\.org)/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$',
    re.IGNORECASE
)

ARXIV_OLD_URL_PATTERN = re.compile(
    r'^https?://(?:arxiv\.org|export\.arxiv\.org)/(?:abs|pdf)/([a-z-]+/\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?$',
    re.IGNORECASE
)

DOI_URL_PATTERN = re.compile(
    r'^https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[-._;()/:A-Z0-9]+)$',
    re.IGNORECASE
)


# ============================================================================
# Main Detection Function
# ============================================================================

def detect_input_type(user_input: str) -> Tuple[InputType, Dict[str, Any]]:
    """
    Detect what type of input the user provided.

    Priority order:
    1. PDF file (local path check)
    2. arXiv ID (pattern + URL parsing)
    3. DOI (pattern + URL parsing)
    4. URL (general)
    5. Title (default fallback)

    Args:
        user_input: The raw user input string

    Returns:
        Tuple of (InputType, extracted_data):
        - InputType.PDF_FILE, {"path": "..."}
        - InputType.ARXIV_ID, {"arxiv_id": "...", "url": "..."} (if URL provided)
        - InputType.DOI, {"doi": "...", "url": "..."} (if URL provided)
        - InputType.URL, {"url": "...", "detected_type": "publisher"} (for other URLs)
        - InputType.TITLE, {"title": "..."}
        - InputType.UNKNOWN, {"raw": "..."}
    """
    if not user_input or not user_input.strip():
        return InputType.UNKNOWN, {"raw": user_input}

    input_str = user_input.strip()

    # 1. Check for PDF file (local path)
    pdf_path = _check_pdf_file(input_str)
    if pdf_path:
        return InputType.PDF_FILE, {"path": str(pdf_path)}

    # 2. Check for arXiv ID (standalone pattern)
    arxiv_id = _extract_arxiv_id(input_str)
    if arxiv_id:
        # Check if it's also a URL
        url_info = _check_url(input_str)
        if url_info:
            return InputType.ARXIV_ID, {"arxiv_id": arxiv_id, "url": input_str}
        return InputType.ARXIV_ID, {"arxiv_id": arxiv_id}

    # 3. Check for DOI (standalone pattern)
    doi = _extract_doi(input_str)
    if doi:
        # Check if it's also a URL
        url_info = _check_url(input_str)
        if url_info:
            return InputType.DOI, {"doi": doi, "url": input_str}
        return InputType.DOI, {"doi": doi}

    # 4. Check for URL (general)
    url_info = _check_url(input_str)
    if url_info:
        # Extract any identifiers from URL
        arxiv_id = _extract_arxiv_id_from_url(input_str)
        if arxiv_id:
            return InputType.ARXIV_ID, {"arxiv_id": arxiv_id, "url": input_str}

        doi = _extract_doi_from_url(input_str)
        if doi:
            return InputType.DOI, {"doi": doi, "url": input_str}

        # Generic URL (publisher page, etc.)
        return InputType.URL, {"url": input_str, "detected_type": url_info}

    # 5. Default to title (treat as search query)
    return InputType.TITLE, {"title": input_str}


# ============================================================================
# Helper Functions
# ============================================================================

def _check_pdf_file(input_str: str) -> Optional[Path]:
    """Check if input points to an existing PDF file."""
    path = Path(input_str).expanduser()

    # Must exist and be a file with .pdf extension
    if path.exists() and path.is_file() and path.suffix.lower() == '.pdf':
        return path

    return None


def _extract_arxiv_id(input_str: str) -> Optional[str]:
    """Extract arXiv ID from standalone input (not URL)."""
    # Skip if it looks like a URL
    if input_str.startswith(('http://', 'https://')):
        return None

    # Try new-style ID (2301.12345)
    match = ARXIV_ID_PATTERN.match(input_str)
    if match:
        return match.group(1)

    # Try old-style ID (cs/2301.12345)
    match = ARXIV_OLD_ID_PATTERN.match(input_str)
    if match:
        return match.group(1)

    return None


def _extract_doi(input_str: str) -> Optional[str]:
    """Extract DOI from standalone input (not URL)."""
    # Skip if it looks like a URL
    if input_str.startswith(('http://', 'https://')):
        return None

    match = DOI_PATTERN.match(input_str)
    if match:
        return match.group(1)

    return None


def _check_url(input_str: str) -> Optional[str]:
    """Check if input is a URL and return type info."""
    if not input_str.startswith(('http://', 'https://')):
        return None

    try:
        parsed = urlparse(input_str)
        if parsed.netloc and parsed.scheme:
            # Determine URL type
            if 'arxiv.org' in parsed.netloc:
                return "arxiv"
            elif 'doi.org' in parsed.netloc:
                return "doi_resolver"
            else:
                return "publisher"
    except Exception:
        pass

    return None


def _extract_arxiv_id_from_url(url: str) -> Optional[str]:
    """Extract arXiv ID from arXiv URL."""
    # Try new-style URL
    match = ARXIV_URL_PATTERN.match(url)
    if match:
        return match.group(1)

    # Try old-style URL
    match = ARXIV_OLD_URL_PATTERN.match(url)
    if match:
        return match.group(1)

    return None


def _extract_doi_from_url(url: str) -> Optional[str]:
    """Extract DOI from DOI resolver URL."""
    match = DOI_URL_PATTERN.match(url)
    if match:
        return match.group(1)

    return None


def is_url(input_str: str) -> bool:
    """Check if input is a URL."""
    return input_str.startswith(('http://', 'https://'))


def is_pdf_file(path: str) -> bool:
    """Check if path points to an existing PDF file."""
    pdf_path = Path(path).expanduser()
    return pdf_path.exists() and pdf_path.is_file() and pdf_path.suffix.lower() == '.pdf'


def extract_arxiv_id(input_str: str) -> Optional[str]:
    """
    Extract arXiv ID from various input formats.

    Handles:
    - Standalone ID: "2301.12345" or "arXiv:2301.12345"
    - arXiv URL: "https://arxiv.org/abs/2301.12345"
    - arXiv PDF URL: "https://arxiv.org/pdf/2301.12345.pdf"

    Returns:
        The arXiv ID without version suffix (e.g., "2301.12345")
    """
    # Try URL extraction first
    if input_str.startswith(('http://', 'https://')):
        arxiv_id = _extract_arxiv_id_from_url(input_str)
        if arxiv_id:
            return arxiv_id
    else:
        # Try standalone pattern
        arxiv_id = _extract_arxiv_id(input_str)
        if arxiv_id:
            return arxiv_id

    return None


def extract_doi(input_str: str) -> Optional[str]:
    """
    Extract DOI from various input formats.

    Handles:
    - Standalone DOI: "10.1234/example" or "doi:10.1234/example"
    - DOI URL: "https://doi.org/10.1234/example"

    Returns:
        The normalized DOI (without "doi:" prefix)
    """
    # Try URL extraction first
    if input_str.startswith(('http://', 'https://')):
        doi = _extract_doi_from_url(input_str)
        if doi:
            return doi
    else:
        # Try standalone pattern
        doi = _extract_doi(input_str)
        if doi:
            return doi

    return None


# ============================================================================
# Public API
# ============================================================================

__all__ = [
    'InputType',
    'detect_input_type',
    'is_url',
    'is_pdf_file',
    'extract_arxiv_id',
    'extract_doi',
]
