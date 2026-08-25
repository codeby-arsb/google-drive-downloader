"""Configuration and environment path management for gdrive-dl."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict


def get_app_dir() -> Path:
    """Return the platform-specific directory for storing gdrive-dl configuration and tokens.

    - Windows: %APPDATA%/gdrive-dl
    - macOS: ~/Library/Application Support/gdrive-dl
    - Linux/Other: $XDG_CONFIG_HOME/gdrive-dl or ~/.config/gdrive-dl
    """
    if sys.platform == "win32":
        base_dir = os.environ.get("APPDATA")
        if base_dir:
            return Path(base_dir) / "gdrive-dl"
        return Path.home() / "AppData" / "Roaming" / "gdrive-dl"
    elif sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "gdrive-dl"
    else:
        xdg_config = os.environ.get("XDG_CONFIG_HOME")
        if xdg_config:
            return Path(xdg_config) / "gdrive-dl"
        return Path.home() / ".config" / "gdrive-dl"


def get_token_path() -> Path:
    """Return path to the OAuth token cache file."""
    return get_app_dir() / "token.json"


def get_credentials_path() -> Path:
    """Return path to the OAuth client credentials file."""
    return get_app_dir() / "credentials.json"


def load_config() -> Dict[str, Any]:
    """Load configuration settings from config file (placeholder for future implementation)."""
    # Placeholder: Real implementation will load JSON/TOML configuration file
    return {
        "chunk_size_mb": 10,
        "concurrent_downloads": 4,
        "retry_limit": 3,
    }
