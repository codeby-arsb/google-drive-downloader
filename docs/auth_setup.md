# Google Drive Authentication Setup Guide

`gdrive-dl` uses Google's official OAuth 2.0 protocol to securely access Google Drive files and folders on your behalf. This guide explains how to configure your own Google Cloud OAuth credentials and authenticate the CLI.

---

## 1. Prerequisites: Google Cloud Project Setup

To use the Google Drive API with your own account:

### Step 1: Create a Google Cloud Project
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project dropdown in the top bar and select **New Project**.
3. Name your project (e.g., `gdrive-dl-personal`) and click **Create**.

### Step 2: Enable the Google Drive API
1. In the Google Cloud Console, navigate to **APIs & Services** > **Library**.
2. Search for `Google Drive API`.
3. Click on **Google Drive API** and click **Enable**.

### Step 3: Configure the OAuth Consent Screen
1. Navigate to **APIs & Services** > **OAuth consent screen**.
2. Select **External** (or **Internal** if using Google Workspace) and click **Create**.
3. Fill in the required basic app details:
   - **App name**: `gdrive-dl`
   - **User support email**: Your Google email
   - **Developer contact information**: Your Google email
4. Click **Save and Continue**.
5. On the **Scopes** page:
   - Click **Add or Remove Scopes**.
   - Select `.../auth/drive.readonly` (Read-only access to Drive).
   - Click **Update**, then **Save and Continue**.
6. On the **Test users** page:
   - Click **Add Users**.
   - Add your Google account email address.
   - Click **Save and Continue**, then back to Dashboard.

### Step 4: Create OAuth Desktop Client ID
1. Navigate to **APIs & Services** > **Credentials**.
2. Click **Create Credentials** > **OAuth client ID**.
3. For **Application type**, select **Desktop app**.
4. Set the name to `gdrive-dl Desktop Client`.
5. Click **Create**.
6. A dialog will appear with your Client ID and Client Secret. Click **Download JSON**.

---

## 2. Placing Your Credentials File

Rename the downloaded JSON file to `credentials.json` (or leave it as `client_secret_*.json`) and place it in the platform-appropriate application directory:

| Operating System | Target Directory | Expected Filepath |
| :--- | :--- | :--- |
| **macOS** | `~/Library/Application Support/gdrive-dl/` | `~/Library/Application Support/gdrive-dl/credentials.json` |
| **Windows** | `%APPDATA%\gdrive-dl\` | `C:\Users\<Username>\AppData\Roaming\gdrive-dl\credentials.json` |
| **Linux / BSD** | `~/.config/gdrive-dl/` | `~/.config/gdrive-dl/credentials.json` |

*Alternatively, you can provide any custom path using the `--credentials` flag during login:*
```bash
gdrive-dl login --credentials /path/to/downloaded_client_secret.json
```

---

## 3. Authenticating with Google Drive

Once your credentials file is placed, run:

```bash
gdrive-dl login
```

### What happens during login:
1. `gdrive-dl` launches a secure local loopback server (`http://localhost:<port>`).
2. Your default web browser will open Google's official sign-in page.
3. Sign in to your authorized Google account and grant read-only Drive permissions.
4. Google returns an authorization code to the local loopback server.
5. `gdrive-dl` exchanges the code for OAuth 2.0 access and refresh tokens.
6. The token is saved to `token.json` inside your local application directory.

---

## 4. Checking Authentication Status

To view current authentication status and configuration directories:

```bash
gdrive-dl config
```

Example output:
```text
Google Drive Downloader Configuration

Authentication:
  Status:                 Authenticated (Active)
  OAuth Scope:            https://www.googleapis.com/auth/drive.readonly

Paths:
  Configuration Dir:      /Users/username/Library/Application Support/gdrive-dl
  Credentials Location:   /Users/username/Library/Application Support/gdrive-dl/credentials.json [Found]
  Token Cache Location:   /Users/username/Library/Application Support/gdrive-dl/token.json [Found]
```

---

## 5. Token Storage & Security Considerations

- **Least-Privilege Scope**: `gdrive-dl` strictly requests `https://www.googleapis.com/auth/drive.readonly`. It cannot create, edit, rename, share, or delete any files in your Google Drive.
- **Local Storage**: Your OAuth tokens and client secrets are stored exclusively in your local OS application directory (`token.json`), outside of the Git repository.
- **File Permissions**: On macOS and Linux, token cache files are saved with restricted `0600` (read/write only by the current user) file permissions.
- **Git Protection**: `.gitignore` is configured to prevent accidental commits of `credentials.json`, `token.json`, and `client_secret*.json`.
- **No Password Handling**: `gdrive-dl` never prompts for, transmits, or stores Google passwords. Authentication is handled directly by Google in your browser.

---

## 6. Changing Accounts or Revoking Access

- **Switching Accounts / Re-authenticating**: Delete `token.json` from your config directory and run `gdrive-dl login`.
- **Revoking Access Remotely**: You can revoke access anytime via [Google Account Security](https://myaccount.google.com/permissions).
