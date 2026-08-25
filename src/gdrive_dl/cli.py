"""CLI entry point for gdrive-dl."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from gdrive_dl import __version__


def create_parser() -> argparse.ArgumentParser:
    """Build and return the top-level argument parser for gdrive-dl."""
    parser = argparse.ArgumentParser(
        prog="gdrive-dl",
        description="A cross-platform CLI tool to download Google Drive files and folders.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(
        title="commands",
        dest="command",
        help="Available commands",
    )

    # login command
    login_parser = subparsers.add_parser(
        "login",
        help="Authenticate with Google Drive via OAuth 2.0",
        description="Initiate Google OAuth 2.0 login flow to obtain credentials.",
    )
    login_parser.add_argument(
        "--credentials",
        metavar="PATH",
        help="Path to custom client_secret.json file",
    )

    # download command
    download_parser = subparsers.add_parser(
        "download",
        help="Download a Google Drive file or folder URL",
        description="Download files or folders from Google Drive to the local filesystem.",
    )
    download_parser.add_argument(
        "url",
        metavar="URL",
        help="Google Drive file or folder URL / ID",
    )
    download_parser.add_argument(
        "-o",
        "--output",
        metavar="DIR",
        default=".",
        help="Destination directory (default: current directory)",
    )
    download_parser.add_argument(
        "--no-recursive",
        action="store_true",
        help="Do not traverse subfolders recursively",
    )
    download_parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Do not resume partial downloads",
    )

    # list command
    list_parser = subparsers.add_parser(
        "list",
        help="List contents of a Google Drive folder URL",
        description="Inspect remote Google Drive folder structure without downloading.",
    )
    list_parser.add_argument(
        "url",
        metavar="URL",
        help="Google Drive folder URL / ID",
    )
    list_parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="List subfolders recursively",
    )

    # config command
    config_parser = subparsers.add_parser(
        "config",
        help="View or update gdrive-dl configuration",
        description="Manage local configuration and default settings.",
    )
    config_parser.add_argument(
        "--show",
        action="store_true",
        help="Display current configuration settings",
    )

    return parser


def cmd_login(args: argparse.Namespace) -> int:
    """Handle 'login' command."""
    print("gdrive-dl: Google OAuth 2.0 authentication is not yet implemented (Phase 2).")
    return 1


def cmd_download(args: argparse.Namespace) -> int:
    """Handle 'download' command."""
    print(f"gdrive-dl: Download engine is not yet implemented (Phase 2). Target: {args.url}")
    return 1


def cmd_list(args: argparse.Namespace) -> int:
    """Handle 'list' command."""
    print(f"gdrive-dl: Remote folder listing is not yet implemented (Phase 2). Target: {args.url}")
    return 1


def cmd_config(args: argparse.Namespace) -> int:
    """Handle 'config' command."""
    print("gdrive-dl: Configuration management is not yet implemented (Phase 2).")
    return 1


def main(argv: Optional[List[str]] = None) -> int:
    """CLI main entry point."""
    parser = create_parser()

    if argv is None:
        argv = sys.argv[1:]

    # Default to showing help if no arguments provided
    if not argv:
        parser.print_help()
        return 0

    args = parser.parse_args(argv)

    handlers = {
        "login": cmd_login,
        "download": cmd_download,
        "list": cmd_list,
        "config": cmd_config,
    }

    handler = handlers.get(args.command)
    if handler:
        return handler(args)

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
