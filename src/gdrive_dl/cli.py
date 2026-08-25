"""CLI entry point for gdrive-dl."""

from __future__ import annotations

import argparse
import sys
import time
import warnings
from typing import List, Optional

# Suppress harmless third-party runtime warnings before imports
warnings.filterwarnings("ignore")

from gdrive_dl import __version__, auth, config, downloader, drive, utils


def create_subcommand_parser() -> argparse.ArgumentParser:
    """Build parser for subcommands (login, download, list, config) and global help/version."""
    parser = argparse.ArgumentParser(
        prog="gdrive-dl",
        description="A cross-platform CLI tool to download Google Drive files and folders.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Quickstart:\n"
            "  gdrive-dl                              # Download target configured in config.py\n"
            "  gdrive-dl <URL>                        # Download target URL directly\n"
            "  gdrive-dl <URL> -o /path/to/downloads  # Download to specific directory\n"
            "  gdrive-dl --dry-run                    # Inspect contents without downloading\n"
        ),
    )

    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect remote contents and show summary without downloading",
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
        description="Initiate Google OAuth 2.0 login flow to obtain and store local credentials.",
    )
    login_parser.add_argument(
        "--credentials",
        metavar="PATH",
        help="Path to custom client secrets JSON file (defaults to config directory)",
    )

    # download command
    download_parser = subparsers.add_parser(
        "download",
        help="Download a Google Drive file or folder URL",
        description="Download files or folders from Google Drive to the local filesystem.",
    )
    download_parser.add_argument(
        "url",
        nargs="?",
        metavar="URL",
        help="Google Drive file or folder URL / ID (defaults to config.py if omitted)",
    )
    download_parser.add_argument(
        "-o",
        "--output",
        metavar="DIR",
        help="Destination directory (overrides config.py)",
    )
    download_parser.add_argument(
        "--folder-name",
        metavar="NAME",
        help="Local folder name override (overrides config.py)",
    )
    download_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect remote contents and show summary without downloading",
    )

    # list command
    list_parser = subparsers.add_parser(
        "list",
        help="List contents of a Google Drive folder URL",
        description="Inspect remote Google Drive folder structure without downloading.",
    )
    list_parser.add_argument(
        "url",
        nargs="?",
        metavar="URL",
        help="Google Drive folder URL / ID (defaults to config.py if omitted)",
    )
    list_parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="List subfolders recursively",
    )

    # config command
    subparsers.add_parser(
        "config",
        help="View current configuration and authentication status",
        description="Display authentication status, paths, and active configuration settings.",
    )

    return parser


def create_direct_parser() -> argparse.ArgumentParser:
    """Build lightweight parser for direct top-level download commands: gdrive-dl <URL> [-o DIR]."""
    parser = argparse.ArgumentParser(
        prog="gdrive-dl",
        add_help=False,
    )
    parser.add_argument(
        "target_url",
        nargs="?",
        metavar="URL",
        help="Google Drive file or folder URL",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="DIR",
        help="Destination directory",
    )
    parser.add_argument(
        "--folder-name",
        metavar="NAME",
        help="Local folder name override",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect remote contents without downloading",
    )
    return parser


