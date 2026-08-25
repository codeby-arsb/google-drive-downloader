# Google Drive Downloader (`gdrive-dl`)

A fast, lightweight, and reliable Python wrapper around **[rclone](https://rclone.org/)** for downloading Google Drive folders directly to the local filesystem without browser-generated ZIPs.

---

## Motivation & Architecture

Downloading large Google Drive folders through a web browser is often slow and bundles files into fragmented, error-prone ZIP archives. 

This utility provides a clean, personal VS Code workflow that delegates file transfers to **rclone** — an industry-standard, high-performance cloud sync engine:

- **Parallel Transfers**: Downloads multiple files simultaneously (`TRANSFERS = 8`).
- **Resumable Transfers**: Interrupted downloads automatically resume where they left off.
- **Skip Unchanged Files**: Files already completely downloaded are skipped automatically without re-downloading.
- **Batch Processing**: Queue multiple Google Drive folders with custom local directory names in a single run.
- **Zero Heavy Dependencies**: Uses Python standard library only.

```text
main.py (Configuration & URL Parsing)
    ↓
rclone subprocess (copy remote: dest --drive-root-folder-id <id>)
    ↓
Google Drive (Multi-threaded streaming, resume, live progress)
```

---

## Quickstart Workflow

### 1. Prerequisites
Install `rclone` and link your Google Drive remote:

* **macOS**: `brew install rclone` (or `sudo -v ; curl https://rclone.org/install.sh | sudo bash`)
* **Windows**: `winget install Rclone.Rclone`
* **Linux**: `sudo apt install rclone`

Then configure your Google Drive remote named `gdrive`:
```bash
rclone config
```
*(See [docs/setup.md](docs/setup.md) for detailed step-by-step setup instructions).*

---

### 2. Configure `main.py`
Open [`main.py`](main.py) in VS Code and edit the settings at the top:

```python
# Local base destination directory
BASE_PATH = "/Users/akashramsb/Downloads"

# Google Drive URL -> local folder name
DOWNLOADS = {
    "https://drive.google.com/drive/folders/1FI--QhRRfHm9yNA5wad9hK4ZvjD_aKbD?usp=sharing": "Novigo",
    "https://drive.google.com/drive/folders/XXXXXXXX": "Synergia 2025",
}

# rclone remote name
RCLONE_REMOTE = "gdrive"

# Number of simultaneous file transfers
TRANSFERS = 8

# Number of parallel checkers
CHECKERS = 8
```

---

### 3. Run
Run the script directly from your terminal or press **F5** in VS Code:

```bash
python main.py
```

To preview transfers without downloading any files:
```bash
python main.py --dry-run
```

---

## Multiple Downloads & Destination Layout

Each folder in `DOWNLOADS` is downloaded into its own directory under `BASE_PATH`:

```text
BASE_PATH/
├── Novigo/
│   ├── Document.pdf
│   └── Assets/
│       └── image.png
└── Synergia 2025/
    ├── Photo1.jpg
    └── Video.mp4
```

---

## Resumption & Interruption Handling

- **Stopping a download**: Press `Ctrl+C` at any time. The process exits safely.
- **Resuming a download**: Simply run `python main.py` again. rclone will check existing files, skip unchanged completed files, and resume the remaining items.

---

## Platform Path Examples

- **macOS / Linux**:
  ```python
  BASE_PATH = "/Users/akashramsb/Downloads"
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

## Development & Testing

Run unit tests:
```bash
# Create venv & install pytest
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run test suite
pytest -v
```

---

## License

This project is licensed under the [MIT License](LICENSE).
