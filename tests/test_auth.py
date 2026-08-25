"""Unit tests for Google OAuth 2.0 authentication module."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from google.oauth2.credentials import Credentials

from gdrive_dl import auth, config


@pytest.fixture
def fake_app_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fixture providing an isolated fake application directory outside repo."""
    app_dir = tmp_path / "gdrive_dl_config"
    app_dir.mkdir()
    monkeypatch.setattr(config, "get_app_dir", lambda: app_dir)
    return app_dir


@pytest.fixture
def mock_credentials_file(fake_app_dir: Path) -> Path:
    """Fixture creating a mock credentials.json."""
    creds_path = fake_app_dir / "credentials.json"
    dummy_data = {
        "installed": {
            "client_id": "test-client-id.apps.googleusercontent.com",
            "client_secret": "test-client-secret",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }
    creds_path.write_text(json.dumps(dummy_data), encoding="utf-8")
    return creds_path


def test_credential_path_resolution_default(fake_app_dir: Path, mock_credentials_file: Path):
    """Test default client credentials file discovery."""
    resolved = auth.find_client_secrets_file()
    assert resolved == mock_credentials_file


def test_credential_path_resolution_custom(tmp_path: Path):
    """Test custom client credentials path resolution."""
    custom_file = tmp_path / "custom_secret.json"
    custom_file.write_text('{"installed": {}}', encoding="utf-8")

    resolved = auth.find_client_secrets_file(custom_file)
    assert resolved == custom_file.resolve()


def test_credential_path_resolution_client_secret_pattern(fake_app_dir: Path):
    """Test finding client_secret_*.json if credentials.json is not present."""
    pattern_file = fake_app_dir / "client_secret_12345.json"
    pattern_file.write_text('{"installed": {}}', encoding="utf-8")

    resolved = auth.find_client_secrets_file()
    assert resolved == pattern_file


def test_missing_credentials_raises_error(fake_app_dir: Path):
    """Test that missing credentials raises CredentialsNotFoundError with informative message."""
    with pytest.raises(auth.CredentialsNotFoundError) as exc_info:
        auth.find_client_secrets_file()
    assert "Google Drive authentication setup required" in str(exc_info.value)
    assert str(config.get_credentials_path()) in str(exc_info.value)


def test_token_save_and_load(fake_app_dir: Path):
    """Test persisting and reading cached credentials."""
    token_path = fake_app_dir / "token.json"

    # Create mock Credentials
    mock_creds = MagicMock(spec=Credentials)
    mock_creds.to_json.return_value = json.dumps({
        "token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
        "client_id": "test-client.apps.googleusercontent.com",
    })
    mock_creds.valid = True

    saved_path = auth.save_token(mock_creds, token_path)
    assert saved_path == token_path
    assert token_path.is_file()

    with patch("google.oauth2.credentials.Credentials.from_authorized_user_file", return_value=mock_creds):
        loaded = auth.load_cached_credentials(token_path)
        assert loaded is not None
        assert loaded.valid is True


def test_load_cached_credentials_missing(fake_app_dir: Path):
    """Test load_cached_credentials returns None when token file does not exist."""
    token_path = fake_app_dir / "nonexistent_token.json"
    loaded = auth.load_cached_credentials(token_path)
    assert loaded is None


def test_token_refresh_when_expired(fake_app_dir: Path):
    """Test automatic token refresh when expired with valid refresh token."""
    token_path = fake_app_dir / "token.json"
    token_path.write_text('{"token": "old"}', encoding="utf-8")

    mock_creds = MagicMock(spec=Credentials)
    mock_creds.valid = False
    mock_creds.expired = True
    mock_creds.refresh_token = "valid-refresh-token"
    mock_creds.to_json.return_value = '{"token": "refreshed"}'

    def do_refresh(request):
        mock_creds.valid = True

    mock_creds.refresh.side_effect = do_refresh

    with patch("google.oauth2.credentials.Credentials.from_authorized_user_file", return_value=mock_creds):
        loaded = auth.load_cached_credentials(token_path)
        assert loaded is not None
        assert loaded.valid is True
        mock_creds.refresh.assert_called_once()


def test_corrupted_token_returns_none(fake_app_dir: Path):
    """Test corrupted token file is handled gracefully without crashing."""
    token_path = fake_app_dir / "token.json"
    token_path.write_text("invalid json content!", encoding="utf-8")

    loaded = auth.load_cached_credentials(token_path)
    assert loaded is None


def test_get_authenticated_credentials_non_interactive_raises(fake_app_dir: Path):
    """Test get_authenticated_credentials raises AuthenticationError when not authenticated."""
    with pytest.raises(auth.AuthenticationError) as exc_info:
        auth.get_authenticated_credentials(allow_interactive=False)
    assert "Authentication required" in str(exc_info.value)


def test_login_when_already_authenticated(fake_app_dir: Path):
    """Test login returns existing credentials without launching browser if already valid."""
    mock_creds = MagicMock(spec=Credentials)
    mock_creds.valid = True

    with patch.object(auth, "load_cached_credentials", return_value=mock_creds):
        creds, is_new = auth.login()
        assert creds == mock_creds
        assert is_new is False


def test_login_fresh_flow(fake_app_dir: Path, mock_credentials_file: Path):
    """Test fresh OAuth flow invocation with mocked InstalledAppFlow."""
    mock_creds = MagicMock(spec=Credentials)
    mock_creds.to_json.return_value = '{"token": "fresh"}'
    mock_creds.valid = True

    mock_flow = MagicMock()
    mock_flow.run_local_server.return_value = mock_creds

    with patch.object(auth, "load_cached_credentials", return_value=None), \
         patch("gdrive_dl.auth.InstalledAppFlow.from_client_secrets_file", return_value=mock_flow) as mock_flow_factory:
        creds, is_new = auth.login(credentials_file=mock_credentials_file)
        assert is_new is True
        assert creds == mock_creds
        mock_flow_factory.assert_called_once_with(str(mock_credentials_file), scopes=auth.SCOPES)
        mock_flow.run_local_server.assert_called_once_with(port=0, prompt="consent", access_type="offline")


def test_get_auth_status_unauthenticated(fake_app_dir: Path):
    """Test get_auth_status when no token is present."""
    status = auth.get_auth_status()
    assert status["authenticated"] is False
    assert status["token_exists"] is False
    assert status["status_message"] == "Unauthenticated"


def test_get_auth_status_authenticated(fake_app_dir: Path):
    """Test get_auth_status when valid token is present."""
    token_path = fake_app_dir / "token.json"
    token_path.write_text('{"token": "test"}', encoding="utf-8")

    mock_creds = MagicMock(spec=Credentials)
    mock_creds.valid = True

    with patch("google.oauth2.credentials.Credentials.from_authorized_user_file", return_value=mock_creds):
        status = auth.get_auth_status(token_path)
        assert status["authenticated"] is True
        assert "Active" in status["status_message"]


def test_sensitive_files_stored_outside_repo():
    """Verify application directory resolves outside the current workspace directory."""
    app_dir = config.get_app_dir()
    repo_dir = Path(__file__).parent.parent.resolve()
    assert not app_dir.is_relative_to(repo_dir)
