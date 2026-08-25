"""Configuration and environment path management for gdrive-dl."""

from __future__ import annotations

import os
import runpy
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional


@dataclass
class DownloadConfig:
    """Resolved download configuration with validated cross-platform paths."""
    drive_url: str = ""
    destination: Path = field(default_factory=lambda: (Path.home() / "Downloads").resolve())
    folder_name: Optional[str] = None


def get_app_dir() -> Path:
    """Return the platform-specific directory for storing gdrive-dl configuration and tokens.

    - Windows: %APPDATA%/gdrive-dl or ~/AppData/Roaming/gdrive-dl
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


def ensure_app_dir() -> Path:
    """Ensure the application configuration directory exists and return its path."""
    app_dir = get_app_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_token_path() -> Path:
    """Return path to the OAuth token cache file."""
    return get_app_dir() / "token.json"


def get_credentials_path() -> Path:
    """Return default path to the OAuth client credentials file."""
    return get_app_dir() / "credentials.json"


def find_user_config_file(custom_path: Optional[Path | str] = None) -> Optional[Path]:
    """Locate the user configuration file (config.py)."""
    if custom_path:
        p = Path(custom_path).expanduser().resolve()
        return p if p.is_file() else None

    # Check current working directory
    cwd_config = Path.cwd() / "config.py"
    if cwd_config.is_file():
        return cwd_config

    # Check repository root (relative to this module)
    repo_root = Path(__file__).resolve().parent.parent.parent / "config.py"
    if repo_root.is_file():
        return repo_root

    return None


def _load_raw_user_dict(config_path: Optional[Path | str] = None) -> Dict[str, Any]:
    """Load raw settings dictionary from user's config.py file."""
    target_file = find_user_config_file(config_path)
    if not target_file:
        return {}

    try:
        settings = runpy.run_path(str(target_file))
        return settings
    except Exception:
        return {}


def load_user_config(config_path: Optional[Path | str] = None) -> DownloadConfig:
    """Load DownloadConfig object from user's config.py file."""
    raw = _load_raw_user_dict(config_path)
    raw_url = str(raw.get("DRIVE_URL", "") or "").strip()
    raw_dest = raw.get("DESTINATION")
    raw_folder = raw.get("FOLDER_NAME")

    dest_path = (
        Path(raw_dest).expanduser().resolve()
        if raw_dest and str(raw_dest).strip()
        else (Path.home() / "Downloads").resolve()
    )
    folder_name = str(raw_folder).strip() if raw_folder and str(raw_folder).strip() else None

    return DownloadConfig(
        drive_url=raw_url,
        destination=dest_path,
        folder_name=folder_name,
    )


def resolve_config(
    cli_url: Optional[str] = None,
    cli_destination: Optional[str | Path] = None,
    cli_folder_name: Optional[str] = None,
    config_file: Optional[Path | str] = None,
) -> DownloadConfig:
    """Resolve configuration by applying precedence:

    1. CLI arguments (highest priority)
    2. User configuration file (config.py)
    3. Environment variables (GDRIVE_URL, GDRIVE_DESTINATION, GDRIVE_FOLDER_NAME)
    4. Safe defaults (lowest priority)
    """
    raw_file_cfg = _load_raw_user_dict(config_file)

    # 1. Resolve Drive URL
    file_url = str(raw_file_cfg.get("DRIVE_URL", "") or "").strip()
    url = (
        cli_url.strip() if cli_url and cli_url.strip()
        else file_url if file_url
        else os.environ.get("GDRIVE_URL", "").strip()
    )

    # 2. Resolve Destination Directory
    file_dest = raw_file_cfg.get("DESTINATION")
    if cli_destination:
        destination = Path(cli_destination).expanduser().resolve()
    elif file_dest is not None and str(file_dest).strip():
        destination = Path(file_dest).expanduser().resolve()
    elif os.environ.get("GDRIVE_DESTINATION"):
        destination = Path(os.environ["GDRIVE_DESTINATION"]).expanduser().resolve()
    else:
        destination = (Path.home() / "Downloads").resolve()

    # 3. Resolve Folder Name Override
    file_folder = raw_file_cfg.get("FOLDER_NAME")
    if cli_folder_name is not None and cli_folder_name.strip():
        folder_name: Optional[str] = cli_folder_name.strip()
    elif file_folder is not None and str(file_folder).strip():
        folder_name = str(file_folder).strip()
    elif os.environ.get("GDRIVE_FOLDER_NAME"):
        folder_name = os.environ["GDRIVE_FOLDER_NAME"].strip()
    else:
        folder_name = None

    return DownloadConfig(
        drive_url=url,
        destination=destination,
        folder_name=folder_name,
    )


def load_config() -> Dict[str, Any]:
    """Load internal application defaults."""
    return {
        "chunk_size_mb": 10,
        "concurrent_downloads": 4,
        "retry_limit": 3,
    }
