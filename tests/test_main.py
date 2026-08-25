"""Unit tests for the rclone-based Google Drive downloader."""

from __future__ import annotations

from pathlib import Path
import subprocess
from unittest.mock import MagicMock, patch

import pytest

import main


# ==============================================================================
# 1. URL Parsing Tests
# ==============================================================================

def test_extract_folder_id_standard_url():
    """Test extracting folder ID from standard Google Drive URL."""
    url = "https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD"
    assert main.extract_folder_id(url) == "1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD"


def test_extract_folder_id_with_user_index_and_query():
    """Test extracting folder ID from URL with /u/0/ and query parameters."""
    url = "https://drive.google.com/drive/u/0/folders/1abcXYZ_1234567890?usp=sharing"
    assert main.extract_folder_id(url) == "1abcXYZ_1234567890"


def test_extract_folder_id_open_query_url():
    """Test extracting folder ID from open?id= URL."""
    url = "https://drive.google.com/open?id=1ghiJKL_5555555555"
    assert main.extract_folder_id(url) == "1ghiJKL_5555555555"


def test_extract_folder_id_raw_id():
    """Test extracting from raw ID string."""
    raw_id = "1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD"
    assert main.extract_folder_id(raw_id) == raw_id


def test_extract_folder_id_invalid_urls():
    """Test that invalid URLs and empty strings return None."""
    assert main.extract_folder_id("") is None
    assert main.extract_folder_id("   ") is None
    assert main.extract_folder_id("https://example.com/not/a/drive/folder") is None
    assert main.extract_folder_id("some random invalid text") is None


# ==============================================================================
# 2. Command Construction Tests
# ==============================================================================

def test_build_rclone_command_standard(tmp_path: Path):
    """Test building standard rclone command list."""
    dest = tmp_path / "Novigo"
    cmd = main.build_rclone_command(
        remote="gdrive",
        folder_id="1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD",
        dest_path=dest,
        transfers=8,
        checkers=8,
        dry_run=False,
    )

    expected = [
        "rclone",
        "copy",
        "gdrive:",
        str(dest),
        "--drive-root-folder-id",
        "1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD",
        "--progress",
        "--transfers",
        "8",
        "--checkers",
        "8",
        "--fast-list",
    ]
    assert cmd == expected


def test_build_rclone_command_with_dry_run(tmp_path: Path):
    """Test that --dry-run is appended when dry_run=True."""
    dest = tmp_path / "Novigo"
    cmd = main.build_rclone_command(
        remote="gdrive:",  # Trailing colon should be handled cleanly
        folder_id="folder123",
        dest_path=dest,
        transfers=4,
        checkers=4,
        dry_run=True,
    )
    assert "--dry-run" in cmd
    assert cmd[2] == "gdrive:"
    assert cmd[8] == "4"
    assert cmd[10] == "4"


# ==============================================================================
# 3. Environment & Remote Verification Tests
# ==============================================================================

def test_check_rclone_installed_found(monkeypatch: pytest.MonkeyPatch):
    """Test detection when rclone is found in PATH."""
    monkeypatch.setattr(main.shutil, "which", lambda cmd: "/usr/local/bin/rclone" if cmd == "rclone" else None)
    assert main.check_rclone_installed() is True


def test_check_rclone_installed_missing(monkeypatch: pytest.MonkeyPatch):
    """Test detection when rclone is not found in PATH."""
    monkeypatch.setattr(main.shutil, "which", lambda cmd: None)
    assert main.check_rclone_installed() is False


def test_check_rclone_remote_exists(monkeypatch: pytest.MonkeyPatch):
    """Test checking configured rclone remotes."""
    mock_res = MagicMock()
    mock_res.stdout = "gdrive:\nonedrive:\nmy_backup:\n"
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: mock_res)

    assert main.check_rclone_remote("gdrive") is True
    assert main.check_rclone_remote("gdrive:") is True
    assert main.check_rclone_remote("nonexistent_remote") is False


# ==============================================================================
# 4. Configuration Validation Tests
# ==============================================================================

def test_validate_config_valid(tmp_path: Path):
    """Test validation with correct settings produces no errors."""
    downloads = {
        "https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD": "TestFolder"
    }
    errors = main.validate_config(
        base_path=str(tmp_path),
        downloads=downloads,
        remote="gdrive",
        transfers=8,
        checkers=8,
    )
    assert len(errors) == 0


