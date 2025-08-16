"""Project path helpers.

This repo frequently reads prompt/data files using relative paths (e.g. "prompts/...").
When the app is run as an MCP stdio server, the working directory can be arbitrary,
so we resolve paths relative to the project root (parent of the package directory).
"""

from __future__ import annotations

from pathlib import Path


def project_root() -> Path:
    """Return the repository root directory (parent of the package directory)."""
    return Path(__file__).resolve().parent.parent


def project_path(*parts: str) -> Path:
    """Join *parts onto the project root."""
    return project_root().joinpath(*parts)

