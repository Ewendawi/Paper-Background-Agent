#!/usr/bin/env python3
"""
Paper PDF Import Management Script

Manages PDF paper imports using GROBID-based naming (Title_Date format).

Usage:
    from paper_import import PaperImportManager

    manager = PaperImportManager()
    success, message = manager.import_file("/path/to/paper.pdf")
    stats = manager.import_directory("/path/to/papers")
"""

import json
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, Union

from grobid_client.grobid_client import GrobidClient

import modules.grobid as grobid
from modules.paper_metadata import PaperMetadata
from modules.utils import sanitize_title

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
DEFAULT_SOURCE_DIR = "data/paper_source"
GROBID_OUTPUT_DIR = "data/temp_grobid_output"
DEFAULT_CONFIG_PATH = "config/config.json"
DEFAULT_GROBID_CONFIG_PATH = "config/grobid.json"


class PaperImportManager:
    """
    Manages PDF paper imports with GROBID-based naming.

    Storage structure:
        data/paper_source/
        ├── Title/
        │   ├── Title.pdf
        │   ├── Title.grobid.tei.xml
        │   ├── metadata.json
        │   └── bibliography.json
        └── Another_Paper/
            ├── Another_Paper.pdf
            ├── Another_Paper.grobid.tei.xml
            ├── metadata.json
            └── bibliography.json

    Singleton Usage:
        manager = PaperImportManager.get_instance()
    """

    _instance: Optional['PaperImportManager'] = None

    def __init__(
        self,
        source_dir: Optional[str] = None,
        grobid_output_dir: Optional[str] = None,
        config_path: Optional[str] = None,
        grobid_config_path: Optional[str] = None
    ):
        """
        Initialize the PaperImportManager.

        Args:
            source_dir: Directory to store imported PDFs. Defaults to "data/paper_source".
            grobid_output_dir: Directory for GROBID output. Defaults to "grobid_output".
            config_path: Path to GROBID client config. Defaults to "config.json".
        """
        self.source_dir = Path(source_dir or DEFAULT_SOURCE_DIR)
        self.grobid_output_dir = Path(grobid_output_dir or GROBID_OUTPUT_DIR)
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.grobid_config_path = grobid_config_path or DEFAULT_GROBID_CONFIG_PATH

        # Create directories if they don't exist
        self.source_dir.mkdir(parents=True, exist_ok=True)
        self.grobid_output_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_instance(
        cls,
        source_dir: Optional[str] = None,
        grobid_output_dir: Optional[str] = None,
        config_path: Optional[str] = None,
        grobid_config_path: Optional[str] = None
    ) -> 'PaperImportManager':
        if cls._instance is None:
            cls._instance = cls(source_dir, grobid_output_dir, config_path, grobid_config_path)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        cls._instance = None

    @classmethod
    def has_instance(cls) -> bool:
        return cls._instance is not None

    def _is_pdf_file(self, file_path: Path) -> bool:
        """
        Check if a file is a PDF.

        Args:
            file_path: Path to the file.

        Returns:
            True if the file is a PDF, False otherwise.
        """
        # Check extension
        if file_path.suffix.lower() != '.pdf':
            return False

        # Check file exists and is a file
        if not file_path.is_file():
            return False

        return True

    def _process_with_grobid(self, pdf_path: Path) -> Optional[Path]:
        """
        Process a PDF with GROBID to extract metadata.

        Args:
            pdf_path: Path to the PDF file.

        Returns:
            Path to the generated TEI XML file, or None if processing fails.
        """
        # Get the modification time of the grobid_output_dir before processing
        # to identify newly created files
        before_time = None
        if self.grobid_output_dir.exists():
            existing_files = list(self.grobid_output_dir.glob("*.grobid.tei.xml"))
            before_time = max((f.stat().st_mtime for f in existing_files), default=0)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            # Copy PDF to temp directory with a simple name
            temp_pdf = temp_path / "input.pdf"
            try:
                shutil.copy2(pdf_path, temp_pdf)
            except (IOError, OSError) as e:
                logger.error(f"Failed to copy PDF to temp directory: {e}")
                return None

            # Process with GROBID
            try:
                client = GrobidClient(config_path=self.grobid_config_path)
                client.process(
                    "processFulltextDocument",
                    str(temp_path),
                    n=1,
                    output=str(self.grobid_output_dir),
                    markdown_output=False
                )
            except Exception as e:
                logger.error(f"GROBID processing failed: {e}")
                return None

        # Find the generated TEI XML file (newly created after processing)
        tei_files = [
            f for f in self.grobid_output_dir.glob("*.grobid.tei.xml")
            if before_time is None or f.stat().st_mtime > before_time
        ]

        if not tei_files:
            logger.error("No TEI XML file generated by GROBID")
            return None

        # Get the most recently modified file
        tei_path = max(tei_files, key=lambda p: p.stat().st_mtime)
        logger.info(f"GROBID generated TEI XML: {tei_path}")
        return tei_path

    def _extract_metadata_from_tei(self, tei_path: Path) -> Optional[PaperMetadata]:
        """
        Extract metadata from GROBID TEI XML.

        Args:
            tei_path: Path to the TEI XML file.

        Returns:
            PaperMetadata instance, or None if extraction fails.
        """
        metadata = grobid.extract_paper_metadata(tei_path)
        if metadata is None:
            return None

        return PaperMetadata.from_grobid_metadata(metadata)

    def _save_metadata_file(
        self, paper_dir: Path, metadata: PaperMetadata
    ) -> bool:
        """
        Save paper metadata to a JSON file.

        Args:
            paper_dir: Directory containing the paper files.
            metadata: PaperMetadata instance containing paper information.

        Returns:
            True if successful, False otherwise.
        """
        metadata_path = paper_dir / "metadata.json"
        try:
            with open(metadata_path, "w", encoding="utf-8") as f:
                json.dump(metadata.to_dict(), f, indent=2, ensure_ascii=False)
            logger.info(f"Saved metadata: {metadata_path}")
            return True
        except (IOError, OSError) as e:
            logger.warning(f"Failed to save metadata file: {e}")
            return False

    def _save_bibliography_file(
        self, paper_dir: Path, tei_path: Path
    ) -> bool:
        """
        Extract and save bibliography to a JSON file.

        Args:
            paper_dir: Directory containing the paper files.
            tei_path: Path to the TEI XML file.

        Returns:
            True if successful, False otherwise.
        """
        # Load and parse TEI XML
        root, ns = grobid.load_and_parse_xml_with_ns(str(tei_path))

        # Extract bibliography
        bibliography = grobid.extract_bibliography(root, ns)

        # Save to JSON
        bib_path = paper_dir / "bibliography.json"
        try:
            with open(bib_path, "w", encoding="utf-8") as f:
                json.dump(bibliography, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved bibliography with {len(bibliography)} entries: {bib_path}")
            return True
        except (IOError, OSError) as e:
            logger.warning(f"Failed to save bibliography file: {e}")
            return False

    def import_from_metadata(
        self,
        metadata: PaperMetadata,
        pdf_path: Optional[str] = None,
        tei_path: Optional[str] = None,
        update_existing: bool = True
    ) -> Tuple[str, str]:
        """Import a paper from PaperMetadata.

        Args:
            metadata: PaperMetadata instance with paper information
            pdf_path: Optional path to PDF file to copy
            tei_path: Optional path to TEI XML file to copy
            update_existing: If True (default), merge metadata when paper exists

        Returns:
            Tuple of (sanitized_name, message)
        """
        # Generate sanitized filename
        if metadata.sanitized_filename:
            sanitized_name = metadata.sanitized_filename
        else:
            sanitized_name = metadata.compute_sanitized_filename()
            metadata.sanitized_filename = sanitized_name

        # Create paper subdirectory
        paper_dir = self.source_dir / sanitized_name
        try:
            paper_dir.mkdir(parents=True, exist_ok=True)
        except (IOError, OSError) as e:
            logger.error(f"Failed to create paper directory: {e}")
            return "", f"Failed to create paper directory: {e}"

        # Check if paper already exists
        existing = self.lookup_by_filename(sanitized_name)
        if existing:
            if update_existing and existing.get("metadata"):
                # Merge metadata
                existing_metadata = existing["metadata"]
                merged_metadata = existing_metadata.merge(metadata)
                self._save_metadata_file(paper_dir, merged_metadata)
                return sanitized_name, f"Updated metadata: {sanitized_name}/"
            else:
                return "", f"Paper already exists: {sanitized_name}"

        # Copy PDF if provided
        if pdf_path:
            pdf_src = Path(pdf_path).expanduser().resolve()
            if pdf_src.exists():
                pdf_dest = paper_dir / f"{sanitized_name}.pdf"
                try:
                    shutil.copy2(pdf_src, pdf_dest)
                    logger.info(f"Copied PDF: {pdf_dest}")
                except (IOError, OSError) as e:
                    logger.warning(f"Failed to copy PDF: {e}")

        # Copy TEI XML if provided
        if tei_path:
            tei_src = Path(tei_path).expanduser().resolve()
            if tei_src.exists():
                tei_dest = paper_dir / f"{sanitized_name}.grobid.tei.xml"
                try:
                    shutil.copy2(tei_src, tei_dest)
                    logger.info(f"Copied TEI XML: {tei_dest}")

                    # Save bibliography from TEI
                    self._save_bibliography_file(paper_dir, tei_dest)
                except (IOError, OSError) as e:
                    logger.warning(f"Failed to copy TEI XML: {e}")

        # Save metadata.json
        self._save_metadata_file(paper_dir, metadata)

        logger.info(f"Imported from metadata: {sanitized_name}/")
        return sanitized_name, f"Imported successfully: {sanitized_name}/"

    def import_file(self, file_path: str, metadata: Optional[PaperMetadata] = None) -> Tuple[str, str]:
        """
        Import a single PDF file.

        Args:
            file_path: Path to the PDF file.
            metadata: Optional PaperMetadata instance to use instead of extracting from TEI.
        Returns:
            Tuple of (dest_filename, message).
            - dest_filename: Sanitized filename if successful, else empty string.
            - message: Human-readable result message.
        """
        path = Path(file_path).expanduser().resolve()

        # Check if file exists
        if not path.exists():
            return "", f"File not found: {file_path}"

        # Check if it's a PDF
        if not self._is_pdf_file(path):
            return "", f"Not a PDF file: {file_path}"

        # Process with GROBID
        logger.info(f"Processing PDF with GROBID: {file_path}")
        tei_path = self._process_with_grobid(path)
        if tei_path is None:
            return "", f"GROBID processing failed for: {file_path}"

        # Extract metadata from TEI XML
        new_metadata = self._extract_metadata_from_tei(tei_path)
        if new_metadata is None:
            if metadata:
                new_metadata = metadata
            else:
                return "", f"Failed to extract metadata from GROBID output: {file_path}"
        else:
            new_metadata = new_metadata.merge(metadata) if metadata else new_metadata
            
        # Generate sanitized filename (title only)
        sanitized_name = sanitize_title(new_metadata.title)
        new_metadata.sanitized_filename = sanitized_name
        logger.info(f"Extracted: title='{new_metadata.title}', date='{new_metadata.date}' -> filename='{sanitized_name}'")

        # Create paper subdirectory
        paper_dir = self.source_dir / sanitized_name
        try:
            paper_dir.mkdir(parents=True, exist_ok=True)
        except (IOError, OSError) as e:
            logger.error(f"Failed to create paper directory: {e}")
            return "", f"Failed to create paper directory: {e}"

        pdf_dest = paper_dir / f"{sanitized_name}.pdf"
        # Copy PDF to paper subdirectory
        try:
            shutil.copy2(path, pdf_dest)
        except (IOError, OSError) as e:
            logger.error(f"Failed to copy PDF: {e}")
            return "", f"Failed to copy PDF: {e}"

        # Copy TEI XML to paper subdirectory
        tei_dest = paper_dir / f"{sanitized_name}.grobid.tei.xml"
        try:
            shutil.copy2(tei_path, tei_dest)
        except (IOError, OSError) as e:
            logger.warning(f"Failed to copy TEI to paper directory: {e}")

        # Clean up: remove the temporary TEI file from grobid_output
        try:
            tei_path.unlink()
        except OSError:
            pass

        # Update metadata with full author list from TEI
        full_metadata_dict = grobid.extract_paper_metadata(tei_dest)
        if full_metadata_dict:
            new_metadata.authors = full_metadata_dict.get("authors", [])

        # Save metadata.json
        metadata_dest = paper_dir / "metadata.json"
        if not metadata_dest.exists():
            self._save_metadata_file(paper_dir, new_metadata)
        else:
            # Merge with existing metadata
            with open(metadata_dest, "r", encoding="utf-8") as f:
                existing_metadata_dict = json.load(f)
            existing_metadata = PaperMetadata.from_dict(existing_metadata_dict)
            if existing_metadata:
                merged_metadata = existing_metadata.merge(new_metadata)
                self._save_metadata_file(paper_dir, merged_metadata)

        # Save bibliography.json
        self._save_bibliography_file(paper_dir, tei_dest)

        logger.info(f"Imported: {file_path} -> {paper_dir}/")
        return sanitized_name, f"Imported successfully: {sanitized_name}/"

    def _compute_string_similarity(self, s1: str, s2: str) -> float:
        """
        Compute similarity between two strings using multiple metrics.

        Combines Jaccard word similarity and SequenceMatcher character-level
        similarity to produce a score between 0.0 and 1.0.

        Args:
            s1: First string to compare
            s2: Second string to compare

        Returns:
            Similarity score between 0.0 and 1.0
        """
        if not s1 or not s2:
            return 0.0

        # Normalize: lower case, remove extra spaces, replace underscores with spaces
        s1_norm = " ".join(s1.lower().replace("_", " ").split())
        s2_norm = " ".join(s2.lower().replace("_", " ").split())

        # Jaccard similarity (word overlap)
        words1 = set(s1_norm.split())
        words2 = set(s2_norm.split())

        if not words1 or not words2:
            return 0.0

        ratio = len(words1 & words2) / len(words1)

        return ratio

    def fuzzy_find_by_filename(
        self, filename: str, threshold: float = 0.8
    ) -> list[str]:
        if not filename:
            return None

        # Sanitize the input filename
        sanitized_input = sanitize_title(filename)

        best_matches = []

        # Iterate through all papers
        for paper_name in self.list_papers():
            # Compare sanitized filenames
            score = self._compute_string_similarity(sanitized_input, paper_name)
            if score > threshold:
                best_matches = [paper_name]

        return best_matches

    def list_papers(self) -> List[str]:
        """
        Get a list of all imported paper filenames.

        Returns:
            List of paper filenames (without .pdf extension).
        """
        pdf_files = list(self.source_dir.glob("*/*.pdf"))
        return [f.stem for f in pdf_files]

    def lookup_by_filename(
        self, filename: str
    ) -> Optional[Dict[str, Any]]:
        """
        Look up a paper by its filename, title, or sanitized title.

        Args:
            filename: The filename, title, or sanitized title
                      (e.g., "Title", "Title.pdf", "Some Title").

        Returns:
            Dictionary with file information and PaperMetadata, or None if not found.
            Format: {
                "filename": str,
                "pdf_path": str,
                "tei_path": Optional[str],
                "metadata_path": Optional[str],
                "bibliography_path": Optional[str],
                "file_size": int,
                "metadata": PaperMetadata,
                "bibliography_count": int,
            }
        """
        # Normalize filename (remove .pdf if present)
        if filename.endswith(".pdf"):
            filename = filename[:-4]

        # Sanitize the input filename to match stored filenames
        sanitized = sanitize_title(filename)

        # New path structure: paper_dir / sanitized_name / files
        paper_dir = self.source_dir / sanitized
        pdf_path = paper_dir / f"{sanitized}.pdf"
        tei_path = paper_dir / f"{sanitized}.grobid.tei.xml"
        metadata_path = paper_dir / "metadata.json"
        bibliography_path = paper_dir / "bibliography.json"

        if not pdf_path.exists():
            return None

        # Load metadata from metadata.json if available
        paper_metadata: Optional[PaperMetadata] = None
        if metadata_path.exists():
            try:
                with open(metadata_path, "r", encoding="utf-8") as f:
                    metadata_dict = json.load(f)
                paper_metadata = PaperMetadata.from_dict(metadata_dict)
                paper_metadata.sanitized_filename = sanitized
            except (IOError, OSError, json.JSONDecodeError):
                pass

        # Load bibliography info
        bibliography = {}
        if bibliography_path.exists():
            try:
                with open(bibliography_path, "r", encoding="utf-8") as f:
                    bibliography = json.load(f)
            except (IOError, OSError, json.JSONDecodeError):
                pass

        return {
            "filename": sanitized,
            "pdf_path": str(pdf_path),
            "tei_path": str(tei_path) if tei_path.exists() else None,
            "metadata_path": str(metadata_path) if metadata_path.exists() else None,
            "bibliography_path": str(bibliography_path) if bibliography_path.exists() else None,
            "file_size": pdf_path.stat().st_size,
            "metadata": paper_metadata,
            "bibliography_count": len(bibliography),
        }

    def lookup_metadata_by_filename(self, filename: str) -> Optional[PaperMetadata]:
        """
        Look up paper metadata by its filename, title, or sanitized title.

        This is a convenience method that returns only the metadata,
        unlike lookup_by_filename which returns full file information.
        It directly checks the metadata.json file without verifying PDF existence.

        Args:
            filename: The filename, title, or sanitized title
                      (e.g., "Title", "Title.pdf", "Some Title").

        Returns:
            PaperMetadata instance if found, None otherwise.
        """
        # Normalize filename (remove .pdf if present)
        if filename.endswith(".pdf"):
            filename = filename[:-4]

        # Sanitize the input filename to match stored filenames
        sanitized = sanitize_title(filename)

        # Path to metadata.json
        paper_dir = self.source_dir / sanitized
        metadata_path = paper_dir / "metadata.json"

        # Check if metadata file exists
        if not metadata_path.exists():
            return None

        # Load and parse metadata
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                metadata_dict = json.load(f)
            paper_metadata = PaperMetadata.from_dict(metadata_dict)
            paper_metadata.sanitized_filename = sanitized
            return paper_metadata
        except (IOError, OSError, json.JSONDecodeError) as e:
            logger.warning(f"Failed to load metadata from {metadata_path}: {e}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about imported papers.

        Returns:
            Dictionary with statistics:
            - total_papers: Total number of unique papers
            - total_size_bytes: Total size of all papers in bytes
            - total_size_mb: Total size of all papers in MB
        """
        pdf_files = list(self.source_dir.glob("*/*.pdf"))
        total_size = sum(f.stat().st_size for f in pdf_files)

        return {
            "total_papers": len(pdf_files),
            "total_size_bytes": total_size,
            "total_size_mb": total_size / (1024 * 1024),
        }

    def delete_paper(self, filename: str) -> bool:
        """
        Delete a paper from the source directory.

        Args:
            filename: The filename, title, or sanitized title of the paper to delete
                      (with or without .pdf extension).

        Returns:
            True if deletion was successful, False otherwise.
        """
        # Normalize filename (remove .pdf if present)
        if filename.endswith(".pdf"):
            filename = filename[:-4]

        # Sanitize the input filename to match stored filenames
        sanitized = sanitize_title(filename)

        # New path structure: paper_dir / sanitized_name / files
        paper_dir = self.source_dir / sanitized
        pdf_path = paper_dir / f"{sanitized}.pdf"

        if not pdf_path.exists():
            logger.warning(f"Paper not found: {filename}")
            return False

        # Delete the entire paper directory
        try:
            shutil.rmtree(paper_dir)
        except OSError as e:
            logger.error(f"Failed to delete paper directory: {e}")
            return False

        logger.info(f"Deleted paper directory: {paper_dir}")
        return True

# if __name__ == "__main__":
#     manager = PaperImportManager.get_instance()

#     matchs = manager.fuzzy_find_by_filename("llamea-bo", threshold=0.5)

#     s = manager._compute_string_similarity("llamea-bo", "LLaMEA_BO_A_Large_Language_Model_Evolutionary_Algorithm_for_Automatically_Generating_Bayesian_Optimization_Algorithms")

#     print("Fuzzy matches found:", matchs)