def test_validate_config_invalid_fields():
    """Test validation detects empty base path, empty downloads, invalid URLs, and negative numbers."""
    errors = main.validate_config(
        base_path="",
        downloads={},
        remote="",
        transfers=-1,
        checkers=0,
    )
    assert any("BASE_PATH is empty" in e for e in errors)
    assert any("DOWNLOADS is empty" in e for e in errors)
    assert any("RCLONE_REMOTE is empty" in e for e in errors)
    assert any("TRANSFERS must be a positive integer" in e for e in errors)
    assert any("CHECKERS must be a positive integer" in e for e in errors)


def test_validate_config_invalid_url_in_downloads(tmp_path: Path):
    """Test validation detects invalid Google Drive URL inside downloads dict."""
    downloads = {"https://example.com/not_drive": "Folder"}
    errors = main.validate_config(
        base_path=str(tmp_path),
        downloads=downloads,
        remote="gdrive",
        transfers=8,
        checkers=8,
    )
    assert any("Invalid Google Drive folder URL" in e for e in errors)


# ==============================================================================
# 5. Execution Workflow Tests (Mocked Subprocess)
# ==============================================================================

def test_run_downloader_rclone_missing(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch):
    """Test clean error message when rclone is not installed."""
    monkeypatch.setattr(main, "check_rclone_installed", lambda: False)
    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads={"https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD": "Folder"},
    )
    assert ret == 1
    captured = capsys.readouterr()
    assert "rclone was not found" in captured.out
    assert "brew install rclone" in captured.out


def test_run_downloader_remote_missing(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch):
    """Test clean error message when rclone remote is not configured."""
    monkeypatch.setattr(main, "check_rclone_installed", lambda: True)
    monkeypatch.setattr(main, "check_rclone_remote", lambda name: False)

    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads={"https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD": "Folder"},
        remote="missing_remote",
    )
    assert ret == 1
    captured = capsys.readouterr()
    assert "The rclone remote 'missing_remote' was not found" in captured.out
    assert "rclone config" in captured.out


def test_run_downloader_multiple_folders_success(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch):
    """Test downloading multiple folders successfully."""
    monkeypatch.setattr(main, "check_rclone_installed", lambda: True)
    monkeypatch.setattr(main, "check_rclone_remote", lambda name: True)

    executed_cmds = []

    def mock_subprocess_run(cmd, *args, **kwargs):
        executed_cmds.append(cmd)
        mock_res = MagicMock()
        mock_res.returncode = 0
        return mock_res

    monkeypatch.setattr(subprocess, "run", mock_subprocess_run)

    downloads = {
        "https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD": "Novigo",
        "https://drive.google.com/drive/folders/2ABC--XYZ9876543210": "Synergia 2025",
    }

    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads=downloads,
        remote="gdrive",
        transfers=8,
        checkers=8,
    )

    assert ret == 0
    assert len(executed_cmds) == 2
    assert (tmp_path / "Novigo").is_dir()
    assert (tmp_path / "Synergia 2025").is_dir()

    captured = capsys.readouterr()
    assert "ALL DOWNLOADS FINISHED SUCCESSFULLY" in captured.out
    assert "Completed: 2 / 2 folders" in captured.out


def test_run_downloader_one_failure_continues_subsequent(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch):
    """Test that a failure in one download does not prevent subsequent downloads."""
    monkeypatch.setattr(main, "check_rclone_installed", lambda: True)
    monkeypatch.setattr(main, "check_rclone_remote", lambda name: True)

    call_count = 0

    def mock_subprocess_run(cmd, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        mock_res = MagicMock()
        # First download fails (code 1), second succeeds (code 0)
        mock_res.returncode = 1 if call_count == 1 else 0
        return mock_res

    monkeypatch.setattr(subprocess, "run", mock_subprocess_run)

    downloads = {
        "https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD": "FailedFolder",
        "https://drive.google.com/drive/folders/2ABC--XYZ9876543210": "SuccessfulFolder",
    }

    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads=downloads,
        remote="gdrive",
    )

    assert ret == 1
    assert call_count == 2
    captured = capsys.readouterr()
    assert "DOWNLOAD SUMMARY (WITH ERRORS)" in captured.out
    assert "Completed: 1" in captured.out
    assert "Failed:    1" in captured.out
    assert "FailedFolder" in captured.out
