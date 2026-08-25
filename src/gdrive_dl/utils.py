"""Cross-platform utility functions for gdrive-dl."""

from __future__ import annotations

import re
import sys
from pathlib import Path


# Windows-reserved characters and reserved filenames
INVALID_WIN_CHARS = r'[<>:"/\\|?*\x00-\x1F]'
RESERVED_WIN_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
}


def sanitize_filename(name: str, replacement: str = "_") -> str:
    """Sanitize a filename to ensure safe cross-platform file saving.

    Removes or replaces characters not permitted on Windows, macOS, or Linux.
    """
    if not name:
        return "unnamed_file"

    # Replace forward and backward slashes on all platforms
    cleaned = name.replace("/", replacement).replace("\\", replacement)

    # Clean Windows-specific invalid characters
    cleaned = re.sub(INVALID_WIN_CHARS, replacement, cleaned)

    # Strip trailing spaces and dots (invalid on Windows)
    cleaned = cleaned.strip(". ")

    # Check for reserved device names on Windows
    root_stem = cleaned.split(".")[0].upper()
    if root_stem in RESERVED_WIN_NAMES:
        cleaned = f"_{cleaned}"

    return cleaned or "unnamed_file"


def format_bytes(byte_count: int | float) -> str:
    """Format byte sizes into human-readable strings (KB, MB, GB)."""
    if byte_count < 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    unit_idx = 0
    size = float(byte_count)
    while size >= 1024.0 and unit_idx < len(units) - 1:
        size /= 1024.0
        unit_idx += 1
    return f"{size:.2f} {units[unit_idx]}" if unit_idx > 0 else f"{int(size)} B"


def ensure_directory(path: Path) -> Path:
    """Ensure a directory exists, creating parents if necessary."""
    path.mkdir(parents=True, exist_ok=True)
    return path
