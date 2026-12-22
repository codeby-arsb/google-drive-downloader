#!/usr/bin/env python3
"""
==============================================================================
Google Drive Downloader (rclone wrapper)
==============================================================================

A lightweight Python wrapper around rclone for downloading Google Drive folders
directly to the local filesystem with automatic resumption, live progress,
and multi-threaded transfers.

Workflow:
  Run: python main.py "<Google Drive link>" --to "<destination>"
  Without a link, it downloads the folders in DOWNLOADS below, or asks for a
  link if DOWNLOADS is empty.
"""

from __future__ import annotations

import argparse
from getpass import getpass
import hashlib
import html
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple
import urllib.request
import zipfile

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
# Leave the name as "" to use the folder's own name from Google Drive.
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

# Matches the ID in /folders/<id>, ?id=<id> and &id=<id>
RE_URL_ID = re.compile(r"(?:/folders/|[?&]id=)([a-zA-Z0-9_-]+)")
RE_RAW_ID = re.compile(r"^[a-zA-Z0-9_-]{10,120}$")

# Characters that are not allowed in folder names on Windows, macOS or Linux
RE_UNSAFE_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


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
    match = RE_URL_ID.search(raw)
    if match:
        return match.group(1)
    return raw if RE_RAW_ID.match(raw) else None


def fetch_public_folder_name(folder_id: str) -> Optional[str]:
    """Read a publicly shared folder's name from its Google Drive page title."""
    url = f"https://drive.google.com/embeddedfolderview?id={folder_id}"
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            if not response.geturl().startswith("https://drive.google.com/"):
                return None  # Redirected to a sign-in page
            page = response.read().decode("utf-8", errors="replace")
    except OSError:  # Includes HTTP errors, which private folders return
        return None
    match = re.search(r"<title>(.*?)</title>", page, re.DOTALL)
    return html.unescape(match.group(1)).strip() if match else None


