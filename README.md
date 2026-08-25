# gdrive-dl

A cross-platform command-line utility for downloading Google Drive files and folders directly to the local filesystem.

## Motivation & Overview

Google's browser-based "Download folder" feature often bundles folder contents into split, slow, or error-prone ZIP archives. `gdrive-dl` is designed as a lightweight, reliable, and portable CLI tool to download Google Drive files and traverse folder hierarchies directly onto your local disk using the official Google Drive API and OAuth 2.0.

### Key Goals & Intended Use Case
- **Personal Multi-Device Utility**: Designed to run seamlessly across macOS, Windows, and Linux environments.
- **Reliable & Resumable**: Download large folders with direct chunk streaming, automated retry, and resumption support.
- **Direct Filesystem Output**: Reconstructs folder trees locally without browser ZIP generation.
- **Security First**: Uses standard Google OAuth 2.0 with minimal read-only permissions (`drive.readonly`). Never stores or prompts for Google user passwords.

---

## Current Status

> **Development Phase**: Phase 2 — Google OAuth 2.0 Authentication & Configuration.
> 
> *OAuth authentication, token caching, token auto-refresh, and configuration status inspection are fully implemented.*
> *Google Drive folder traversal and file download engines will follow in Phase 3.*

---

## Supported Platforms

- macOS (x86_64, Apple Silicon)
- Windows 10 / 11
- Linux (Ubuntu, Debian, Fedora, Arch, etc.)
- Python: 3.9+

---

## Getting Started / Development Setup

### 1. Clone the Repository
```bash
git clone https://github.com/codeby-arsb/google-drive-downloader.git
cd google-drive-downloader
```

### 2. Create and Activate Virtual Environment

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### 3. Install in Editable Mode with Dev Dependencies
```bash
pip install --upgrade pip
pip install -e ".[dev]"
```

---

## Google Authentication Setup

`gdrive-dl` uses Google OAuth 2.0 desktop authentication to securely access Google Drive using your personal Google account.

### Quick Setup Steps
1. **Google Cloud Project**: Create a project in [Google Cloud Console](https://console.cloud.google.com/) and enable the **Google Drive API**.
2. **OAuth Consent Screen**: Configure the consent screen for **External** user type with scope `.../auth/drive.readonly` and add your email as a test user.
3. **Desktop Credentials**: Create an **OAuth client ID** with Application type **Desktop app**, download the JSON file, and save it as `credentials.json` in your configuration directory:
   - **macOS**: `~/Library/Application Support/gdrive-dl/credentials.json`
   - **Windows**: `%APPDATA%\gdrive-dl\credentials.json`
   - **Linux**: `~/.config/gdrive-dl/credentials.json`
4. **Authenticate**:
   ```bash
   gdrive-dl login
   ```
   *(Or specify custom path: `gdrive-dl login --credentials /path/to/client_secret.json`)*

For detailed step-by-step instructions with troubleshooting, see [docs/auth_setup.md](docs/auth_setup.md).

---

## CLI Interface

```text
usage: gdrive-dl [-h] [-v] {login,download,list,config} ...

A cross-platform CLI tool to download Google Drive files and folders.

positional arguments:
  {login,download,list,config}
                        Available commands
    login               Authenticate with Google Drive via OAuth 2.0
    download            Download a Google Drive file or folder URL
    list                List contents of a Google Drive folder URL
    config              View or update gdrive-dl configuration

options:
  -h, --help            show this help message and exit
  -v, --version         show program's version number and exit
```

### Subcommands Overview
- `gdrive-dl login` — Authenticate and establish local OAuth tokens (`token.json`)
- `gdrive-dl config` — Inspect local configuration, credential paths, and authentication state
- `gdrive-dl download <URL>` — Download file or folder to local destination *(Phase 3)*
- `gdrive-dl list <URL>` — Inspect remote folder items without downloading *(Phase 3)*

---

## Running Tests

Run the unit test suite:

```bash
pytest
```

---

## Roadmap

- [x] Initial project structure, packaging (`pyproject.toml`), and CLI skeleton
- [x] Google OAuth 2.0 authentication flow, local token caching, and auto-refresh
- [ ] Google Drive URL parsing (files, folders, shortcuts) and API metadata resolution
- [ ] Recursive folder traversal and directory structure preservation
- [ ] Resumable chunked file downloader with integrity verification
- [ ] Download state manifest and skip-existing support
- [ ] Terminal progress indicators, transfer speed, and ETA display
- [ ] Concurrent downloads and robust network retry logic

---

## License

This project is licensed under the [MIT License](LICENSE).
