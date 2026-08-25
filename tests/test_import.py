"""Tests verifying package imports and metadata."""

import gdrive_dl
import gdrive_dl.auth
import gdrive_dl.cli
import gdrive_dl.config
import gdrive_dl.downloader
import gdrive_dl.drive
import gdrive_dl.manifest
import gdrive_dl.progress
import gdrive_dl.utils


def test_package_import():
    """Verify top-level package and modules can be imported without errors."""
    assert gdrive_dl.__version__ == "0.1.0"


def test_utils_sanitize():
    """Verify filename sanitization works on unsafe strings."""
    assert gdrive_dl.utils.sanitize_filename("bad:name/test?.txt") == "bad_name_test_.txt"
    assert gdrive_dl.utils.sanitize_filename("valid_file.pdf") == "valid_file.pdf"
