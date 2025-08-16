#!/usr/bin/env python3
"""
Extract References from Sections Module

Extracts bibliography entries from specified sections of imported papers.

This module handles:
- Loading TEI XML for each paper
- Extracting bibliography entries
- Filtering by section keywords
- Returning all_references dict
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional

import modules.grobid as grobid
from modules.paper_import import PaperImportManager

logger = logging.getLogger(__name__)


def extract_section_references(
    sanitized_names: List[str],
    section_keywords: List[str],
    manager: Optional[PaperImportManager] = None
) -> Dict[str, dict]:
    """
    Extract references from specified sections of papers.

    Args:
        sanitized_names: List of sanitized paper names to process
        manager: PaperImportManager instance for looking up papers
        section_keywords: Keywords to filter sections (e.g., ["Introduction"])

    Returns:
        Dictionary mapping ref_key to reference info:
        {
            "sanitized_name_bid": {
                "title": str,
                "year": str,
                "authors": List[str],
                "idnos": dict,
                "source_paper": str
            },
            ...
        }
    """
    if manager is None:
        manager = PaperImportManager.get_instance()

    all_references = {}

    for sanitized_name in sanitized_names:
        metadata = manager.lookup_by_filename(sanitized_name)
        xml_path = metadata.get("tei_path", "")
        if not xml_path or not Path(xml_path).exists():
            logger.warning(f"GROBID output not found: {xml_path}")
            continue

        root, ns = grobid.load_and_parse_xml_with_ns(str(xml_path))
        bib = grobid.extract_bibliography(root, ns)
        sec2bibs, _ = grobid.extract_sections_and_references(
            root, ns,
            ref_handling=grobid.RefHandling.PRESERVE,
            section_keywords=section_keywords
        )

        for section, bids in sec2bibs.items():
            logger.info(f"Section '{section}' in {sanitized_name}: {len(bids)} references")
            for bid in bids:
                if bid in bib:
                    ref_info = bib[bid].copy()
                    ref_info["source_paper"] = sanitized_name
                    all_references[f"{sanitized_name}_{bid}"] = ref_info

    logger.info(f"Total unique references to search: {len(all_references)}")
    return all_references
