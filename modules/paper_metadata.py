#!/usr/bin/env python3
"""
PaperMetadata Dataclass

Unified paper metadata dataclass used across the paper_bg system.
Provides a consistent interface for paper metadata from various sources:
- GROBID TEI XML (PaperImportManager)
- Search APIs (PaperSearcher)
- Bibliography entries (grobid.py)
"""

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any


@dataclass
class PaperMetadata:
    """Unified paper metadata dataclass used across the paper_bg system.

    Core fields (required for most operations):
        title: Paper title
        authors: List of author names

    Date/Year fields:
        date: Full date string (YYYY-MM-DD) from GROBID
        year: Integer year for comparisons

    Identifiers:
        doi: DOI identifier
        arxiv_id: arXiv identifier

    Optional fields from search results:
        abstract: Paper abstract
        citation_count: Number of citations

    URL fields:
        pdf_url: Direct PDF download URL
        url: Paper landing page URL

    Internal fields:
        sanitized_filename: Sanitized filename for storage
        source: Source system ('grobid', 'semantic_scholar', etc.)

    Extensibility:
        extra: Additional metadata not covered by standard fields
    """

    # Core fields
    title: str
    authors: List[str] = field(default_factory=list)

    # Date/Year fields
    date: Optional[str] = None      # Full date string (YYYY-MM-DD) from GROBID
    year: Optional[int] = None      # Integer year for comparisons

    # Identifiers
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None

    # Optional fields from search results
    abstract: Optional[str] = None
    citation_count: Optional[int] = None

    # URL fields
    pdf_url: Optional[str] = None
    url: Optional[str] = None

    # Internal fields
    sanitized_filename: Optional[str] = None
    source: Optional[str] = None     # Source system: 'grobid', 'semantic_scholar', etc.

    # Extensibility
    extra: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_grobid_metadata(
        cls,
        metadata_dict: Dict[str, Any],
        sanitized_filename: Optional[str] = None
    ) -> "PaperMetadata":
        """Convert GROBID metadata dict to PaperMetadata.

        Args:
            metadata_dict: Dictionary from grobid.extract_paper_metadata()
                format: {"title": str, "date": str, "authors": List[str]}
            sanitized_filename: Optional sanitized filename for storage

        Returns:
            PaperMetadata instance
        """
        # Parse year from date string
        year = None
        date_str = metadata_dict.get("date")
        if date_str:
            year = _parse_year_from_date(date_str)

        return cls(
            title=metadata_dict.get("title", ""),
            authors=metadata_dict.get("authors", []),
            date=date_str,
            year=year,
            sanitized_filename=sanitized_filename,
            source="grobid"
        )

    @classmethod
    def from_paper_match(
        cls,
        paper_match: "PaperMatch",
        sanitized_filename: Optional[str] = None
    ) -> "PaperMetadata":
        """Convert PaperMatch from search results to PaperMetadata.

        Args:
            paper_match: PaperMatch dataclass from search_paper.py
            sanitized_filename: Optional sanitized filename for storage

        Returns:
            PaperMetadata instance
        """
        # Parse year from string
        year = None
        if paper_match.year:
            year = _parse_year_from_date(paper_match.year)

        return cls(
            title=paper_match.title or "",
            authors=paper_match.authors or [],
            date=paper_match.year,
            year=year,
            doi=paper_match.doi,
            arxiv_id=paper_match.arxivId,
            abstract=paper_match.abstract,
            citation_count=paper_match.citationCount,
            pdf_url=paper_match.pdfUrl,
            url=paper_match.url,
            sanitized_filename=sanitized_filename,
            source=paper_match.source
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PaperMetadata":
        """Create PaperMetadata from dictionary (JSON deserialization).

        Handles both old format (title, date, authors) and new format
        with additional fields.

        Args:
            data: Dictionary from metadata.json or similar

        Returns:
            PaperMetadata instance
        """
        # Extract known fields
        known_fields = {
            "title": data.get("title", ""),
            "authors": data.get("authors", []),
            "date": data.get("date"),
            "year": data.get("year"),
            "doi": data.get("doi"),
            "arxiv_id": data.get("arxiv_id"),
            "abstract": data.get("abstract"),
            "citation_count": data.get("citation_count"),
            "pdf_url": data.get("pdf_url"),
            "url": data.get("url"),
            "sanitized_filename": data.get("sanitized_filename"),
            "source": data.get("source"),
        }

        # Put remaining fields in extra
        extra = {}
        for key, value in data.items():
            if key not in known_fields:
                extra[key] = value
        known_fields["extra"] = extra

        return cls(**known_fields)

    def to_dict(self) -> Dict[str, Any]:
        """Convert PaperMetadata to dictionary (JSON serialization).

        Returns:
            Dictionary representation
        """
        data = asdict(self)
        # Remove None values to keep JSON clean
        return {k: v for k, v in data.items() if v is not None and v != [] and v != {}}

    def compute_sanitized_filename(self) -> str:
        """Compute sanitized filename from title.

        Returns:
            Sanitized filename string
        """
        return _sanitize_title(self.title)

    def merge(self, other: "PaperMetadata") -> "PaperMetadata":
        """Merge another PaperMetadata into this one.

        The other metadata's values take precedence for non-None values.
        Lists are concatenated (for authors) or replaced based on content.

        Args:
            other: Another PaperMetadata instance

        Returns:
            New PaperMetadata instance with merged data
        """
        merged_extra = {**self.extra, **other.extra}

        # Merge authors (deduplicated)
        merged_authors = list(set(self.authors + other.authors))

        return PaperMetadata(
            title=other.title if other.title else self.title,
            authors=merged_authors,
            date=other.date if other.date else self.date,
            year=other.year if other.year is not None else self.year,
            doi=other.doi if other.doi else self.doi,
            arxiv_id=other.arxiv_id if other.arxiv_id else self.arxiv_id,
            abstract=other.abstract if other.abstract else self.abstract,
            citation_count=other.citation_count if other.citation_count is not None else self.citation_count,
            pdf_url=other.pdf_url if other.pdf_url else self.pdf_url,
            url=other.url if other.url else self.url,
            sanitized_filename=other.sanitized_filename if other.sanitized_filename else self.sanitized_filename,
            source=other.source if other.source else self.source,
            extra=merged_extra
        )

    def has_identifiers(self) -> bool:
        """Check if DOI or arXiv ID exists.

        Returns:
            True if either DOI or arXiv ID is present
        """
        return bool(self.doi or self.arxiv_id)

    def __str__(self) -> str:
        """Human-readable string representation.

        Returns:
            Formatted string with key metadata
        """
        parts = [f'"{self.title}"']

        if self.authors:
            author_str = ", ".join(self.authors[:3])
            if len(self.authors) > 3:
                author_str += f" +{len(self.authors) - 3} more"
            parts.append(f"by {author_str}")

        if self.year:
            parts.append(f"({self.year})")

        if self.doi:
            parts.append(f"DOI: {self.doi}")

        if self.arxiv_id:
            parts.append(f"arXiv: {self.arxiv_id}")

        return " | ".join(parts)


# Helper functions

def _parse_year_from_date(date_str: Optional[str]) -> Optional[int]:
    """Parse year from date string.

    Supports formats:
    - "2017-02-15" -> 2017
    - "2017-02" -> 2017
    - "2017" -> 2017
    - None -> None

    Args:
        date_str: Date string

    Returns:
        Integer year or None
    """
    if not date_str:
        return None

    date_str = str(date_str).strip()

    # Try parsing as different date formats
    date_formats = [
        "%Y-%m-%d",   # 2017-02-15
        "%Y-%m",      # 2017-02
        "%Y",         # 2017
    ]

    for fmt in date_formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.year
        except ValueError:
            continue

    # Fallback: extract first 4 digits
    match = re.match(r'(\d{4})', date_str)
    if match:
        return int(match.group(1))

    return None


def _sanitize_title(title: str) -> str:
    """Sanitize a title string for use as filename.

    Args:
        title: Paper title

    Returns:
        Sanitized title string
    """
    # Sanitize title: keep alphanumeric and spaces, replace others with underscore
    sanitized_title = re.sub(r'[^\w\s]', '_', title)
    # Convert spaces to underscores
    sanitized_title = re.sub(r'\s+', '_', sanitized_title)
    # Remove consecutive underscores
    sanitized_title = re.sub(r'_+', '_', sanitized_title)
    # Strip leading/trailing underscores
    sanitized_title = sanitized_title.strip('_')

    # Limit title length to prevent issues with very long filenames
    max_title_length = 250
    if len(sanitized_title) > max_title_length:
        sanitized_title = sanitized_title[:max_title_length]

    return sanitized_title
