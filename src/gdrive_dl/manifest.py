"""Download manifest and state tracking (Interface / Stub)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional


@dataclass
class ManifestEntry:
    """State record for an individual file being downloaded."""
    file_id: str
    relative_path: str
    size: int
    downloaded_bytes: int = 0
    status: str = "pending"  # pending, in_progress, completed, failed
    checksum: Optional[str] = None


@dataclass
class DownloadManifest:
    """Manifest tracking the overall state of a folder download."""
    target_id: str
    target_name: str
    output_dir: str
    entries: Dict[str, ManifestEntry] = field(default_factory=dict)

    def save(self, manifest_file: Path) -> None:
        """Persist manifest to JSON file."""
        raise NotImplementedError("Manifest persistence is not yet implemented.")

    @classmethod
    def load(cls, manifest_file: Path) -> DownloadManifest:
        """Load manifest from JSON file."""
        raise NotImplementedError("Manifest loading is not yet implemented.")
