#!/usr/bin/env python3
"""
GROBID Parsing Utilities

Combines metadata extraction and reference/section parsing from GROBID TEI XML files.
"""

import logging
from collections import defaultdict
from pathlib import Path
from typing import Optional, Dict, Any

from lxml import etree

from modules.utils import sanitize_date, sanitize_title
from modules.paper_metadata import PaperMetadata

logger = logging.getLogger(__name__)

# TEI XML namespace
NS = {"tei": "http://www.tei-c.org/ns/1.0"}


class RefHandling:
    """Modes for handling in-text citations (ref elements)."""
    REPLACE = "replace"  # Replace with [b11]
    DELETE = "delete"    # Remove completely
    PRESERVE = "preserve"  # Keep original


def load_and_parse_xml(file_path: Path | str) -> Optional[etree._Element]:
    """Load and parse a TEI XML file.

    Args:
        file_path: Path to the TEI XML file.

    Returns:
        Root element, or None if parsing fails.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            tei_xml = f.read()
        return etree.fromstring(tei_xml.encode("utf-8"))
    except (IOError, OSError, etree.XMLSyntaxError) as e:
        logger.error(f"Failed to parse TEI XML file {file_path}: {e}")
        return None


def load_and_parse_xml_with_ns(file_path: Path | str) -> tuple[Optional[etree._Element], dict]:
    """Load and parse a TEI XML file and return namespace dict."""
    root = load_and_parse_xml(file_path)
    return root, NS


def extract_title(root: etree._Element) -> Optional[str]:
    """Extract the title from TEI XML."""
    title_xpath = ".//tei:fileDesc/tei:titleStmt/tei:title[@level='a'][1]"
    title_elem = root.xpath(title_xpath, namespaces=NS)

    if not title_elem:
        title_xpath = ".//tei:fileDesc/tei:titleStmt/tei:title[1]"
        title_elem = root.xpath(title_xpath, namespaces=NS)

    if title_elem:
        title = title_elem[0].xpath("string(.)", namespaces=NS).strip()
        return title if title else None

    return None


def extract_date(root: etree._Element) -> Optional[str]:
    """Extract the publication date from TEI XML."""
    date_xpath = ".//tei:fileDesc/tei:publicationStmt/tei:date[@type='published'][1]/@when"
    date_value = root.xpath(date_xpath, namespaces=NS)

    if date_value:
        return sanitize_date(date_value[0])

    date_xpath_fallback = ".//tei:teiHeader/tei:fileDesc/tei:sourceDesc//tei:date/@when"
    date_value = root.xpath(date_xpath_fallback, namespaces=NS)

    if date_value:
        return sanitize_date(date_value[0])

    return None


def _extract_authors_from_header(root: etree._Element) -> list:
    """Extract author names from TEI header."""
    authors = []
    for author in root.xpath(".//tei:fileDesc/tei:sourceDesc//tei:author", namespaces=NS):
        persname = author.xpath(".//tei:persName", namespaces=NS)
        if persname:
            forename = persname[0].xpath(".//tei:forename[last()]/text()", namespaces=NS)
            surname = persname[0].xpath(".//tei:surname/text()", namespaces=NS)
            name_parts = []
            if forename:
                name_parts.append("".join(forename).strip())
            if surname:
                name_parts.append("".join(surname).strip())
            if name_parts:
                authors.append(" ".join(name_parts))
    return authors


def extract_paper_metadata(tei_path: Path | str) -> Optional[Dict[str, Any]]:
    """Extract paper metadata from GROBID TEI XML file."""
    root = load_and_parse_xml(tei_path)
    if root is None:
        return None

    title = extract_title(root)
    date = extract_date(root)
    authors = _extract_authors_from_header(root)

    if not title:
        logger.warning(f"No title found in TEI XML: {tei_path}")
        return None

    return {
        "title": title,
        "date": date,
        "authors": authors,
    }

def extract_paper_metadata_as_dataclass(
    tei_path: Path | str,
    sanitized_filename: Optional[str] = None
) -> Optional["PaperMetadata"]:
    """Extract paper metadata as a PaperMetadata dataclass."""
    metadata = extract_paper_metadata(tei_path)
    if metadata is None:
        return None

    return PaperMetadata.from_grobid_metadata(metadata, sanitized_filename)


def _process_refs_in_text(element, ns: dict, mode: str) -> str:
    """Process ref elements within text based on mode."""
    if mode == "preserve":
        return element.xpath("string(.)", namespaces=ns).strip()

    text_parts = []
    for node in element.iter():
        if node.tag == f"{{{ns['tei']}}}ref":
            if mode == "replace" and node.get("type") == "bibr":
                target = node.get("target", "")
                if target.startswith("#"):
                    text_parts.append(f"[{target[1:]}]")
        elif node.text and node.text.strip():
            text_parts.append(node.text.strip())
        if node.tail and node.tail.strip():
            text_parts.append(node.tail.strip())

    return " ".join(text_parts)


def _section_title_matches(section_title: str, keywords: list[str] | None) -> bool:
    """Check if section title contains any of the specified keywords."""
    if not keywords:
        return True
    section_lower = section_title.lower()
    return any(keyword.lower() in section_lower for keyword in keywords)


def _extract_authors_from_bibl(bibl_elem, ns: dict) -> list:
    """Extract author names from a bibliography entry."""
    authors = []
    for author in bibl_elem.xpath(".//tei:author", namespaces=ns):
        persname = author.xpath(".//tei:persName", namespaces=ns)
        if persname:
            forename = persname[0].xpath(".//tei:forename[last()]/text()", namespaces=ns)
            surname = persname[0].xpath(".//tei:surname/text()", namespaces=ns)
            name_parts = []
            if forename:
                name_parts.append("".join(forename).strip())
            if surname:
                name_parts.append("".join(surname).strip())
            if name_parts:
                authors.append(" ".join(name_parts))
    return authors


def extract_bibliography(root, ns: dict) -> dict:
    """Extract bibliography entries from TEI XML."""
    bib = {}
    for b in root.xpath(".//tei:listBibl/tei:biblStruct", namespaces=ns):
        bid = b.get("{http://www.w3.org/XML/1998/namespace}id")
        title_elem = b.xpath(".//tei:title[@level='a' or @level='m'][1]", namespaces=ns)
        title = title_elem[0].xpath("string(.)", namespaces=ns) if title_elem else ""
        year = b.xpath(".//tei:date[@type='published'][1]/@when", namespaces=ns)

        idnos = {}
        for idno in b.xpath(".//tei:idno", namespaces=ns):
            idno_type = idno.get("type", "")
            idno_value = idno.xpath("string(.)", namespaces=ns).strip()
            if idno_type and idno_value:
                idnos[idno_type] = idno_value

        authors = _extract_authors_from_bibl(b, ns)

        bib[bid] = {
            "title": title.strip() if title else "",
            "year": year[0] if year else "",
            "idnos": idnos,
            "authors": authors
        }
    return bib


def extract_sections_and_references(
    root,
    ns: dict,
    ref_handling: str = RefHandling.PRESERVE,
    section_keywords: list[str] | None = None
) -> tuple:
    """Extract sections, their text content, and in-text citations.

    Two modes:
    - If the document has any numbered heads (tei:head/@n), treat level-1 numbers as
      parent sections and merge unnumbered + numbered subsections (e.g., 3.1) into
      their parent section.
    - Otherwise, fall back to the simple "each div/head is a section" behavior where
      keyword filtering applies per div/head.
    """
    divs = _get_body_divs(root, ns)
    if not divs:
        return defaultdict(set), {}

    if _has_numbered_heads(divs, ns):
        return _extract_sections_numbered_merge(divs, ns, ref_handling, section_keywords)
    return _extract_sections_simple(divs, ns, ref_handling, section_keywords)


def _get_body_divs(root, ns: dict) -> list:
    bodies = root.xpath(".//tei:text/tei:body", namespaces=ns)
    if not bodies:
        return []

    # Prefer top-level body divs (direct children) to avoid double-counting nested divs.
    divs = bodies[0].xpath("./tei:div", namespaces=ns)
    if divs:
        return divs
    return root.xpath(".//tei:text/tei:body//tei:div", namespaces=ns)


def _has_numbered_heads(divs: list, ns: dict) -> bool:
    return any(d.xpath("./tei:head/@n", namespaces=ns) for d in divs)


def _div_head_text_and_n(div, ns: dict) -> tuple[str, str]:
    head_elems = div.xpath("./tei:head", namespaces=ns)
    head_elem = head_elems[0] if head_elems else None
    head_text = head_elem.xpath("string(.)", namespaces=ns).strip() if head_elem is not None else ""
    head_n = head_elem.get("n").strip() if (head_elem is not None and head_elem.get("n")) else ""
    return head_text, head_n


def _make_unique_section_key(
    base_title: str,
    head_n: str,
    sec2text_chunks: dict[str, list[str]],
    current_section_key: str | None,
) -> str:
    # Keep original title as key for compatibility; disambiguate only on collisions.
    section_key = base_title
    if section_key in sec2text_chunks and section_key != current_section_key:
        section_key = f"{base_title} ({head_n})"
    return section_key


def _add_div_content(
    sec2text_chunks: dict[str, list[str]],
    sec2bibs: dict[str, set[str]],
    section_key: str,
    div_elem,
    ns: dict,
    ref_handling: str,
    include_head: str | None = None,
) -> None:
    if include_head:
        head_txt = include_head.strip()
        if head_txt:
            sec2text_chunks[section_key].append(head_txt)

    for p in div_elem.xpath("./tei:p", namespaces=ns):
        text = _process_refs_in_text(p, ns, ref_handling)
        if text:
            sec2text_chunks[section_key].append(text)

    for ref in div_elem.xpath(".//tei:ref[@type='bibr']/@target", namespaces=ns):
        if ref.startswith("#"):
            sec2bibs[section_key].add(ref[1:])


def _extract_sections_simple(
    divs: list,
    ns: dict,
    ref_handling: str,
    section_keywords: list[str] | None,
) -> tuple[dict, dict]:
    # Original behavior: each div is a "section" keyed by its head string.
    sec2bibs: dict[str, set[str]] = defaultdict(set)
    sec2text_chunks: dict[str, list[str]] = defaultdict(list)

    for div in divs:
        head_text, _ = _div_head_text_and_n(div, ns)
        sec_title = head_text or "UNKNOWN_SECTION"
        if not _section_title_matches(sec_title, section_keywords):
            continue

        _add_div_content(sec2text_chunks, sec2bibs, sec_title, div, ns, ref_handling)

    sec2text = {k: "\n\n".join(v) for k, v in sec2text_chunks.items()}
    return sec2bibs, sec2text


def _extract_sections_numbered_merge(
    divs: list,
    ns: dict,
    ref_handling: str,
    section_keywords: list[str] | None,
) -> tuple[dict, dict]:
    sec2bibs: dict[str, set[str]] = defaultdict(set)
    sec2text_chunks: dict[str, list[str]] = defaultdict(list)

    # Numbered mode: merge unnumbered-head divs into the previous numbered parent section.
    current_section_key: str | None = None
    current_section_included = False
    current_parent_n: str | None = None

    def _n_level(n: str) -> int:
        # "3" -> 1, "3.1" -> 2, "A.2.3" -> 3
        parts = [p for p in n.split(".") if p]
        return len(parts) if parts else 0

    for div in divs:
        head_text, head_n = _div_head_text_and_n(div, ns)
        if head_n:
            level = _n_level(head_n)

            if level <= 1:
                # Start (or switch) parent section.
                sec_title = head_text or "UNKNOWN_SECTION"
                current_section_included = _section_title_matches(sec_title, section_keywords)
                if not current_section_included:
                    current_section_key = None
                    current_parent_n = None
                    continue

                current_section_key = _make_unique_section_key(
                    sec_title, head_n, sec2text_chunks, current_section_key
                )
                current_parent_n = head_n
                _add_div_content(sec2text_chunks, sec2bibs, current_section_key, div, ns, ref_handling)
                continue

            # Numbered subsection (e.g., 3.1): merge into the current parent section (e.g., 3).
            marker = f"{head_n} {head_text}".strip()
            if (
                current_section_key is not None
                and current_section_included
                and current_parent_n
                and head_n.startswith(f"{current_parent_n}.")
            ):
                _add_div_content(
                    sec2text_chunks,
                    sec2bibs,
                    current_section_key,
                    div,
                    ns,
                    ref_handling,
                    include_head=marker,
                )
                continue

            # Fallback if no parent exists (or numbering doesn't align): treat as its own section.
            # sec_title = head_text or "UNKNOWN_SECTION"
            # if not _section_title_matches(sec_title, section_keywords):
            #     continue
            # current_section_key = _make_unique_section_key(
            #     sec_title, head_n, sec2text_chunks, current_section_key
            # )
            # current_parent_n = None
            # current_section_included = True
            # _add_div_content(sec2text_chunks, sec2bibs, current_section_key, div, ns, ref_handling)
            continue

        # Unnumbered head: treat as a subsection of the current numbered section (if any).
        if current_section_key is not None and current_section_included:
            _add_div_content(
                sec2text_chunks,
                sec2bibs,
                current_section_key,
                div,
                ns,
                ref_handling,
                include_head=head_text,
            )
            continue

        # Edge case: unnumbered content before the first numbered head (or after excluded sections).
        # Keep old behavior for these blocks so keyword filtering still works.
        sec_title = head_text or "UNKNOWN_SECTION"
        if not _section_title_matches(sec_title, section_keywords):
            continue
        current_section_key = sec_title
        current_section_included = True
        _add_div_content(sec2text_chunks, sec2bibs, current_section_key, div, ns, ref_handling)

    sec2text = {k: "\n\n".join(v) for k, v in sec2text_chunks.items()}
    return sec2bibs, sec2text


def print_results(sec2bibs: dict, bib: dict) -> None:
    """Print section-to-bibliography mapping."""
    for sec, bids in sec2bibs.items():
        print(f"Section: {sec}")
        for bid in sorted(bids):
            binfo = bib.get(bid, {})
            print(f"  - [{bid}]")
            print(f"      title: {binfo.get('title','')}")
            print(f"      year: {binfo.get('year','')}")
            if binfo.get("idnos"):
                print(f"      idnos: {binfo['idnos']}")
            if binfo.get("authors"):
                authors_str = "; ".join(binfo["authors"][:3])
                if len(binfo["authors"]) > 3:
                    authors_str += " ..."
                print(f"      authors: {authors_str}")
        print()


def build_result(sec2bibs: dict, bib: dict) -> dict:
    """Build final result dictionary."""
    return {
        sec: [(bid, bib.get(bid, {})) for bid in sorted(bids)]
        for sec, bids in sec2bibs.items()
    }


def bibliography_entry_to_metadata(
    bib_info: Dict[str, Any],
    sanitized_filename: Optional[str] = None
) -> Optional["PaperMetadata"]:
    """Convert a bibliography entry to PaperMetadata."""
    if not bib_info:
        return None

    idnos = bib_info.get("idnos", {})
    doi = idnos.get("doi") or idnos.get("DOI")
    arxiv_id = idnos.get("arXiv") or idnos.get("arxiv")

    year = None
    year_str = bib_info.get("year")
    if year_str:
        try:
            year = int(year_str[:4])
        except (ValueError, TypeError):
            pass

    return PaperMetadata(
        title=bib_info.get("title", ""),
        authors=bib_info.get("authors", []),
        date=year_str,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        sanitized_filename=sanitized_filename,
        source="grobid_bibliography"
    )


def test(
    ref_handling: str = RefHandling.PRESERVE,
    section_keywords: list[str] | None = None
):
    """Demo main for reference handling and section filtering."""
    file_path = "grobid_output/2505.21034v1.grobid.tei.xml"

    root, ns = load_and_parse_xml_with_ns(file_path)
    if root is None:
        return {}, {}

    bib = extract_bibliography(root, ns)
    sec2bibs, sec2text = extract_sections_and_references(root, ns, ref_handling, section_keywords)
    print_results(sec2bibs, bib)
    result = build_result(sec2bibs, bib)
    return result, sec2text


# if __name__ == "__main__":
#     result, sec2text = test(
#         ref_handling=RefHandling.DELETE,
#         section_keywords=["Introduction", "Related", "Evaluation"]
#     )
