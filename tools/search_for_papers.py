#!/usr/bin/env python3
"""
Search for Papers Module

Searches for papers via APIs with local cache optimization.

This module handles:
- Checking local cache for existing papers
- Searching via APIs for non-existing papers
- Returning search_results dict
"""

import logging
from typing import Dict, Any, Optional, Callable

from modules.paper_import import PaperImportManager
import modules.search_paper as search_paper
from modules.search_paper import PaperMatch, SearchStatus

logger = logging.getLogger(__name__)

# Progress callback type: (stage, current, total, status, item_key, message, extra) -> None
ProgressCallback = Callable[
    [str, int, int, str, str, Optional[str], Optional[dict]],
    None
]

def _notify_progress(
    callback: Optional[ProgressCallback],
    current: int,
    total: int,
    status: str,
    item_key: str,
    message: Optional[str] = None,
    extra: Optional[dict] = None
) -> None:
    if callback:
        callback(
            stage='search',
            current=current,
            total=total,
            status=status,
            item_key=item_key,
            message=message,
            extra=extra
        )

def print_stats(stats: Dict[str, Any]) -> None:
    """Print search statistics"""
    print("\n" + "=" * 50)
    print("SEARCH STATISTICS")
    print("=" * 50)
    print(f"Total:     {stats['total']}")
    print(f"Found:     {stats['found']} ({stats['found']/max(stats['total'],1)*100:.1f}%)")
    print(f"Partial:   {stats['partial']} ({stats['partial']/max(stats['total'],1)*100:.1f}%)")
    print(f"Not found: {stats['not_found']} ({stats['not_found']/max(stats['total'],1)*100:.1f}%)")
    print("\nBy source:")
    for source, count in stats["by_source"].items():
        if count > 0:
            print(f"  {source}: {count}")
    print("=" * 50 + "\n")

class SearchStat:
    def __init__(self):
        self.total = 0
        self.found = 0
        self.partial = 0
        self.not_found = 0
        self.by_source: Dict[str, int] = {}

    def print(self):
        print("\n" + "=" * 50)
        print("SEARCH STATISTICS")
        print("=" * 50)
        print(f"Total:     {self.total}")
        print(f"Found:     {self.found} ({self.found/max(self.total,1)*100:.1f}%)")
        print(f"Partial:   {self.partial} ({self.partial/max(self.total,1)*100:.1f}%)")
        print(f"Not found: {self.not_found} ({self.not_found/max(self.total,1)*100:.1f}%)")
        print("\nBy source:")
        for source, count in self.by_source.items():
            if count > 0:
                print(f"  {source}: {count}")
        print("=" * 50 + "\n")

def search_papers(
    all_references: Dict[str, dict],
    searcher: search_paper.PaperSearcher,
    manager: Optional[PaperImportManager] = None,
    import_metadata: bool = True,
    force_search: bool = False,
    progress_callback: Optional[ProgressCallback] = None
) -> Dict[str, search_paper.SearchResult]:
    """
    Search for papers via APIs with local cache optimization.

    Args:
        all_references: Dictionary mapping ref_key to reference info
        manager: PaperImportManager instance for looking up existing papers
        searcher: PaperSearcher instance for API searches
        force_search: If True, always perform API search even if paper exists locally
    Returns:
        Dictionary mapping ref_key to SearchResult
    """
    search_results = {}
    stats = SearchStat()
    stats.total = len(all_references)

    if manager is None:
        manager = PaperImportManager.get_instance()

    for idx, (ref_key, ref_info) in enumerate(all_references.items(), 1):
        _notify_progress(
            progress_callback,
            current=idx,
            total=stats.total,
            status='processing',
            item_key=ref_key
        )
        # Check if paper already exists by title lookup
        ref_title = ref_info.get("title")
        if ref_title and not force_search:
            existing_metadata = manager.lookup_metadata_by_filename(ref_title)
            if existing_metadata and existing_metadata.pdf_url is not None:
                # Paper exists - skip API search, create SearchResult from metadata
                logger.info(f"Paper already exists (skipping search): {ref_title}")
                search_results[ref_key] = search_paper.SearchResult(
                    title=ref_title,
                    year=ref_info.get("year", ""),
                    authors=ref_info.get("authors", []),
                    matched=PaperMatch(
                        title=existing_metadata.title,
                        doi=existing_metadata.doi,
                        arxivId=existing_metadata.arxiv_id,
                        year=str(existing_metadata.year) if existing_metadata.year else None,
                        authors=existing_metadata.authors,
                        pdfUrl=existing_metadata.pdf_url,
                        url=existing_metadata.url
                    ),
                    status=SearchStatus.FOUND
                )
                stats.found += 1
                _notify_progress(
                    progress_callback,
                    current=idx,
                    total=stats.total,
                    status='skipped',
                    item_key=ref_key,
                    message=f"Found locally: {ref_title}"
                )
                continue

        # Paper not found locally - proceed with API search
        result = searcher.search_paper(
            title=ref_info.get("title"),
            doi=ref_info.get("idnos", {}).get("doi"),
            arxiv_id=ref_info.get("idnos", {}).get("arXiv"),
            year=ref_info.get("year"),
            authors=ref_info.get("authors")
        )
        search_results[ref_key] = result
        if result.status == SearchStatus.FOUND:
            stats.found += 1
            if result.matched.source in stats.by_source:
                stats.by_source[result.matched.source] += 1
            else:
                stats.by_source[result.matched.source] = 1

            if import_metadata:
                # Import metadata into local cache
                metadata = result.to_paper_metadata()
                if metadata:
                    sanitized_name, message = manager.import_from_metadata(metadata)
                    if sanitized_name:
                        logger.info(f"Imported from search: {result.matched.title} -> {sanitized_name}")
                    else:
                        logger.warning(f"Failed to import from search for {result.matched.title}: {message}")

            _notify_progress(
                progress_callback,
                current=idx,
                total=stats.total,
                status='completed',
                item_key=ref_key,
                message=f"Found: {result.matched.title}",
                extra={'source': result.matched.source}
            )
        elif result.status == SearchStatus.PARTIAL:
            stats.partial += 1
            _notify_progress(
                progress_callback,
                current=idx,
                total=stats.total,
                status='completed',
                item_key=ref_key,
                message=f"Partial match: {result.title}",
                extra={'partial': True, 'source': result.matched.source if result.matched else None}
            )
        else:
            stats.not_found += 1
            _notify_progress(
                progress_callback,
                current=idx,
                total=stats.total,
                status='failed',
                item_key=ref_key,
                message=f"Not found: {result.title}"
            )

    stats.print()
    return search_results
