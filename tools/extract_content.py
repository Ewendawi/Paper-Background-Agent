#!/usr/bin/env python3
"""
Extract Content from Papers Module

Extracts section content from a paper and includes Introduction sections
from all referenced papers.

This module handles:
- Resolving input path to paper directory or TEI XML file
- Extracting specified sections from main paper
- Extracting Introduction sections from referenced papers
- Formatting and writing output to file
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import re

import modules.grobid as grobid
from modules.paper_import import PaperImportManager
from modules.utils import sanitize_title

logger = logging.getLogger(__name__)


def _resolve_file_path(
    file_path: str,
    manager: PaperImportManager
) -> Tuple[Optional[str], Optional[str]]:
    """Resolve input path to paper directory or TEI XML file.

    Args:
        file_path: Path to paper directory or .tei.xml file
        manager: PaperImportManager instance

    Returns:
        Tuple of (sanitized_name, tei_path) or (None, None) if not found
    """
    path = Path(file_path).expanduser().resolve()

    # If it's a .tei.xml file, find the corresponding paper
    if path.suffix == ".xml" or path.name.endswith(".tei.xml"):
        # Try to find the paper directory by looking for a matching name
        tei_name = path.stem.replace(".grobid", "")
        # Remove various suffixes to get base name
        for suffix in [".tei", "_grobid", "-grobid"]:
            if tei_name.endswith(suffix):
                tei_name = tei_name[:-len(suffix)]

        # Look up by sanitized filename
        paper_info = manager.lookup_by_filename(tei_name)
        if paper_info and paper_info.get("tei_path"):
            return tei_name, paper_info["tei_path"]
        return None, None

    # If it's a directory, try to find the paper
    if path.is_dir():
        # Try the directory name as the sanitized name
        sanitized_name = path.name
        paper_info = manager.lookup_by_filename(sanitized_name)
        if paper_info and paper_info.get("tei_path"):
            return sanitized_name, paper_info["tei_path"]

        # Check for TEI XML files in the directory
        tei_files = list(path.glob("*.tei.xml"))
        if tei_files:
            tei_path = str(tei_files[0])
            # Try to get sanitized name from the file
            paper_info = manager.lookup_by_filename(path.name)
            if paper_info:
                return path.name, tei_path
            return path.name, tei_path

    # Try to look up by filename directly
    paper_info = manager.lookup_by_filename(file_path)
    if paper_info and paper_info.get("tei_path"):
        return file_path, paper_info["tei_path"]

    return None, None


def _find_paper_tei_by_bib(
    bib_info: dict,
    manager: PaperImportManager
) -> Optional[Tuple[str, str]]:
    """Find reference paper's TEI XML using title matching.

    Args:
        bib_info: Bibliography entry dict with 'title' field
        manager: PaperImportManager instance

    Returns:
        Tuple of (sanitized_name, tei_path) or None if not found
    """
    title = bib_info.get("title", "")
    if not title:
        return None

    # Normalize the title 
    sanitized_title = sanitize_title(title)

    # Look up directly using lookup_by_filename
    paper_info = manager.lookup_by_filename(sanitized_title)
    if paper_info and paper_info.get("tei_path"):
        tei_path = paper_info["tei_path"]
        if Path(tei_path).exists():
            return sanitized_title, tei_path

    return None


def _extract_introduction_from_tei(
    tei_path: str
) -> str:
    """Extract Introduction section from TEI XML.

    Args:
        tei_path: Path to the TEI XML file

    Returns:
        Introduction section content, or first section if Introduction not found
    """
    root, ns = grobid.load_and_parse_xml_with_ns(tei_path)
    if root is None:
        return ""

    # First try to extract Introduction
    _, sec2text = grobid.extract_sections_and_references(
        root, ns,
        ref_handling=grobid.RefHandling.DELETE,
        section_keywords=["Introduction"]
    )

    # If Introduction found, return it
    if "Introduction" in sec2text:
        return sec2text["Introduction"]

    # If no Introduction, get the first section
    _, sec2text_all = grobid.extract_sections_and_references(
        root, ns,
        ref_handling=grobid.RefHandling.DELETE,
        section_keywords=None
    )

    if sec2text_all:
        first_section = next(iter(sec2text_all.values()))
        return first_section

    return ""


def _natural_sort_key(s: str) -> tuple:
    """Generate a sort key for natural sorting of bibliography IDs.

    Args:
        s: String to sort (e.g., "b0", "b1", "b10", "b11")

    Returns:
        Tuple for sorting (e.g., ('b', 0), ('b', 1), ('b', 10), ('b', 11))
    """
    match = re.match(r'([^\d]*)(\d+)', s)
    if match:
        prefix = match.group(1)
        number = int(match.group(2))
        return (prefix, number)
    return (s, 0)


def _format_output(
    main_content: str,
    ref_contents: Dict[str, str],
    bib: Dict[str, dict]
) -> str:
    """Format output with main content and reference sections.

    Args:
        main_content: Main paper section content
        ref_contents: Dict mapping bib_id to introduction content
        bib: Bibliography dict mapping bib_id to bib info (with 'title')

    Returns:
        Formatted output string
    """
    lines = []

    # Section 1: Main content
    lines.append("## content")
    lines.append("")
    lines.append(main_content)
    lines.append("")

    # Section 2: References with introductions
    lines.append("## reference")
    lines.append("")

    # Sort references naturally (b0, b1, ..., b10, b11)
    sorted_refs = sorted(ref_contents.keys(), key=_natural_sort_key)

    for bib_id in sorted_refs:
        # Get title from bibliography
        bib_info = bib.get(bib_id, {})
        title = bib_info.get("title", "")
        year = bib_info.get("year", "")
        if title:
            header = f"### {bib_id} ({title}, {year})"
        else:
            header = f"### {bib_id}"
        lines.append(header)
        lines.append("")
        lines.append(ref_contents[bib_id])
        lines.append("")

    return "\n".join(lines)


def extract_paper_content(
    file_path: str,
    section_keywords: List[str],
    output_path: str,
    source_dir: Optional[str] = None
) -> Tuple[bool, str]:
    """Extract section content from a paper and include Introductions from references.

    Args:
        file_path: Path to paper directory or .tei.xml file
        section_keywords: Keywords to filter sections (e.g., ["Introduction", "Related Work"])
        output_path: Path to write the output file
        source_dir: Optional source directory for PaperImportManager

    Returns:
        Tuple of (success, message)
    """
    # Initialize manager
    manager = PaperImportManager(source_dir=source_dir)

    # Resolve input path
    sanitized_name, tei_path = _resolve_file_path(file_path, manager)
    if not sanitized_name or not tei_path:
        error_msg = f"Input file not found or not in library: {file_path}"
        logger.error(error_msg)
        return False, error_msg

    # Load main paper TEI XML
    root, ns = grobid.load_and_parse_xml_with_ns(tei_path)
    if root is None:
        error_msg = f"Failed to parse TEI XML: {tei_path}"
        logger.error(error_msg)
        return False, error_msg

    # Extract sections from main paper
    sec2bibs, sec2text = grobid.extract_sections_and_references(
        root, ns,
        ref_handling=grobid.RefHandling.REPLACE,
        section_keywords=section_keywords
    )

    # Extract bibliography
    bib = grobid.extract_bibliography(root, ns)

    # Combine all sections into main content
    main_sections = []
    for section_title in sec2text.keys():
        main_sections.append(sec2text[section_title])
    main_content = "\n\n".join(main_sections)

    # Collect all referenced bibliography IDs from sections
    all_referenced_bibs = set()
    for bids in sec2bibs.values():
        all_referenced_bibs.update(bids)

    # Extract Introduction from each referenced paper
    ref_contents = {}
    for bib_id in all_referenced_bibs:
        if bib_id not in bib:
            logger.warning(f"Bibliography ID {bib_id} not found in bibliography")
            continue

        bib_info = bib[bib_id]

        # Find reference paper in library
        result = _find_paper_tei_by_bib(bib_info, manager)
        if result is None:
            logger.warning(f"Reference paper not in library: {bib_info.get('title', '')}")
            continue

        ref_sanitized_name, ref_tei_path = result

        # Extract Introduction from reference paper
        intro_content = _extract_introduction_from_tei(ref_tei_path)
        ref_contents[bib_id] = intro_content

    # Format output
    output = _format_output(main_content, ref_contents, bib)

    # Write to file
    output_file = Path(output_path)
    try:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(output)
    except (IOError, OSError) as e:
        error_msg = f"Failed to write output file: {e}"
        logger.error(error_msg)
        return False, error_msg

    success_msg = f"Extracted content from {sanitized_name} with {len(ref_contents)} reference introductions"
    logger.info(success_msg)
    return True, success_msg


def test_extract_paper_content():
    """Test function for extract_paper_content."""

    file_path = "data/paper_source/LLaMEA_BO_A_Large_Language_Model_Evolutionary_Algorithm_for_Automatically_Generating_Bayesian_Optimization_Algorithms"
    output_path = "data/output/extracted_content_bo.txt"

    file_path = "data/paper_source/Reinforcement_learning_based_motion_imitation_for_physiologically_plausible_musculoskeletal_motor_control"
    output_path = "data/output/extracted_content_rl.txt"

    section_keywords = [
        "introduction",
        "related work", 
        "background",
    ]


    success, message = extract_paper_content(
        file_path=file_path,
        section_keywords=section_keywords,
        output_path=output_path
    )

    if success:
        print(f"Success: {message}")
    else:
        print(f"Error: {message}")