def run_download_workflow(cfg: config.DownloadConfig, dry_run: bool = False) -> int:
    """Execute download or inspection workflow using resolved configuration."""
    if not cfg.drive_url:
        print("No Google Drive URL specified.\n")
        print("To download, specify a target:")
        print("  1. Set DRIVE_URL in config.py")
        print("  2. Or pass a URL directly on the command line:")
        print("     gdrive-dl \"https://drive.google.com/drive/folders/...\"\n")
        print("Run 'gdrive-dl --help' for more options.")
        return 1

    try:
        # Validate URL format before attempting authentication
        drive.parse_drive_url(cfg.drive_url)
    except drive.InvalidDriveURLError as e:
        print(f"Error: {e}")
        return 1

    try:
        creds = auth.get_authenticated_credentials(allow_interactive=False)
    except auth.AuthenticationError as e:
        print("Google Drive Authentication Required.\n")
        print(f"{e}\n")
        print("Please authenticate first by running:\n  gdrive-dl login")
        return 1

    client = drive.DriveClient(credentials=creds)

    try:
        # 1. Inspect remote resource & traverse hierarchy
        summary = client.inspect_target(
            url_or_id=cfg.drive_url,
            destination_root=cfg.destination,
            folder_name_override=cfg.folder_name,
        )

        if dry_run:
            output = client.format_inspection_summary(summary)
            print(output)
            return 0

        # 2. Execute active resumable download
        engine = downloader.Downloader(drive_client=client)
        result = engine.download_tree(summary=summary, destination_root=cfg.destination)

        # 3. Render final summary report
        print("\n" + "─" * 60)
        if result.interrupted:
            print("Download paused.")
            print(f"Completed:  {result.completed_files} files")
            print(f"Skipped:    {result.skipped_files} files")
            print(f"Downloaded: {utils.format_bytes(result.total_downloaded_bytes)}")
            print("\nPartial files preserved. Run the same command again to resume.")
            return 130

        if result.failed_files > 0:
            print("Download finished with errors")
            print(f"Completed:  {result.completed_files}")
            print(f"Skipped:    {result.skipped_files}")
            print(f"Failed:     {result.failed_files}\n")
            print("Failed files:")
            for idx, (fname, err_msg) in enumerate(result.failed_items, 1):
                print(f"  {idx}. {fname}: {err_msg}")
            print("\nRun the same command again to retry failed files.")
            return 1

        avg_speed = (
            result.total_downloaded_bytes / result.duration_seconds
            if result.duration_seconds > 0
            else 0.0
        )
        duration_mins = int(result.duration_seconds // 60)
        duration_secs = int(result.duration_seconds % 60)
        time_str = f"{duration_mins}m {duration_secs}s" if duration_mins > 0 else f"{duration_secs}s"

        print("Download complete")
        print(f"Completed:  {result.completed_files} / {result.total_files} files")
        if result.skipped_files > 0:
            print(f"Skipped:    {result.skipped_files} already complete / unsupported")
        print(f"Failed:     0")
        print(f"\nDownloaded: {utils.format_bytes(result.total_downloaded_bytes)}")
        print(f"Time:       {time_str}")
        print(f"Average:    {utils.format_bytes(avg_speed)}/s")
        print(f"\nDestination:\n  {summary.destination_path}")
        print("─" * 60)
        return 0

    except drive.InvalidDriveURLError as e:
        print(f"Error: {e}")
        return 1
    except drive.ResourceNotFoundError as e:
        print(f"Error: {e}")
        return 1
    except drive.DriveError as e:
        print(f"Drive API Error: {e}")
        return 1
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return 1


def cmd_login(args: argparse.Namespace) -> int:
    """Handle 'login' command."""
    try:
        credentials_file = getattr(args, "credentials", None)
        print("Google Drive Authentication\n")
        creds, is_new_login = auth.login(credentials_file=credentials_file)

        if is_new_login:
            print("✓ Authentication successful!\n")
            print("Credentials saved locally to:")
            print(f"  {config.get_token_path()}\n")
        else:
            print("✓ Already authenticated with valid credentials.\n")
            print("Token cache:")
            print(f"  {config.get_token_path()}\n")

        print("You can now use:")
        print("  gdrive-dl list <drive-url>")
        print("  gdrive-dl download <drive-url>")
        return 0

    except auth.CredentialsNotFoundError as e:
        print(str(e))
        return 1
    except auth.AuthenticationError as e:
        print(f"Authentication error: {e}")
        return 1
    except Exception as e:
        print(f"An unexpected error occurred during authentication: {e}")
        return 1


def cmd_download(args: argparse.Namespace) -> int:
    """Handle 'download' command."""
    url = getattr(args, "url", None)
    output = getattr(args, "output", None)
    folder_name = getattr(args, "folder_name", None)
    dry_run = getattr(args, "dry_run", False)
    cfg = config.resolve_config(cli_url=url, cli_destination=output, cli_folder_name=folder_name)
    return run_download_workflow(cfg, dry_run=dry_run)


def cmd_list(args: argparse.Namespace) -> int:
    """Handle 'list' command."""
    url = getattr(args, "url", None)
    cfg = config.resolve_config(cli_url=url)
    if not cfg.drive_url:
        print("No Google Drive URL specified for listing.\n")
        print("Specify a URL via CLI or config.py:\n  gdrive-dl list \"https://drive.google.com/drive/folders/...\"")
        return 1
    return run_download_workflow(cfg, dry_run=True)


def cmd_config(args: argparse.Namespace) -> int:
    """Handle 'config' command."""
    auth_status = auth.get_auth_status()
    user_cfg = config.resolve_config()

    creds_state = "Found" if auth_status["credentials_exist"] else "Missing (place credentials.json here)"
    token_state = "Found" if auth_status["token_exists"] else "Not created (run 'gdrive-dl login')"
    user_config_file = config.find_user_config_file()
    config_file_display = str(user_config_file) if user_config_file else "None found (using defaults)"

    print("Google Drive Downloader Configuration\n")
    print("Authentication:")
    print(f"  Status:                 {auth_status['status_message']}")
    print(f"  OAuth Scope:            {', '.join(auth_status['scopes'])}")
    print("\nPaths:")
    print(f"  Configuration Dir:      {auth_status['app_dir']}")
    print(f"  Credentials Location:   {auth_status['credentials_path']} [{creds_state}]")
    print(f"  Token Cache Location:   {auth_status['token_path']} [{token_state}]")
    print(f"  User Config File:       {config_file_display}")
    print("\nActive Settings (config.py / CLI):")
    print(f"  DRIVE_URL:              {user_cfg.drive_url or '(Not set)'}")
    print(f"  DESTINATION:            {user_cfg.destination}")
    print(f"  FOLDER_NAME:            {user_cfg.folder_name or '(Auto-detect from Google Drive)'}")
    return 0


def create_parser() -> argparse.ArgumentParser:
    """Compatibility alias for create_subcommand_parser."""
    return create_subcommand_parser()


def main(argv: Optional[List[str]] = None) -> int:
    """CLI main entry point."""
    if argv is None:
        argv = sys.argv[1:]

    # 1. Zero arguments provided -> execute download workflow using config.py
    if not argv:
        cfg = config.resolve_config()
        return run_download_workflow(cfg)

    # 2. Check if first argument is a known subcommand or standard help/version flag
    known_commands = {"login", "download", "list", "config"}
    first_arg = argv[0]

    if first_arg in known_commands:
        sub_parser = create_subcommand_parser()
        args = sub_parser.parse_args(argv)
        handlers = {
            "login": cmd_login,
            "download": cmd_download,
            "list": cmd_list,
            "config": cmd_config,
        }
        handler = handlers.get(args.command)
        if handler:
            return handler(args)

    if first_arg in {"-h", "--help", "-v", "--version"}:
        sub_parser = create_subcommand_parser()
        sub_parser.parse_args(argv)
        return 0

    # 3. Direct execution: gdrive-dl <URL> [-o DIR] [--folder-name NAME] [--dry-run]
    direct_parser = create_direct_parser()
    args = direct_parser.parse_args(argv)
    cfg = config.resolve_config(
        cli_url=args.target_url,
        cli_destination=args.output,
        cli_folder_name=args.folder_name,
    )
    dry_run = getattr(args, "dry_run", False)
    return run_download_workflow(cfg, dry_run=dry_run)


if __name__ == "__main__":
    sys.exit(main())
