# Architecture & Design Overview

`gdrive-dl` is structured into decoupled, modular components to ensure portability across operating systems, clean unit testing, and separation of concerns between user-facing CLI operations and underlying Drive API/download routines.

## Module Map

```text
src/gdrive_dl/
├── __init__.py      # Package metadata & version
├── cli.py           # CLI argument parsing, subcommands, exit handling
├── auth.py          # OAuth 2.0 flow, token cache & refresh mechanisms
├── drive.py         # Drive API client, URL parsing, tree traversal
├── downloader.py    # Chunked download engine, stream processing, resume logic
├── manifest.py      # Download state tracking, manifest persistence
├── config.py        # Cross-platform config and cache directory paths
├── progress.py      # Progress indicators, throughput, and ETA tracking
└── utils.py         # Path sanitization and OS-specific helpers
```

## Component Boundaries

1. **CLI Layer (`cli.py`)**:
   - Parses CLI flags and arguments.
   - Delegates tasks to respective service modules (`auth`, `drive`, `downloader`, `config`).
   - Translates domain exceptions into user-friendly terminal output and exit codes.

2. **Authentication Layer (`auth.py`)**:
   - Manages client credentials and token life-cycles.
   - Performs browser-based OAuth 2.0 consent flow.
   - Saves tokens locally in user's OS config folder (`~/.config/gdrive-dl/` or `%APPDATA%\gdrive-dl`).

3. **Drive Client Layer (`drive.py`)**:
   - Parses Google Drive URLs / IDs (files, folders).
   - Queries metadata (size, mimeType, checksum, parent hierarchy).
   - Traverses remote directory trees recursively.

4. **Download Engine (`downloader.py`)**:
   - Performs chunked media downloads using the Drive API.
   - Supports range requests for resuming interrupted downloads.
   - Writes directly to local disk paths.

5. **Manifest & State (`manifest.py`)**:
   - Keeps track of completed vs in-progress files.
   - Facilitates idempotent runs and resumption.

6. **Configuration & OS Utilities (`config.py`, `utils.py`)**:
   - Provides safe file name sanitization across macOS, Windows, and Linux filesystems (e.g. invalid filename characters like `:`, `/`, `\`, `*`, `?`, `"`, `<`, `>`, `|`).
