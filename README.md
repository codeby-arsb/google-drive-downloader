# Google Drive Downloader (`gdrive-dl`)

A fast, lightweight, and reliable Python wrapper around **[rclone](https://rclone.org/)** for downloading Google Drive folders directly to the local filesystem without browser-generated ZIP downloads.

---

## What it does

Downloading large Google Drive folders through a web browser is often slow and bundles files into fragmented, error-prone ZIP archives.

This utility provides a clean, personal VS Code workflow that coordinates folder transfers using **rclone** — an industry-standard, high-performance cloud sync engine.

### Features
- **Direct Downloads**: Downloads files and preserves complete subfolder hierarchies directly to local disk.
- **Resumable Transfers**: Interrupted transfers automatically resume where they left off without restarting from scratch.
- **Skip Unchanged Files**: Files that are already completely downloaded and unchanged are skipped automatically.
- **Multiple Folders in One Run**: Queue multiple Google Drive folders with custom local directory names in a single run.
- **Automatic Folder Names**: Leave the name as `""` and the folder keeps its Google Drive name.
- **Parallel Transfers**: Configurable simultaneous file transfers (`TRANSFERS = 8`) and parallel checkers (`CHECKERS = 8`).
- **Live Terminal Progress**: Native rclone `--progress` displays real-time speeds, individual file progress, and overall ETA.
- **Cross-Platform**: Works identically on macOS, Windows, and Linux.
- **Zero Heavy Dependencies**: Uses Python standard library only.

```text
main.py (Configuration & URL Parsing)
    ↓
rclone subprocess (rclone copy remote: dest --drive-root-folder-id <id> --progress --transfers 8 --checkers 8 --fast-list)
    ↓
Google Drive (Multi-threaded streaming, resume, live progress)
```

---

## Quick start on a new Windows PC

1. On GitHub, choose **Code > Download ZIP**, then right-click the ZIP and choose **Extract All**.
2. Double-click `start.bat`, then paste the link and choose a destination.
3. The first time, your browser opens. Sign in to Google and allow access. The download then starts.

`start.bat` installs Python if it is missing, and the downloader installs the latest rclone if it is missing.

The browser sign-in uses rclone's shared Google app, which rclone says will be heavily rate limited from 1 April 2027. For faster, more reliable access, [create your own client ID](https://rclone.org/drive/#making-your-own-client-id) and set up the remote with `rclone config`. You can reuse that setup on another computer by copying its `rclone.conf` next to `main.py` (`rclone config file` shows where it is).

**Keep `rclone.conf` private.** It gives access to your Google Drive. Never upload it, and delete it from computers that are not yours.

---

## Requirements

1. **Python 3.8+**
2. **rclone** (installed automatically in `~/.gdrive-dl` if it is missing)
3. A configured Google Drive remote in rclone (default name: `gdrive`)

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/codeby-arsb/google-drive-downloader.git
cd google-drive-downloader
```

### 2. Install rclone
* **macOS**: `brew install rclone` (or `sudo -v ; curl https://rclone.org/install.sh | sudo bash`)
* **Windows**: `winget install Rclone.Rclone` (or download from [rclone.org](https://rclone.org/downloads/))
* **Linux**: `sudo apt install rclone`

### 3. Link Your Google Drive
Run the interactive rclone setup in your terminal:
```bash
rclone config
```
1. Type `n` for **New remote**.
2. **Name**: `gdrive` *(matches `RCLONE_REMOTE = "gdrive"` in `main.py`)*.
3. **Storage type**: Type `drive` for **Google Drive**.
4. Press `Enter` through Client ID & Client Secret (or provide your own if preferred).
5. **Scope**: Choose `drive.readonly` (Read-only access) or press `Enter` for full access.
6. **Auto config**: `y` (opens your web browser to sign in and authorize).
7. Type `q` to quit config.

*(See [docs/setup.md](docs/setup.md) for detailed step-by-step instructions).*

---

## Configuration

This is optional if you pass the link and destination when you run it. To save defaults, open [`main.py`](main.py) and edit the configuration block at the top:

```python
# Base directory where downloaded folders will be stored
BASE_PATH = "~/Downloads"

# Google Drive URL -> local folder name ("" uses the name from Google Drive)
DOWNLOADS = {
    "https://drive.google.com/drive/folders/YOUR_FOLDER_ID": "",
    "https://drive.google.com/drive/folders/ANOTHER_FOLDER_ID": "Event Photos",
}

# Name of the rclone remote
RCLONE_REMOTE = "gdrive"

# Number of simultaneous file transfers
TRANSFERS = 8

# Number of parallel file checkers
CHECKERS = 8
```

---

## How to Run

Pass the link and where to save it. Keep the quotes, because links contain characters that terminals treat specially:

```bash
python main.py "https://drive.google.com/drive/folders/YOUR_FOLDER_ID" --to "~/Downloads"
```

You can pass several links at once. Without `--to`, folders are saved to `BASE_PATH`.

Running `python main.py` without a link (or pressing **F5** in VS Code) downloads the folders in `DOWNLOADS`. If `DOWNLOADS` is empty, it asks you to paste a link and choose a destination.

### Dry Run (Preview Only)
To inspect the files that would be downloaded without transferring any data:
```bash
python main.py --dry-run
```

---

## Multiple Folders & Directory Structure

Each entry in `DOWNLOADS` is downloaded into its own folder under `BASE_PATH`:

```text
BASE_PATH/
├── Project Assets/
│   ├── Document.pdf
│   └── Branding/
│       └── logo.png
└── Event Photos/
    ├── Photo1.jpg
    └── Video.mp4
```

---

## Resumption & Existing Files

- **Stopping**: Press `Ctrl+C` at any time. The script exits cleanly.
- **Resuming**: Simply run the same command again. rclone compares local files against Google Drive metadata, automatically skips unchanged completed files, and resumes downloading remaining or interrupted items.

---

## Platform Path Examples

- **macOS / Linux**:
  ```python
  BASE_PATH = "~/Downloads"
  # or
  BASE_PATH = "/Volumes/ExternalSSD/Downloads"
  ```

- **Windows**:
  ```python
  BASE_PATH = r"C:\Users\YourName\Downloads"
  # or
  BASE_PATH = r"D:\Google Drive Downloads"
  ```

---

## Troubleshooting

- **`rclone was not found in your system PATH`**: Install rclone and ensure it is in your system PATH.
- **`The rclone remote 'gdrive' was not found`**: Run `rclone config` and create a Google Drive remote named `gdrive`.
- **`Invalid Google Drive folder URL or ID`**: Ensure the URL has the format `https://drive.google.com/drive/folders/<FOLDER_ID>` or `https://drive.google.com/open?id=<FOLDER_ID>`.
- **`Could not read the folder name`**: The link is not public and your rclone account cannot see the folder. Check the link, or type a name for it in `DOWNLOADS`.

---

## Testing

Run the automated test suite:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

pytest -v
```

---

## License

This project is licensed under the [MIT License](LICENSE).
