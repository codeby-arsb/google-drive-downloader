# Architecture & Design Overview

`gdrive-dl` is a personal, cross-platform CLI utility designed for high reliability, zero-friction developer workflow in VS Code, and resumable downloads of large Google Drive folders.

---

## 1. Module Structure

```text
gdrive-dl/
├── config.py             # User configuration file (DRIVE_URL, DESTINATION, FOLDER_NAME)
├── run.py                # Direct Python runner for VS Code execution
├── src/gdrive_dl/
│   ├── __init__.py       # Package metadata & runtime filters
│   ├── __main__.py       # Module entry point (python -m gdrive_dl)
│   ├── cli.py            # CLI argument parsing & zero-menu execution workflow
│   ├── auth.py           # Google OAuth 2.0 engine, token caching & auto-refresh
│   ├── config.py         # App directories & configuration precedence resolver
│   ├── drive.py          # Drive API client, URL parsing & tree traversal (Phase 3)
│   ├── downloader.py     # Chunked download engine & two-tier resume logic (Phase 4)
│   ├── manifest.py       # Download state tracking & manifest persistence
│   ├── progress.py       # Progress indicators, throughput & ETA calculations
│   └── utils.py          # Path sanitization & cross-platform filesystem helpers
├── tests/                # Automated test suite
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
4. **No interactive menus**: The application immediately proceeds using the configured values.

### CLI Override Workflow
Command-line arguments override values set in `config.py`:
```bash
# Override URL directly
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..."

# Override URL and destination
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." -o "/Volumes/SSD/Downloads"

# Override local folder name
gdrive-dl "https://drive.google.com/drive/folders/2defUVW..." --folder-name "Custom Name"
```

### Configuration Precedence
```text
CLI arguments (highest)
    ↓
User config.py
    ↓
Environment variables (GDRIVE_URL, GDRIVE_DESTINATION, GDRIVE_FOLDER_NAME)
    ↓
Safe defaults (lowest)
```

---

## 3. Remote Folder Name & Directory Structure

### Remote Folder Name Auto-Detection
When given a Google Drive folder URL:
1. Extract the folder ID.
2. Query the Google Drive API for the folder metadata.
3. Retrieve the remote folder's real name (e.g., `Synergia 2025`).
4. If `FOLDER_NAME` in config is `None`, use the remote folder name as the root local folder name.
5. If `FOLDER_NAME` is set to a string, use the custom name as an override.

### Directory Hierarchy Preservation
The remote directory structure is preserved verbatim on disk:
```text
DESTINATION/
└── <Google Drive Folder Name>/
    ├── Subfolder A/
    │   ├── file1.pdf
    │   └── file2.jpg
    ├── Subfolder B/
    │   └── file3.zip
    └── file4.mp4
```

---

## 4. Two-Tier Resumable Download Strategy

To guarantee that interrupted downloads can be stopped and restarted without re-downloading data, the download engine employs two layers of resumption:

### 1. Completed-File Resume
- Before initiating a download for any file, check if the destination file already exists.
- Compare local file size and/or MD5 checksum against the Google Drive API metadata (`file.size`, `file.md5Checksum`).
- If already complete and valid, skip the file immediately:
  ```text
  ✓ Skipping [already completed]: Subfolder A/file1.pdf (12.4 MB)
  ```

### 2. Partial-File Resume (Interrupted Downloads)
- Active downloads write to temporary files with a `.part` extension (e.g. `file4.mp4.part`).
- If a download is cancelled or interrupted mid-stream:
  1. Measure existing bytes in `file4.mp4.part`.
  2. Issue an HTTP Range request via the Drive API: `Range: bytes=<existing_bytes>-`.
  3. Append incoming chunk bytes to the `.part` file.
  4. Once 100% downloaded and verified, atomically rename `file4.mp4.part` to `file4.mp4`.

---

## 5. Security & Authentication Isolation

- **Independent Authentication Layer (`auth.py`)**: `drive.py` and `downloader.py` obtain valid `google.oauth2.credentials.Credentials` via `auth.get_authenticated_credentials()` without knowing or managing OAuth flows.
- **Minimum Permissions**: Uses `https://www.googleapis.com/auth/drive.readonly` (strictly read-only).
- **Secure Local Storage**: Tokens and credentials reside outside the repository in the OS application support directory (`~/Library/Application Support/gdrive-dl/` or `%APPDATA%\gdrive-dl\`).
