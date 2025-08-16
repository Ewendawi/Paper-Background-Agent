#!/usr/bin/env python3
"""
Translate into English:
Paper Search Module
Paper search script - supports batch searching of papers through multiple APIs and obtaining PDF links

Supported APIs (in order of priority):
1. Semantic Scholar API (preferred)
2. Unpaywall API (OA specialist)
3. Crossref API
4. arXiv API
5. OpenAlex API (fallback)
"""

import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict, field
from pathlib import Path
import logging

from modules.search_client import SemanticScholarClient, UnpaywallClient, ArxivClient, OpenAlexClient, DDGSSearchClient, PaperMatch
from modules.paper_metadata import PaperMetadata

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class SearchStatus:
    FOUND = "found"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"

@dataclass
class SearchResult:
    """Search result for a single paper"""
    title: str
    year: str
    authors: List[str]
    matched: Optional[PaperMatch] = None  # Primary match (backward compat)
    matches: List[PaperMatch] = field(default_factory=list)  # All matches
    status: str = SearchStatus.NOT_FOUND  # found, partial, not_found
    error: Optional[str] = None

    def get_all_matches(self) -> List[PaperMatch]:
        """Get all matches (prioritizing new matches list over legacy matched)"""
        if self.matches:
            return self.matches
        return [self.matched] if self.matched else []

    def to_paper_metadata(self, sanitized_filename: Optional[str] = None, index: int = 0) -> Optional[PaperMetadata]:
        """Convert SearchResult to PaperMetadata.

        Args:
            sanitized_filename: Optional sanitized filename for storage
            index: Index of match to convert (default: 0 for first/primary match)

        Returns:
            PaperMetadata instance if match found, None otherwise
        """
        matches = self.get_all_matches()
        if 0 <= index < len(matches):
            return PaperMetadata.from_paper_match(matches[index], sanitized_filename)
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert SearchResult to dictionary"""
        result = asdict(self)
        if self.matched:
            result["matched"] = asdict(self.matched)
        return result


class PaperSearcher:
    """Paper searcher - integrates multiple APIs and implements fallback logic"""
    _instance: Optional['PaperSearcher'] = None

    def __init__(self, config: Optional[Dict] = None):
        config = config or {}
        search_config = config.get("search", {})

        self.semantic_scholar = SemanticScholarClient(
            api_key=search_config.get("semantic_scholar_api_key"),
            timeout=search_config.get("timeout", 10)
        )
        self.unpaywall = UnpaywallClient(
            email=search_config.get("unpaywall_email"),
            timeout=search_config.get("timeout", 10)
        )
        self.arxiv = ArxivClient(
            timeout=search_config.get("timeout", 10)
        )
        self.openalex = OpenAlexClient(
            mailto=search_config.get("crossref_mailto"),
            user_agent=search_config.get("user_agent", "PaperBg/1.0"),
            timeout=search_config.get("timeout", 10)
        )
        self.ddgs = DDGSSearchClient(
            timeout=search_config.get("timeout", 10)
        )

    @classmethod
    def get_instance(
        cls,
        config: Optional[Dict] = None
    ) -> 'PaperSearcher':
        if cls._instance is None:
            cls._instance = cls(config)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        cls._instance = None

    @classmethod
    def has_instance(cls) -> bool:
        return cls._instance is not None
    
    def search_paper(
        self,
        title: Optional[str] = None,
        doi: Optional[str] = None,
        arxiv_id: Optional[str] = None,
        authors: Optional[List[str]] = None,
        year: Optional[str] = None,
        max_results: int = 1
    ) -> SearchResult:
        """
        Search for a single paper

        Args:
            title: Paper title
            doi: DOI
            arxiv_id: arXiv ID
            authors: List of authors (for validation)
            year: Publication year (for validation)
            max_results: Maximum number of results to return (default: 1)
        Returns:
            SearchResult: Search result
        """

        # Construct title (for logging if not provided)
        paper_title = title or doi or arxiv_id or "Unknown"
        logger.info(f"Searching for: {paper_title}")

        # Prefer exact queries (DOI, arXiv ID)
        # Note: max_results only applies to title searches

        # 1. Try DOI search
        if doi:
            logger.info(f"Trying DOI search: {doi}")
            match = self._try_doi(doi)
            if match and (match.title or match.doi or match.pdfUrl):
                return self._build_result(paper_title, year, authors, [match])

        # 2. Try arXiv ID search
        if arxiv_id:
            logger.info(f"Trying arXiv ID search: {arxiv_id}")
            match = self._try_arxiv(arxiv_id)
            if match and (match.title or match.doi or match.pdfUrl):
                return self._build_result(paper_title, year, authors, [match])

        # 3. Try title search (using fallback chain)
        if title:
            logger.info(f"Trying title search: {title}")
            matches = self._try_title_search(title, year, max_results)
            if matches:
                return self._build_result(title, year, authors, matches)

        # 未找到
        result = SearchResult(
            title=paper_title,
            year=year or "",
            authors=authors or [],
            status="not_found"
        )
        return result

    def _try_doi(self, doi: str) -> Optional[PaperMatch]:
        """Try search by DOI"""
        # Clean DOI
        doi = doi.strip()
        if doi.startswith("https://doi.org/"):
            doi = doi.replace("https://doi.org/", "")
        if doi.startswith("doi:"):
            doi = doi.replace("doi:", "")

        # Try each API
        last_match: PaperMatch = PaperMatch()
        for client in [self.semantic_scholar, self.openalex, self.unpaywall]:
            if client.is_valid() is False:
                continue
            match = client.search_by_doi(doi)
            last_match.merge(match)
            if last_match.pdfUrl:
                break
        return last_match

    def _try_arxiv(self, arxiv_id: str) -> Optional[PaperMatch]:
        """Try search by arXiv ID"""
        # Try Semantic Scholar first (faster)
        last_match: PaperMatch = PaperMatch()
        if self.semantic_scholar.is_valid() :
            match = self.semantic_scholar.search_by_arxiv(arxiv_id)
            last_match.merge(match)
            if last_match.pdfUrl:
                return last_match

        # Try arXiv API next
        match = self.arxiv.search_by_id(arxiv_id)
        last_match.merge(match)

        return last_match

    def _try_title_search(self, title: str, year: Optional[str] = None, max_results: int = 1) -> List[PaperMatch]:
        """Try title search, returning list of matches (simplified - no deduplication)"""
        clients = [
            self.semantic_scholar,
            self.arxiv,
            self.openalex,
            self.ddgs,
        ]

        if max_results == 1:
            # Fast path: use existing single-result logic
            last_match: PaperMatch = PaperMatch()
            for client in clients:
                if client.is_valid() is False:
                    continue
                match = client.search_by_title(title, year)
                last_match.merge(match)
                if last_match.pdfUrl:
                    break
            return [last_match] if last_match.title or last_match.doi or last_match.pdfUrl else []
        else:
            # Multi-result: collect from clients until we have enough
            all_matches = []

            for client in clients:
                if client.is_valid() is False:
                    continue

                matches = client.search_by_title_multi(title, year, max_results)
                all_matches.extend(matches)

                # Return as soon as we have enough results
                if len(all_matches) >= max_results:
                    return all_matches[:max_results]

            return all_matches

    def _build_result(
        self,
        title: str,
        year: Optional[str],
        authors: Optional[List[str]],
        matches: List[PaperMatch],
    ) -> SearchResult:
        """Build search result from list of matches"""
        if not matches:
            return SearchResult(
                title=title,
                year=year or "",
                authors=authors or [],
                status=SearchStatus.NOT_FOUND
            )

        # Check if fully matched (first match determines status)
        status = SearchStatus.FOUND
        if not matches[0].pdfUrl:
            status = SearchStatus.PARTIAL

        return SearchResult(
            title=title,
            year=year or matches[0].year or "",
            authors=authors or [],
            matched=matches[0],
            matches=matches if len(matches) > 1 else [],
            status=status
        )

    def get_pdf_url(self, result: SearchResult) -> Optional[str]:
        if result.matched and result.matched.pdfUrl:
            return result.matched.pdfUrl

        # Try to construct link from DOI
        if result.matched and result.matched.doi:
            # Some open access PDF link patterns
            return f"https://doi.org/{result.matched.doi}"

        return None


# if __name__ == "__main__":
#     searcher = PaperSearcher.get_instance()

#     # Example searches
#     queries = [
#         # {"title": "Attention Is All You Need"},
#         # {"doi": "10.1038/s41586-020-2649-2"},
#         # {"arxiv_id": "1706.03762"},
#         # {"title": "Nonexistent Paper Title 12345"},
#         # {"title": "reinforcement learning"},
#         {"title": "llamea"}
#     ]

#     for query in queries:
#         result = searcher.search_paper(
#             title=query.get("title"),
#             doi=query.get("doi"),
#             arxiv_id=query.get("arxiv_id"),
#             max_results=10
#         )
#         print(f"Search Query: {query}")
#         print(f"Result: {result.to_dict()}")
#         print("-" * 40)

