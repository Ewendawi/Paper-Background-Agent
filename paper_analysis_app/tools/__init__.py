"""
Tool wrappers for the Paper Analysis System.

This package provides modular tools for paper discovery, extraction, and analysis.
Tools are organized into separate modules by functional domain.
"""

# Discovery tools
from .discovery import (
    list_library_tool,
    search_local_tool,
    search_online_tool,
    smart_search_tool,
    import_paper_tool,
    import_url_tool,
    import_artifact_tool,
)

# Extraction tools
from .extraction import (
    get_paper_metadata_tool,
    extract_paper_content_tool,
    combine_extraction_analysis_tool
)

# Analysis tools
from .analysis import (
    save_analysis_tool,
)

# Reference tools
from .reference import (
    import_references_tool,
)

# Filesystem tools
from .filesystem import (
    list_directory_tool,
    search_directory_tool,
    read_file_tool,
    save_file_tool,
)

__all__ = [
    # Discovery tools
    "list_library_tool",
    "search_local_tool",
    "search_online_tool",
    "smart_search_tool",
    "import_paper_tool",
    "import_url_tool",
    "import_artifact_tool",
    # Extraction tools
    "get_paper_metadata_tool",
    "extract_paper_content_tool",
    # Analysis tools
    "save_analysis_tool",
    "combine_extraction_analysis_tool",
    # Reference tools
    "import_references_tool",
    # Filesystem tools
    "list_directory_tool",
    "search_directory_tool",
    "read_file_tool",
    "save_file_tool",
]
