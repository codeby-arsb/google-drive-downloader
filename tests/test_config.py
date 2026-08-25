"""Unit tests for configuration loading and precedence resolution."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from gdrive_dl import config
from gdrive_dl.config import DownloadConfig, load_user_config, resolve_config


def test_default_config():
    """Verify default DownloadConfig initialization values."""
    cfg = DownloadConfig()
    assert cfg.drive_url == ""
    assert cfg.destination == Path.home() / "Downloads"
    assert cfg.folder_name is None


def test_load_user_config_valid(tmp_path: Path):
    """Test loading valid values from custom config.py file."""
    cfg_file = tmp_path / "config.py"
    cfg_file.write_text(
        'DRIVE_URL = "https://drive.google.com/drive/folders/test12345"\n'
        'DESTINATION = "/tmp/my_downloads"\n'
        'FOLDER_NAME = "Custom Event 2026"\n',
        encoding="utf-8",
    )

    loaded = load_user_config(cfg_file)
    assert loaded.drive_url == "https://drive.google.com/drive/folders/test12345"
    assert loaded.destination == Path("/tmp/my_downloads").resolve()
    assert loaded.folder_name == "Custom Event 2026"


def test_load_user_config_with_home_tilde(tmp_path: Path):
    """Test that destination paths containing tilde (~) expand to user home."""
    cfg_file = tmp_path / "config.py"
    cfg_file.write_text(
        'DRIVE_URL = "https://drive.google.com/drive/folders/test"\n'
        'DESTINATION = "~/CustomFolder"\n'
        'FOLDER_NAME = None\n',
        encoding="utf-8",
    )

    loaded = load_user_config(cfg_file)
    assert loaded.destination == (Path.home() / "CustomFolder").resolve()
    assert loaded.folder_name is None


def test_load_user_config_missing_file():
    """Test loading a nonexistent configuration file falls back to defaults."""
    loaded = load_user_config(Path("/nonexistent/path/config.py"))
    assert loaded.drive_url == ""
    assert loaded.destination == Path.home() / "Downloads"
    assert loaded.folder_name is None


def test_load_user_config_invalid_syntax(tmp_path: Path):
    """Test config file with invalid Python syntax falls back cleanly without crashing."""
    cfg_file = tmp_path / "config.py"
    cfg_file.write_text("INVALID PYTHON SYNTAX ::: !!!", encoding="utf-8")

    loaded = load_user_config(cfg_file)
    assert loaded.drive_url == ""
    assert loaded.destination == Path.home() / "Downloads"


def test_precedence_cli_overrides_file(tmp_path: Path):
    """Test that CLI arguments take precedence over user config.py."""
    cfg_file = tmp_path / "config.py"
    cfg_file.write_text(
        'DRIVE_URL = "https://drive.google.com/from_file"\n'
        'DESTINATION = "/tmp/file_dest"\n'
        'FOLDER_NAME = "FromFile"\n',
        encoding="utf-8",
    )

    resolved = resolve_config(
        cli_url="https://drive.google.com/from_cli",
        cli_destination="/tmp/cli_dest",
        cli_folder_name="FromCLI",
        config_file=cfg_file,
    )

    assert resolved.drive_url == "https://drive.google.com/from_cli"
    assert resolved.destination == Path("/tmp/cli_dest").resolve()
    assert resolved.folder_name == "FromCLI"


def test_precedence_file_overrides_env_and_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Test that file config takes precedence over environment variables."""
    monkeypatch.setenv("GDRIVE_URL", "https://drive.google.com/from_env")
    monkeypatch.setenv("GDRIVE_DESTINATION", "/tmp/env_dest")
    monkeypatch.setenv("GDRIVE_FOLDER_NAME", "FromEnv")

    cfg_file = tmp_path / "config.py"
    cfg_file.write_text(
        'DRIVE_URL = "https://drive.google.com/from_file"\n'
        'DESTINATION = "/tmp/file_dest"\n'
        'FOLDER_NAME = "FromFile"\n',
        encoding="utf-8",
    )

    resolved = resolve_config(config_file=cfg_file)
    assert resolved.drive_url == "https://drive.google.com/from_file"
    assert resolved.destination == Path("/tmp/file_dest").resolve()
    assert resolved.folder_name == "FromFile"


def test_precedence_env_overrides_defaults(monkeypatch: pytest.MonkeyPatch):
    """Test that environment variables take precedence when file config is empty."""
    monkeypatch.setenv("GDRIVE_URL", "https://drive.google.com/from_env")
    monkeypatch.setenv("GDRIVE_DESTINATION", "/tmp/env_dest")
    monkeypatch.setenv("GDRIVE_FOLDER_NAME", "FromEnv")

    resolved = resolve_config(config_file=Path("/nonexistent/config.py"))
    assert resolved.drive_url == "https://drive.google.com/from_env"
    assert resolved.destination == Path("/tmp/env_dest").resolve()
    assert resolved.folder_name == "FromEnv"


def test_no_hardcoded_paths_in_config():
    """Verify that default config uses standard platform home directory."""
    cfg = config.resolve_config(config_file=Path("/nonexistent/config.py"))
    assert cfg.destination == (Path.home() / "Downloads").resolve()
    # Destination should not contain any hardcoded username string
    assert not str(cfg.destination).startswith("/Volumes/SSD/Downloads")
