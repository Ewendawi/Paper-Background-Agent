"""
Filesystem Tools - Common file system operations.

This module contains tools for listing directories, searching files,
reading files, and saving files.
"""

import logging
from pathlib import Path
from typing import Optional

from ._common import (
    ToolContext,
    logger,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Public Filesystem Tools
# ============================================================================

def list_directory_tool(
    directory: str,
    tool_context: ToolContext,
    pattern: str = "*",
    recursive: bool = False,
) -> str:
    """List contents of a directory.

    Args:
        directory: Path to directory to list (default: use working directory from state)
        pattern: Glob pattern for filtering files (default: "*" for all)
        recursive: Whether to list recursively (default: False)

    Returns:
        A formatted list with file names, sizes, and types.
    """
    try:
        # Expand user paths and resolve to absolute path
        dir_path = Path(directory).expanduser().resolve()

        # Create directory if it doesn't exist (consistent with existing pattern)
        if not dir_path.exists():
            dir_path.mkdir(parents=True, exist_ok=True)
            return f"Created new directory: {dir_path}"

        if not dir_path.is_dir():
            return f"Error: {dir_path} is not a directory"

        # Gather files based on recursive flag
        if recursive:
            files = sorted(dir_path.rglob(pattern), key=lambda p: (p.is_dir(), p.name))
        else:
            files = sorted(dir_path.glob(pattern), key=lambda p: (p.is_dir(), p.name))

        if not files:
            return f"No files found matching pattern '{pattern}' in {dir_path}"

        # Build formatted result
        result = [f"## Directory Listing: {dir_path}\n"]
        result.append(f"Pattern: {pattern}, Recursive: {recursive}\n")

        for item in files:
            if item.is_dir():
                result.append(f"[DIR]  {item.name}/")
            else:
                size = item.stat().st_size
                size_str = _format_size(size)
                result.append(f"[FILE] {item.name} ({size_str})")

        return "\n".join(result)

    except Exception as e:
        logger.error(f"Error listing directory: {e}")
        return f"Error listing directory: {str(e)}"


def search_directory_tool(
    directory: str,
    tool_context: ToolContext,
    search_term: str,
    case_sensitive: bool = False,
) -> str:
    """Search for files/directories matching a term.

    Args:
        directory: Path to search (default: use working directory from state)
        search_term: String to search for in filenames
        case_sensitive: Whether search is case-sensitive (default: False)

    Returns:
        A formatted list of matching files with paths.
    """
    try:
        # Expand user paths and resolve to absolute path
        dir_path = Path(directory).expanduser().resolve()

        if not dir_path.exists():
            return f"Error: Directory {dir_path} does not exist"

        if not dir_path.is_dir():
            return f"Error: {dir_path} is not a directory"

        # Prepare search term
        term = search_term if case_sensitive else search_term.lower()

        # Search recursively through directory tree
        matches = []
        for item in dir_path.rglob("*"):
            item_name = item.name if case_sensitive else item.name.lower()
            if term in item_name:
                matches.append(item)

        if not matches:
            return f"No matches found for '{search_term}' in {dir_path}"

        # Build formatted result
        result = [f"## Search Results: '{search_term}' in {dir_path}\n"]
        result.append(f"Found {len(matches)} match(es)\n")

        for match in sorted(matches):
            if match.is_dir():
                result.append(f"[DIR]  {match.relative_to(dir_path)}/")
            else:
                size = match.stat().st_size
                size_str = _format_size(size)
                result.append(f"[FILE] {match.relative_to(dir_path)} ({size_str})")

        return "\n".join(result)

    except Exception as e:
        logger.error(f"Error searching directory: {e}")
        return f"Error searching directory: {str(e)}"


def read_file_tool(
    filepath: str,
    tool_context: ToolContext,
    encoding: str = "utf-8",
) -> str:
    """Read contents of a text file.

    Args:
        filepath: Path to file to read
        encoding: File encoding (default: "utf-8")

    Returns:
        File contents as a string.
    """
    try:
        # Expand user paths and resolve to absolute path
        file_path = Path(filepath).expanduser().resolve()

        if not file_path.exists():
            return f"Error: File {file_path} does not exist"

        if not file_path.is_file():
            return f"Error: {file_path} is not a file"

        # Try to read as text file
        try:
            content = file_path.read_text(encoding=encoding)
            return f"{content}"
        except UnicodeDecodeError:
            return (f"Error: Could not read {file_path} as text with encoding '{encoding}'. "
                    f"The file may be binary or use a different encoding. "
                    f"Consider using a binary file viewer or checking the file encoding.")

    except Exception as e:
        logger.error(f"Error reading file: {e}")
        return f"Error reading file: {str(e)}"


def save_file_tool(
    content: str,
    filepath: str,
    tool_context: ToolContext,
    encoding: str = "utf-8",
    create_dirs: bool = True,
) -> str:
    """Save content to a text file.

    Args:
        content: String content to save
        filepath: Path to save file (relative or absolute)
        encoding: File encoding (default: "utf-8")
        create_dirs: Create parent directories if needed (default: True)

    Returns:
        Confirmation with saved file path.
    """
    try:
        # Expand user paths and resolve to absolute path
        file_path = Path(filepath).expanduser().resolve()

        # Create parent directories if needed
        if create_dirs:
            file_path.parent.mkdir(parents=True, exist_ok=True)

        # Write content to file
        file_path.write_text(content, encoding=encoding)

        # Track saved files in state
        saved_files = tool_context.state.get("saved_files", [])
        saved_files.append({
            "path": str(file_path),
            "size": len(content),
        })
        tool_context.state["saved_files"] = saved_files

        return f"File saved successfully: {file_path}"

    except Exception as e:
        logger.error(f"Error saving file: {e}")
        return f"Error saving file: {str(e)}"


# ============================================================================
# Private Utilities
# ============================================================================

def _format_size(size: int) -> str:
    """Format file size in human-readable format.

    Args:
        size: Size in bytes

    Returns:
        Formatted size string (e.g., "1.5 KB", "2.3 MB")
    """
    for unit, suffix in [
        (1024**3, "GB"),
        (1024**2, "MB"),
        (1024**1, "KB"),
    ]:
        if size >= unit:
            return f"{size / unit:.1f} {suffix}"
    return f"{size} bytes"


__all__ = [
    "list_directory_tool",
    "search_directory_tool",
    "read_file_tool",
    "save_file_tool",
]
