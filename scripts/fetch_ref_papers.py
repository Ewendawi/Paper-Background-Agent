#!/usr/bin/env python3
"""
Fetch Papers Referenced in Specified Sections

This is the main orchestration module for fetching referenced papers.
It coordinates the workflow by calling step functions from specialized modules.

Architecture:
    This is a thin orchestration layer that delegates to focused modules:
    - import_papers: Import input PDFs
    - extract_references: Extract references from sections
    - search_for_papers: Search for papers via APIs
    - import_search_results: Import search results as metadata
    - download_pdfs: Download PDF files
    - import_downloaded_papers: Import downloaded PDFs

Usage:
    from fetch_ref_papers import fetch_references

    results = fetch_references(
        file_paths=["paper1.pdf", "paper2.pdf"],
        section_keywords=["Introduction"],
        temp_dir="data/temp_refs",
        download=True
    )
"""

import logging
from pathlib import Path
from typing import List, Optional, Dict, Any, Callable

from modules.paper_import import PaperImportManager
from modules.search_paper import PaperSearcher, PaperMetadata, SearchResult, SearchStatus
from modules.utils import load_config

# Import step modules
from tools.extract_references import extract_section_references
import tools.search_for_papers as search_for_papers
import tools.download_pdfs as download_pdfs

# Constants
DEFAULT_TEMP_DIR = "data/temp_refs"
GROBID_OUTPUT_DIR = "grobid_output"
DEBUG_DATA_DIR = "data/debug"
DEFAULT_SECTION_KEYWORDS = ["Introduction"]

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def _cleanup_temp_files(temp_dir: str) -> None:
    """
    Delete all files in temp directory and remove the directory.

    Args:
        temp_dir: Path to temporary directory to clean up
    """
    temp_path = Path(temp_dir)
    if not temp_path.exists():
        return

    for f in temp_path.iterdir():
        try:
            f.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete temp file {f}: {e}")
    try:
        temp_path.rmdir()
    except Exception as e:
        logger.warning(f"Failed to delete temp directory {temp_path}: {e}")


def fetch_references(
    file_path: str,
    section_keywords: List[str] = DEFAULT_SECTION_KEYWORDS,
    temp_dir: str = DEFAULT_TEMP_DIR,
    download: bool = True,
    config_path: str = "config/config.json",
    limits: Optional[int] = None,
    progress_callback: Optional[Callable] = None
) -> Dict[str, Any]:

    results = {
        "imported_paper": "",
        "all_references": {},
        "search_results": {},
        "downloaded_count": 0,
        "temp_dir": temp_dir
    }

    logger.info("Processing PDF file...")
    # Initialize manager and searcher
    manager = PaperImportManager.get_instance()
    config = load_config(config_path)
    searcher = PaperSearcher.get_instance(config)

    # Import input PDF
    sanitized_name, message = manager.import_file(file_path)
    results["imported_paper"] = sanitized_name

    if not sanitized_name:
        logger.warning("No files were imported")
        return results

    # Extract references from specified sections
    all_references = extract_section_references(
        [sanitized_name], section_keywords, manager=manager
    )
    results["all_references"] = all_references
    if not all_references:
        logger.warning("No references found in specified sections")
        return results

    # Search for papers via APIs (with local cache check)
    search_results = search_for_papers.search_papers(
        all_references, searcher,
        manager=manager,
        import_metadata=True,
        force_search=False,
        progress_callback=progress_callback
    )
    results["search_results"] = search_results

    # Save unfound results for debugging
    unfound_path = Path(DEBUG_DATA_DIR) / "unfound_references.json"
    unfound_refs = {k: v for k, v in search_results.items() if v.status != SearchStatus.FOUND}
    if unfound_refs:
        import json
        unfound_path.parent.mkdir(parents=True, exist_ok=True)
        with open(unfound_path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in unfound_refs.items()}, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved unfound references to {unfound_path}")

    metadatas: List[PaperMetadata] = []
    for ref_key, search_result in search_results.items():
        if search_result.matched and search_result.status == SearchStatus.FOUND:
            metadata = search_result.to_paper_metadata()
            if metadata:
                metadatas.append(metadata)
        
    # Download PDFs, import them, and cleanup (if download=True)
    if download:
        downloaded, failed = download_pdfs.download_paper_pdfs(
            metadatas, manager, temp_dir,
            import_file=True,
            max_workers=0,
            limits=limits,
            progress_callback=progress_callback
        )
        results["downloaded_count"] = len(downloaded)
        results["failed_count"] = len(failed)
        _cleanup_temp_files(temp_dir)

    return results


def test_fetch_references():
    # file_path="data/samples/2503.14637v1.pdf"

    file_path="data/samples/2503.14637v1.pdf"

    # file_path="data/samples/ASE_Large_Scale_Reusable_Adversarial_Skill_Embeddings_for_Physically_Simulated_Characters.pdf"

    # Test with existing PDF files
    results = fetch_references(
        file_path=file_path,
        section_keywords=[
            "introduction",
            "related work", 
            "background",
            # "LLaMEA-BO"
        ],
        temp_dir="data/temp_refs",
        download=True,
        limits=8
    )

    print(f"Imported: {results['imported_paper']}")
    print(f"References: {len(results['all_references'])}")
    print(f"Downloaded: {results['downloaded_count']}")