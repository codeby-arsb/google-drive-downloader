# Architecture & Design Overview

`gdrive-dl` is a personal, cross-platform CLI utility designed for high reliability, zero-friction developer workflow in VS Code, and resumable downloads of large Google Drive folders.

---

## 1. Module Structure & Boundaries

```text
gdrive-dl/
├── config.py             # User configuration file (DRIVE_URL, DESTINATION, FOLDER_NAME)
├── run.py                # Direct Python runner for VS Code execution / F5 debugging
├── src/gdrive_dl/
│   ├── __init__.py       # Package metadata & warning suppression filters
│   ├── __main__.py       # Module entry point (python -m gdrive_dl)
│   ├── cli.py            # CLI parser, dry-run flags & execution orchestration
│   ├── auth.py           # Google OAuth 2.0 engine, token caching & auto-refresh
│   ├── config.py         # Cross-platform paths, app dir & precedence resolution
│   ├── drive.py          # Drive API v3 client, URL parsing & recursive tree traversal
│   ├── downloader.py     # Resumable chunked streaming engine, retries & atomic writes
│   ├── manifest.py       # Persistent download state manifest with atomic updates
│   ├── progress.py       # Progress calculations, EMA throughput & ETA estimation
│   └── utils.py          # Path sanitization & cross-platform filesystem helpers
├── tests/                # Automated test suite (70 unit tests)
└── docs/                 # Documentation guides
```

---

## 2. Intended User Experience & Workflow

### Primary Workflow (VS Code & Direct Run)
1. Open the project folder in VS Code.
2. Edit [`config.py`](../config.py) in the project root:
   ```python
   DRIVE_URL = "https://drive.google.com/drive/folders/1abcXYZ..."
   DESTINATION = "~/Downloads"
   FOLDER_NAME = None  # None = auto-detect from Google Drive folder name
   ```
3. Run the application directly:
   - Press **F5** / **Run** on `run.py` in VS Code, or
   - Run `gdrive-dl` in your terminal.
4. **Zero interactive menus**: The application immediately proceeds using the configured values.

### CLI Override Workflow
Command-line arguments override values set in `config.py`:
```bash
# Download URL directly
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..."

# Override URL and destination
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." -o "/Volumes/SSD/Downloads"

# Override local folder name
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." --folder-name "Custom Name"

# Dry run inspection (without downloading)
gdrive-dl --dry-run
```

---

## 3. Streaming & Partial File Safety (`.part`)

- **Constant Memory Footprint**: Downloads are streamed in chunks (default 8 MB) directly to disk using official Google Drive API media download requests (`files().get_media()`). Large files (5 GB to 100 GB+) consume minimal RAM.
- **`.part` File Isolation**: Active downloads write exclusively to `<destination>/<filename>.part`.
- **Atomic Renaming**: Only when 100% of bytes have been received and verified (against remote size and MD5 checksum) is the file atomically renamed to `<destination>/<filename>` using `os.replace`.
- This ensures an interrupted or partial download is never mistaken for a valid, completed file.

---

## 4. Two-Tier Resumable Download Strategy

To guarantee that interrupted downloads can be stopped and restarted without re-downloading data:

### Tier 1: Completed-File Verification & Skip
- Before downloading, check if the target destination file already exists.
- Verify that local file size matches `item.size` and local MD5 checksum matches `item.md5_checksum` (where available).
- If valid, mark as `"completed"` in the manifest and skip:
  ```text
  ✓ Photo1.jpg [already complete]
  ```

### Tier 2: Mid-Stream Resumption for Partial Files
- If an interrupted `<filename>.part` file is detected:
  1. Inspect local size (`existing_bytes = part.stat().st_size`).
  2. Compare remote `modified_time` and `size` with the manifest.
  3. If the remote file changed or `.part` is oversized, restart from byte 0.
  4. If unchanged and `0 < existing_bytes < expected_size`, open `.part` in append mode (`'ab'`).
  5. Issue an HTTP Range request via `MediaIoBaseDownload` starting at `existing_bytes` (`Range: bytes=OFFSET-`).
  6. Stream remaining bytes, verify integrity upon completion, and atomically rename.

---

## 5. Persistent State Manifest (`manifest.py`)

- **Job Identity**: Computed deterministically as `SHA256(root_id + resolved_destination + folder_override)[:16]`.
  - Running the same folder to the same destination reuses state.
  - Running to a different destination creates a separate manifest.
- **Storage Location**: Stored in the local OS application data directory (`<app_dir>/manifests/<job_id>.json`), completely outside the Git repository.
- **Atomic Updates**: Manifest writes use a temporary file (`.json.tmp`) followed by `os.replace` to prevent corruption on crash or interruption.
- **Tracked State**:
  - `file_id`: Google Drive unique file identifier
  - `name`: Remote file name
  - `relative_path`: Preserved subfolder path
  - `size`, `md5_checksum`, `modified_time`: Remote verification metadata
  - `downloaded_bytes`: Progress tracker
  - `status`: `"pending"`, `"in_progress"`, `"completed"`, `"skipped"`, `"failed"`
  - `error_message`: Failure diagnostic if applicable

---

## 6. Transient Retries & Graceful Interruption

- **Exponential Backoff**: Transient errors (HTTP 429, 500, 502, 503, 504, connection timeouts, socket resets) automatically retry with exponential backoff up to 5 times.
- **Permanent Errors**: Permanent errors (404 Not Found, 403 Access Denied) fail immediately without endless retries.
- **Ctrl+C Handling**: Captures `SIGINT`, flushes written buffers to disk, closes file handles, persists current progress in the manifest, and exits cleanly with exit code 130 and a reminder that running the command again will resume.

---

## 7. Google Workspace Files & Shortcuts

- **Google Workspace Docs (Docs, Sheets, Slides, Forms)**: Identified via MIME type (`application/vnd.google-apps.*`). Explicitly skipped with informative notices and marked `"skipped"` in the manifest, as they require export conversions rather than raw binary streaming.
- **Google Drive Shortcuts**: Evaluated via `shortcutDetails.targetId`. If the shortcut points to an accessible binary file, it is downloaded under the shortcut's local name. Inaccessible or folder shortcuts are reported and skipped.
