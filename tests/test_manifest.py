"""Unit tests for download manifest tracking and state persistence."""

from __future__ import annotations

from pathlib import Path
import pytest

from gdrive_dl import config
from gdrive_dl.manifest import DownloadManifest, FileState


@pytest.fixture
def fake_app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fixture providing isolated application directory."""
    app_dir = tmp_path / "app_dir"
    app_dir.mkdir()
    monkeypatch.setattr(config, "get_app_dir", lambda: app_dir)
    return app_dir


def test_compute_job_id_deterministic():
    """Test job ID hash is deterministic for same inputs and distinct for different destinations."""
    dest1 = Path("/Volumes/SSD/Downloads")
    dest2 = Path("/Volumes/HDD/Downloads")

    id1 = DownloadManifest.compute_job_id("root123", dest1, folder_override=None)
    id1_again = DownloadManifest.compute_job_id("root123", dest1, folder_override=None)
    id2 = DownloadManifest.compute_job_id("root123", dest2, folder_override=None)
    id3 = DownloadManifest.compute_job_id("root123", dest1, folder_override="Custom")

    assert id1 == id1_again
    assert id1 != id2
    assert id1 != id3


def test_manifest_save_and_load(fake_app_dir: Path):
    """Test saving manifest atomically and reloading state."""
    job_id = "job_test_123"
    manifest = DownloadManifest(
        job_id=job_id,
        root_id="root_folder_id",
        root_name="Synergia 2025",
        destination="/tmp/dest",
    )

    manifest.record_progress(
        file_id="file1",
        name="photo.jpg",
        relative_path="Synergia 2025/photo.jpg",
        downloaded_bytes=1024,
        size=1024,
        md5_checksum="d41d8cd98f00b204e9800998ecf8427e",
        status="completed",
    )
    manifest.record_progress(
        file_id="file2",
        name="video.mp4",
        relative_path="Synergia 2025/video.mp4",
        downloaded_bytes=512,
        size=2048,
        status="in_progress",
    )

    saved_path = manifest.save()
    assert saved_path.is_file()

    loaded = DownloadManifest.load(job_id)
    assert loaded is not None
    assert loaded.job_id == job_id
    assert loaded.root_name == "Synergia 2025"
    assert len(loaded.files) == 2

    f1 = loaded.get_file_state("file1")
    assert f1 is not None
    assert f1.status == "completed"
    assert f1.downloaded_bytes == 1024
    assert f1.completed_at is not None

    f2 = loaded.get_file_state("file2")
    assert f2 is not None
    assert f2.status == "in_progress"
    assert f2.downloaded_bytes == 512


def test_manifest_load_missing_returns_none(fake_app_dir: Path):
    """Test loading nonexistent manifest returns None."""
    loaded = DownloadManifest.load("nonexistent_job_id")
    assert loaded is None


def test_manifest_load_corrupted_json_returns_none(fake_app_dir: Path):
    """Test loading corrupted manifest file returns None without raising exception."""
    path = DownloadManifest.get_manifest_path("corrupted_job")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("CORRUPTED NOT JSON CONTENT!", encoding="utf-8")

    loaded = DownloadManifest.load("corrupted_job")
    assert loaded is None
