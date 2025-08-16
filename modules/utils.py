

import json
import os
from typing import Dict, Optional
import logging
from pathlib import Path

import requests

logger = logging.getLogger(__name__)


def title_similarity(s1: str, s2: str) -> float:
    """Calculate Jaccard similarity between two title strings.

    Args:
        s1: First title string
        s2: Second title string

    Returns:
        Float between 0.0 and 1.0 representing similarity
    """
    sanitized_s1 = sanitize_title(s1).replace("_", " ")
    sanitized_s2 = sanitize_title(s2).replace("_", " ")
    words1 = set(sanitized_s1.lower().split())
    words2 = set(sanitized_s2.lower().split())
    if not words1 or not words2:
        return 0.0
    intersection = len(words1 & words2)
    union = len(words1)
    return intersection / union if union > 0 else 0.0


def compute_title_similarity_with_year(
    title1: str,
    title2: str,
    year1: Optional[str] = None,
    year2: Optional[str] = None,
    year_tolerance: int = 1
) -> float:
    """Calculate title similarity with optional year match bonus.

    Args:
        title1: First title string (query title)
        title2: Second title string (result title)
        year1: First year (query year)
        year2: Second year (result year)
        year_tolerance: Years difference allowed for year match penalty (default: 1)

    Returns:
        Float between -0.2 and 1.0 representing similarity (year penalty subtracts 0.2)
    """
    similarity = title_similarity(title1, title2)

    # Apply year match bonus if both years provided
    if year1 and year2:
        try:
            y1 = int(year1) if isinstance(year1, str) else year1
            y2 = int(year2) if isinstance(year2, str) else year2
            if abs(y1 - y2) > year_tolerance:
                similarity -= 0.2
        except (ValueError, TypeError):
            pass

    return similarity


def sanitize_date(date_str: str) -> str:
    """Sanitize date string to YYYY-MM-DD format."""
    if not date_str:
        return "unknown"

    date_part = date_str.split("T")[0]

    parts = date_part.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        return date_part

    return date_part if len(date_part) >= 4 else "unknown"


def sanitize_title(title: str) -> str:
    """Sanitize a title string for use as filename."""
    import re

    sanitized_title = re.sub(r"[^\w\s]", "_", title)
    sanitized_title = re.sub(r"\s+", "_", sanitized_title)
    sanitized_title = re.sub(r"_+", "_", sanitized_title)
    sanitized_title = sanitized_title.strip("_")

    max_title_length = 250
    if len(sanitized_title) > max_title_length:
        sanitized_title = sanitized_title[:max_title_length]

    return sanitized_title


def load_config(config_path: str = "config/config.json") -> Dict:
    """Load config from JSON file, with environment variable fallback."""
    config = {}

    # Try loading from JSON file
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        logger.warning(f"Config file not found: {config_path}, using defaults")

    # Fallback to environment variables
    env_config = {
        "semantic_scholar_api_key": os.getenv("SEMANTIC_SCHOLAR_API_KEY"),
        "unpaywall_email": os.getenv("UNPAYWALL_EMAIL"),
        "crossref_mailto": os.getenv("CROSSREF_MAILTO"),
    }

    # Merge env vars (env vars override JSON)
    for key, value in env_config.items():
        if value is not None:
            if "search" not in config:
                config["search"] = {}
            config["search"][key] = value

    return config


def download_pdf_file(
    url: str,
    output_path: str,
    safe_callback: Optional[object] = None,
    metadata: Optional[object] = None,
    current: int = 0,
    total: int = 0,
) -> bool:
    """Download a PDF file to a local path.

    Keeps behavior aligned with prior download helper: warn if not PDF but do not
    block the download.
    """
    item_key = getattr(metadata, "title", None) or output_path

    if safe_callback:
        safe_callback.notify(
            stage="download",
            current=current,
            total=total,
            status="processing",
            item_key=item_key,
            message=f"Downloading from {url}",
        )

    try:
        response = requests.get(url, timeout=30, stream=True)
        response.raise_for_status()

        content_type = response.headers.get("content-type", "")
        if "application/pdf" not in content_type:
            raise ValueError(f"URL does not point to a PDF file: {content_type}")

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        logger.info(f"Downloaded: {output_path}")

        if safe_callback:
            safe_callback.notify(
                stage="download",
                current=current,
                total=total,
                status="completed",
                item_key=item_key,
                message=f"Downloaded to {output_path}",
            )

        return True
    except Exception as e:
        logger.error(f"Failed to download PDF from {url}: {e}")

        if safe_callback:
            safe_callback.notify(
                stage="download",
                current=current,
                total=total,
                status="failed",
                item_key=item_key,
                message=f"Error: {e}",
            )

        return False
