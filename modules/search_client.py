import json
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from pathlib import Path
import logging
from datetime import datetime

import requests
import arxiv

from modules.utils import compute_title_similarity_with_year

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_year(year: Optional[str]) -> Optional[int]:
    """
    Extract year from date string

    Supported date formats:
    - "2017" -> 2017
    - "2017-02" -> 2017
    - "2017-02-15" -> 2017
    - None -> None

    Args:
        year: Year or date string

    Returns:
        Integer year or None
    """
    if not year:
        return None

    year = str(year).strip()

    # Try parsing different date formats
    date_formats = [
        "%Y-%m-%d",   # 2017-02-15
        "%Y-%m",      # 2017-02
        "%Y",         # 2017
    ]

    for fmt in date_formats:
        try:
            dt = datetime.strptime(year, fmt)
            return dt.year
        except ValueError:
            continue

    # If all formats fail, try extracting the first 4 digits as a fallback
    match = re.match(r'(\d{4})', year)
    if match:
        return int(match.group(1))

    return None

class PaperSource:
    """Enumeration of paper sources"""
    NONE = "none"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    UNPAYWALL = "unpaywall"
    CROSSREF = "crossref"
    ARXIV = "arxiv"
    OPENALEX = "openalex"
    LOCAL = "local"
    DDGS = "ddgs"

@dataclass
class PaperMatch:
    """Paper match result from search APIs"""
    source: str = PaperSource.NONE  # semantic_scholar, crossref, arxiv, openalex, local
    doi: Optional[str] = None
    arxivId: Optional[str] = None
    title: Optional[str] = None
    abstract: Optional[str] = None
    year: Optional[str] = None
    authors: Optional[List[str]] = None
    citationCount: Optional[int] = None
    pdfUrl: Optional[str] = None
    url: Optional[str] = None  # Paper homepage URL

    def merge(self, other: Optional['PaperMatch']) -> 'PaperMatch':
        """Merge another PaperMatch into this one, preferring non-None values"""
        if not other:
            return self
        for field in asdict(self).keys():
            value = getattr(other, field)
            if value is not None:
                setattr(self, field, value)
        return self


class SearchClient:
    def is_valid(self) -> bool:
        return True

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        raise NotImplementedError

    def search_by_title_multi(self, title: str, year: Optional[str] = None, max_results: int = 5) -> List[PaperMatch]:
        """Search by title returning multiple results"""
        raise NotImplementedError

    def search_by_doi(self, doi: str) -> Optional[PaperMatch]:
        raise NotImplementedError

    def search_by_arxiv(self, arxiv_id: str) -> Optional[PaperMatch]:
        raise NotImplementedError

