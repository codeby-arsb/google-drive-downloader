"""gdrive-dl: Cross-platform command-line utility for downloading Google Drive files and folders."""

import warnings

# Suppress harmless third-party runtime warnings (e.g. system OpenSSL/LibreSSL and library EOL notices on legacy interpreters)
warnings.filterwarnings("ignore", category=FutureWarning, module="google.auth")
warnings.filterwarnings("ignore", category=FutureWarning, module="google.oauth2")
warnings.filterwarnings("ignore", message=".*NotOpenSSLWarning.*")

__version__ = "0.1.0"
__all__ = ["__version__"]
