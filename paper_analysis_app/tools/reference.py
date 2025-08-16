"""
Reference Tools - Import references from paper sections.
"""

import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

from ._common import (
    PaperImportManager,
    ToolContext,
    load_config,
    logger,
)

# Import core modules
import modules.search_paper as search_paper
from modules.search_paper import PaperSearcher, SearchStatus

# Import workflow functions from tools/
import tools.extract_references as extract_references
import tools.search_for_papers as search_for_papers
import tools.download_pdfs as download_pdfs

# Constants
DEFAULT_TEMP_DIR = "data/temp_refs"
DEBUG_DATA_DIR = "data/debug"


def import_references_tool(
    filename: str,
    tool_context: ToolContext,
    sections: str = "Introduction, Related Work, Background",
    limits: Optional[int] = None,
) -> str:
    """Import references from specified sections of a paper.

    This tool extracts bibliography entries from specified sections of a paper,
    searches for each reference online via multiple APIs (Semantic Scholar, arXiv,
    OpenAlex), downloads PDFs of found papers, and imports them into the library.

    Args:
        filename: The paper filename or title to extract references from.
                  Uses fuzzy matching to find papers in the library.
        sections: Comma-separated section keywords to extract references from
                  (default: "Introduction, Related Work, Background"). Examples: "Introduction", "Introduction,Related Work"
        limits: Maximum number of PDFs to download (default: None = all found papers)

    Returns:
        A summary of the imported references including:
        - Paper that was processed
        - Number of references extracted
        - Number of papers found online
        - Number of PDFs downloaded
        - Unfound references 
    """
    try:
        manager = PaperImportManager.get_instance()

        # Step 1: Find the paper in the library using fuzzy matching
        papers = manager.fuzzy_find_by_filename(filename, threshold=0.6)

        if not papers:
            return f"Paper '{filename}' not found in the library. Please import it first using the discovery agent."

        if len(papers) > 1:
            result = [f"Multiple papers match '{filename}':\n"]
            for i, paper in enumerate(papers, 1):
                paper_info = manager.lookup_by_filename(paper)
                if paper_info and paper_info.get("metadata"):
                    metadata = paper_info["metadata"]
                    result.append(f"{i}. {paper}")
                    result.append(f"   Title: {metadata.title}")
            result.append("\nPlease specify which paper to use by providing a more specific filename.")
            return "\n".join(result)

        sanitized_name = papers[0]
        paper_info = manager.lookup_by_filename(sanitized_name)

        result = [f"## Importing References from: {sanitized_name}\n"]

        if paper_info and paper_info.get("metadata"):
            metadata = paper_info["metadata"]
            result.append(f"**Title:** {metadata.title}")
            if metadata.authors:
                result.append(f"**Authors:** {', '.join(metadata.authors[:3])}" +
                             (f" et al." if len(metadata.authors) > 3 else ""))
            if metadata.year:
                result.append(f"**Year:** {metadata.year}")
            result.append("")

        # Step 2: Extract references from specified sections
        section_keywords = [s.strip() for s in sections.split(",")]
        result.append(f"**Extracting references from sections:** {', '.join(section_keywords)}")
        result.append("")

        all_references = extract_references.extract_section_references(
            [sanitized_name], section_keywords, manager=manager
        )

        if not all_references:
            return "\n".join(result) + "No references found in the specified sections."

        result.append(f"**Total references extracted:** {len(all_references)}")
        result.append("")

        # Step 3: Search for papers via APIs (with local cache check)
        config_path = tool_context.state.get("config_path", "config/config.json")
        config = load_config(config_path)
        searcher = PaperSearcher.get_instance(config)

        result.append("**Searching for papers online...**")
        result.append("")

        search_results = search_for_papers.search_papers(
            all_references, searcher,
            manager=manager,
            import_metadata=True,
            force_search=False,
        )

        # Count results by status
        found_count = sum(1 for r in search_results.values() if r.status == SearchStatus.FOUND)
        partial_count = sum(1 for r in search_results.values() if r.status == SearchStatus.PARTIAL)
        not_found_count = sum(1 for r in search_results.values() if r.status == SearchStatus.NOT_FOUND)

        result.append(f"**Search results:**")
        result.append(f"  - Found: {found_count}")
        result.append(f"  - Partial (metadata only): {partial_count}")
        result.append(f"  - Not found: {not_found_count}")
        result.append("")

        # Save unfound results for debugging
        unfound_refs = {k: v for k, v in search_results.items() if v.status != SearchStatus.FOUND}

        # Step 4: Download PDFs (if requested)
        downloaded_count = 0
        metadatas: List[search_paper.PaperMetadata] = []
        for ref_key, search_result in search_results.items():
            if search_result.matched and search_result.status == SearchStatus.FOUND:
                metadata = search_result.to_paper_metadata()
                if metadata:
                    metadatas.append(metadata)

        if metadatas:
            temp_dir = tool_context.state.get("temp_dir", DEFAULT_TEMP_DIR)
            result.append(f"**Downloading PDFs...** (limit: {limits if limits else 'no limit'})")
            result.append("")

            downloaded, failed = download_pdfs.download_paper_pdfs(
                metadatas, manager, temp_dir,
                import_file=True,
                max_workers=4,
                limits=limits,
            )
            downloaded_count = len(downloaded)

            # Clean up temp directory
            temp_path = Path(temp_dir)
            if temp_path.exists():
                for f in temp_path.iterdir():
                    try:
                        f.unlink()
                    except Exception:
                        pass

            result.append(f"**Successfully imported {downloaded_count} papers:**")

        # Summary
        result.append("**Summary:**")
        result.append(f"  - Paper: {sanitized_name}")
        result.append(f"  - References extracted: {len(all_references)}")
        result.append(f"  - Papers found: {found_count}")
        result.append(f"  - Papers imported: {downloaded_count}")
        if unfound_refs:
            result.append(f"  - Unfound references: {len(unfound_refs)}")
            for ref_key, search_result in unfound_refs.items():
                result.append(f"    {search_result.title}")
        if failed:
            result.append(f"  - Failed to import: {len(failed)}")
            for m in failed:
                result.append(f"    {m.title}: {m.pdf_url}")

        return "\n".join(result)

    except Exception as e:
        logger.error(f"Error importing references: {e}")
        return f"Error importing references: {str(e)}"


__all__ = [
    "import_references_tool",
]
