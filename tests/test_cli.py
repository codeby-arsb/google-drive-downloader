"""Tests verifying CLI argument parsing and commands."""

from unittest.mock import MagicMock, patch
import pytest
from gdrive_dl.cli import create_parser, main
from gdrive_dl import auth


def test_parser_creation():
    """Verify argument parser is configured properly."""
    parser = create_parser()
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


def test_cli_no_args(capsys):
    """Verify calling without args displays help."""
    ret = main([])
    assert ret == 0
    captured = capsys.readouterr()
    assert "usage: gdrive-dl" in captured.out


def test_cli_login_missing_credentials(capsys):
    """Verify login command handles missing credentials gracefully without traceback."""
    with patch.object(auth, "login", side_effect=auth.CredentialsNotFoundError(expected_path="credentials.json")):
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
    assert "OAuth Scope:" in captured.out
    assert "Paths:" in captured.out


def test_cli_future_subcommands(capsys):
    """Verify unimplemented commands state they belong to Phase 3."""
    # download
    ret_download = main(["download", "https://drive.google.com/drive/folders/12345"])
    assert ret_download == 1
    assert "not yet implemented (Phase 3)" in capsys.readouterr().out

    # list
    ret_list = main(["list", "https://drive.google.com/drive/folders/12345"])
    assert ret_list == 1
    assert "not yet implemented (Phase 3)" in capsys.readouterr().out
