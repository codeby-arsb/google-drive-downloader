"""Tests verifying CLI argument parsing, execution workflows, and subcommands."""

from unittest.mock import MagicMock, patch
from pathlib import Path
import pytest
from gdrive_dl.cli import create_subcommand_parser, main
from gdrive_dl import auth, config, drive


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


def test_cli_no_args_with_configured_url_runs_inspection(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify calling without args when DRIVE_URL is configured runs inspection workflow."""
    monkeypatch.setattr(
        config,
        "_load_raw_user_dict",
        lambda *args, **kwargs: {
            "DRIVE_URL": "https://drive.google.com/drive/folders/from_config",
            "DESTINATION": "/tmp/downloads",
            "FOLDER_NAME": None,
        },
    )

    mock_summary = drive.InspectionSummary(
        root_item=drive.DriveItem(id="from_config", name="Event Photos", mime_type=drive.MIME_FOLDER, is_folder=True),
        destination_path=Path("/tmp/downloads/Event Photos"),
        total_files=2,
        total_folders=1,
        total_downloadable_bytes=50000000,
    )

    with patch.object(auth, "get_authenticated_credentials", return_value=MagicMock()), \
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary):
        ret = main([])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Google Drive Inspection (Dry Run)" in captured.out
        assert "Event Photos" in captured.out
        assert "Total Files:              2" in captured.out


def test_cli_unauthenticated_shows_clean_prompt(capsys):
    """Verify running inspection while unauthenticated shows helpful login message."""
    with patch.object(auth, "get_authenticated_credentials", side_effect=auth.AuthenticationError("Not authenticated")):
        ret = main(["https://drive.google.com/drive/folders/test12345"])
        assert ret == 1
        captured = capsys.readouterr()
        assert "Google Drive Authentication Required" in captured.out
        assert "gdrive-dl login" in captured.out


def test_cli_direct_positional_url_runs_inspection(capsys):
    """Verify passing a URL directly on CLI runs inspection."""
    mock_summary = drive.InspectionSummary(
        root_item=drive.DriveItem(id="cli_url_id", name="Direct Target", mime_type=drive.MIME_FOLDER, is_folder=True),
        destination_path=Path("/tmp/downloads/Direct Target"),
        total_files=1,
        total_folders=1,
    )

    with patch.object(auth, "get_authenticated_credentials", return_value=MagicMock()), \
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary):
        ret = main(["https://drive.google.com/drive/folders/cli_url_id"])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Google Drive Inspection (Dry Run)" in captured.out
        assert "Direct Target" in captured.out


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
    """Verify list command runs inspection for target URL."""
    mock_summary = drive.InspectionSummary(
        root_item=drive.DriveItem(id="list_target", name="List Folder", mime_type=drive.MIME_FOLDER, is_folder=True),
        destination_path=Path("/tmp/downloads/List Folder"),
        total_files=5,
        total_folders=2,
    )

    with patch.object(auth, "get_authenticated_credentials", return_value=MagicMock()), \
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary):
        ret = main(["list", "https://drive.google.com/drive/folders/list_target"])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Google Drive Inspection (Dry Run)" in captured.out
        assert "List Folder" in captured.out
