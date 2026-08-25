"""Download manifest and state persistence."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from gdrive_dl import config

logger = logging.getLogger(__name__)


@dataclass
class FileState:
    """State record for an individual file being downloaded."""
    file_id: str
    name: str
    relative_path: str
    size: Optional[int] = None
    md5_checksum: Optional[str] = None
    modified_time: Optional[str] = None
    downloaded_bytes: int = 0
    status: str = "pending"  # "pending", "in_progress", "completed", "skipped", "failed"
    error_message: Optional[str] = None
    completed_at: Optional[float] = None


@dataclass
class DownloadManifest:
    """Persistent state manifest for a download job."""
    job_id: str
    root_id: str
    root_name: str
    destination: str
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    files: Dict[str, FileState] = field(default_factory=dict)  # Keyed by file_id

    @staticmethod
    def compute_job_id(
        root_id: str,
        destination: Path,
        folder_override: Optional[str] = None,
    ) -> str:
        """Compute a deterministic job hash ID based on remote root and local target path."""
        norm_dest = str(destination.resolve())
        norm_override = folder_override.strip() if folder_override else ""
        raw_key = f"{root_id}:{norm_dest}:{norm_override}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def get_manifest_path(cls, job_id: str) -> Path:
        """Return the filesystem path for storing this job's manifest."""
        manifest_dir = config.get_app_dir() / "manifests"
        return manifest_dir / f"{job_id}.json"

    def save(self) -> Path:
        """Persist the manifest to disk using an atomic write strategy."""
        manifest_path = self.get_manifest_path(self.job_id)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = manifest_path.with_suffix(".json.tmp")

        self.updated_at = time.time()
        data = {
            "job_id": self.job_id,
            "root_id": self.root_id,
            "root_name": self.root_name,
            "destination": self.destination,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "files": {fid: asdict(state) for fid, state in self.files.items()},
        }

        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())

        # Atomic replacement on Unix and Windows
        os.replace(tmp_path, manifest_path)
        return manifest_path

    @classmethod
    def load(cls, job_id: str) -> Optional[DownloadManifest]:
        """Load manifest from disk if it exists and is valid."""
        path = cls.get_manifest_path(job_id)
        if not path.is_file():
            return None

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            files_dict: Dict[str, FileState] = {}
            for fid, f_data in data.get("files", {}).items():
                files_dict[fid] = FileState(
                    file_id=f_data.get("file_id", fid),
                    name=f_data.get("name", ""),
                    relative_path=f_data.get("relative_path", ""),
                    size=f_data.get("size"),
                    md5_checksum=f_data.get("md5_checksum"),
                    modified_time=f_data.get("modified_time"),
                    downloaded_bytes=f_data.get("downloaded_bytes", 0),
                    status=f_data.get("status", "pending"),
                    error_message=f_data.get("error_message"),
                    completed_at=f_data.get("completed_at"),
                )

            return cls(
                job_id=data["job_id"],
                root_id=data.get("root_id", ""),
                root_name=data.get("root_name", ""),
                destination=data.get("destination", ""),
                created_at=data.get("created_at", time.time()),
                updated_at=data.get("updated_at", time.time()),
                files=files_dict,
            )
        except Exception as e:
            logger.warning("Failed to parse manifest file %s: %s", path, e)
            return None

    def get_file_state(self, file_id: str) -> Optional[FileState]:
        """Retrieve existing file state record."""
        return self.files.get(file_id)

    def record_progress(
        self,
        file_id: str,
        name: str,
        relative_path: str,
        downloaded_bytes: int,
        size: Optional[int] = None,
        md5_checksum: Optional[str] = None,
        modified_time: Optional[str] = None,
        status: str = "in_progress",
        error_message: Optional[str] = None,
    ) -> None:
        """Update or create a file record in the manifest."""
        state = self.files.get(file_id)
        if not state:
            state = FileState(
                file_id=file_id,
                name=name,
                relative_path=relative_path,
                size=size,
                md5_checksum=md5_checksum,
                modified_time=modified_time,
                downloaded_bytes=downloaded_bytes,
                status=status,
                error_message=error_message,
            )
            self.files[file_id] = state
        else:
            state.downloaded_bytes = downloaded_bytes
            state.status = status
            state.error_message = error_message
            if size is not None:
                state.size = size
            if md5_checksum is not None:
                state.md5_checksum = md5_checksum
            if modified_time is not None:
                state.modified_time = modified_time

        if status == "completed":
            state.completed_at = time.time()
