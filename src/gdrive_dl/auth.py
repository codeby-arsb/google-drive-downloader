"""Google OAuth 2.0 authentication handling for gdrive-dl."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from gdrive_dl import config

logger = logging.getLogger(__name__)

# Minimum practical Google Drive scope: read-only access to files, metadata, and folders.
# Does NOT permit file creation, editing, sharing changes, or deletion.
SCOPES: List[str] = ["https://www.googleapis.com/auth/drive.readonly"]


class AuthenticationError(Exception):
    """Base exception for authentication failures."""
    pass


class CredentialsNotFoundError(AuthenticationError):
    """Raised when the OAuth client secrets file cannot be found."""

    def __init__(self, expected_path: Path, message: Optional[str] = None) -> None:
        self.expected_path = expected_path
        if not message:
            message = (
                "Google Drive authentication setup required.\n\n"
                "OAuth client credentials were not found.\n\n"
                f"Please place your Google OAuth credentials file at:\n"
                f"  {expected_path}\n\n"
                "See the authentication setup documentation in docs/auth_setup.md for instructions.\n\n"
                "Then run:\n"
                "  gdrive-dl login"
            )
        super().__init__(message)


class InvalidTokenError(AuthenticationError):
    """Raised when the stored token is invalid, revoked, or cannot be refreshed."""
    pass


def find_client_secrets_file(custom_path: Optional[Path | str] = None) -> Path:
    """Find the OAuth client secrets JSON file.

    Checks:
    1. custom_path (if provided)
    2. config.get_credentials_path() (e.g. ~/Library/Application Support/gdrive-dl/credentials.json)
    3. Any file matching client_secret*.json in the application directory.

    Raises:
        CredentialsNotFoundError: If no valid credentials file is located.
    """
    if custom_path:
        path = Path(custom_path).expanduser().resolve()
        if path.is_file():
            return path
        raise CredentialsNotFoundError(
            expected_path=path,
            message=f"Provided credentials file not found: {path}",
        )

    default_creds_path = config.get_credentials_path()
    if default_creds_path.is_file():
        return default_creds_path

    app_dir = config.get_app_dir()
    if app_dir.is_dir():
        for candidate in app_dir.glob("client_secret*.json"):
            if candidate.is_file():
                return candidate

    raise CredentialsNotFoundError(expected_path=default_creds_path)


def save_token(credentials: Credentials, token_path: Optional[Path] = None) -> Path:
    """Persist OAuth credentials securely to the local token cache file."""
    if token_path is None:
        token_path = config.get_token_path()

    config.ensure_app_dir()
    token_json = credentials.to_json()

    # Write token file
    token_path.write_text(token_json, encoding="utf-8")

    # Set user-only read/write permissions on Unix-like systems (macOS / Linux)
    if sys.platform != "win32":
        try:
            os.chmod(token_path, 0o600)
        except OSError:
            pass

    return token_path


def load_cached_credentials(token_path: Optional[Path] = None) -> Optional[Credentials]:
    """Load cached OAuth credentials from token file, refreshing them if necessary.

    Returns:
        Credentials if valid or successfully refreshed, None otherwise.
    """
    if token_path is None:
        token_path = config.get_token_path()

    if not token_path.is_file():
        return None

    try:
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    except Exception as e:
        logger.debug("Failed to load token file %s: %s", token_path, e)
        return None

    if not creds:
        return None

    if creds.valid:
        return creds

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            save_token(creds, token_path)
            return creds
        except Exception as e:
            logger.debug("Failed to refresh expired token: %s", e)
            return None

    return None


def get_authenticated_credentials(
    credentials_file: Optional[Path | str] = None,
    allow_interactive: bool = False,
) -> Credentials:
    """Retrieve valid credentials for Google Drive API operations.

    Args:
        credentials_file: Optional path to client_secrets JSON file.
        allow_interactive: Whether to trigger interactive browser login if not authenticated.

    Returns:
        Valid google.oauth2.credentials.Credentials.

    Raises:
        AuthenticationError: If credentials are not available or invalid and interactive login is disabled.
    """
    cached = load_cached_credentials()
    if cached and cached.valid:
        return cached

    if not allow_interactive:
        raise AuthenticationError(
            "Authentication required. Please run 'gdrive-dl login' to authenticate your account."
        )

    creds, _ = login(credentials_file=credentials_file)
    return creds


def login(
    credentials_file: Optional[Path | str] = None,
    port: int = 0,
) -> Tuple[Credentials, bool]:
    """Perform or verify Google OAuth 2.0 login.

    Args:
        credentials_file: Optional path to client credentials JSON file.
        port: Port for local loopback server (0 for random available port).

    Returns:
        Tuple of (Credentials, is_new_login: bool).

    Raises:
        CredentialsNotFoundError: If client credentials file is missing.
        AuthenticationError: If the OAuth flow fails.
    """
    # 1. Check if existing token is already valid
    cached = load_cached_credentials()
    if cached and cached.valid:
        return cached, False

    # 2. Locate client secrets JSON
    client_secrets = find_client_secrets_file(credentials_file)

    # 3. Initialize InstalledAppFlow for desktop applications
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(client_secrets),
            scopes=SCOPES,
        )
    except Exception as e:
        raise AuthenticationError(f"Failed to read OAuth client secrets file: {e}") from e

    # 4. Run local loopback server to handle browser OAuth callback
    try:
        credentials = flow.run_local_server(
            port=port,
            prompt="consent",
            access_type="offline",
        )
    except Exception as e:
        raise AuthenticationError(f"OAuth authentication flow failed: {e}") from e

    # 5. Persist credentials locally
    save_token(credentials)
    return credentials, True


def get_auth_status(token_path: Optional[Path] = None) -> Dict[str, Any]:
    """Inspect current authentication and configuration state without logging in."""
    if token_path is None:
        token_path = config.get_token_path()

    creds_path = config.get_credentials_path()
    app_dir = config.get_app_dir()

    status: Dict[str, Any] = {
        "authenticated": False,
        "token_exists": token_path.is_file(),
        "token_path": token_path,
        "credentials_path": creds_path,
        "credentials_exist": creds_path.is_file(),
        "app_dir": app_dir,
        "scopes": SCOPES,
        "status_message": "Unauthenticated",
    }

    if status["token_exists"]:
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
            if creds.valid:
                status["authenticated"] = True
                status["status_message"] = "Authenticated (Active)"
            elif creds.expired and creds.refresh_token:
                status["authenticated"] = True
                status["status_message"] = "Authenticated (Token expired, refreshable)"
            else:
                status["status_message"] = "Token invalid or expired (Re-authentication required)"
        except Exception:
            status["status_message"] = "Token file corrupted (Re-authentication required)"

    return status
