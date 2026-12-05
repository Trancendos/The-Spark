"""Small filesystem helpers with explicit failure behaviour (stdlib only)."""
from __future__ import annotations

from pathlib import Path


def safe_exists(path: Path) -> bool:
    """True only when the path is confirmed to exist. A path that cannot be inspected (e.g. permission denied on a
    parent directory) is treated as absent, so detection and status code degrades instead of crashing."""
    try:
        return path.exists()
    except OSError:
        return False


def safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False