class SemanticScholarClient(SearchClient):
    """Semantic Scholar API client"""

    BASE_URL = "https://api.semanticscholar.org/graph/v1"

    def __init__(self, api_key: Optional[str] = None, timeout: int = 10):
        self.api_key = api_key
        self.timeout = timeout
        self.headers = {}
        if api_key:
            self.headers["x-api-key"] = api_key

    def is_valid(self) -> bool:
        """Check if API Key is valid"""
        return self.api_key is not None

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        """Search by title"""
        matches = self.search_by_title_multi(title, year, max_results=1)
        return matches[0] if matches else None

    def search_by_title_multi(self, title: str, year: Optional[str] = None, max_results: int = 5) -> List[PaperMatch]:
        """Search by title returning multiple results"""
        try:
            params = {
                "query": title,
                "fields": "paperId,title,abstract,year,authors,citationCount,openAccessPdf,externalIds,url",
                "limit": max_results
            }
            response = requests.get(
                f"{self.BASE_URL}/paper/search",
                params=params,
                headers=self.headers,
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()

            if data.get("total", 0) == 0:
                return []

            results = []
            for paper in data.get("data", []):
                paper_title = paper.get("title", "")
                paper_year = str(paper.get("year", "")) if paper.get("year") else None

                # Calculate similarity with year bonus
                similarity = compute_title_similarity_with_year(title, paper_title, year, paper_year)

                if similarity > 0.7:  # Similarity threshold
                    # Extract PDF URL
                    pdf_url = None
                    if paper.get("openAccessPdf"):
                        pdf_url = paper["openAccessPdf"].get("url")

                    # Extract authors
                    authors = None
                    if paper.get("authors"):
                        authors = [a.get("name", "") for a in paper["authors"] if a.get("name")]

                    results.append(PaperMatch(
                        source=PaperSource.SEMANTIC_SCHOLAR,
                        doi=paper.get("externalIds", {}).get("DOI"),
                        arxivId=paper.get("externalIds", {}).get("ArXiv"),
                        title=paper.get("title"),
                        abstract=paper.get("abstract"),
                        year=str(paper.get("year", "")) if paper.get("year") else None,
                        authors=authors,
                        citationCount=paper.get("citationCount"),
                        pdfUrl=pdf_url,
                        url=paper.get("url")
                    ))

            return results
        except Exception as e:
            logger.warning(f"Semantic Scholar search error: {e}")
            return []

    def search_by_doi(self, doi: str) -> Optional[PaperMatch]:
        """通过DOI查询"""
        try:
            params = {
                "fields": "paperId,title,abstract,year,authors,citationCount,openAccessPdf,externalIds,url"
            }
            url = f"{self.BASE_URL}/paper/DOI:{doi}"
            response = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            paper = response.json()

            pdf_url = None
            if paper.get("openAccessPdf"):
                pdf_url = paper["openAccessPdf"].get("url")

            authors = None
            if paper.get("authors"):
                authors = [a.get("name", "") for a in paper["authors"] if a.get("name")]

            return PaperMatch(
                source=PaperSource.SEMANTIC_SCHOLAR,
                doi=paper.get("externalIds", {}).get("DOI"),
                arxivId=paper.get("externalIds", {}).get("ArXiv"),
                title=paper.get("title"),
                abstract=paper.get("abstract"),
                year=str(paper.get("year", "")) if paper.get("year") else None,
                authors=authors,
                citationCount=paper.get("citationCount"),
                pdfUrl=pdf_url,
                url=paper.get("url")
            )
        except Exception as e:
            logger.warning(f"Semantic Scholar DOI lookup error: {e}")
            return None

    def search_by_arxiv(self, arxiv_id: str) -> Optional[PaperMatch]:
        """Search by arXiv ID"""
        try:
            params = {
                "fields": "paperId,title,abstract,year,authors,citationCount,openAccessPdf,externalIds,url"
            }
            url = f"{self.BASE_URL}/paper/arXiv:{arxiv_id}"
            response = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            paper = response.json()

            pdf_url = None
            if paper.get("openAccessPdf"):
                pdf_url = paper["openAccessPdf"].get("url")

            authors = None
            if paper.get("authors"):
                authors = [a.get("name", "") for a in paper["authors"] if a.get("name")]

            return PaperMatch(
                source=PaperSource.SEMANTIC_SCHOLAR,
                doi=paper.get("externalIds", {}).get("DOI"),
                arxivId=paper.get("externalIds", {}).get("ArXiv"),
                title=paper.get("title"),
                abstract=paper.get("abstract"),
                year=str(paper.get("year", "")) if paper.get("year") else None,
                authors=authors,
                citationCount=paper.get("citationCount"),
                pdfUrl=pdf_url,
                url=paper.get("url")
            )
        except Exception as e:
            logger.warning(f"Semantic Scholar arXiv lookup error: {e}")
            return None

class ArxivClient(SearchClient):
    """arXiv API client"""

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def is_valid(self) -> bool:
        return True

    def _normalize_arxiv_id(self, arxiv_id: str) -> str:
        """Normalize arXiv ID for id_list usage"""
        arxiv_id = arxiv_id.strip()
        # Strip arXiv: prefix if present
        if arxiv_id.lower().startswith("arxiv:"):
            arxiv_id = arxiv_id.split(":", 1)[1]
        # Strip URL prefix if provided
        if arxiv_id.startswith("http"):
            arxiv_id = arxiv_id.rstrip("/").split("/")[-1]
        return arxiv_id

    def search_by_id(self, arxiv_id: str) -> Optional[PaperMatch]:
        """Search by arXiv ID"""
        try:
            arxiv_id = self._normalize_arxiv_id(arxiv_id)
            search = arxiv.Search(id_list=[arxiv_id])
            client = arxiv.Client(page_size=1, delay_seconds=1)
            result = next(client.results(search), None)

            if not result:
                return None

            authors = [a.name for a in result.authors]

            return PaperMatch(
                source=PaperSource.ARXIV,
                arxivId=result.entry_id.split("/")[-1],
                title=result.title,
                abstract=result.summary.replace("\n", " "),
                year=str(result.published.year) if result.published else None,
                authors=authors,
                pdfUrl=result.pdf_url,
                url=result.entry_id
            )
        except Exception as e:
            logger.warning(f"arXiv lookup error: {e}")
            return None

    def search_by_arxiv(self, arxiv_id: str) -> Optional[PaperMatch]:
        """Search by arXiv ID (SearchClient interface)"""
        return self.search_by_id(arxiv_id)

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        """Search by title (arXiv usually has exact titles)"""
        matches = self.search_by_title_multi(title, year, max_results=1)
        return matches[0] if matches else None

    def search_by_title_multi(self, title: str, year: Optional[str] = None, max_results: int = 5) -> List[PaperMatch]:
        """Search by title returning multiple results"""
        try:
            if "Isaac" in title:
                logger.info("Debug breakpoint for title search")

            search = arxiv.Search(
                query=f'ti:"{title}"',
                max_results=max_results
            )
            client = arxiv.Client(page_size=max_results, delay_seconds=1)

            results = []
            for result in client.results(search):
                # Calculate title similarity with year bonus
                result_year = str(result.published.year) if result.published else None
                similarity = compute_title_similarity_with_year(title, result.title, year, result_year)

                if similarity > 0.7:  # Similarity threshold
                    authors = [a.name for a in result.authors]
                    results.append(PaperMatch(
                        source=PaperSource.ARXIV,
                        arxivId=result.entry_id.split("/")[-1],
                        title=result.title,
                        abstract=result.summary.replace("\n", " "),
                        year=str(result.published.year) if result.published else None,
                        authors=authors,
                        pdfUrl=result.pdf_url,
                        url=result.entry_id
                    ))

            return results
        except Exception as e:
            logger.warning(f"arXiv search error: {e}")
            return []

class OpenAlexClient(SearchClient):
    """OpenAlex API client"""

    BASE_URL = "https://api.openalex.org"

    def __init__(self, mailto: Optional[str] = None, user_agent: str = "PaperBg/1.0", timeout: int = 10):
        self.timeout = timeout
        self.params = {}
        if mailto:
            self.params["mailto"] = mailto
        self.headers = {"User-Agent": user_agent}

    def is_valid(self) -> bool:
        return True

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        """Search by title"""
        matches = self.search_by_title_multi(title, year, max_results=1)
        return matches[0] if matches else None

    def search_by_title_multi(self, title: str, year: Optional[str] = None, max_results: int = 5) -> List[PaperMatch]:
        """Search by title returning multiple results"""
        try:
            safe_title = title.replace(',', ' ')

            params = {
                "filter": f"title.search:{safe_title}",
                "per-page": max_results
            }
            params.update(self.params)

            response = requests.get(
                f"{self.BASE_URL}/works",
                params=params,
                headers=self.headers,
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()

            if isinstance(data, dict):
                results = data.get("results", [])
            elif isinstance(data, list):
                results = data
            else:
                results = []

            if not results:
                return []

            matches = []
            for item in results[:max_results]:
                # Extract title (may be a list in some API responses)
                paper_title = item.get("title", "")
                if isinstance(paper_title, list):
                    paper_title = paper_title[0] if paper_title else ""

                paper_year = str(item.get("publication_year", "")) if item.get("publication_year") else None

                # Calculate similarity with year bonus
                similarity = compute_title_similarity_with_year(title, paper_title, year, paper_year)

                if similarity > 0.7:  # Similarity threshold
                    # 提取作者
                    authors = None
                    if item.get("authorships"):
                        authors = [a.get("author", {}).get("display_name", "") for a in item["authorships"] if a.get("author")]

                    # 提取PDF链接
                    pdf_url = None
                    if item.get("best_oa_location"):
                        pdf_url = item["best_oa_location"].get("pdf_url")

                    # 提取DOI
                    doi = None
                    if item.get("ids", {}).get("doi"):
                        doi = item["ids"]["doi"].replace("https://doi.org/", "")

                    matches.append(PaperMatch(
                        source=PaperSource.OPENALEX,
                        doi=doi,
                        arxivId=item.get("ids", {}).get("arxiv"),
                        title=paper_title,
                        abstract=item.get("abstract"),
                        year=paper_year,
                        authors=authors,
                        citationCount=item.get("cited_by_count"),
                        pdfUrl=pdf_url,
                        url=item.get("id")
                    ))

            return matches
        except Exception as e:
            logger.warning(f"OpenAlex search error: {e}")
            return []

    def search_by_doi(self, doi: str) -> Optional[PaperMatch]:
        """Search by DOI"""
        try:
            params = {}
            params.update(self.params)

            response = requests.get(
                f"{self.BASE_URL}/works/https://doi.org/{doi}",
                params=params,
                headers=self.headers,
                timeout=self.timeout
            )
            response.raise_for_status()
            item = response.json()

            # Extract authors
            authors = None
            if item.get("authorships"):
                authors = [a.get("author", {}).get("display_name", "") for a in item["authorships"] if a.get("author")]

            # Extract PDF URL
            pdf_url = None
            if item.get("best_oa_location"):
                pdf_url = item["best_oa_location"].get("pdf_url")

            return PaperMatch(
                source=PaperSource.OPENALEX,
                doi=item.get("ids", {}).get("doi", "").replace("https://doi.org/", ""),
                arxivId=item.get("ids", {}).get("arxiv"),
                title=item.get("title"),
                abstract=item.get("abstract"),
                year=str(item.get("publication_year", "")) if item.get("publication_year") else None,
                authors=authors,
                citationCount=item.get("cited_by_count"),
                pdfUrl=pdf_url,
                url=item.get("id")
            )
        except Exception as e:
            logger.warning(f"OpenAlex DOI lookup error: {e}")
            return None


class UnpaywallClient(SearchClient):
    """Unpaywall API client - Open access PDF discovery specialist"""

    BASE_URL = "https://api.unpaywall.org/v2"

    def __init__(self, email: Optional[str] = None, timeout: int = 10):
        self.email = email
        self.timeout = timeout

    def is_valid(self) -> bool:
        """Check if email is configured (required by Unpaywall API)"""
        return self.email is not None

    def search_by_doi(self, doi: str) -> Optional[PaperMatch]:
        """Query by DOI - Unpaywall's primary method"""
        try:
            # Clean DOI
            doi = doi.strip()
            if doi.startswith("https://doi.org/"):
                doi = doi.replace("https://doi.org/", "")

            response = requests.get(
                f"{self.BASE_URL}/{doi}",
                params={"email": self.email},
                timeout=self.timeout
            )

            # Handle rate limiting
            if response.status_code == 429:
                logger.warning("Unpaywall rate limit exceeded")
                return None

            response.raise_for_status()
            data = response.json()

            if not data.get("is_oa"):
                return None

            # Extract PDF URL from best_oa_location
            pdf_url = None
            if data.get("best_oa_location"):
                pdf_url = data["best_oa_location"].get("url")

            # Fallback to first OA location
            if not pdf_url and data.get("oa_locations"):
                pdf_url = data["oa_locations"][0].get("url")

            return PaperMatch(
                source=PaperSource.UNPAYWALL,
                doi=data.get("doi"),
                title=data.get("title"),
                year=str(data["year"]) if data.get("year") else None,
                pdfUrl=pdf_url,
                url=f"https://doi.org/{data.get('doi', '')}" if data.get("doi") else None
            )
        except Exception as e:
            logger.warning(f"Unpaywall DOI lookup error: {e}")
            return None

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        """Search by title using Unpaywall's search endpoint"""
        try:
            params = {
                "query": title,
                "email": self.email,
                "is_oa": "true"  # Only search OA articles
            }

            response = requests.get(
                f"{self.BASE_URL}/search/",
                params=params,
                timeout=self.timeout
            )

            if response.status_code == 429:
                logger.warning("Unpaywall rate limit exceeded")
                return None

            response.raise_for_status()
            data = response.json()

            results = data.get("results", [])
            if not results:
                return None

            # Get best result (highest score)
            best_result = max(results, key=lambda r: r.get("score", 0))
            response_data = best_result["response"]

            # Year validation if provided
            if year and response_data.get("year"):
                parsed_year = parse_year(year)
                if parsed_year and abs(int(response_data["year"]) - parsed_year) > 2:
                    logger.debug(f"Year mismatch for '{title}': expected {year}, got {response_data['year']}")
                    # Try next best result if available
                    if len(results) > 1:
                        for result in results[1:]:
                            resp = result["response"]
                            if resp.get("year") and abs(int(resp["year"]) - parsed_year) <= 2:
                                response_data = resp
                                break

            # Extract PDF URL
            pdf_url = None
            if response_data.get("best_oa_location"):
                pdf_url = response_data["best_oa_location"].get("url")
            if not pdf_url and response_data.get("oa_locations"):
                pdf_url = response_data["oa_locations"][0].get("url")

            return PaperMatch(
                source=PaperSource.UNPAYWALL,
                doi=response_data.get("doi"),
                title=response_data.get("title"),
                year=str(response_data["year"]) if response_data.get("year") else None,
                pdfUrl=pdf_url,
                url=f"https://doi.org/{response_data.get('doi', '')}" if response_data.get("doi") else None
            )
        except Exception as e:
            logger.warning(f"Unpaywall title search error: {e}")
            return None


class DDGSSearchClient(SearchClient):
    """DuckDuckGo search client for finding PDF URLs"""

    def __init__(self, timeout: int = 10):
        self.timeout = timeout

    def is_valid(self) -> bool:
        try:
            from ddgs import DDGS
            return True
        except ImportError:
            logger.warning("ddgs library not installed")
            return False

    def search_by_title(self, title: str, year: Optional[str] = None) -> Optional[PaperMatch]:
        """Search for paper PDF via DuckDuckGo with filetype:pdf"""
        matches = self.search_by_title_multi(title, year, max_results=1)
        return matches[0] if matches else None

    def search_by_title_multi(self, title: str, year: Optional[str] = None, max_results: int = 5) -> List[PaperMatch]:
        """Search for paper PDFs via DuckDuckGo with filetype:pdf, returning multiple results"""
        try:
            from ddgs import DDGS

            # Search for PDF files
            query = f"{title} filetype:pdf"

            # DDGS().text() returns results as a list
            results = DDGS().text(query, max_results=max_results)

            if not results:
                return []

            matches = []
            for result in results[:max_results]:
                url = result.get("href", "")
                result_title = result.get("title", "")
                body = result.get("body", "")

                similarity = compute_title_similarity_with_year(title, result_title)

                if similarity > 0.7:  # Similarity threshold
                    if url.lower().endswith(".pdf"):
                        matches.append(PaperMatch(
                            source=PaperSource.DDGS,
                            title=title,
                            abstract=body,
                            pdfUrl=url,
                            url=url
                        ))

            return matches

        except Exception as e:
            logger.warning(f"DuckDuckGoSearch error: {e}")
            return []

    def search_by_doi(self, doi: str) -> Optional[PaperMatch]:
        """Not supported for web search"""
        return None

    def search_by_arxiv(self, arxiv_id: str) -> Optional[PaperMatch]:
        """Not supported for web search"""
        return None
