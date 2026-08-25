"""Download engine for file streaming and resumption (Interface / Stub)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional


class Downloader:
    """Core download engine for Google Drive files and folders."""

    def __init__(
        self,
        drive_client: Any = None,
        chunk_size: int = 10 * 1024 * 1024,
        resume: bool = True,
    ) -> None:
        self.drive_client = drive_client
        self.chunk_size = chunk_size
        self.resume = resume

    def download_file(
        self,
        file_id: str,
        destination_path: Path,
        expected_size: Optional[int] = None,
    ) -> bool:
        """Download a single file by ID to destination path."""
        raise NotImplementedError("File download engine is not yet implemented.")

    def download_folder(
        self,
        folder_id: str,
        destination_dir: Path,
        recursive: bool = True,
    ) -> bool:
        """Download a folder recursively preserving directory structure."""
        raise NotImplementedError("Folder download engine is not yet implemented.")
