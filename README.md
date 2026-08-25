# gdrive-dl

A cross-platform command-line utility for downloading Google Drive files and folders directly to the local filesystem.

## Motivation & Overview

Google's browser-based "Download folder" feature often bundles folder contents into split, slow, or error-prone ZIP archives. `gdrive-dl` is a lightweight, reliable, and portable CLI tool to download Google Drive files and traverse folder hierarchies directly onto your local disk using the official Google Drive API and OAuth 2.0.

### Key Highlights
- **Frictionless Developer Experience**: Open VS Code, paste Drive URL into `config.py`, and run. Zero interactive menus.
- **Personal Multi-Device Utility**: Designed to run seamlessly across macOS, Windows, and Linux.
- **Resumable Two-Tier Downloads**: Automatically skips verified completed files and resumes interrupted transfers from partial `.part` files via HTTP Range requests.
- **Crash-Safe Manifest State**: Tracks remote file IDs, checksums, and completion states with atomic state writes.
- **Constant Memory Footprint**: Streams chunks progressively to disk (8 MB chunks) without buffering large files in RAM.
- **Security First**: Uses standard Google OAuth 2.0 with minimal read-only permissions (`drive.readonly`). Never prompts for or stores passwords.

---

## Current Status

> **Development Phase**: Phase 4 — Resumable Download Engine & Manifest Tracking.
> 
> *Google OAuth authentication, Drive API traversal, chunked streaming, `.part` file safety, two-tier resumption, exponential retry backoff, and manifest state tracking are fully implemented and tested.*

---

## Quickstart / Primary Workflow

### 1. Configure in VS Code
Edit [`config.py`](config.py) in the root of the repository:

```python
# Google Drive folder or file URL (or raw ID)
DRIVE_URL = "https://drive.google.com/drive/folders/1abcXYZ..."

# Local destination folder
DESTINATION = "~/Downloads"

# Optional local folder name override (None = auto-detect from Drive folder)
FOLDER_NAME = None
```

### 2. Run Directly
Run the program with **zero interactive prompts**:

```bash
# Option A: Run the CLI
gdrive-dl

# Option B: Run Python directly (or press F5 in VS Code)
python run.py
```

### 3. CLI Override & Options (Optional)
Command-line arguments automatically override values in `config.py`:

```bash
# Download URL directly
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..."

# Override destination
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." -o "/Volumes/SSD/Downloads"

# Override local folder name
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." --folder-name "Custom Name"

# Dry run inspection (inspect without downloading)
gdrive-dl --dry-run
```

---

## Google Authentication Setup

`gdrive-dl` uses Google OAuth 2.0 desktop authentication.

1. **Google Cloud**: Create a project in [Google Cloud Console](https://console.cloud.google.com/) and enable the **Google Drive API**.
2. **OAuth Consent Screen**: Configure for **External** user type with scope `.../auth/drive.readonly` and add your email as a test user.
3. **Desktop Credentials**: Create an **OAuth client ID** for **Desktop app**, download the JSON file, and save it as `credentials.json` in:
   - **macOS**: `~/Library/Application Support/gdrive-dl/credentials.json`
   - **Windows**: `%APPDATA%\gdrive-dl\credentials.json`
   - **Linux**: `~/.config/gdrive-dl/credentials.json`
4. **Authenticate**:
   ```bash
   gdrive-dl login
   ```

For detailed instructions, see [docs/auth_setup.md](docs/auth_setup.md).

---

## Development Setup

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install in editable mode with test dependencies
pip install -e ".[dev]"

# Run test suite
pytest
```

---

## CLI Commands Overview

```text
gdrive-dl [URL] [-o DIR] [--folder-name NAME] [--dry-run]
├── login      Authenticate with Google Drive via OAuth 2.0
├── download   Explicit download command
├── list       List contents of a remote Google Drive folder (dry-run)
└── config     Inspect authentication status and active configuration
```

---

## Roadmap

- [x] Initial project structure, packaging (`pyproject.toml`), and CLI skeleton
- [x] Google OAuth 2.0 authentication flow, local token caching, and auto-refresh
- [x] Simplified developer configuration workflow (`config.py`) and zero-menu execution
- [x] Google Drive URL parsing (files, folders, docs, raw IDs) and remote folder name resolution
- [x] Recursive folder traversal, pagination, and dry-run inspection
- [x] Resumable chunked file downloader with HTTP Range requests
- [x] Completed-file checksum/size verification and skip logic
- [x] Atomic `.part` file renaming and crash-safe manifest persistence
- [x] Exponential backoff retries and graceful Ctrl+C interruption handling
- [ ] Multi-threaded concurrent file downloads (Future phase)

---

## License

This project is licensed under the [MIT License](LICENSE).
