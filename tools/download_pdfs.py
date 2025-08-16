#!/usr/bin/env python3
"""
Download PDFs Module

Downloads PDF files for search results and imports them.

This module handles:
- Checking if PDFs already exist
- Downloading to temp directory
- Importing downloaded papers
- Returning downloaded count
"""

import logging
from pathlib import Path
from typing import Dict, Optional, Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from modules.paper_import import PaperImportManager
import modules.search_paper as search_paper
from modules.utils import sanitize_title, download_pdf_file
from modules.paper_metadata import PaperMetadata

logger = logging.getLogger(__name__)

# Progress callback type: (stage, current, total, status, item_key, message, extra) -> None
ProgressCallback = Callable[
    [str, int, int, str, str, Optional[str], Optional[dict]],
    None
]


class _ThreadSafeCallback:
    """Thread-safe wrapper for progress callbacks in parallel downloads."""
    def __init__(self, callback: ProgressCallback):
        self.callback = callback
        self.lock = threading.Lock()

    def notify(self, **kwargs):
        if self.callback:
            with self.lock:
                self.callback(**kwargs)


def download_paper_pdfs(
    metadatas: list[PaperMetadata],
    manager: PaperImportManager,
    temp_dir: str,
    import_file: bool = True,
    max_workers: int = 0,
    limits: Optional[int] = None,
    progress_callback: Optional[ProgressCallback] = None
) -> tuple[list[PaperMetadata], list[PaperMetadata]]:
    """
    Download PDF files for search results and import them.

    Args:
        search_results: Dictionary mapping ref_key to SearchResult
        manager: PaperImportManager instance for importing files
        temp_dir: Directory for temporary PDF downloads
        limits: Optional limit on number of PDFs to download

    Returns:
        Number of PDFs successfully downloaded
    """
    temp_path = Path(temp_dir)
    temp_path.mkdir(parents=True, exist_ok=True)

    downloaded: list[PaperMetadata] = []
    failed: list[PaperMetadata] = []

    # Create thread-safe callback wrapper if provided
    safe_callback = _ThreadSafeCallback(progress_callback) if progress_callback else None

    work_loads: list[tuple[PaperMetadata, Path]] = []
    for metadata in metadatas:
        if limits is not None and len(downloaded) >= limits:
            break
        if metadata.pdf_url:
            # Check if PDF already exists
            sanitized = sanitize_title(metadata.title)
            paper_dir = manager.source_dir / sanitized
            pdf_path = paper_dir / f"{sanitized}.pdf"

            if pdf_path.exists():
                logger.info(f"PDF already exists (skipping download): {pdf_path}")
                continue

            # Proceed with download
            output_path = temp_path / f"{sanitized}.pdf"
            work_loads.append((metadata, output_path))

    if max_workers > 1:
        # Parallel downloads with atomic counter
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_metadata = {}
            counter = {'value': 0}  # Use dict for atomic-like updates in callbacks
            total = len(work_loads)

            for metadata, output_path in work_loads:
                counter['value'] += 1
                current = counter['value']
                future = executor.submit(
                    download_pdf_file,
                    metadata.pdf_url,
                    str(output_path),
                    safe_callback,
                    metadata,
                    current,
                    total
                )
                future_to_metadata[future] = (metadata, output_path)

            for future in as_completed(future_to_metadata):
                metadata, output_path = future_to_metadata[future]
                if future.result():
                    downloaded.append(metadata)
                    if import_file:
                        sanitized_name, message = manager.import_file(str(output_path), metadata)
                        if sanitized_name is None:
                            logger.warning(f"Failed to import downloaded paper {output_path}: {message}")
                else:
                    failed.append(metadata)
    else:
        # Sequential downloads
        for idx, (metadata, output_path) in enumerate(work_loads, 1):
            if download_pdf_file(
                metadata.pdf_url,
                str(output_path),
                safe_callback,
                metadata,
                idx,
                len(work_loads)
            ):
                downloaded.append(metadata)
                if import_file:
                    sanitized_name, message = manager.import_file(str(output_path), metadata)
                    if sanitized_name is None:
                        logger.warning(f"Failed to import downloaded paper {output_path}: {message}")
            else:
                failed.append(metadata)


    logger.info(f"Downloaded {len(downloaded)}/{len(metadatas)} papers to: {temp_dir}")
    return downloaded, failed
