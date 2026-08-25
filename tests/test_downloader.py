"""Unit tests for the resumable download engine, verification, retry, and tree download."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from gdrive_dl import config, downloader, drive, progress
from gdrive_dl.downloader import (
    Downloader,
    InterruptedDownloadError,
    calculate_file_md5,
    verify_completed_file,
)
from gdrive_dl.drive import DriveClient, DriveItem, FolderNode, InspectionSummary
from gdrive_dl.manifest import DownloadManifest


@pytest.fixture
def fake_app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fixture providing isolated application directory for manifests."""
    app_dir = tmp_path / "app_dir"
    app_dir.mkdir()
    monkeypatch.setattr(config, "get_app_dir", lambda: app_dir)
    return app_dir


# ==============================================================================
# 1. Integrity & Checksum Verification Tests
# ==============================================================================

def test_calculate_file_md5(tmp_path: Path):
    """Test chunked file MD5 calculation against hashlib."""
    test_file = tmp_path / "test.dat"
    content = b"Hello, Google Drive Downloader! " * 1000
    test_file.write_bytes(content)

    expected_md5 = hashlib.md5(content).hexdigest()
    computed_md5 = calculate_file_md5(test_file)
    assert computed_md5 == expected_md5


def test_verify_completed_file(tmp_path: Path):
    """Test verification with size and MD5 checksum."""
    test_file = tmp_path / "valid.bin"
    content = b"binary data 12345"
    test_file.write_bytes(content)
    file_size = len(content)
    md5 = hashlib.md5(content).hexdigest()

    # Matching size and MD5 -> True
    assert verify_completed_file(test_file, expected_size=file_size, expected_md5=md5) is True

    # Matching size, no MD5 -> True
    assert verify_completed_file(test_file, expected_size=file_size, expected_md5=None) is True

    # Mismatching size -> False
    assert verify_completed_file(test_file, expected_size=9999, expected_md5=md5) is False

    # Mismatching MD5 -> False
    assert verify_completed_file(test_file, expected_size=file_size, expected_md5="wronghash") is False

    # Nonexistent file -> False
    assert verify_completed_file(tmp_path / "missing.bin", expected_size=10) is False


# ==============================================================================
# 2. File Download & Streaming Tests (Mocked API)
# ==============================================================================

def test_download_file_fresh_success(tmp_path: Path, fake_app_dir: Path):
    """Test downloading a file from byte 0 to completion with atomic rename."""
    content = b"chunk1_data_and_chunk2_data"
    total_size = len(content)
    md5 = hashlib.md5(content).hexdigest()

    item = DriveItem(
        id="file_abc_1",
        name="sample.dat",
        mime_type="application/octet-stream",
        size=total_size,
        md5_checksum=md5,
        modified_time="2026-08-25T12:00:00Z",
        relative_path="sample.dat",
    )

    dest_file = tmp_path / "sample.dat"
    part_file = tmp_path / "sample.dat.part"

    manifest = DownloadManifest(
        job_id="job_test_1",
        root_id="root_1",
        root_name="Root",
        destination=str(tmp_path),
    )
    job_prog = progress.JobProgress(total_files=1, total_bytes=total_size)

    mock_client = MagicMock(spec=DriveClient)

    # Mock MediaIoBaseDownload execution
    def mock_next_chunk_impl(downloader_instance):
        downloader_instance._fd.write(content)
        mock_status = MagicMock()
        mock_status.resumable_progress = total_size
        return mock_status, True

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls:
        mock_instance = MagicMock()
        mock_instance.next_chunk.side_effect = lambda **kwargs: mock_next_chunk_impl(mock_instance)
        mock_downloader_cls.return_value = mock_instance

        # Capture fd in mock instance
        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect

        engine = Downloader(drive_client=mock_client)
        success = engine.download_file(item, dest_file, manifest, job_prog)

        assert success is True
        assert dest_file.is_file()
        assert not part_file.exists()
        assert dest_file.read_bytes() == content
        assert job_prog.completed_files == 1

        state = manifest.get_file_state("file_abc_1")
        assert state is not None
        assert state.status == "completed"


