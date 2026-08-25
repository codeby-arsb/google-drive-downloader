#!/usr/bin/env python3
"""
==============================================================================
Google Drive Downloader (rclone wrapper)
==============================================================================

A lightweight Python wrapper around rclone for downloading Google Drive folders
directly to the local filesystem with automatic resumption, live progress,
and multi-threaded transfers.

Workflow:
  1. Configure BASE_PATH and DOWNLOADS below.
  2. Run: python main.py
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

# ==============================================================================
# CONFIGURATION
# ==============================================================================

# Base directory where downloaded folders will be stored.
# Examples:
#   macOS / Linux: "/path/to/download/location" or "~/Downloads"
#   Windows:       r"C:\Users\YourName\Downloads" or r"D:\Downloads"
BASE_PATH = "/path/to/download/location"

# Google Drive URL -> local folder name
# Add one or more folders to download in a single run.
DOWNLOADS: Dict[str, str] = {
    # "https://drive.google.com/drive/folders/YOUR_FOLDER_ID": "My Folder",
}

# Name of the rclone remote configured with Google Drive (via 'rclone config')
RCLONE_REMOTE = "gdrive"

# Number of simultaneous file transfers
TRANSFERS = 8

# Number of parallel folder / file checkers
CHECKERS = 8


# ==============================================================================
# URL PARSING & HELPERS
# ==============================================================================

# Regex patterns for extracting Google Drive folder IDs
RE_FOLDER_URL = re.compile(r"/folders/([a-zA-Z0-9_-]+)")
RE_OPEN_ID_URL = re.compile(r"[?&]id=([a-zA-Z0-9_-]+)")
RE_RAW_ID = re.compile(r"^[a-zA-Z0-9_-]{10,120}$")


def extract_folder_id(url_or_id: str) -> Optional[str]:
    """Extract Google Drive folder ID from a URL or raw ID string.

    Supported patterns:
      - https://drive.google.com/drive/folders/<FOLDER_ID>
      - https://drive.google.com/drive/u/0/folders/<FOLDER_ID>
      - https://drive.google.com/open?id=<FOLDER_ID>
      - https://drive.google.com/uc?id=<FOLDER_ID>
      - Raw resource ID (e.g. 1a2b3c4d5e6f7g8h9i0j_k-l)
    """
    raw = (url_or_id or "").strip()
    if not raw:
        return None

    # Check for /folders/<id> pattern
    match = RE_FOLDER_URL.search(raw)
    if match:
        return match.group(1)

    # Check for ?id=<id> or &id=<id> pattern
    match = RE_OPEN_ID_URL.search(raw)
    if match:
        return match.group(1)

    # Check for raw ID
    if RE_RAW_ID.match(raw):
        return raw

    return None


def check_rclone_installed() -> bool:
    """Check if rclone binary is installed and available in system PATH."""
    return shutil.which("rclone") is not None


def check_rclone_remote(remote_name: str) -> bool:
    """Check if the specified remote name exists in rclone configuration."""
    try:
        result = subprocess.run(
            ["rclone", "listremotes"],
            capture_output=True,
            text=True,
            check=True,
        )
        remotes = [line.strip().rstrip(":") for line in result.stdout.splitlines() if line.strip()]
        return remote_name.rstrip(":") in remotes
    except (subprocess.SubprocessError, FileNotFoundError, OSError):
        return False


def build_rclone_command(
    remote: str,
    folder_id: str,
    dest_path: Path,
    transfers: int = 8,
    checkers: int = 8,
    dry_run: bool = False,
) -> List[str]:
    """Construct the list-based rclone command safely."""
    clean_remote = remote.rstrip(":")
    cmd = [
        "rclone",
        "copy",
        f"{clean_remote}:",
        str(dest_path),
        "--drive-root-folder-id",
        folder_id,
        "--progress",
        "--transfers",
        str(transfers),
        "--checkers",
        str(checkers),
        "--fast-list",
    ]
    if dry_run:
        cmd.append("--dry-run")
    return cmd


def validate_config(
    base_path: str,
    downloads: Dict[str, str],
    remote: str,
    transfers: int,
    checkers: int,
) -> List[str]:
    """Validate user configuration and return a list of error descriptions."""
    errors: List[str] = []

    if not base_path or not str(base_path).strip() or base_path == "/path/to/download/location":
        errors.append("BASE_PATH is empty or not configured. Please specify a local directory in main.py.")

    if not downloads or not isinstance(downloads, dict):
        errors.append("DOWNLOADS is empty. Please add at least one 'URL: folder_name' entry in main.py.")
    else:
        for url, name in downloads.items():
            if not url or not str(url).strip():
                errors.append("DOWNLOADS contains an empty Google Drive URL.")
            elif not extract_folder_id(url):
                errors.append(f"Invalid Google Drive folder URL or ID: '{url}'")
            if not name or not str(name).strip():
                errors.append(f"Local folder name is empty for URL: '{url}'")

    if not remote or not str(remote).strip():
        errors.append("RCLONE_REMOTE is empty. Please set the remote name (e.g. 'gdrive') in main.py.")

    if not isinstance(transfers, int) or transfers <= 0:
        errors.append("TRANSFERS must be a positive integer (e.g. 8).")

    if not isinstance(checkers, int) or checkers <= 0:
        errors.append("CHECKERS must be a positive integer (e.g. 8).")

    return errors


# ==============================================================================
# DOWNLOAD ORCHESTRATOR
# ==============================================================================

def run_downloader(
    base_path: str = BASE_PATH,
    downloads: Dict[str, str] = DOWNLOADS,
    remote: str = RCLONE_REMOTE,
    transfers: int = TRANSFERS,
    checkers: int = CHECKERS,
    dry_run: bool = False,
) -> int:
    """Execute the configured Google Drive downloads using rclone."""
    print("=" * 60)
    print(" Google Drive Downloader (rclone engine)")
    print("=" * 60)

    # 1. Validate configuration
    validation_errors = validate_config(base_path, downloads, remote, transfers, checkers)
    if validation_errors:
        print("\nConfiguration Notice:")
        for err in validation_errors:
            print(f"  • {err}")
        print("\nPlease update main.py and run the script again.")
        return 1

    # 2. Check if rclone is installed
    if not check_rclone_installed():
        print("\nrclone was not found in your system PATH.\n")
        print("Please install rclone and configure your Google Drive remote:")
        print("  • macOS (Homebrew): brew install rclone")
        print("  • macOS / Linux:    sudo -v ; curl https://rclone.org/install.sh | sudo bash")
        print("  • Windows:          winget install Rclone.Rclone")
        print("\nThen run 'rclone config' to link your Google Drive, and run main.py again.")
        return 1

    # 3. Check if rclone remote exists
    if not check_rclone_remote(remote):
        print(f"\nThe rclone remote '{remote}' was not found in your rclone configuration.\n")
        print("To configure Google Drive in rclone, run:")
        print("  rclone config")
        print(f"and create a new remote named '{remote}' with type 'drive'.")
        return 1

    # 4. Resolve base destination path
    resolved_base = Path(base_path).expanduser().resolve()
    resolved_base.mkdir(parents=True, exist_ok=True)

    mode_label = " [DRY RUN]" if dry_run else ""
    print(f"\nBase Destination: {resolved_base}")
    print(f"Remote:           {remote}:")
    print(f"Parallelism:      {transfers} transfers / {checkers} checkers{mode_label}")
    print(f"Queued Folders:   {len(downloads)}\n")

    completed_list: List[str] = []
    failed_list: List[Tuple[str, str]] = []

    # 5. Process each configured download
    for idx, (url, local_folder_name) in enumerate(downloads.items(), 1):
        folder_id = extract_folder_id(url)
        if not folder_id:
            failed_list.append((local_folder_name, f"Invalid Drive URL: {url}"))
            print(f"[{idx}/{len(downloads)}] Skipping invalid URL for '{local_folder_name}': {url}")
            continue

        dest_dir = resolved_base / local_folder_name
        dest_dir.mkdir(parents=True, exist_ok=True)

        print("-" * 60)
        print(f"[{idx}/{len(downloads)}] Downloading: '{local_folder_name}'")
        print(f"      Folder ID:   {folder_id}")
        print(f"      Destination: {dest_dir}")
        print("-" * 60)

        cmd = build_rclone_command(
            remote=remote,
            folder_id=folder_id,
            dest_path=dest_dir,
            transfers=transfers,
            checkers=checkers,
            dry_run=dry_run,
        )

        try:
            # Run rclone with live progress streamed directly to the terminal
            result = subprocess.run(cmd)
            if result.returncode == 0:
                completed_list.append(local_folder_name)
                print(f"\n✓ Completed: '{local_folder_name}'\n")
            else:
                failed_list.append((local_folder_name, f"rclone exited with code {result.returncode}"))
                print(f"\n✗ Failed: '{local_folder_name}' (exit code {result.returncode})\n")
        except KeyboardInterrupt:
            print("\n\n^C Download interrupted by user.")
            print(f"Partial downloads preserved in {dest_dir}.")
            print("Run 'python main.py' again to resume.")
            return 130
        except Exception as e:
            failed_list.append((local_folder_name, str(e)))
            print(f"\n✗ Error running rclone for '{local_folder_name}': {e}\n")

    # 6. Final Summary
    print("=" * 60)
    if failed_list:
        print(" DOWNLOAD SUMMARY (WITH ERRORS)")
        print("=" * 60)
        print(f"Completed: {len(completed_list)}")
        print(f"Failed:    {len(failed_list)}\n")
        print("Failed folders:")
        for name, err in failed_list:
            print(f"  • {name}: {err}")
        print("\nRun 'python main.py' again to retry failed folders.")
        return 1
    else:
        print(" ALL DOWNLOADS FINISHED SUCCESSFULLY")
        print("=" * 60)
        print(f"Completed: {len(completed_list)} / {len(downloads)} folders")
        print(f"Destination: {resolved_base}")
        print("=" * 60)
        return 0


def main() -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Google Drive Downloader using rclone",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Quickstart:\n"
            "  1. Edit BASE_PATH and DOWNLOADS at top of main.py\n"
            "  2. Run: python main.py\n"
            "  3. Run with --dry-run to preview transfers without downloading.\n"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a trial run with no changes made",
    )

    args = parser.parse_args()
    return run_downloader(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
