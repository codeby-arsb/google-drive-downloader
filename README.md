# gdrive-dl

A cross-platform command-line utility for downloading Google Drive files and folders directly to the local filesystem.

## Motivation & Overview

Google's browser-based "Download folder" feature often bundles folder contents into split, slow, or error-prone ZIP archives. `gdrive-dl` is designed as a lightweight, reliable, and portable CLI tool to download Google Drive files and traverse folder hierarchies directly onto your local disk using the official Google Drive API and OAuth 2.0.

### Key Highlights
- **Frictionless Developer Experience**: Open VS Code, paste Drive URL into `config.py`, and run. Zero interactive menus.
- **Personal Multi-Device Utility**: Designed to run seamlessly across macOS, Windows, and Linux.
- **Hierarchical Remote Inspection**: Traverses remote Drive folder trees recursively and displays dry-run file/folder summaries without downloading.
- **Two-Tier Resumable Downloads**: Automatically skips already-downloaded files and resumes partial files mid-stream using HTTP range requests (Phase 4).
- **Security First**: Uses standard Google OAuth 2.0 with minimal read-only permissions (`drive.readonly`). Never prompts for or stores passwords.

---

## Current Status

> **Development Phase**: Phase 3 — Google Drive API Integration & Folder Traversal.
> 
> *Google Drive API integration, URL parsing, metadata retrieval, recursive folder traversal, and dry-run inspection are complete.*
> *File downloading, HTTP chunk streaming, and resume handling are scheduled for Phase 4.*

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

### 3. CLI Override (Optional)
Command-line arguments automatically override values in `config.py`:

```bash
# Inspect URL directly
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..."

# Override destination
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." -o "/Volumes/SSD/Downloads"

# Override local folder name
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." --folder-name "Custom Name"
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
gdrive-dl [URL] [-o DIR] [--folder-name NAME]
├── login      Authenticate with Google Drive via OAuth 2.0
├── download   Explicit download / inspection command
├── list       List contents of a remote Google Drive folder
└── config     Inspect authentication status and active configuration
```

---

## Roadmap

- [x] Initial project structure, packaging (`pyproject.toml`), and CLI skeleton
- [x] Google OAuth 2.0 authentication flow, local token caching, and auto-refresh
- [x] Simplified developer configuration workflow (`config.py`) and zero-menu execution
- [x] Google Drive URL parsing (files, folders, docs, raw IDs) and remote folder name resolution
- [x] Recursive folder traversal, pagination, and dry-run inspection
- [ ] Resumable chunked file downloader with HTTP range requests (Phase 4)
- [ ] Completed-file checksum/size verification and skip logic (Phase 4)
- [ ] Terminal progress indicators, transfer speed, and ETA display (Phase 4)

---

## License

This project is licensed under the [MIT License](LICENSE).