def test_download_file_resume_from_part(tmp_path: Path, fake_app_dir: Path):
    """Test resuming an interrupted download from existing partial bytes."""
    part1 = b"FIRST_PART_OF_DATA_"
    part2 = b"SECOND_PART_OF_DATA"
    full_content = part1 + part2
    total_size = len(full_content)
    md5 = hashlib.md5(full_content).hexdigest()

    dest_file = tmp_path / "interrupted.bin"
    part_file = tmp_path / "interrupted.bin.part"

    # Write existing partial file
    part_file.write_bytes(part1)

    item = DriveItem(
        id="file_interrupted",
        name="interrupted.bin",
        mime_type="application/octet-stream",
        size=total_size,
        md5_checksum=md5,
        modified_time="2026-08-25T12:00:00Z",
        relative_path="interrupted.bin",
    )

    manifest = DownloadManifest(
        job_id="job_resume",
        root_id="root_1",
        root_name="Root",
        destination=str(tmp_path),
    )
    job_prog = progress.JobProgress(total_files=1, total_bytes=total_size)
    mock_client = MagicMock(spec=DriveClient)

    def mock_next_chunk_resume(downloader_instance):
        assert downloader_instance._progress == len(part1)
        downloader_instance._fd.write(part2)
        mock_status = MagicMock()
        mock_status.resumable_progress = total_size
        return mock_status, True

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls:
        mock_instance = MagicMock()
        mock_instance._progress = 0
        mock_instance.next_chunk.side_effect = lambda **kwargs: mock_next_chunk_resume(mock_instance)

        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            mock_instance._progress = len(part1)
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect
        mock_downloader_cls.return_value = mock_instance

        engine = Downloader(drive_client=mock_client)
        success = engine.download_file(item, dest_file, manifest, job_prog)

        assert success is True
        assert dest_file.is_file()
        assert dest_file.read_bytes() == full_content


def test_download_file_remote_changed_restarts(tmp_path: Path, fake_app_dir: Path):
    """Test that if the remote file was updated, existing .part is discarded and restarted from 0."""
    part_file = tmp_path / "changed.bin.part"
    part_file.write_bytes(b"OLD_PARTIAL_DATA")

    new_content = b"BRAND_NEW_COMPLETE_DATA"
    total_size = len(new_content)
    md5 = hashlib.md5(new_content).hexdigest()

    item = DriveItem(
        id="file_changed",
        name="changed.bin",
        mime_type="application/octet-stream",
        size=total_size,
        md5_checksum=md5,
        modified_time="2026-08-25T15:00:00Z",  # Newer time
        relative_path="changed.bin",
    )

    manifest = DownloadManifest(
        job_id="job_changed",
        root_id="root_1",
        root_name="Root",
        destination=str(tmp_path),
    )
    # Manifest previously recorded older modified time
    manifest.record_progress(
        file_id="file_changed",
        name="changed.bin",
        relative_path="changed.bin",
        downloaded_bytes=16,
        modified_time="2026-08-20T00:00:00Z",  # Older time
    )

    job_prog = progress.JobProgress(total_files=1, total_bytes=total_size)
    mock_client = MagicMock(spec=DriveClient)

    def mock_next_chunk(downloader_instance):
        downloader_instance._fd.write(new_content)
        mock_status = MagicMock()
        mock_status.resumable_progress = total_size
        return mock_status, True

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls:
        mock_instance = MagicMock()
        mock_instance.next_chunk.side_effect = lambda **kwargs: mock_next_chunk(mock_instance)

        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect
        mock_downloader_cls.return_value = mock_instance

        engine = Downloader(drive_client=mock_client)
        dest_file = tmp_path / "changed.bin"
        success = engine.download_file(item, dest_file, manifest, job_prog)

        assert success is True
        assert dest_file.read_bytes() == new_content


def test_download_file_retry_on_transient_error(tmp_path: Path, fake_app_dir: Path):
    """Test retry with exponential backoff on transient HTTP 503 error."""
    content = b"retry_data"
    total_size = len(content)
    md5 = hashlib.md5(content).hexdigest()

    item = DriveItem(
        id="file_retry",
        name="retry.bin",
        mime_type="application/octet-stream",
        size=total_size,
        md5_checksum=md5,
        relative_path="retry.bin",
    )

    manifest = DownloadManifest(job_id="job_retry", root_id="r", root_name="R", destination=str(tmp_path))
    job_prog = progress.JobProgress(total_files=1, total_bytes=total_size)
    mock_client = MagicMock(spec=DriveClient)

    call_count = 0

    def mock_next_chunk_retry(downloader_instance):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            resp = Response({"status": 503})
            raise HttpError(resp, b"Service Unavailable")
        downloader_instance._fd.write(content)
        mock_status = MagicMock()
        mock_status.resumable_progress = total_size
        return mock_status, True

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls, \
         patch("time.sleep"):
        mock_instance = MagicMock()
        mock_instance.next_chunk.side_effect = lambda **kwargs: mock_next_chunk_retry(mock_instance)

        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect
        mock_downloader_cls.return_value = mock_instance

        engine = Downloader(drive_client=mock_client, max_retries=3, backoff_factor=1.0)
        dest_file = tmp_path / "retry.bin"
        success = engine.download_file(item, dest_file, manifest, job_prog)

        assert success is True
        assert call_count == 2
        assert dest_file.read_bytes() == content


