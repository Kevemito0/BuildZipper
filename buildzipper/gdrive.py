"""Google Drive upload.

Uses the 'drive.file' scope: the tool can only see and change files and folders it created
itself, never the rest of your Drive.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from .security import protect_file, write_secret

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME = "application/vnd.google-apps.folder"
CHUNK_SIZE = 16 * 1024 * 1024  # must be a multiple of 256 KB


class DriveError(Exception):
    """Raised for Drive setup problems (missing credentials, login needed...)."""


def folder_link(folder_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{folder_id}"


def load_credentials(
    credentials_file: Path,
    token_file: Path,
    *,
    interactive: bool = True,
    log: Callable[[str], None] = print,
):
    """Returns Google credentials, opening the browser for login when needed."""
    try:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise DriveError("Google libraries are not installed. Run setup.bat / setup.sh first.") from None

    creds = None
    if token_file.exists():
        protect_file(token_file)
        try:
            creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
        except ValueError:
            creds = None

    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(token_file, creds)
            return creds
        except RefreshError:
            log("Your Google session has expired; you need to sign in again.")

    if not interactive:
        raise DriveError(
            "Not signed in to Google. Click 'Sign in to Google' in the Unity / Godot panel, "
            "or run: buildzipper auth"
        )
    if not credentials_file.exists():
        raise DriveError(
            f"Google OAuth client file not found: {credentials_file}\n"
            "      Follow docs/google-drive.md and save the downloaded JSON file at this path."
        )

    log("Opening the Google sign-in page in your browser... (if it doesn't open, copy the link below)")
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
    creds = flow.run_local_server(port=0, open_browser=True)
    _save_token(token_file, creds)
    return creds


def _save_token(token_file: Path, creds) -> None:
    # The token grants access to the files this tool created: keep it private to this user.
    write_secret(token_file, creds.to_json())


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


class DriveClient:
    def __init__(self, creds, service=None):
        if service is None:
            from googleapiclient.discovery import build

            service = build("drive", "v3", credentials=creds, cache_discovery=False)
        self.service = service

    def user_email(self) -> str:
        about = self.service.about().get(fields="user(emailAddress)").execute()
        return about.get("user", {}).get("emailAddress", "?")

    def find_or_create_folder(self, name: str, parent_id: str | None = None) -> str:
        query = [f"name = '{_quote(name)}'", f"mimeType = '{FOLDER_MIME}'", "trashed = false"]
        if parent_id:
            query.append(f"'{parent_id}' in parents")
        found = self._list(" and ".join(query))
        if found:
            return found[0]["id"]
        body = {"name": name, "mimeType": FOLDER_MIME}
        if parent_id:
            body["parents"] = [parent_id]
        return self.service.files().create(body=body, fields="id").execute()["id"]

    def share_with_link(self, file_id: str) -> None:
        """Anyone with the link can view (and download). Never makes the file searchable."""
        self.service.permissions().create(
            fileId=file_id, body={"type": "anyone", "role": "reader", "allowFileDiscovery": False}, fields="id"
        ).execute()

    def upload_file(self, path: Path, folder_id: str, log: Callable[[str], None] = print) -> dict:
        """Uploads `path` into the folder; a file with the same name there is replaced."""
        from googleapiclient.http import MediaFileUpload

        existing = self._list(
            f"name = '{_quote(path.name)}' and '{folder_id}' in parents and trashed = false"
        )
        media = MediaFileUpload(str(path), mimetype="application/zip", chunksize=CHUNK_SIZE, resumable=True)
        files = self.service.files()
        if existing:
            log(f"  A file with this name is already in Drive, replacing it: {path.name}")
            request = files.update(fileId=existing[0]["id"], media_body=media, fields="id, webViewLink")
        else:
            request = files.create(
                body={"name": path.name, "parents": [folder_id]},
                media_body=media,
                fields="id, webViewLink",
            )

        response = None
        next_report = 10
        while response is None:
            status, response = request.next_chunk(num_retries=5)
            if status:
                percent = int(status.progress() * 100)
                if percent >= next_report:
                    log(f"  %{percent}")
                    next_report = (percent // 10 + 1) * 10
        return response

    def _list(self, query: str) -> list:
        result = self.service.files().list(
            q=query, spaces="drive", fields="files(id, name)", pageSize=10
        ).execute()
        return result.get("files", [])
