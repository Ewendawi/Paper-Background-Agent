"""
Discovery Tools - Paper search, import, and library management.

This module contains tools for discovering and importing papers from
various sources including local files, arXiv, DOI, and online searches.
"""

import logging
from pathlib import Path
from typing import Optional
import asyncio
import os
import re
from urllib.parse import urlparse


from ._common import (
    PaperImportManager,
    ToolContext,
    load_config,
    sanitize_title,
    search_paper,
    detect_input_type,
    InputType,
    download_paper_pdfs,
    download_pdf_file,
    logger,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Public Discovery Tools
# ============================================================================

def list_library_tool(tool_context: ToolContext) -> str:
    """List all papers currently in the paper library.

    Returns:
        A formatted list of all imported papers with their metadata.
    """
    manager = PaperImportManager.get_instance()
    papers = manager.list_papers()

    if not papers:
        return "No papers found in the library."

    result = ["## Papers in Library\n"]
    for paper_name in papers:
        paper_info = manager.lookup_by_filename(paper_name)
        if paper_info and paper_info.get("metadata"):
            metadata = paper_info["metadata"]
            result.append(f"### {paper_name}")
            result.append(f"  - Title: {metadata.title}")
            if metadata.authors:
                result.append(f"  - Authors: {', '.join(metadata.authors[:3])}" +
                             (f" et al." if len(metadata.authors) > 3 else ""))
            if metadata.year:
                result.append(f"  - Year: {metadata.year}")
            result.append("")

    return "\n".join(result)


def search_local_tool(
    filename: str,
    tool_context: ToolContext,
    threshold: float = 0.8,
) -> str:
    """Fuzzy search for papers in the library by filename.

    Args:
        filename: The filename or partial title to search for.
        threshold: Similarity threshold (0.0 to 1.0) for matching (default: 0.8)

    Returns:
        A formatted list of matching papers with their metadata.
    """
    manager = PaperImportManager.get_instance()
    matches = manager.fuzzy_find_by_filename(filename, threshold)

    if not matches:
        return f"No fuzzy matches found for '{filename}' with threshold {threshold}."

    result = [f"## Fuzzy Matches for '{filename}' (threshold: {threshold})\n"]
    for paper_name in matches:
        paper_info = manager.lookup_by_filename(paper_name)
        if paper_info and paper_info.get("metadata"):
            metadata = paper_info["metadata"]
            result.append(f"### {paper_name}")
            result.append(f"  - Title: {metadata.title}")
            if metadata.authors:
                result.append(f"  - Authors: {', '.join(metadata.authors[:3])}" +
                             (f" et al." if len(metadata.authors) > 3 else ""))
            if metadata.year:
                result.append(f"  - Year: {metadata.year}")
            result.append("")

    return "\n".join(result)


def search_online_tool(
    query: str,
    tool_context: ToolContext,
    max_results: int = 10,
) -> str:
    """Search for papers by identifier, title, author, or keywords.

    This tool handles multiple input types:
    - DOI (e.g., "10.1234/example")
    - arXiv ID (e.g., "2301.12345" or "arXiv:2301.12345")
    - Title, author, or keywords

    Searches multiple academic sources (Semantic Scholar, arXiv, OpenAlex,
    Unpaywall) to find papers matching the query.

    Args:
        query: The search query - can be DOI, arXiv ID, URL, title, author, or keywords
        max_results: Maximum number of results to return (default: 10)

    Returns:
        A formatted list of search results with title, authors, year, and availability.
        Results are stored in last_search_results for use with import_paper_tool.
    """
    try:
        # Load config for searcher
        config_path = tool_context.state.get("config_path", "config/config.json")
        config = load_config(config_path)
        searcher = search_paper.PaperSearcher.get_instance(config)

        # Detect input type
        input_type, data = detect_input_type(query)

        results_list = []

        # Route to appropriate search based on input type
        if input_type == InputType.ARXIV_ID:
            result = searcher.search_paper(arxiv_id=data["arxiv_id"])
        elif input_type == InputType.DOI:
            result = searcher.search_paper(doi=data["doi"])
        else:  # TITLE or keywords
            result = searcher.search_paper(title=query, max_results=max_results)

        # Process all search results
        matches = result.get_all_matches()
        for matched in matches:
            results_list.append({
                "title": matched.title or query,
                "authors": matched.authors or [],
                "year": matched.year or "Unknown",
                "doi": matched.doi or "N/A",
                "arxiv": matched.arxivId or "N/A",
                "pdf_url": matched.pdfUrl or "N/A",
                "source": matched.source or "Unknown"
            })

        # Store search results in session state for potential download
        tool_context.state["last_search_results"] = results_list

        if not results_list:
            return f"No papers found for query: '{query}'"

        output = [f"## Search Results for '{query}'\n"]
        for i, paper in enumerate(results_list, 1):
            output.append(f"{i}. **{paper['title']}**")
            if paper['authors']:
                output.append(f"   - Authors: {', '.join(paper['authors'][:3])}" +
                             (f" et al." if len(paper['authors']) > 3 else ""))
            output.append(f"   - Year: {paper['year']}")
            output.append(f"   - Source: {paper['source']}")
            if paper['doi'] != "N/A":
                output.append(f"   - DOI: {paper['doi']}")
            if paper['arxiv'] != "N/A":
                output.append(f"   - arXiv: {paper['arxiv']}")
            if paper['pdf_url'] != "N/A":
                output.append(f"   - PDF Available: Yes")
            output.append("")

        output.append("**To import, use import_paper_tool with the index number(s).**")
        output.append("Example: import_paper_tool with indices=\"1\" or indices=\"1,3,5\"")

        return "\n".join(output)

    except Exception as e:
        logger.error(f"Error searching for papers: {e}")
        return f"Error searching for papers: {str(e)}"


def smart_search_tool(
    query: str,
    tool_context: ToolContext,
    threshold: float = 0.8,
    max_results: int = 10,
) -> str:
    """Intelligently search for papers by checking local library first.

    This tool automatically:
    1. Searches local library using fuzzy matching
    2. If found locally: shows local results with option to search online
    3. If not found locally: automatically searches online databases

    Use this tool when a user provides a paper title, DOI, arXiv ID, or
    keywords and wants to find a paper. It saves time by checking the local
    library first before making online API calls.

    Args:
        query: Paper title, DOI, arXiv ID, URL, or search keywords
        threshold: Fuzzy match threshold for local search (0.0-1.0, default 0.8)
        max_results: Max online results if local search fails (default 10)

    Returns:
        Formatted search results from local or online search with guidance
        on next steps.
    """
    manager = PaperImportManager.get_instance()

    # Step 1: Check local library first
    local_matches = manager.fuzzy_find_by_filename(query, threshold)

    if local_matches:
        # Found locally - show results and note online option
        result = [f"## Found in Local Library for '{query}'\n"]
        result.append("The following paper(s) match your search in your local library:\n")

        for paper_name in local_matches:
            paper_info = manager.lookup_by_filename(paper_name)
            if paper_info and paper_info.get("metadata"):
                metadata = paper_info["metadata"]
                result.append(f"### {paper_name}")
                result.append(f"  - Title: {metadata.title}")
                if metadata.authors:
                    result.append(f"  - Authors: {', '.join(metadata.authors[:3])}" +
                                 (f" et al." if len(metadata.authors) > 3 else ""))
                if metadata.year:
                    result.append(f"  - Year: {metadata.year}")
                result.append("")

        result.append("**Would you like to:**")
        result.append("- Use one of these local papers? (Tell me which one)")
        result.append("- Search online for a newer/different version? (Say 'Search online')")
        result.append("")
        result.append("*To search online despite the local match, use search_online_tool directly.*")

        return "\n".join(result)

    # Step 2: Not found locally - search online automatically
    result = [f"## Not Found Locally - Searching Online for '{query}'\n"]
    result.append("No matches found in your local library.")
    result.append("Searching online databases (Semantic Scholar, arXiv, OpenAlex)...\n")

    # Delegate to search_online_tool for the actual online search
    online_result = search_online_tool(query, tool_context, max_results)

    # Combine the messages
    return "\n".join(result) + "\n\n" + online_result


def import_paper_tool(
    tool_context: ToolContext,
    indices: Optional[str] = None,
    titles: Optional[str] = None,
) -> str:
    """import papers from the last search results.
    Args:
        indices: Comma-separated list of result indices to import (e.g., "1,3,5")
        titles: Comma-separated list of paper titles to import (e.g., "Title A,Title B")

    Returns:
        A summary of import results.
    """
    try:
        last_results = tool_context.state.get("last_search_results", [])
        if not last_results:
            return "No search results available. Please search for papers first."

        manager = PaperImportManager.get_instance()
        temp_dir = tool_context.state.get("temp_dir", "data/temp_downloads")
        Path(temp_dir).mkdir(parents=True, exist_ok=True)

        # Determine which papers to download
        papers_to_download = []
        if indices:
            idx_list = [int(x.strip()) - 1 for x in indices.split(",")]
            for idx in idx_list:
                if 0 <= idx < len(last_results):
                    papers_to_download.append(last_results[idx])
        elif titles:
            title_list = [t.strip() for t in titles.split(",")]
            for paper in last_results:
                if any(title.lower() in paper['title'].lower() for title in title_list):
                    papers_to_download.append(paper)
        else:
            # Download all papers
            papers_to_download = last_results

        if not papers_to_download:
            return "No papers matched the selection criteria."

        # Convert to PaperMetadata for download function
        from modules.paper_metadata import PaperMetadata
        metadatas = []
        for paper in papers_to_download:
            if paper['pdf_url'] and paper['pdf_url'] != "N/A":
                metadata = PaperMetadata(
                    title=paper['title'],
                    authors=paper['authors'],
                    year=int(paper['year']) if paper['year'] != "Unknown" else None,
                    doi=paper['doi'] if paper['doi'] != "N/A" else None,
                    arxiv_id=paper['arxiv'] if paper['arxiv'] != "N/A" else None,
                    pdf_url=paper['pdf_url']
                )
                metadatas.append(metadata)

        if not metadatas:
            return "No PDF URLs available for the selected papers."

        # Import papers
        downloaded, failed = download_paper_pdfs(
            metadatas=metadatas,
            manager=manager,
            temp_dir=temp_dir,
            import_file=True,
            max_workers=4
        )

        # clean up temp dir
        for file in Path(temp_dir).glob("*"):
            file.unlink()

        results = [f"## Import Results\n"]

        results.append(f"Successfully imported {len(downloaded)} papers:")
        results.extend(f"  - {m.title}" for m in downloaded)

        if failed:
            results.append(f"\nFailed to import {len(failed)} papers:")
            results.extend(f"  - {m.title}" for m in failed)

        return "\n".join(results)
    except Exception as e:
        logger.error(f"Error importing papers: {e}")
        return f"Error importing papers: {str(e)}"

def import_url_tool(
    tool_context: ToolContext,
    urls: str,
) -> str:
    """Import papers from direct PDF URLs.

    Args:
        urls: Comma-separated list of direct PDF URLs.

    Returns:
        A summary of import results with per-URL status.
    """
    if not urls:
        return "No URLs provided."

    url_parts = [part.strip() for part in re.split(r"[,\n]+", urls) if part.strip()]
    if not url_parts:
        return "No URLs provided."

    seen_urls = set()
    url_list = []
    for url in url_parts:
        if url not in seen_urls:
            seen_urls.add(url)
            url_list.append(url)

    manager = PaperImportManager.get_instance()
    temp_dir = tool_context.state.get("temp_dir", "data/temp_url_imports")
    Path(temp_dir).mkdir(parents=True, exist_ok=True)

    results = []
    used_filenames = set()

    for idx, url in enumerate(url_list, 1):
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            results.append((url, False, "Invalid URL (must be http/https)."))
            continue

        filename = Path(parsed.path).name or f"paper_{idx}.pdf"
        stem, ext = os.path.splitext(filename)
        if not stem:
            stem = f"paper_{idx}"
        if ext.lower() != ".pdf":
            ext = ".pdf"

        safe_stem = sanitize_title(stem) or f"paper_{idx}"
        candidate = f"{safe_stem}{ext}"
        counter = 2
        while candidate in used_filenames:
            candidate = f"{safe_stem}_{counter}{ext}"
            counter += 1
        used_filenames.add(candidate)

        output_path = Path(temp_dir) / candidate
        downloaded = download_pdf_file(url, str(output_path))
        if not downloaded:
            results.append((url, False, "Download failed."))
            continue

        sanitized_name, message = manager.import_file(str(output_path))

        try:
            output_path.unlink()
        except FileNotFoundError:
            pass

        if not sanitized_name:
            error_message = message or "Unknown error."
            results.append((url, False, f"Import failed: {error_message}"))
            continue

        if message:
            results.append((url, True, f"Imported as {sanitized_name}. {message}"))
        else:
            results.append((url, True, f"Imported as {sanitized_name}."))

    success_count = sum(1 for _, ok, _ in results if ok)
    failure_count = len(results) - success_count

    output = ["## Import Results from URL(s)\n"]
    output.append(f"Success: {success_count}")
    output.append(f"Failed: {failure_count}\n")

    for url, ok, message in results:
        status = "SUCCESS" if ok else "FAILED"
        output.append(f"- [{status}] {url}")
        output.append(f"  - {message}")

    return "\n".join(output)


async def import_artifact_tool(
    tool_context: ToolContext,
    artifact_name: str,
) -> str:
    """Import an uploaded PDF artifact into the paper library.

    When users upload PDF files through the chat interface, they are saved
    as artifacts by the SaveFilesAsArtifactsPlugin. Use this tool to import
    those artifacts into the paper library for processing and analysis.

    Args:
        artifact_name: Name of the artifact to import.

    Returns:
        Import result message with paper details.
    """
    try:
        manager = PaperImportManager.get_instance()

        # Load the artifact
        try:
            artifact_part = await tool_context.load_artifact(artifact_name)
        except KeyError:
            return f"Artifact '{artifact_name}' not found."

        # Check if it's a PDF
        if not artifact_part.inline_data:
            return f"Artifact '{artifact_name}' does not contain inline data."

        mime_type = artifact_part.inline_data.mime_type or ""
        if "pdf" not in mime_type.lower() and not artifact_name.lower().endswith(".pdf"):
            return f"Artifact '{artifact_name}' is not a PDF file (mime type: {mime_type}). Only PDF artifacts can be imported."

        # Create temp directory for artifact
        temp_dir = Path("data/temp_artifacts")
        temp_dir.mkdir(parents=True, exist_ok=True)

        # Save artifact bytes to temp file
        temp_path = temp_dir / artifact_name
        pdf_bytes = artifact_part.inline_data.data
        temp_path.write_bytes(pdf_bytes)

        # Import using PaperImportManager (runs GROBID processing)
        sanitized_name, message = manager.import_file(str(temp_path))

        # Clean up temp file
        temp_path.unlink()

        if not sanitized_name:
            return f"Failed to import artifact '{artifact_name}': {message}"

        # Get paper info
        paper_info = manager.lookup_by_filename(sanitized_name)
        result = [f"## Imported Artifact: {artifact_name}\n"]
        result.append(f"**Paper ID:** {sanitized_name}")

        if paper_info and paper_info.get("metadata"):
            metadata = paper_info["metadata"]
            result.append(f"**Title:** {metadata.title}")
            if metadata.authors:
                result.append(f"**Authors:** {', '.join(metadata.authors[:3])}" +
                             (f" et al." if len(metadata.authors) > 3 else ""))
            if metadata.year:
                result.append(f"**Year:** {metadata.year}")
            result.append(f"\n{message}")

        return "\n".join(result)

    except Exception as e:
        logger.error(f"Error importing artifact: {e}")
        return f"Error importing artifact: {str(e)}"

__all__ = [
    # Public tools
    "list_library_tool",
    "search_local_tool",
    "search_online_tool",
    "smart_search_tool",
    "import_paper_tool",
    "import_url_tool",
    "import_artifact_tool",
]
