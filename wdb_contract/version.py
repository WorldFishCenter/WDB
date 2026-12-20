"""Single source of truth for the WDB platform version.

Reads the installed package version dynamically from ``pyproject.toml`` (when running from a
source checkout) or from installed package metadata (``importlib.metadata.version("wdb")``).
Never hardcode the version string in Python code; bump ``CHANGELOG.md`` and run
``uv run python scripts/version.py sync``.
"""

from __future__ import annotations

import tomllib
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path


def get_version() -> str:
    """Return the current WDB platform version string (semver)."""
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        project_version = data.get("project", {}).get("version")
        if isinstance(project_version, str) and project_version.strip():
            return project_version.strip()
    try:
        return _dist_version("wdb")
    except PackageNotFoundError:
        return "0.0.0"


__version__ = get_version()
