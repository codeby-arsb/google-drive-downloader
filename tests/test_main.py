"""Unit tests for the rclone-based Google Drive downloader."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import subprocess
from unittest.mock import MagicMock
import zipfile

import pytest

import main


# ==============================================================================
# 1. URL Parsing Tests
# ==============================================================================

def test_extract_folder_id_standard_url():
    """Test extracting folder ID from standard Google Drive URL."""
    url = "https://drive.google.com/drive/folders/1abcXYZ_1234567890"
    assert main.extract_folder_id(url) == "1abcXYZ_1234567890"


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
    raw_id = "1abcXYZ_1234567890"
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
    dest = tmp_path / "MyFolder"
    cmd = main.build_rclone_command(
        remote="gdrive",
        folder_id="1abcXYZ_1234567890",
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
        "1abcXYZ_1234567890",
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
    dest = tmp_path / "MyFolder"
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
        "https://drive.google.com/drive/folders/1abcXYZ_1234567890": "TestFolder"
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
    monkeypatch.setattr(main, "install_rclone", lambda: False)
    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads={"https://drive.google.com/drive/folders/1abcXYZ_1234567890": "Folder"},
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
        downloads={"https://drive.google.com/drive/folders/1abcXYZ_1234567890": "Folder"},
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
        "https://drive.google.com/drive/folders/1abcXYZ_1111111111": "FolderA",
        "https://drive.google.com/drive/folders/2defUVW_2222222222": "FolderB",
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
    assert (tmp_path / "FolderA").is_dir()
    assert (tmp_path / "FolderB").is_dir()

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
        "https://drive.google.com/drive/folders/1abcXYZ_1111111111": "FailedFolder",
        "https://drive.google.com/drive/folders/2defUVW_2222222222": "SuccessfulFolder",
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


# ==============================================================================
# 6. Automatic Folder Name Tests
# ==============================================================================

def fake_page(body: str, url: str = "https://drive.google.com/embeddedfolderview?id=x"):
    """Build a stand-in for urlopen that returns the given page."""
    response = MagicMock()
    response.__enter__.return_value = response
    response.geturl.return_value = url
    response.read.return_value = body.encode("utf-8")
    return lambda *args, **kwargs: response


def test_public_folder_name(monkeypatch: pytest.MonkeyPatch):
    """Test that the page title is used and HTML entities are decoded."""
    monkeypatch.setattr(main.urllib.request, "urlopen", fake_page("<title>Tom &amp; Jerry</title>"))
    assert main.fetch_public_folder_name("abc") == "Tom & Jerry"


def test_public_folder_name_ignores_sign_in_page(monkeypatch: pytest.MonkeyPatch):
    """Test that a sign-in page title is never used as a folder name."""
    page = fake_page("<title>Sign in</title>", url="https://accounts.google.com/signin")
    monkeypatch.setattr(main.urllib.request, "urlopen", page)
    assert main.fetch_public_folder_name("abc") is None


def test_private_folder_name(monkeypatch: pytest.MonkeyPatch):
    """Test finding a folder by ID in rclone's query output."""
    result = MagicMock(stdout='[{"id": "other", "name": "No"}, {"id": "abc", "name": "Yes"}]')
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    assert main.fetch_private_folder_name("abc", "gdrive") == "Yes"
    assert main.fetch_private_folder_name("missing", "gdrive") is None


@pytest.mark.parametrize("drive_name, expected", [
    ("Photos 2024", "Photos 2024"),
    ("a/b: c?", "a_b_ c_"),
    ("../secret", "_secret"),
    ("..", None),
    (None, None),
])
def test_get_folder_name_is_safe(monkeypatch: pytest.MonkeyPatch, drive_name, expected):
    """Test that Drive names cannot escape BASE_PATH or break the filesystem."""
    monkeypatch.setattr(main, "fetch_public_folder_name", lambda folder_id: None)
    monkeypatch.setattr(main, "fetch_private_folder_name", lambda folder_id, remote: drive_name)
    assert main.get_folder_name("abc", "gdrive") == expected


