"""Google Drive API client, URL parsing, metadata retrieval, and recursive traversal."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from gdrive_dl import utils

logger = logging.getLogger(__name__)

# Google Drive MIME Type constants
MIME_FOLDER = "application/vnd.google-apps.folder"
MIME_SHORTCUT = "application/vnd.google-apps.shortcut"

# Standard Google Workspace native documents (require export/conversion)
GOOGLE_DOC_MIMES = {
    "application/vnd.google-apps.document": "Google Doc",
    "application/vnd.google-apps.spreadsheet": "Google Sheet",
    "application/vnd.google-apps.presentation": "Google Slides",
    "application/vnd.google-apps.drawing": "Google Drawing",
    "application/vnd.google-apps.form": "Google Form",
    "application/vnd.google-apps.script": "Google Apps Script",
    "application/vnd.google-apps.site": "Google Site",
    "application/vnd.google-apps.jam": "Google Jamboard",
}

# URL Parsing patterns
RE_FOLDER_URL = re.compile(r"/folders/([a-zA-Z0-9_-]+)")
RE_FILE_URL = re.compile(r"/file/d/([a-zA-Z0-9_-]+)")
RE_DOCS_URL = re.compile(r"/(?:document|spreadsheets|presentation)/d/([a-zA-Z0-9_-]+)")
RE_RAW_ID = re.compile(r"^[a-zA-Z0-9_-]{4,120}$")


class DriveError(Exception):
    """Base exception for Google Drive API operations."""
    pass


class InvalidDriveURLError(DriveError):
    """Raised when a Google Drive URL or resource ID is invalid."""
    pass


class ResourceNotFoundError(DriveError):
    """Raised when a Google Drive file or folder is not found or inaccessible."""
    pass


@dataclass
class ParsedDriveTarget:
    """Result of parsing a Google Drive URL or raw resource ID."""
    resource_id: str
    hint_type: str  # "folder", "file", "document", or "unknown"
    original_input: str


@dataclass
class DriveItem:
    """Metadata record for a Google Drive resource."""
    id: str
    name: str
    mime_type: str
    size: Optional[int] = None
    md5_checksum: Optional[str] = None
    modified_time: Optional[str] = None
    is_folder: bool = False
    is_google_doc: bool = False
    is_shortcut: bool = False
    shortcut_target_id: Optional[str] = None
    shortcut_target_mime_type: Optional[str] = None
    relative_path: str = ""


@dataclass
class FolderNode:
    """In-memory tree node representing a Google Drive folder and its contents."""
    item: DriveItem
    subfolders: List[FolderNode] = field(default_factory=list)
    files: List[DriveItem] = field(default_factory=list)


@dataclass
class InspectionSummary:
    """Aggregate statistics and hierarchy summary of an inspected Google Drive target."""
    root_item: DriveItem
    root_node: Optional[FolderNode] = None  # None if root is a single file
    destination_path: Path = field(default_factory=Path.cwd)
    total_files: int = 0
    total_folders: int = 0
    total_downloadable_bytes: int = 0
    google_docs_count: int = 0
    shortcuts_count: int = 0
    unknown_size_files_count: int = 0


def is_folder(mime_type: str) -> bool:
    """Return True if MIME type represents a Google Drive folder."""
    return mime_type == MIME_FOLDER


def is_shortcut(mime_type: str) -> bool:
    """Return True if MIME type represents a Google Drive shortcut."""
    return mime_type == MIME_SHORTCUT


def is_google_doc(mime_type: str) -> bool:
    """Return True if MIME type represents a Google-native Workspace document."""
    return mime_type in GOOGLE_DOC_MIMES or (
        mime_type.startswith("application/vnd.google-apps.") and not is_folder(mime_type) and not is_shortcut(mime_type)
    )


def parse_drive_url(url_or_id: str) -> ParsedDriveTarget:
    """Parse Google Drive URL or raw resource ID into a ParsedDriveTarget.

    Supported URL patterns:
    - https://drive.google.com/drive/folders/<FOLDER_ID>
    - https://drive.google.com/drive/u/0/folders/<FOLDER_ID>
    - https://drive.google.com/file/d/<FILE_ID>/view
    - https://drive.google.com/open?id=<ID>
    - https://drive.google.com/uc?id=<ID>
    - https://docs.google.com/document/d/<DOC_ID>/edit
    - https://docs.google.com/spreadsheets/d/<SHEET_ID>/edit
    - https://docs.google.com/presentation/d/<SLIDE_ID>/edit
    - Raw resource IDs (e.g. 1abcXYZ-1234567890)

    Raises:
        InvalidDriveURLError: If the input cannot be parsed as a valid Google Drive target.
    """
    raw = (url_or_id or "").strip()
    if not raw:
        raise InvalidDriveURLError("No Google Drive URL or ID provided.")

    # 1. Check for folder URL (/folders/<id>)
    folder_match = RE_FOLDER_URL.search(raw)
    if folder_match:
        return ParsedDriveTarget(
            resource_id=folder_match.group(1),
            hint_type="folder",
            original_input=raw,
        )

    # 2. Check for standard file URL (/file/d/<id>)
    file_match = RE_FILE_URL.search(raw)
    if file_match:
        return ParsedDriveTarget(
            resource_id=file_match.group(1),
            hint_type="file",
            original_input=raw,
        )

    # 3. Check for Google Docs / Sheets / Slides URLs
    doc_match = RE_DOCS_URL.search(raw)
    if doc_match:
        return ParsedDriveTarget(
            resource_id=doc_match.group(1),
            hint_type="document",
            original_input=raw,
        )

    # 4. Check query parameter id (e.g. ?id=<id>)
    if "id=" in raw:
        try:
            parsed_url = urlparse(raw)
            qs = parse_qs(parsed_url.query)
            if "id" in qs and qs["id"][0]:
                return ParsedDriveTarget(
                    resource_id=qs["id"][0],
                    hint_type="unknown",
                    original_input=raw,
                )
        except Exception:
            pass

    # 5. Check if plain raw resource ID
    if RE_RAW_ID.match(raw):
        return ParsedDriveTarget(
            resource_id=raw,
            hint_type="unknown",
            original_input=raw,
        )

    raise InvalidDriveURLError(
        f"Unable to parse Google Drive target: '{raw}'.\n"
        "Expected format:\n"
        "  - https://drive.google.com/drive/folders/<FOLDER_ID>\n"
        "  - https://drive.google.com/file/d/<FILE_ID>/view\n"
        "  - https://drive.google.com/open?id=<RESOURCE_ID>\n"
        "  - Or a raw resource ID string."
    )


def drive_file_to_item(data: Dict[str, Any], relative_path: str = "") -> DriveItem:
    """Convert raw Drive API v3 JSON dictionary to typed DriveItem."""
    mime_type = data.get("mimeType", "application/octet-stream")
    raw_size = data.get("size")
    size = int(raw_size) if raw_size is not None else None

    item = DriveItem(
        id=data.get("id", ""),
        name=data.get("name", "Unnamed"),
        mime_type=mime_type,
        size=size,
        md5_checksum=data.get("md5Checksum"),
        modified_time=data.get("modifiedTime"),
        is_folder=is_folder(mime_type),
        is_google_doc=is_google_doc(mime_type),
        is_shortcut=is_shortcut(mime_type),
        relative_path=relative_path,
    )

    if item.is_shortcut:
        details = data.get("shortcutDetails", {})
        item.shortcut_target_id = details.get("targetId")
        item.shortcut_target_mime_type = details.get("targetMimeType")

    return item


class DriveClient:
    """Client for Google Drive API v3 operations."""

    def __init__(self, credentials: Any = None, service: Any = None) -> None:
        self.credentials = credentials
        self._service = service

    @property
    def service(self) -> Any:
        """Lazily initialize Google Drive v3 service client."""
        if self._service is None:
            self._service = build("drive", "v3", credentials=self.credentials, cache_discovery=False)
        return self._service

    def get_media_request(self, file_id: str) -> Any:
        """Create an HttpRequest for downloading binary media content."""
        return self.service.files().get_media(
            fileId=file_id,
            supportsAllDrives=True,
        )

    def get_item_metadata(self, resource_id: str) -> DriveItem:
        """Fetch metadata for a file or folder ID.

        Raises:
            ResourceNotFoundError: If the resource does not exist or access is denied.
            DriveError: On API communication error.
        """
        try:
            fields = "id, name, mimeType, size, md5Checksum, modifiedTime, parents, trashed, shortcutDetails"
            res = self.service.files().get(
                fileId=resource_id,
                fields=fields,
                supportsAllDrives=True,
            ).execute()

            if res.get("trashed"):
                raise ResourceNotFoundError(f"Google Drive resource '{resource_id}' is in the trash.")

            return drive_file_to_item(res, relative_path=res.get("name", ""))

        except HttpError as e:
            if e.resp.status == 404:
                raise ResourceNotFoundError(
                    f"Google Drive resource '{resource_id}' not found. "
                    "Verify the URL/ID and ensure your Google account has access."
                ) from e
            elif e.resp.status == 403:
                raise ResourceNotFoundError(
                    f"Access denied to Google Drive resource '{resource_id}'. "
                    "Ensure your Google account has read permission."
                ) from e
            raise DriveError(f"Google Drive API error: {e}") from e
        except Exception as e:
            if isinstance(e, DriveError):
                raise
            raise DriveError(f"Failed to fetch metadata for '{resource_id}': {e}") from e

    def traverse_folder(
        self,
        folder_id: str,
        folder_name: str = "",
        relative_prefix: str = "",
    ) -> FolderNode:
        """Recursively traverse a Google Drive folder and build an in-memory tree hierarchy.

        Args:
            folder_id: Google Drive folder ID.
            folder_name: Display name for this folder.
            relative_prefix: Relative path prefix accumulated during recursion.

        Returns:
            FolderNode tree containing all nested subfolders and files.
        """
        root_item = DriveItem(
            id=folder_id,
            name=folder_name,
            mime_type=MIME_FOLDER,
            is_folder=True,
            relative_path=relative_prefix,
        )
        node = FolderNode(item=root_item)

        page_token = None
        fields = "nextPageToken, files(id, name, mimeType, size, md5Checksum, modifiedTime, parents, shortcutDetails)"
        query = f"'{folder_id}' in parents and trashed = false"

        while True:
            try:
                response = self.service.files().list(
                    q=query,
                    fields=fields,
                    pageSize=1000,
                    pageToken=page_token,
                    includeItemsFromAllDrives=True,
                    supportsAllDrives=True,
                    orderBy="folder,name_natural",
                ).execute()
            except HttpError as e:
                raise DriveError(f"Failed to list folder contents for '{folder_id}': {e}") from e

            files = response.get("files", [])
            for f in files:
                child_name = f.get("name", "Unnamed")
                child_rel_path = f"{relative_prefix}/{child_name}" if relative_prefix else child_name

                if is_folder(f.get("mimeType", "")):
                    subfolder_node = self.traverse_folder(
                        folder_id=f["id"],
                        folder_name=child_name,
                        relative_prefix=child_rel_path,
                    )
                    node.subfolders.append(subfolder_node)
                else:
                    child_item = drive_file_to_item(f, relative_path=child_rel_path)
                    node.files.append(child_item)

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        return node

    def inspect_target(
        self,
        url_or_id: str,
        destination_root: Path,
        folder_name_override: Optional[str] = None,
    ) -> InspectionSummary:
        """Inspect a target URL or ID, query metadata, traverse if folder, and calculate summary."""
        target = parse_drive_url(url_or_id)
        root_item = self.get_item_metadata(target.resource_id)

        summary = InspectionSummary(root_item=root_item)

        if root_item.is_folder:
            # 1. Determine local folder root name
            local_folder_name = (
                folder_name_override.strip()
                if folder_name_override and folder_name_override.strip()
                else root_item.name
            )
            clean_folder_name = utils.sanitize_filename(local_folder_name)
            summary.destination_path = (destination_root / clean_folder_name).resolve()

            # 2. Traverse folder hierarchy
            root_node = self.traverse_folder(
                folder_id=root_item.id,
                folder_name=root_item.name,
                relative_prefix=clean_folder_name,
            )
            summary.root_node = root_node

            # 3. Calculate recursive statistics
            def count_node(n: FolderNode) -> None:
                summary.total_folders += 1
                for sub in n.subfolders:
                    count_node(sub)
                for f in n.files:
                    summary.total_files += 1
                    if f.is_google_doc:
                        summary.google_docs_count += 1
                    elif f.is_shortcut:
                        summary.shortcuts_count += 1
                    elif f.size is not None:
                        summary.total_downloadable_bytes += f.size
                    else:
                        summary.unknown_size_files_count += 1

            count_node(root_node)

        else:
            # Single file target
            clean_file_name = utils.sanitize_filename(root_item.name)
            summary.destination_path = (destination_root / clean_file_name).resolve()
            summary.total_files = 1
            summary.total_folders = 0
            if root_item.is_google_doc:
                summary.google_docs_count = 1
            elif root_item.is_shortcut:
                summary.shortcuts_count = 1
            elif root_item.size is not None:
                summary.total_downloadable_bytes = root_item.size
            else:
                summary.unknown_size_files_count = 1

        return summary

    def format_inspection_summary(self, summary: InspectionSummary) -> str:
        """Format an InspectionSummary into a clean text hierarchy and summary block."""
        lines: List[str] = []
        lines.append("Google Drive Inspection (Dry Run)")
        lines.append("─" * 60)
        lines.append(f"Remote Resource:   {summary.root_item.name}")
        lines.append(f"Resource Type:     {'Folder' if summary.root_item.is_folder else 'File'}")
        lines.append(f"Resource ID:       {summary.root_item.id}")
        lines.append(f"Local Destination: {summary.destination_path}")
        lines.append("")
        lines.append("Contents:")

        if summary.root_node:
            def render_node(node: FolderNode, indent: int = 0) -> None:
                prefix = "  " * indent
                lines.append(f"{prefix}📁 {node.item.name}/")
                for sub in node.subfolders:
                    render_node(sub, indent + 1)
                for f in node.files:
                    file_prefix = "  " * (indent + 1)
                    if f.is_google_doc:
                        tag = f"[{GOOGLE_DOC_MIMES.get(f.mime_type, 'Google Doc')} - Export Required]"
                        lines.append(f"{file_prefix}{f.name} {tag}")
                    elif f.is_shortcut:
                        target = f.shortcut_target_id or "unknown"
                        lines.append(f"{file_prefix}{f.name} [Shortcut -> {target}]")
                    elif f.size is not None:
                        size_str = utils.format_bytes(f.size)
                        lines.append(f"{file_prefix}{f.name} ({size_str})")
                    else:
                        lines.append(f"{file_prefix}{f.name} (Unknown size)")

            render_node(summary.root_node)
        else:
            f = summary.root_item
            if f.is_google_doc:
                tag = f"[{GOOGLE_DOC_MIMES.get(f.mime_type, 'Google Doc')} - Export Required]"
                lines.append(f"  {f.name} {tag}")
            elif f.is_shortcut:
                target = f.shortcut_target_id or "unknown"
                lines.append(f"  {f.name} [Shortcut -> {target}]")
            elif f.size is not None:
                lines.append(f"  {f.name} ({utils.format_bytes(f.size)})")
            else:
                lines.append(f"  {f.name}")

        lines.append("")
        lines.append("─" * 60)
        lines.append("Summary:")
        lines.append(f"  Total Files:              {summary.total_files}")
        lines.append(f"  Total Folders:            {summary.total_folders}")
        lines.append(f"  Downloadable Binary Size: {utils.format_bytes(summary.total_downloadable_bytes)}")
        if summary.google_docs_count > 0:
            lines.append(f"  Google Workspace Docs:    {summary.google_docs_count} (Requires conversion/export)")
        if summary.shortcuts_count > 0:
            lines.append(f"  Drive Shortcuts:          {summary.shortcuts_count}")
        if summary.unknown_size_files_count > 0:
            lines.append(f"  Unknown Size Files:       {summary.unknown_size_files_count}")
        lines.append("─" * 60)
        lines.append("No files were downloaded. (Dry run complete)")

        return "\n".join(lines)


def flatten_tree(root_node: FolderNode) -> List[DriveItem]:
    """Recursively collect all files from a FolderNode tree in pre-order."""
    items: List[DriveItem] = []

    def collect(node: FolderNode) -> None:
        for sub in node.subfolders:
            collect(sub)
        for f in node.files:
            items.append(f)

    collect(root_node)
    return items

