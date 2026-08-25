# gdrive-dl

A cross-platform command-line utility for downloading Google Drive files and folders directly to the local filesystem.

## Motivation & Overview

Google's browser-based "Download folder" feature often bundles folder contents into split, slow, or error-prone ZIP archives. `gdrive-dl` is designed as a lightweight, reliable, and portable CLI tool to download Google Drive files and traverse folder hierarchies directly onto your local disk using the official Google Drive API and OAuth 2.0.

### Key Goals & Intended Use Case
- **Personal Multi-Device Utility**: Designed to run seamlessly across macOS, Windows, and Linux environments.
- **Reliable & Resumable**: Download large folders with direct chunk streaming, automated retry, and resumption support.
- **Direct Filesystem Output**: Reconstructs folder trees locally without browser ZIP generation.
- **Security First**: Uses standard Google OAuth 2.0. Never stores or prompts for Google user passwords.

---

## Current Status

> **Development Phase**: Phase 1 — Project Initialization & CLI Skeleton.
> 
> *Core download engine, OAuth flows, and Google Drive API integration are currently under active development and have not yet been implemented.*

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
git clone https://github.com/your-username/gdrive-dl.git
cd gdrive-dl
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

### 4. Verify Installation
```bash
gdrive-dl --help
```

---

## CLI Interface (Current Skeleton)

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
- `gdrive-dl login` — Authenticate and establish local OAuth tokens *(Pending Implementation)*
- `gdrive-dl download <URL>` — Download file or folder to local destination *(Pending Implementation)*
- `gdrive-dl list <URL>` — Inspect remote folder items without downloading *(Pending Implementation)*
- `gdrive-dl config` — Manage user preferences and credential paths *(Pending Implementation)*

---

## Running Tests

Run the test suite using `pytest`:

```bash
pytest
```

---

## Roadmap

- [x] Initial project structure, packaging (`pyproject.toml`), and CLI skeleton
- [ ] Google OAuth 2.0 authentication flow and secure token management
- [ ] Google Drive URL parsing (files, folders, shortcuts) and API metadata resolution
- [ ] Recursive folder traversal and directory structure preservation
- [ ] Resumable chunked file downloader with integrity verification
- [ ] Download state manifest and skip-existing support
- [ ] Terminal progress indicators, transfer speed, and ETA display
- [ ] Concurrent downloads and robust network retry logic

---

## License

This project is licensed under the [MIT License](LICENSE).