def fetch_private_folder_name(folder_id: str, remote: str) -> Optional[str]:
    """Look up a folder's name among the folders the rclone account can see."""
    query = "mimeType = 'application/vnd.google-apps.folder'"
    try:
        result = subprocess.run(
            ["rclone", "backend", "query", f"{remote.rstrip(':')}:", query],
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
        folders = json.loads(result.stdout) or []
    except (subprocess.SubprocessError, OSError, ValueError):
        return None
    return next((f["name"] for f in folders if f["id"] == folder_id), None)


def get_folder_name(folder_id: str, remote: str) -> Optional[str]:
    """Return the Drive folder's name, made safe for the local filesystem."""
    name = fetch_public_folder_name(folder_id) or fetch_private_folder_name(folder_id, remote) or ""
    return RE_UNSAFE_NAME_CHARS.sub("_", name).strip(" .") or None


# ==============================================================================
# FIRST-TIME SETUP
# ==============================================================================

# rclone is installed here when the computer does not already have it
RCLONE_DIR = Path.home() / ".gdrive-dl"
RCLONE_DOWNLOADS = "https://downloads.rclone.org"


def prepare_environment() -> None:
    """Let every rclone call find our own rclone and a sign-in file next to main.py."""
    os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + str(RCLONE_DIR)
    config = Path(__file__).resolve().parent / "rclone.conf"
    if config.is_file():
        os.environ["RCLONE_CONFIG"] = str(config)


def fetch(url: str) -> bytes:
    """Download a URL into memory."""
    # rclone's server rejects Python's default user agent
    request = urllib.request.Request(url, headers={"User-Agent": "gdrive-dl"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def install_rclone() -> bool:
    """Download the latest official rclone, verify it and save it in RCLONE_DIR."""
    system = {"Windows": "windows", "Darwin": "osx", "Linux": "linux"}.get(platform.system())
    machine = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64", "x86": "386"}.get(
        platform.machine().lower()
    )
    if not system or not machine:
        return False

    print("\nrclone is not installed. Downloading the latest version...")
    try:
        version = fetch(f"{RCLONE_DOWNLOADS}/version.txt").decode().split()[-1]
        name = f"rclone-{version}-{system}-{machine}"
        checksums = fetch(f"{RCLONE_DOWNLOADS}/{version}/SHA256SUMS").decode()
        archive = fetch(f"{RCLONE_DOWNLOADS}/{version}/{name}.zip")
        if f"{hashlib.sha256(archive).hexdigest()}  {name}.zip" not in checksums.splitlines():
            print("The rclone download did not match its official checksum, so it was not installed.")
            return False

        program = "rclone.exe" if system == "windows" else "rclone"
        RCLONE_DIR.mkdir(parents=True, exist_ok=True)
        partial = RCLONE_DIR / f"{program}.tmp"
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            partial.write_bytes(files.read(f"{name}/{program}"))
        partial.chmod(0o755)
        partial.replace(RCLONE_DIR / program)
    except (OSError, KeyError, IndexError, UnicodeDecodeError, zipfile.BadZipFile) as error:
        print(f"Could not install rclone: {error}")
        return False

    print(f"Installed rclone {version} in {RCLONE_DIR}")
    return check_rclone_installed()


def sign_in(remote: str) -> bool:
    """Connect rclone to Google Drive through the browser."""
    if not sys.stdin.isatty():
        return False

    print("\nThis computer is not signed in to Google Drive yet.")
    print("If you use this tool on another computer, the quickest way is to close this and copy")
    print("that computer's rclone.conf next to main.py ('rclone config file' shows where it is).")
    print("\nOtherwise, enter your Google client ID and secret. To create them, see:")
    print("  https://rclone.org/drive/#making-your-own-client-id")
    try:
        client_id = input("Client ID (press Enter to cancel): ").strip()
        client_secret = getpass("Client secret (hidden as you type): ").strip() if client_id else ""
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    if not client_id or not client_secret:
        return False

    print("\nYour browser will open. Sign in to Google and allow access.")
    signed_in = False
    try:
        # rclone prints the saved sign-in to stdout, so keep that off the screen
        signed_in = subprocess.run(
            ["rclone", "config", "create", remote.rstrip(":"), "drive", "scope=drive.readonly",
             f"client_id={client_id}", f"client_secret={client_secret}"],
            stdout=subprocess.DEVNULL,
        ).returncode == 0
    except KeyboardInterrupt:
        print("\nSign-in cancelled.")
    finally:
        if not signed_in:
            # Remove the unfinished remote so that the next run asks again
            subprocess.run(["rclone", "config", "delete", remote.rstrip(":")], capture_output=True)
    return signed_in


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
    except (subprocess.SubprocessError, OSError):
        return False


def build_rclone_command(
    remote: str,
    folder_id: str,
    dest_path: Path,
    transfers: int,
    checkers: int,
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
        errors.append("BASE_PATH is empty or not configured. Please pass --to or set it in main.py.")

    if not downloads or not isinstance(downloads, dict):
        errors.append("DOWNLOADS is empty. Please pass a Google Drive link or add one in main.py.")
    else:
        for url in downloads:
            if not url or not str(url).strip():
                errors.append("DOWNLOADS contains an empty Google Drive URL.")
            elif not extract_folder_id(url):
                errors.append(f"Invalid Google Drive folder URL or ID: '{url}'")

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
        print("\nPlease fix this and run the script again.")
        return 1

    # 2. Check if rclone is installed
    if not check_rclone_installed() and not install_rclone():
        print("\nrclone was not found in your system PATH.\n")
        print("Please install rclone and configure your Google Drive remote:")
        print("  • macOS (Homebrew): brew install rclone")
        print("  • macOS / Linux:    sudo -v ; curl https://rclone.org/install.sh | sudo bash")
        print("  • Windows:          winget install Rclone.Rclone")
        print("\nThen run 'rclone config' to link your Google Drive, and run main.py again.")
        return 1

    # 3. Check if rclone remote exists
    if not check_rclone_remote(remote) and not sign_in(remote):
        print(f"\nThe rclone remote '{remote}' was not found in your rclone configuration.\n")
        print("To configure Google Drive in rclone, run:")
        print("  rclone config")
        print(f"and create a new remote named '{remote}' with type 'drive'.")
        print("Or copy rclone.conf from a computer that is already set up, and put it next to main.py.")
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
    used_names = {name.strip().casefold() for name in downloads.values() if name}

    # 5. Process each configured download
    for idx, (url, local_folder_name) in enumerate(downloads.items(), 1):
        folder_id = extract_folder_id(url)
        if not (local_folder_name or "").strip():
            print(f"[{idx}/{len(downloads)}] Looking up the folder name...")
            local_folder_name = get_folder_name(folder_id, remote)
            if not local_folder_name:
                failed_list.append((url, "Could not read the folder name. Type a name for it in DOWNLOADS."))
                print(f"\n✗ Could not read the folder name for: {url}\n")
                continue
            # Keep two different Drive folders with the same name apart
            if local_folder_name.casefold() in used_names:
                local_folder_name = f"{local_folder_name} ({folder_id})"
            used_names.add(local_folder_name.casefold())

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
            print("Run the same command again to resume.")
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
        print("\nRun the same command again to retry failed folders.")
        return 1
    else:
        print(" ALL DOWNLOADS FINISHED SUCCESSFULLY")
        print("=" * 60)
        print(f"Completed: {len(completed_list)} / {len(downloads)} folders")
        print(f"Destination: {resolved_base}")
        print("=" * 60)
        return 0


def ask_for_download() -> Tuple[Dict[str, str], str]:
    """Ask for a Google Drive link and a destination in the terminal."""
    link = input("Google Drive link: ").strip()
    default = "" if BASE_PATH == "/path/to/download/location" else BASE_PATH
    hint = f" [{default}]" if default else ""
    # Dragging a folder into the terminal can add quotes around its path
    destination = input(f"Download to{hint}: ").strip().strip("'\"")
    return {link: ""}, destination or default


def main() -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Google Drive Downloader using rclone",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Quickstart:\n"
            '  python main.py "<Google Drive link>" --to "<destination>"\n'
            "  Keep the quotes: links contain characters that terminals treat specially.\n"
            "  Without a link, the folders in DOWNLOADS (top of main.py) are downloaded.\n"
            "  If DOWNLOADS is empty, you are asked for a link and destination.\n"
        ),
    )
    parser.add_argument("links", nargs="*", metavar="link", help="Google Drive folder link(s) to download")
    parser.add_argument("--to", metavar="PATH", help="Where to save the folders (default: BASE_PATH)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a trial run with no changes made",
    )

    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        # Older Windows output encodings cannot show symbols such as the check mark
        sys.stdout.reconfigure(errors="replace")
    prepare_environment()
    downloads = {link: "" for link in args.links} or DOWNLOADS
    base_path = args.to or BASE_PATH
    if not downloads and not args.to and sys.stdin.isatty():
        try:
            downloads, base_path = ask_for_download()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.")
            return 130
    return run_downloader(base_path=base_path, downloads=downloads, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
