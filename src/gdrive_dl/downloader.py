"""Download engine for file streaming, resumption, retry handling, and atomic writes."""

from __future__ import annotations

import hashlib
import logging
import os
import signal
import socket
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

from gdrive_dl import drive, manifest, progress, utils
from gdrive_dl.drive import DriveClient, DriveItem, FolderNode, InspectionSummary
from gdrive_dl.manifest import DownloadManifest

logger = logging.getLogger(__name__)

# Default chunk size: 8 MB
DEFAULT_CHUNK_SIZE = 8 * 1024 * 1024

# Transient HTTP status codes eligible for retry
TRANSIENT_HTTP_STATUSES = {429, 500, 502, 503, 504}


class DownloadError(Exception):
    """Base exception for download failures."""
    pass


class InterruptedDownloadError(DownloadError):
    """Raised when a download is interrupted by user signal (Ctrl+C)."""
    pass


def calculate_file_md5(file_path: Path, block_size: int = 65536) -> Optional[str]:
    """Calculate MD5 checksum of a local file in chunks without reading entire file into RAM."""
    if not file_path.is_file():
        return None
    hasher = hashlib.md5()
    try:
        with open(file_path, "rb") as f:
            while chunk := f.read(block_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception as e:
        logger.debug("Failed to compute MD5 for %s: %s", file_path, e)
        return None


def verify_completed_file(
    file_path: Path,
    expected_size: Optional[int],
    expected_md5: Optional[str] = None,
) -> bool:
    """Verify if a local file is complete and intact.

    Checks:
    1. File exists and is a regular file.
    2. File size matches expected_size (if size is known).
    3. MD5 checksum matches expected_md5 (if checksum is known).
    """
    if not file_path.is_file():
        return False

    if expected_size is not None:
        try:
            if file_path.stat().st_size != expected_size:
                return False
        except OSError:
            return False

    if expected_md5:
        local_md5 = calculate_file_md5(file_path)
        if local_md5 != expected_md5.lower():
            return False

    return True


@dataclass
class DownloadResult:
    """Summary of a download execution run."""
    total_files: int = 0
    completed_files: int = 0
    skipped_files: int = 0
    failed_files: int = 0
    total_downloaded_bytes: int = 0
    failed_items: List[Tuple[str, str]] = field(default_factory=list)  # (filename, error_msg)
    interrupted: bool = False
    duration_seconds: float = 0.0


class Downloader:
    """Core streaming download engine with two-tier resumption and retry logic."""

    def __init__(
        self,
        drive_client: DriveClient,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        max_retries: int = 5,
        backoff_factor: float = 1.5,
        printer: Optional[progress.ProgressPrinter] = None,
    ) -> None:
        self.drive_client = drive_client
        self.chunk_size = chunk_size
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.printer = printer or progress.ProgressPrinter()
        self.interrupted = False

    def _is_transient_error(self, exc: Exception) -> bool:
        """Determine if an exception is transient and eligible for retry."""
        if isinstance(exc, (socket.timeout, socket.error, TimeoutError, ConnectionError, OSError)):
            return True
        if isinstance(exc, HttpError):
            return exc.resp.status in TRANSIENT_HTTP_STATUSES
        return False

    def download_file(
        self,
        item: DriveItem,
        dest_path: Path,
        job_manifest: DownloadManifest,
        job_progress: progress.JobProgress,
    ) -> bool:
        """Download a single Drive file with chunk streaming, resumption, and verification.

        Writes to dest_path.part, then atomically renames to dest_path upon verification.
        """
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        part_path = dest_path.with_name(f"{dest_path.name}.part")

        expected_size = item.size
        expected_md5 = item.md5_checksum
        file_state = job_manifest.get_file_state(item.id)

        # 1. Determine if we can resume from existing .part file
        existing_bytes = 0
        file_mode = "wb"

        if part_path.is_file():
            try:
                part_size = part_path.stat().st_size
                # Check if remote file changed since partial download started
                remote_changed = (
                    file_state is not None
                    and file_state.modified_time is not None
                    and item.modified_time is not None
                    and file_state.modified_time != item.modified_time
                )

                if remote_changed or (expected_size is not None and part_size >= expected_size):
                    # Remote file changed or .part file is oversized/corrupted -> restart from 0
                    existing_bytes = 0
                    file_mode = "wb"
                elif expected_size is not None and 0 < part_size < expected_size:
                    # Valid partial file -> resume from byte offset
                    existing_bytes = part_size
                    file_mode = "ab"
                elif expected_size is None and part_size > 0:
                    existing_bytes = part_size
                    file_mode = "ab"
            except OSError:
                existing_bytes = 0
                file_mode = "wb"

        file_prog = progress.FileProgress(
            filename=item.name,
            total_bytes=expected_size,
            downloaded_bytes=existing_bytes,
            start_bytes=existing_bytes,
        )

        job_manifest.record_progress(
            file_id=item.id,
            name=item.name,
            relative_path=item.relative_path,
            downloaded_bytes=existing_bytes,
            size=expected_size,
            md5_checksum=expected_md5,
            modified_time=item.modified_time,
            status="in_progress",
        )
        job_manifest.save()

        # 2. Perform streaming download in chunks with retries
        current_offset = existing_bytes
        attempt = 0
        fd = None

        try:
            fd = open(part_path, file_mode)
            media_request = self.drive_client.get_media_request(item.id)
            downloader = MediaIoBaseDownload(fd, media_request, chunksize=self.chunk_size)

            # Set starting byte offset for resumption
            if current_offset > 0:
                downloader._progress = current_offset

            done = False
            while not done:
                if self.interrupted:
                    raise InterruptedDownloadError(f"Download interrupted by user for {item.name}")

                try:
                    status, done = downloader.next_chunk(num_retries=0)
                    if status:
                        current_offset = status.resumable_progress
                        file_prog.update(current_offset)
                        self.printer.print_progress(file_prog.render_line())

                    attempt = 0  # Reset retry counter on successful chunk transfer

                except Exception as exc:
                    if self._is_transient_error(exc) and attempt < self.max_retries:
                        attempt += 1
                        wait_sec = self.backoff_factor ** attempt
                        logger.warning(
                            "Transient error downloading %s (attempt %d/%d): %s. Retrying in %.1fs...",
                            item.name, attempt, self.max_retries, exc, wait_sec,
                        )
                        time.sleep(wait_sec)
                        continue
                    else:
                        raise

            # Flush bytes to disk
            fd.flush()
            os.fsync(fd.fileno())
            fd.close()
            fd = None

            # 3. Verify downloaded file integrity on .part file
            is_valid = verify_completed_file(part_path, expected_size, expected_md5)
            if not is_valid:
                raise DownloadError(
                    f"Integrity check failed for '{item.name}' (size or checksum mismatch)."
                )

            # 4. Atomic rename from .part to destination
            os.replace(part_path, dest_path)

            # 5. Update progress and manifest
            newly_downloaded = current_offset - existing_bytes
            job_progress.file_completed(newly_downloaded)
            job_manifest.record_progress(
                file_id=item.id,
                name=item.name,
                relative_path=item.relative_path,
                downloaded_bytes=current_offset,
                size=expected_size,
                md5_checksum=expected_md5,
                modified_time=item.modified_time,
                status="completed",
            )
            job_manifest.save()

            size_str = utils.format_bytes(current_offset)
            resumed_note = f" (resumed from {utils.format_bytes(existing_bytes)})" if existing_bytes > 0 else ""
            self.printer.finish_line(f"✓ {item.name} [{size_str}]{resumed_note}")
            return True

        except InterruptedDownloadError:
            if fd and not fd.closed:
                fd.flush()
                fd.close()
            job_manifest.record_progress(
                file_id=item.id,
                name=item.name,
                relative_path=item.relative_path,
                downloaded_bytes=current_offset,
                size=expected_size,
                status="in_progress",
            )
            job_manifest.save()
            raise

        except Exception as e:
            if fd and not fd.closed:
                fd.flush()
                fd.close()

            error_msg = str(e)
            job_progress.file_failed()
            job_manifest.record_progress(
                file_id=item.id,
                name=item.name,
                relative_path=item.relative_path,
                downloaded_bytes=current_offset,
                size=expected_size,
                status="failed",
                error_message=error_msg,
            )
            job_manifest.save()
            self.printer.finish_line(f"✗ Failed: {item.name} ({error_msg})")
            return False

    def download_tree(
        self,
        summary: InspectionSummary,
        destination_root: Path,
    ) -> DownloadResult:
        """Download all files in an inspected Google Drive hierarchy in deterministic order."""
        result = DownloadResult(total_files=summary.total_files)
        start_time = time.time()

        # Compute job ID and load or create persistent manifest
        job_id = DownloadManifest.compute_job_id(
            root_id=summary.root_item.id,
            destination=summary.destination_path,
        )
        job_manifest = DownloadManifest.load(job_id)
        if not job_manifest:
            job_manifest = DownloadManifest(
                job_id=job_id,
                root_id=summary.root_item.id,
                root_name=summary.root_item.name,
                destination=str(summary.destination_path),
            )
            job_manifest.save()

        # Flatten tree into deterministic sequence
        items_to_download: List[DriveItem] = []
        if summary.root_node:
            items_to_download = drive.flatten_tree(summary.root_node)
        else:
            items_to_download = [summary.root_item]

        job_progress = progress.JobProgress(
            total_files=len(items_to_download),
            total_bytes=summary.total_downloadable_bytes,
        )

        # Set up graceful Ctrl+C handler
        original_sigint = signal.getsignal(signal.SIGINT)

        def handle_sigint(signum, frame):
            self.interrupted = True
            self.printer.print_message("\n^C Stopping safely...")

        signal.signal(signal.SIGINT, handle_sigint)

        self.printer.print_message(f"Starting download to: {summary.destination_path}\n")

        try:
            for item in items_to_download:
                if self.interrupted:
                    result.interrupted = True
                    break

                # 1. Handle Google Workspace documents (Docs, Sheets, Slides)
                if item.is_google_doc:
                    doc_type = drive.GOOGLE_DOC_MIMES.get(item.mime_type, "Google Doc")
                    self.printer.print_message(f"Skipped: {item.name} [{doc_type} - export required]")
                    job_progress.file_skipped()
                    result.skipped_files += 1
                    job_manifest.record_progress(
                        file_id=item.id,
                        name=item.name,
                        relative_path=item.relative_path,
                        downloaded_bytes=0,
                        size=0,
                        status="skipped",
                        error_message="Google Workspace document requires export",
                    )
                    continue

                # 2. Handle Shortcuts
                target_item = item
                if item.is_shortcut:
                    if not item.shortcut_target_id:
                        self.printer.print_message(f"Skipped: {item.name} [Shortcut with missing target]")
                        job_progress.file_skipped()
                        result.skipped_files += 1
                        continue

                    try:
                        resolved_target = self.drive_client.get_item_metadata(item.shortcut_target_id)
                        if resolved_target.is_folder:
                            self.printer.print_message(f"Skipped: {item.name} [Folder shortcut]")
                            job_progress.file_skipped()
                            result.skipped_files += 1
                            continue
                        elif resolved_target.is_google_doc:
                            self.printer.print_message(f"Skipped: {item.name} [Shortcut to Google Doc]")
                            job_progress.file_skipped()
                            result.skipped_files += 1
                            continue
                        # Use target's ID and size for download, but keep local shortcut file name
                        target_item = DriveItem(
                            id=resolved_target.id,
                            name=item.name,
                            mime_type=resolved_target.mime_type,
                            size=resolved_target.size,
                            md5_checksum=resolved_target.md5_checksum,
                            modified_time=resolved_target.modified_time,
                            relative_path=item.relative_path,
                        )
                    except Exception as e:
                        self.printer.print_message(f"Skipped: {item.name} [Inaccessible shortcut: {e}]")
                        job_progress.file_skipped()
                        result.skipped_files += 1
                        continue

                # 3. Determine local destination path
                dest_file_path = destination_root / target_item.relative_path

                # 4. Check if already completely downloaded and verified
                if verify_completed_file(dest_file_path, target_item.size, target_item.md5_checksum):
                    job_progress.file_skipped()
                    result.skipped_files += 1
                    job_manifest.record_progress(
                        file_id=target_item.id,
                        name=target_item.name,
                        relative_path=target_item.relative_path,
                        downloaded_bytes=target_item.size or 0,
                        size=target_item.size,
                        md5_checksum=target_item.md5_checksum,
                        modified_time=target_item.modified_time,
                        status="completed",
                    )
                    self.printer.print_message(f"✓ {target_item.name} [already complete]")
                    continue

                # 5. Download file
                success = self.download_file(
                    item=target_item,
                    dest_path=dest_file_path,
                    job_manifest=job_manifest,
                    job_progress=job_progress,
                )

                if success:
                    result.completed_files += 1
                else:
                    result.failed_files += 1
                    err = job_manifest.get_file_state(target_item.id)
                    result.failed_items.append((target_item.name, err.error_message if err else "Unknown error"))

        except InterruptedDownloadError:
            result.interrupted = True

        finally:
            signal.signal(signal.SIGINT, original_sigint)
            job_manifest.save()

        result.duration_seconds = time.time() - start_time
        result.total_downloaded_bytes = job_progress.total_downloaded_bytes
        return result
