"""Tests verifying CLI argument parsing, execution workflows, and subcommands."""

from unittest.mock import MagicMock, patch
from pathlib import Path
import pytest
from gdrive_dl.cli import create_subcommand_parser, main
from gdrive_dl import auth, config, downloader, drive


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


def test_cli_dry_run_flag(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify running with --dry-run shows inspection output and does not invoke downloader."""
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
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary), \
         patch.object(downloader.Downloader, "download_tree") as mock_download_tree:
        ret = main(["--dry-run"])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Google Drive Inspection (Dry Run)" in captured.out
        assert "Event Photos" in captured.out
        mock_download_tree.assert_not_called()


def test_cli_active_download_success(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify active download executes and prints final download summary report."""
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
        total_files=5,
        total_downloadable_bytes=100000000,
    )

    mock_result = downloader.DownloadResult(
        total_files=5,
        completed_files=4,
        skipped_files=1,
        failed_files=0,
        total_downloaded_bytes=80000000,
        duration_seconds=10.0,
    )

    with patch.object(auth, "get_authenticated_credentials", return_value=MagicMock()), \
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary), \
         patch.object(downloader.Downloader, "download_tree", return_value=mock_result):
        ret = main([])
        assert ret == 0
        captured = capsys.readouterr()
        assert "Download complete" in captured.out
        assert "Completed:  4 / 5 files" in captured.out
        assert "Skipped:    1 already complete / unsupported" in captured.out


def test_cli_interrupted_download(capsys, monkeypatch: pytest.MonkeyPatch):
    """Verify interrupted download returns exit code 130 with paused message."""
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
        total_files=10,
    )

    mock_result = downloader.DownloadResult(
        total_files=10,
        completed_files=3,
        skipped_files=1,
        failed_files=0,
        total_downloaded_bytes=30000000,
        interrupted=True,
    )

    with patch.object(auth, "get_authenticated_credentials", return_value=MagicMock()), \
         patch.object(drive.DriveClient, "inspect_target", return_value=mock_summary), \
         patch.object(downloader.Downloader, "download_tree", return_value=mock_result):
        ret = main([])
        assert ret == 130
        captured = capsys.readouterr()
        assert "Download paused" in captured.out
        assert "Partial files preserved" in captured.out


def test_cli_unauthenticated_shows_clean_prompt(capsys):
    """Verify running download while unauthenticated shows helpful login message."""
    with patch.object(auth, "get_authenticated_credentials", side_effect=auth.AuthenticationError("Not authenticated")):
        ret = main(["https://drive.google.com/drive/folders/test12345"])
        assert ret == 1
        captured = capsys.readouterr()
        assert "Google Drive Authentication Required" in captured.out
        assert "gdrive-dl login" in captured.out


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
    """Verify list command runs dry-run inspection for target URL."""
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
