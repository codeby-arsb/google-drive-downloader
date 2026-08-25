"""gdrive-dl user configuration.

Edit these values when downloading from VS Code or running without CLI arguments.
Values provided via command-line arguments will override these settings.
"""

# Google Drive folder or file URL (or raw resource ID)
# Example: "https://drive.google.com/drive/folders/1abcXYZ-example-folder-id"
DRIVE_URL = ""

# Local download destination directory
# Examples:
#   macOS / Linux: "~/Downloads" or "/Volumes/ExternalSSD/Downloads"
#   Windows:       r"D:\Google Drive Downloads" or "C:\\Users\\Username\\Downloads"
DESTINATION = "~/Downloads"

# Optional local folder name override
#   None                 -> Automatically retrieves and uses the Google Drive folder's real name.
#   "My Custom Folder"   -> Overrides the local folder name with this string.
FOLDER_NAME = None
