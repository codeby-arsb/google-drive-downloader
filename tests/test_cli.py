"""Tests verifying CLI argument parsing and commands."""

import pytest
from gdrive_dl.cli import create_parser, main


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


def test_cli_subcommands(capsys):
    """Verify subcommands execute and state they are unimplemented."""
    # login
    ret_login = main(["login"])
    assert ret_login == 1
    assert "not yet implemented" in capsys.readouterr().out

    # download
    ret_download = main(["download", "https://drive.google.com/drive/folders/12345"])
    assert ret_download == 1
    assert "not yet implemented" in capsys.readouterr().out

    # list
    ret_list = main(["list", "https://drive.google.com/drive/folders/12345"])
    assert ret_list == 1
    assert "not yet implemented" in capsys.readouterr().out

    # config
    ret_config = main(["config"])
    assert ret_config == 1
    assert "not yet implemented" in capsys.readouterr().out
