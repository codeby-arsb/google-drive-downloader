"""Progress display and throughput calculation (Interface / Stub)."""

from __future__ import annotations

import time
from typing import Optional


class ProgressReporter:
    """Tracks and reports download speed, ETA, and byte progress."""

    def __init__(self, total_bytes: int = 0) -> None:
        self.total_bytes = total_bytes
        self.downloaded_bytes = 0
        self.start_time = time.time()

    def update(self, chunk_bytes: int) -> None:
        """Update progress with newly downloaded chunk bytes."""
        self.downloaded_bytes += chunk_bytes

    def get_speed(self) -> float:
        """Calculate current download speed in bytes per second."""
        elapsed = time.time() - self.start_time
        return self.downloaded_bytes / elapsed if elapsed > 0 else 0.0

    def get_eta_seconds(self) -> Optional[float]:
        """Estimate remaining time in seconds."""
        speed = self.get_speed()
        if speed <= 0 or self.total_bytes <= 0:
            return None
        remaining_bytes = max(0, self.total_bytes - self.downloaded_bytes)
        return remaining_bytes / speed