def test_run_downloader_automatic_names(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch):
    """Test automatic names, same-name folders, typed names and failed lookups."""
    names = {"1aaaaaaaaaaa": "Photos", "2bbbbbbbbbbb": "Photos", "4ddddddddddd": None}
    monkeypatch.setattr(main, "check_rclone_installed", lambda: True)
    monkeypatch.setattr(main, "check_rclone_remote", lambda name: True)
    monkeypatch.setattr(main, "get_folder_name", lambda folder_id, remote: names[folder_id])
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: MagicMock(returncode=0))

    ret = main.run_downloader(
        base_path=str(tmp_path),
        downloads={"1aaaaaaaaaaa": "", "2bbbbbbbbbbb": "", "3ccccccccccc": "Typed", "4ddddddddddd": ""},
    )

    assert ret == 1
    assert {p.name for p in tmp_path.iterdir()} == {"Photos", "Photos (2bbbbbbbbbbb)", "Typed"}
    assert "Could not read the folder name" in capsys.readouterr().out


# ==============================================================================
# 7. Command Line Tests
# ==============================================================================

LINK = "https://drive.google.com/drive/folders/1abcXYZ_1234567890?usp=sharing"


@pytest.mark.parametrize("argv, answers, configured, expected", [
    ([LINK, "--to", "/dest"], [], {"saved": "x"}, ("/dest", {LINK: ""})),
    ([LINK], [], {}, ("/base", {LINK: ""})),
    ([], [], {"saved": "x"}, ("/base", {"saved": "x"})),
    ([], [LINK, "'/my dest'"], {}, ("/my dest", {LINK: ""})),
    ([], [LINK, ""], {}, ("/base", {LINK: ""})),
])
def test_main_chooses_downloads(monkeypatch: pytest.MonkeyPatch, argv, answers, configured, expected):
    """Test links from the command line, from DOWNLOADS and from the prompts."""
    calls = []
    replies = iter(answers)
    monkeypatch.setattr(main, "prepare_environment", lambda: None)
    monkeypatch.setattr(main.sys, "argv", ["main.py", *argv])
    monkeypatch.setattr(main.sys, "stdin", MagicMock(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    monkeypatch.setattr(main, "BASE_PATH", "/base")
    monkeypatch.setattr(main, "DOWNLOADS", configured)
    monkeypatch.setattr(main, "run_downloader", lambda **kwargs: calls.append(kwargs) or 0)

    assert main.main() == 0
    assert calls == [{"base_path": expected[0], "downloads": expected[1], "dry_run": False}]


# ==============================================================================
# 8. First-Time Setup Tests
# ==============================================================================

@pytest.mark.parametrize("system, machine, build, program", [
    ("Windows", "AMD64", "windows-amd64", "rclone.exe"),
    ("Darwin", "arm64", "osx-arm64", "rclone"),
])
@pytest.mark.parametrize("tampered", [False, True])
def test_install_rclone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system, machine, build, program, tampered):
    """Test that the right build is installed, and only when its checksum matches."""
    name = f"rclone-v9.9.9-{build}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as files:
        files.writestr(f"{name}/{program}", "program")
    archive = buffer.getvalue()
    checksum = "0" * 64 if tampered else hashlib.sha256(archive).hexdigest()
    base = "https://downloads.rclone.org"
    pages = {
        f"{base}/version.txt": b"rclone v9.9.9\n",
        f"{base}/v9.9.9/SHA256SUMS": f"{checksum}  {name}.zip\n".encode(),
        f"{base}/v9.9.9/{name}.zip": archive,
    }
    monkeypatch.setattr(main.platform, "system", lambda: system)
    monkeypatch.setattr(main.platform, "machine", lambda: machine)
    monkeypatch.setattr(main, "fetch", pages.__getitem__)
    monkeypatch.setattr(main, "RCLONE_DIR", tmp_path / "bin")
    monkeypatch.setattr(main, "check_rclone_installed", lambda: True)

    assert main.install_rclone() is not tampered
    assert (tmp_path / "bin" / program).exists() is not tampered


def test_install_rclone_offline(monkeypatch: pytest.MonkeyPatch):
    """Test that a failed download is reported instead of crashing."""
    monkeypatch.setattr(main, "fetch", MagicMock(side_effect=OSError("offline")))
    assert main.install_rclone() is False


@pytest.mark.parametrize("returncode", [0, 1])
def test_sign_in(monkeypatch: pytest.MonkeyPatch, returncode):
    """Test that a failed sign-in does not leave a broken remote behind."""
    commands = []

    def mock_run(cmd, **kwargs):
        commands.append(cmd[1:4])
        return MagicMock(returncode=returncode)

    monkeypatch.setattr(main.sys, "stdin", MagicMock(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda prompt: "id")
    monkeypatch.setattr(main, "getpass", lambda prompt: "secret")
    monkeypatch.setattr(subprocess, "run", mock_run)

    assert main.sign_in("gdrive") is (returncode == 0)
    assert (["config", "delete", "gdrive"] in commands) is (returncode != 0)
