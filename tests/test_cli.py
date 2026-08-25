"""Tests verifying CLI argument parsing, execution workflows, and subcommands."""

from unittest.mock import MagicMock, patch
from pathlib import Path
import pytest
from gdrive_dl.cli import create_subcommand_parser, main
from gdrive_dl import auth, config


def test_parser_creation():
    """Verify argument parser is configured properly."""
    parser = create_subcommand_parser()
    assert parser.prog == "gdrive-dl"


def test_cli_help(capsys):
    """Verify --help flag exits cleanly with returncode 0."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "usage: gdrive-dl" in captured.out
    assert "login" in captured.out
    assert "download" in captured.out
    assert "config" in captured.out


def test_cli_version(capsys):
    """Verify --version flag prints version string."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "0.1.0" in captured.out or "0.1.0" in captured.err


def test_cli_no_args_empty_config(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify calling without args and without configured URL gives clean guidance and no menu."""
    monkeypatch.setattr(config, "_load_raw_user_dict", lambda *args, **kwargs: {"DRIVE_URL": ""})
    ret = main([])
    assert ret == 1
    captured = capsys.readouterr()
    assert "No Google Drive URL specified" in captured.out
    assert "Set DRIVE_URL in config.py" in captured.out
    # Verify no interactive menu prompts
    assert "Choose:" not in captured.out


def test_cli_no_args_with_configured_url(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify calling without args when DRIVE_URL is configured immediately runs download."""
    monkeypatch.setattr(
        config,
        "_load_raw_user_dict",
        lambda *args, **kwargs: {
            "DRIVE_URL": "https://drive.google.com/drive/folders/from_config",
            "DESTINATION": "/tmp/downloads",
            "FOLDER_NAME": None,
        },
    )
    ret = main([])
    assert ret == 1  # Phase 3 stub returns 1
    captured = capsys.readouterr()
    assert "https://drive.google.com/drive/folders/from_config" in captured.out
    assert "Auto-detect from Google Drive" in captured.out


def test_cli_direct_positional_url(capsys):
    """Verify passing a URL directly on CLI runs download without requiring 'download' subcommand."""
    ret = main(["https://drive.google.com/drive/folders/cli_direct_url"])
    assert ret == 1  # Phase 3 stub
    captured = capsys.readouterr()
    assert "https://drive.google.com/drive/folders/cli_direct_url" in captured.out


def test_cli_direct_url_with_flags(capsys):
    """Verify direct URL with -o and --folder-name flags."""
    ret = main([
        "https://drive.google.com/drive/folders/cli_direct_url",
        "-o", "/tmp/custom_dir",
        "--folder-name", "Event 2026",
    ])
    assert ret == 1
    captured = capsys.readouterr()
    assert "https://drive.google.com/drive/folders/cli_direct_url" in captured.out
    assert "/tmp/custom_dir" in captured.out
    assert "Event 2026" in captured.out


def test_cli_login_missing_credentials(capsys):
    """Verify login command handles missing credentials gracefully without traceback."""
    with patch.object(auth, "login", side_effect=auth.CredentialsNotFoundError(expected_path=Path("credentials.json"))):
        ret = main(["login"])
        assert ret == 1
        captured = capsys.readouterr()
        assert "Google Drive authentication setup required" in captured.out


def test_cli_login_success_fresh(capsys):
    """Verify login command displays success on fresh authentication."""
    mock_creds = MagicMock()
    with patch.object(auth, "login", return_value=(mock_creds, True)):
        ret = main(["login"])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Authentication successful" in captured.out
        assert "Credentials saved locally" in captured.out


def test_cli_login_success_already_authenticated(capsys):
    """Verify login command reports already authenticated."""
    mock_creds = MagicMock()
    with patch.object(auth, "login", return_value=(mock_creds, False)):
        ret = main(["login"])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Already authenticated with valid credentials" in captured.out


def test_cli_config(capsys):
    """Verify config command displays authentication and path information."""
    ret = main(["config"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Google Drive Downloader Configuration" in captured.out
    assert "Authentication:" in captured.out
    assert "Active Settings (config.py / CLI):" in captured.out
    assert "DRIVE_URL:" in captured.out


def test_cli_list_subcommand(capsys):
    """Verify list command handles target URL."""
    ret = main(["list", "https://drive.google.com/drive/folders/12345"])
    assert ret == 1
    assert "Remote folder listing is not yet implemented (Phase 3)" in capsys.readouterr().out
