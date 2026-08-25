"""Google OAuth 2.0 authentication handling (Interface / Stub)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional


SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


class AuthenticationError(Exception):
    """Raised when authentication fails or credentials are invalid."""
    pass


def get_credentials(credentials_file: Optional[Path] = None) -> Any:
    """Retrieve or refresh valid user Google OAuth credentials.

    Note: This is a placeholder interface for Phase 2 implementation.
    """
    raise NotImplementedError(
        "OAuth authentication is not yet implemented. This will be available in Phase 2."
    )


def login_flow(credentials_file: Optional[Path] = None) -> None:
    """Initiate local server OAuth 2.0 browser login flow.

    Note: This is a placeholder interface for Phase 2 implementation.
    """
    raise NotImplementedError(
        "OAuth login flow is not yet implemented. This will be available in Phase 2."
    )