def test_download_file_interruption(tmp_path: Path, fake_app_dir: Path):
    """Test that Ctrl+C / interruption preserves .part file and raises InterruptedDownloadError."""
    item = DriveItem(
        id="file_ctrl_c",
        name="large.mp4",
        mime_type="video/mp4",
        size=1000000,
        relative_path="large.mp4",
    )

    manifest = DownloadManifest(job_id="job_int", root_id="r", root_name="R", destination=str(tmp_path))
    job_prog = progress.JobProgress(total_files=1, total_bytes=1000000)
    mock_client = MagicMock(spec=DriveClient)

    dest_file = tmp_path / "large.mp4"
    part_file = tmp_path / "large.mp4.part"

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls:
        mock_instance = MagicMock()

        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            # Simulate writing initial chunk
            fd.write(b"PARTIAL_CHUNK_BYTES")
            fd.flush()
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect
        mock_downloader_cls.return_value = mock_instance

        engine = Downloader(drive_client=mock_client)
        engine.interrupted = True  # Signal interruption

        with pytest.raises(InterruptedDownloadError):
            engine.download_file(item, dest_file, manifest, job_prog)

        assert part_file.is_file()
        assert part_file.read_bytes() == b"PARTIAL_CHUNK_BYTES"
        assert not dest_file.exists()


# ==============================================================================
# 3. Tree Download & High-Level Policy Tests
# ==============================================================================

def test_download_tree_skips_already_complete_files(tmp_path: Path, fake_app_dir: Path):
    """Test that already complete and verified files are skipped without downloading."""
    content = b"EXISTING_COMPLETE_FILE"
    complete_file = tmp_path / "already_done.txt"
    complete_file.write_bytes(content)

    item = DriveItem(
        id="already_done_id",
        name="already_done.txt",
        mime_type="text/plain",
        size=len(content),
        md5_checksum=hashlib.md5(content).hexdigest(),
        relative_path="already_done.txt",
    )

    summary = InspectionSummary(
        root_item=item,
        destination_path=tmp_path,
        total_files=1,
        total_downloadable_bytes=len(content),
    )

    mock_client = MagicMock(spec=DriveClient)
    engine = Downloader(drive_client=mock_client)

    result = engine.download_tree(summary=summary, destination_root=tmp_path)
    assert result.completed_files == 0
    assert result.skipped_files == 1
    assert result.failed_files == 0
    # No media request should have been made
    mock_client.get_media_request.assert_not_called()


def test_download_tree_skips_google_docs(tmp_path: Path, fake_app_dir: Path):
    """Test that Google Workspace documents are skipped with notification."""
    doc_item = DriveItem(
        id="doc_id_123",
        name="Meeting Notes",
        mime_type="application/vnd.google-apps.document",
        is_google_doc=True,
        relative_path="Meeting Notes",
    )

    summary = InspectionSummary(
        root_item=doc_item,
        destination_path=tmp_path,
        total_files=1,
        google_docs_count=1,
    )

    mock_client = MagicMock(spec=DriveClient)
    engine = Downloader(drive_client=mock_client)

    result = engine.download_tree(summary=summary, destination_root=tmp_path)
    assert result.skipped_files == 1
    assert result.completed_files == 0


def test_download_tree_resolves_shortcut(tmp_path: Path, fake_app_dir: Path):
    """Test that shortcuts to downloadable files resolve target and download under shortcut name."""
    content = b"TARGET_FILE_CONTENT"
    md5 = hashlib.md5(content).hexdigest()

    shortcut_item = DriveItem(
        id="shortcut_id",
        name="MyShortcut.pdf",
        mime_type="application/vnd.google-apps.shortcut",
        is_shortcut=True,
        shortcut_target_id="target_file_id",
        relative_path="MyShortcut.pdf",
    )

    target_metadata = DriveItem(
        id="target_file_id",
        name="RealFile.pdf",
        mime_type="application/pdf",
        size=len(content),
        md5_checksum=md5,
    )

    summary = InspectionSummary(
        root_item=shortcut_item,
        destination_path=tmp_path,
        total_files=1,
        shortcuts_count=1,
    )

    mock_client = MagicMock(spec=DriveClient)
    mock_client.get_item_metadata.return_value = target_metadata

    def mock_next_chunk(downloader_instance):
        downloader_instance._fd.write(content)
        mock_status = MagicMock()
        mock_status.resumable_progress = len(content)
        return mock_status, True

    with patch("gdrive_dl.downloader.MediaIoBaseDownload") as mock_downloader_cls:
        mock_instance = MagicMock()
        mock_instance.next_chunk.side_effect = lambda **kwargs: mock_next_chunk(mock_instance)

        def init_side_effect(fd, request, chunksize):
            mock_instance._fd = fd
            return mock_instance

        mock_downloader_cls.side_effect = init_side_effect
        mock_downloader_cls.return_value = mock_instance

        engine = Downloader(drive_client=mock_client)
        result = engine.download_tree(summary=summary, destination_root=tmp_path)

        assert result.completed_files == 1
        downloaded_file = tmp_path / "MyShortcut.pdf"
        assert downloaded_file.is_file()
        assert downloaded_file.read_bytes() == content
