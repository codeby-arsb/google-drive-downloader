"""Progress display, throughput calculation, and ETA estimation."""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from typing import Optional

from gdrive_dl import utils


@dataclass
class FileProgress:
    """Tracks progress, transfer speed, and ETA for a single file download."""
    filename: str
    total_bytes: Optional[int]
    downloaded_bytes: int = 0
    start_bytes: int = 0
    start_time: float = field(default_factory=time.time)
    last_update_time: float = field(default_factory=time.time)
    last_bytes: int = 0
    current_speed: float = 0.0  # bytes per second (smoothed)

    def update(self, current_bytes: int) -> None:
        """Update progress with current total downloaded bytes for this file."""
        now = time.time()
        self.downloaded_bytes = current_bytes
        delta_time = now - self.last_update_time

        if delta_time >= 0.2:  # Update speed every 200ms
            delta_bytes = self.downloaded_bytes - self.last_bytes
            instant_speed = delta_bytes / delta_time if delta_time > 0 else 0.0

            # Exponential Moving Average for smoother speed reading
            if self.current_speed == 0.0:
                self.current_speed = instant_speed
            else:
                self.current_speed = 0.7 * self.current_speed + 0.3 * instant_speed

            self.last_update_time = now
            self.last_bytes = self.downloaded_bytes

    def get_speed(self) -> float:
        """Return current smoothed transfer speed in bytes per second."""
        if self.current_speed > 0:
            return self.current_speed
        elapsed = time.time() - self.start_time
        delta_bytes = self.downloaded_bytes - self.start_bytes
        return delta_bytes / elapsed if elapsed > 0 else 0.0

    def get_eta_seconds(self) -> Optional[float]:
        """Estimate remaining time in seconds for this file."""
        if self.total_bytes is None or self.total_bytes <= 0:
            return None
        remaining_bytes = max(0, self.total_bytes - self.downloaded_bytes)
        speed = self.get_speed()
        if speed <= 0 or remaining_bytes == 0:
            return 0.0
        return remaining_bytes / speed

    def render_line(self, prefix: str = "") -> str:
        """Format a single-line progress string."""
        speed_str = f"{utils.format_bytes(self.get_speed())}/s"
        eta = self.get_eta_seconds()
        eta_str = f"ETA: {int(eta)}s" if eta is not None else "ETA: --"

        if self.total_bytes and self.total_bytes > 0:
            pct = min(100.0, (self.downloaded_bytes / self.total_bytes) * 100)
            cur_str = utils.format_bytes(self.downloaded_bytes)
            tot_str = utils.format_bytes(self.total_bytes)
            return f"{prefix}{self.filename}: {pct:5.1f}% [{cur_str} / {tot_str}] ({speed_str}, {eta_str})"
        else:
            cur_str = utils.format_bytes(self.downloaded_bytes)
            return f"{prefix}{self.filename}: {cur_str} ({speed_str})"


@dataclass
class JobProgress:
    """Tracks aggregate progress across all files in a download job."""
    total_files: int
    total_bytes: int
    completed_files: int = 0
    skipped_files: int = 0
    failed_files: int = 0
    total_downloaded_bytes: int = 0
    start_time: float = field(default_factory=time.time)

    def file_completed(self, file_bytes: int) -> None:
        """Record a completed file."""
        self.completed_files += 1
        self.total_downloaded_bytes += file_bytes

    def file_skipped(self) -> None:
        """Record a skipped file."""
        self.skipped_files += 1

    def file_failed(self) -> None:
        """Record a failed file."""
        self.failed_files += 1

    def get_overall_speed(self) -> float:
        """Calculate overall transfer speed in bytes per second."""
        elapsed = time.time() - self.start_time
        return self.total_downloaded_bytes / elapsed if elapsed > 0 else 0.0

    def get_overall_eta_seconds(self) -> Optional[float]:
        """Estimate overall remaining time across the entire job."""
        if self.total_bytes <= 0:
            return None
        remaining = max(0, self.total_bytes - self.total_downloaded_bytes)
        speed = self.get_overall_speed()
        if speed <= 0 or remaining == 0:
            return 0.0
        return remaining / speed


class ProgressPrinter:
    """Handles clean dynamic terminal output."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.is_tty = sys.stdout.isatty() if hasattr(sys.stdout, "isatty") else False

    def print_progress(self, message: str) -> None:
        """Print or update active progress line."""
        if not self.enabled:
            return
        if self.is_tty:
            # Overwrite current line
            sys.stdout.write(f"\r\033[K{message}")
            sys.stdout.flush()
        else:
            # Non-interactive terminal: do not spam
            pass

    def finish_line(self, message: Optional[str] = None) -> None:
        """Finalize the current line and advance to the next."""
        if not self.enabled:
            return
        if message:
            if self.is_tty:
                sys.stdout.write(f"\r\033[K{message}\n")
            else:
                sys.stdout.write(f"{message}\n")
        elif self.is_tty:
            sys.stdout.write("\n")
        sys.stdout.flush()

    def print_message(self, message: str) -> None:
        """Print standard static message line."""
        if self.enabled:
            if self.is_tty:
                sys.stdout.write(f"\r\033[K{message}\n")
            else:
                sys.stdout.write(f"{message}\n")
            sys.stdout.flush()
