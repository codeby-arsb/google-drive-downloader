"""Unit tests for Google Drive URL parsing, metadata retrieval, and recursive traversal."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from gdrive_dl import drive
from gdrive_dl.drive import (
    DriveClient,
    DriveItem,
    FolderNode,
    InspectionSummary,
    InvalidDriveURLError,
    ResourceNotFoundError,
    is_folder,
    is_google_doc,
    is_shortcut,
    parse_drive_url,
)


# ==============================================================================
# 1. URL Parsing Tests
# ==============================================================================

def test_parse_drive_url_folder_standard():
    """Test parsing standard Google Drive folder URL."""
    url = "https://drive.google.com/drive/folders/1abcXYZ_1234567890"
    target = parse_drive_url(url)
    assert target.resource_id == "1abcXYZ_1234567890"
    assert target.hint_type == "folder"


def test_parse_drive_url_folder_with_user_and_query():
    """Test parsing folder URL with user index and query params."""
    url = "https://drive.google.com/drive/u/0/folders/1abcXYZ_1234567890?usp=sharing"
    target = parse_drive_url(url)
    assert target.resource_id == "1abcXYZ_1234567890"
    assert target.hint_type == "folder"


def test_parse_drive_url_file_view():
    """Test parsing standard file view URL."""
    url = "https://drive.google.com/file/d/1defUVW_9876543210/view?usp=sharing"
    target = parse_drive_url(url)
    assert target.resource_id == "1defUVW_9876543210"
    assert target.hint_type == "file"


def test_parse_drive_url_open_id_query():
    """Test parsing open?id= query parameter URL."""
    url = "https://drive.google.com/open?id=1ghiJKL_5555555555"
    target = parse_drive_url(url)
    assert target.resource_id == "1ghiJKL_5555555555"


def test_parse_drive_url_google_docs():
    """Test parsing Google Docs URL."""
    url = "https://docs.google.com/document/d/1docABC_1111111111/edit"
    target = parse_drive_url(url)
    assert target.resource_id == "1docABC_1111111111"
    assert target.hint_type == "document"


def test_parse_drive_url_google_sheets():
    """Test parsing Google Sheets URL."""
    url = "https://docs.google.com/spreadsheets/d/1sheetXYZ_2222222222/edit#gid=0"
    target = parse_drive_url(url)
    assert target.resource_id == "1sheetXYZ_2222222222"
    assert target.hint_type == "document"


def test_parse_drive_url_raw_id():
    """Test parsing raw resource ID string."""
    raw_id = "1a2b3c4d5e6f7g8h9i0j-k_l12345"
    target = parse_drive_url(raw_id)
    assert target.resource_id == raw_id
    assert target.hint_type == "unknown"


def test_parse_drive_url_invalid_urls():
    """Test that invalid URLs and empty strings raise InvalidDriveURLError."""
    with pytest.raises(InvalidDriveURLError):
        parse_drive_url("")

    with pytest.raises(InvalidDriveURLError):
        parse_drive_url("https://example.com/not/a/drive/url")

    with pytest.raises(InvalidDriveURLError):
        parse_drive_url("just random text with spaces")


# ==============================================================================
# 2. MIME Type Classification Tests
# ==============================================================================

def test_mime_type_classification():
    """Test classification of folders, docs, and shortcuts."""
    assert is_folder("application/vnd.google-apps.folder") is True
    assert is_folder("image/jpeg") is False

    assert is_shortcut("application/vnd.google-apps.shortcut") is True
    assert is_shortcut("application/vnd.google-apps.folder") is False

    assert is_google_doc("application/vnd.google-apps.document") is True
    assert is_google_doc("application/vnd.google-apps.spreadsheet") is True
    assert is_google_doc("application/vnd.google-apps.presentation") is True
    assert is_google_doc("application/vnd.google-apps.folder") is False
    assert is_google_doc("image/png") is False


# ==============================================================================
# 3. Metadata Retrieval Tests (Mocked API)
# ==============================================================================

def test_get_item_metadata_folder():
    """Test fetching folder metadata."""
    mock_service = MagicMock()
    mock_service.files().get().execute.return_value = {
        "id": "folder123",
        "name": "Synergia 2025",
        "mimeType": "application/vnd.google-apps.folder",
        "trashed": False,
    }

    client = DriveClient(service=mock_service)
    item = client.get_item_metadata("folder123")

    assert item.id == "folder123"
    assert item.name == "Synergia 2025"
    assert item.is_folder is True
    assert item.is_google_doc is False


def test_get_item_metadata_file_with_size():
    """Test fetching binary file metadata with size and md5."""
    mock_service = MagicMock()
    mock_service.files().get().execute.return_value = {
        "id": "file123",
        "name": "EventVideo.mp4",
        "mimeType": "video/mp4",
        "size": "104857600",
        "md5Checksum": "d41d8cd98f00b204e9800998ecf8427e",
        "trashed": False,
    }

    client = DriveClient(service=mock_service)
    item = client.get_item_metadata("file123")

    assert item.id == "file123"
    assert item.name == "EventVideo.mp4"
    assert item.size == 104857600
    assert item.is_folder is False
    assert item.md5_checksum == "d41d8cd98f00b204e9800998ecf8427e"


def test_get_item_metadata_shortcut():
    """Test fetching shortcut metadata with target details."""
    mock_service = MagicMock()
    mock_service.files().get().execute.return_value = {
        "id": "shortcut123",
        "name": "LinkToEvent",
        "mimeType": "application/vnd.google-apps.shortcut",
        "shortcutDetails": {
            "targetId": "target456",
            "targetMimeType": "application/pdf",
        },
        "trashed": False,
    }

    client = DriveClient(service=mock_service)
    item = client.get_item_metadata("shortcut123")

    assert item.is_shortcut is True
    assert item.shortcut_target_id == "target456"
    assert item.shortcut_target_mime_type == "application/pdf"


def test_get_item_metadata_trashed_raises():
    """Test that trashed resources raise ResourceNotFoundError."""
    mock_service = MagicMock()
    mock_service.files().get().execute.return_value = {
        "id": "trashed123",
        "name": "OldFile.zip",
        "mimeType": "application/zip",
        "trashed": True,
    }

    client = DriveClient(service=mock_service)
    with pytest.raises(ResourceNotFoundError):
        client.get_item_metadata("trashed123")


def test_get_item_metadata_not_found_raises():
    """Test that 404 HttpError raises ResourceNotFoundError."""
    mock_service = MagicMock()
    resp = Response({"status": 404})
    mock_service.files().get().execute.side_effect = HttpError(resp, b"Not Found")

    client = DriveClient(service=mock_service)
    with pytest.raises(ResourceNotFoundError):
        client.get_item_metadata("missing_id")


# ==============================================================================
# 4. Traversal & Pagination Tests (Mocked API)
# ==============================================================================

def test_traverse_folder_with_pagination():
    """Test folder traversal handling multi-page responses."""
    mock_service = MagicMock()

    # Page 1 returns 2 files + nextPageToken
    page1 = {
        "files": [
            {"id": "f1", "name": "IMG001.ARW", "mimeType": "image/x-sony-arw", "size": "25000000"},
            {"id": "f2", "name": "IMG002.ARW", "mimeType": "image/x-sony-arw", "size": "25000000"},
        ],
        "nextPageToken": "token_page_2",
    }
    # Page 2 returns 1 file + no token
    page2 = {
        "files": [
            {"id": "f3", "name": "IMG003.ARW", "mimeType": "image/x-sony-arw", "size": "25000000"},
        ],
    }

    mock_service.files().list().execute.side_effect = [page1, page2]

    client = DriveClient(service=mock_service)
    tree = client.traverse_folder("root_folder_id", folder_name="Photos")

    assert len(tree.files) == 3
    assert tree.files[0].name == "IMG001.ARW"
    assert tree.files[1].name == "IMG002.ARW"
    assert tree.files[2].name == "IMG003.ARW"


def test_traverse_folder_nested_hierarchy():
    """Test recursive traversal of nested subfolders."""
    mock_service = MagicMock()

    # Root folder contains 1 subfolder (Photos) and 1 file (Event.mp4)
    root_listing = {
        "files": [
            {"id": "photos_id", "name": "Photos", "mimeType": "application/vnd.google-apps.folder"},
            {"id": "video_id", "name": "Event.mp4", "mimeType": "video/mp4", "size": "1000000"},
        ]
    }
    # Photos subfolder contains 1 file (IMG001.JPG)
    photos_listing = {
        "files": [
            {"id": "img_id", "name": "IMG001.JPG", "mimeType": "image/jpeg", "size": "500000"},
        ]
    }

    mock_service.files().list().execute.side_effect = [root_listing, photos_listing]

    client = DriveClient(service=mock_service)
    tree = client.traverse_folder("root_id", folder_name="RootEvent", relative_prefix="RootEvent")

    assert len(tree.subfolders) == 1
    assert tree.subfolders[0].item.name == "Photos"
    assert len(tree.subfolders[0].files) == 1
    assert tree.subfolders[0].files[0].name == "IMG001.JPG"
    assert len(tree.files) == 1
    assert tree.files[0].name == "Event.mp4"


# ==============================================================================
# 5. Target Inspection & Formatting Tests
# ==============================================================================

def test_inspect_target_folder_with_summary(tmp_path: Path):
    """Test inspect_target calculates summary statistics accurately."""
    mock_service = MagicMock()

    # Root folder metadata
    mock_service.files().get().execute.return_value = {
        "id": "root_id",
        "name": "Synergia 2025",
        "mimeType": "application/vnd.google-apps.folder",
        "trashed": False,
    }

    # Root folder traversal listing
    mock_service.files().list().execute.return_value = {
        "files": [
            {"id": "f1", "name": "Photo1.jpg", "mimeType": "image/jpeg", "size": "1000000"},
            {"id": "f2", "name": "Notes", "mimeType": "application/vnd.google-apps.document"},
            {
                "id": "f3",
                "name": "ShortcutLink",
                "mimeType": "application/vnd.google-apps.shortcut",
                "shortcutDetails": {"targetId": "target999"},
            },
        ]
    }

    client = DriveClient(service=mock_service)
    summary = client.inspect_target(
        url_or_id="https://drive.google.com/drive/folders/root_id",
        destination_root=tmp_path,
        folder_name_override=None,
    )

    assert summary.root_item.name == "Synergia 2025"
    assert summary.destination_path == tmp_path / "Synergia 2025"
    assert summary.total_files == 3
    assert summary.total_folders == 1
    assert summary.total_downloadable_bytes == 1000000
    assert summary.google_docs_count == 1
    assert summary.shortcuts_count == 1

    formatted = client.format_inspection_summary(summary)
    assert "Synergia 2025" in formatted
    assert "Photo1.jpg" in formatted
    assert "[Google Doc - Export Required]" in formatted
    assert "[Shortcut -> target999]" in formatted
    assert "Downloadable Binary Size: 976.56 KB" in formatted


def test_inspect_target_folder_name_override(tmp_path: Path):
    """Test folder_name_override overrides the remote Drive folder name in destination."""
    mock_service = MagicMock()
    mock_service.files().get().execute.return_value = {
        "id": "root_id",
        "name": "Remote Name",
        "mimeType": "application/vnd.google-apps.folder",
        "trashed": False,
    }
    mock_service.files().list().execute.return_value = {"files": []}

    client = DriveClient(service=mock_service)
    summary = client.inspect_target(
        url_or_id="root_id",
        destination_root=tmp_path,
        folder_name_override="Custom Event Folder",
    )

    assert summary.destination_path == tmp_path / "Custom Event Folder"
