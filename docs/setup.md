# Setup & Installation Guide

This project is a lightweight Python wrapper that coordinates downloads via **rclone** — a battle-tested, high-performance cloud sync engine.

---

## 1. Install rclone

### macOS
Using [Homebrew](https://brew.sh/):
```bash
brew install rclone
```
Or using the official install script:
```bash
sudo -v ; curl https://rclone.org/install.sh | sudo bash
```

### Windows
Using [winget](https://learn.microsoft.com/en-us/windows/package-manager/winget/):
```powershell
winget install Rclone.Rclone
```
Or download the zip executable directly from [rclone.org/downloads](https://rclone.org/downloads/) and add `rclone.exe` to your `PATH`.

### Linux (Ubuntu/Debian)
```bash
sudo apt update && sudo apt install rclone
```

---

## 2. Configure Your Google Drive Remote in rclone

Run the interactive rclone setup in your terminal:

```bash
rclone config
```

Follow these simple prompts:

1. Type `n` for **New remote**.
2. **Name**: `gdrive` *(this matches `RCLONE_REMOTE = "gdrive"` in `main.py`)*.
3. **Storage type**: Type `drive` or select the number for **Google Drive**.
4. **Client ID**: Press `Enter` (leave blank to use rclone's default, or paste your custom client ID).
5. **Client Secret**: Press `Enter` (leave blank, or paste your custom secret).
6. **Scope**: Choose `drive.readonly` (Read-only access) or press `Enter` for full access.
7. **Service Account Credentials**: Press `Enter` (leave blank).
8. **Edit advanced config**: `n` (No).
9. **Use web browser to automatically authenticate**: `y` (Yes).
   - Your default browser will open Google's login page.
   - Log in and click **Allow**.
10. **Configure this as a Shared Drive (Team Drive)**: `n` (No).
11. **Keep this "gdrive" remote?**: `y` (Yes).
12. Type `q` to **Quit config**.

---

## 3. Run Google Drive Downloader

Pass the link and destination:

```bash
python main.py "https://drive.google.com/drive/folders/YOUR_FOLDER_ID" --to "~/Downloads"
```

Or save them in `main.py`:

1. Open [`main.py`](../main.py) in VS Code.
2. Configure your local destination directory and Google Drive folder URLs:
   ```python
   BASE_PATH = "~/Downloads"

   DOWNLOADS = {
       "https://drive.google.com/drive/folders/YOUR_FOLDER_ID": "",
       "https://drive.google.com/drive/folders/ANOTHER_FOLDER_ID": "Event Photos",
   }
   ```
   Leave the name as `""` to use the folder's own name from Google Drive.
3. Run directly:
   ```bash
   python main.py
   ```
   *(Or press **F5** in VS Code)*.

---

## 4. How rclone Handles Resumes & Existing Files

* **Completed Files**: rclone automatically compares local file sizes and modification timestamps against Google Drive metadata. Files that are already completely downloaded and unchanged are **skipped automatically**.
* **Interrupted Transfers**: If you press `Ctrl+C` or lose network connection, running the same command again will automatically resume downloading the remaining files.
