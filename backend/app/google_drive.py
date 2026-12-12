"""Week 12: Google Drive, through Google's official Python client library.

Three local files, all in backend/.secrets/ (the whole folder is ignored by Git):

  google-oauth-client.json  PRIVATE. Says which app is asking (ZANYRA Mini
                            Classroom). Downloaded once from Google Cloud.
  google-token.json         PRIVATE. The permission YOU gave when you signed
                            in. Made by `connect`, refreshed automatically.
  google-connection.json    Not secret. Which ZANYRA Mini account owns this
                            connection, and the Drive ids `bootstrap` recorded.

Only the narrow drive.file permission is asked for: the app can see ONLY the
files it created itself, never the rest of your Drive. That is why the
teaching CSV is uploaded BY the app (bootstrap) instead of by hand.

Only the `connect` command may open a browser. Everything else, including
the scheduler at 9 AM, uses the saved token and fails with a clear
"reconnect" message instead of waiting for someone to sign in.
"""
from dataclasses import dataclass
import hashlib
import io
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from app.config import MAX_FILE_BYTES, backend_path, settings


logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_NAME = "ZANYRA Mini Teaching"
FOLDER_MIME = "application/vnd.google-apps.folder"
CSV_MIME = "text/csv"
# Some computers upload a .csv as one of these. Google's own documents
# (Sheets, Docs: application/vnd.google-apps.*) are refused in Week 12.
CSV_LIKE_MIMES = {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel", "text/comma-separated-values"}
FILE_FIELDS = "id,name,mimeType,size,md5Checksum,modifiedTime,trashed,webViewLink,parents"
HTTP_TIMEOUT_SECONDS = 60
CONNECT_HINT = '.\\google-drive.ps1 connect --account "<your ZANYRA Mini e-mail>"'


class DriveError(Exception):
    """A Drive problem explained in one sentence. `code` is one of:
    no_client, not_connected, reconnect_required, wrong_owner, not_found,
    unsupported, too_large, network, google_error."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DriveFile:
    content: bytes
    metadata: dict

    def source_record(self) -> dict:
        """What the run row remembers about the input (never a token)."""
        return {
            "kind": "google_drive_csv",
            "file_id": self.metadata["id"],
            "name": self.metadata.get("name"),
            "mime_type": self.metadata.get("mimeType"),
            "modified_time": self.metadata.get("modifiedTime"),
            "md5": self.metadata.get("md5Checksum"),
            "sha256": hashlib.sha256(self.content).hexdigest(),
            "size_bytes": len(self.content),
            "web_link": self.metadata.get("webViewLink"),
        }


# ---- the three local files --------------------------------------------------

def client_file() -> Path:
    return backend_path(settings.google_oauth_client_file)


def token_file() -> Path:
    return backend_path(settings.google_oauth_token_file)


def connection_file() -> Path:
    return backend_path(settings.google_connection_file)


def _write_private(path: Path, text: str) -> None:
    """Write the whole file or nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def read_connection() -> dict:
    try:
        return json.loads(connection_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_connection(data: dict) -> None:
    _write_private(connection_file(), json.dumps(data, indent=2))


def update_connection(**values) -> dict:
    data = {**read_connection(), **values}
    write_connection(data)
    return data


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


# ---- signing in -------------------------------------------------------------

def check_client_file() -> dict:
    """The downloaded client file must exist and be a DESKTOP app client."""
    path = client_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise DriveError(
            "no_client",
            f"No Google client file at {path}. Download it from Google Cloud (Clients -> Desktop app) "
            "and save it there with exactly that name.",
        ) from exc
    except ValueError as exc:
        raise DriveError("no_client", f"{path.name} is not a valid JSON file. Download it again.") from exc
    if "installed" not in data:
        kind = next(iter(data), "unknown")
        raise DriveError(
            "no_client",
            f"{path.name} is a '{kind}' client. Create a client of type 'Desktop app' and download that one.",
        )
    return data


def connect(owner_user_id: str, owner_email: str | None) -> dict:
    """Open the browser ONCE so the owner can sign in to Google and approve
    drive.file. Only the `connect` command calls this."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    check_client_file()
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file()), SCOPES)
    # prompt=consent: Google always returns a refresh token, so the
    # scheduler can keep working without a browser afterwards.
    try:
        credentials = flow.run_local_server(
            port=0, open_browser=True, prompt="consent", timeout_seconds=300,
            authorization_prompt_message="A browser window is opening. Sign in with your Google TEST USER account.\n"
                                         "If it does not open, copy this address into the browser: {url}",
            success_message="ZANYRA Mini is connected to Google Drive. You can close this tab.",
        )
    except Exception as exc:
        # Closed tab, "Cancel", access_denied, or no answer within 5 minutes.
        raise DriveError(
            "not_connected",
            "The Google sign-in did not finish (cancelled, refused, or no answer within 5 minutes). Nothing was "
            "saved. Check that your Google account is a TEST USER of the app, then run connect again.",
        ) from exc
    if not credentials.refresh_token:
        raise DriveError("reconnect_required", "Google did not return a refresh token. Run connect again.")
    _write_private(token_file(), credentials.to_json())
    return update_connection(
        owner_user_id=owner_user_id,
        owner_email=mask_email(owner_email),
        connected_at=datetime.now(timezone.utc).isoformat(),
        scope=SCOPES[0],
        reconnect_required=False,
        last_error=None,
    )


def load_credentials():
    """The saved permission, refreshed if needed. NEVER opens a browser."""
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    path = token_file()
    if not path.exists():
        raise DriveError("not_connected", f"Google Drive is not connected on this computer. Run: {CONNECT_HINT}")
    try:
        credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
    except (ValueError, KeyError) as exc:
        raise _needs_reconnect("The saved Google permission file is damaged.") from exc

    if credentials.valid:
        return credentials
    if not credentials.refresh_token:
        raise _needs_reconnect("The saved Google permission cannot be renewed.")
    try:
        credentials.refresh(Request())
    except RefreshError as exc:
        # Revoked, or expired: a Google Cloud app in "Testing" gives refresh
        # tokens that stop working after 7 days.
        raise _needs_reconnect(
            "Google refused to renew the permission (it was removed, or it expired: apps in "
            "'Testing' mode must reconnect every 7 days)."
        ) from exc
    except TransportError as exc:
        raise DriveError("network", "Could not reach Google to renew the permission. Check the internet.") from exc
    _write_private(path, credentials.to_json())
    return credentials


def _needs_reconnect(reason: str) -> DriveError:
    update_connection(reconnect_required=True, last_error=reason)
    return DriveError("reconnect_required", f"{reason} Run: {CONNECT_HINT}")


def disconnect() -> bool:
    """Revoke the permission at Google (best effort) and forget it here.
    The recorded Drive ids are kept, so bootstrap can find the same file again."""
    import httpx

    path = token_file()
    if not path.exists():
        update_connection(owner_user_id=None, owner_email=None)
        return False
    try:
        token = json.loads(path.read_text(encoding="utf-8")).get("refresh_token")
    except (OSError, ValueError):
        token = None
    if token:
        try:
            httpx.post("https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=15)
        except httpx.HTTPError:
            logger.warning("Could not reach Google to revoke the permission; it is forgotten here anyway.")
    path.unlink(missing_ok=True)
    update_connection(owner_user_id=None, owner_email=None, reconnect_required=False, last_error=None)
    return True


# ---- who may use it ---------------------------------------------------------

def require_owner(user_id: str) -> dict:
    connection = read_connection()
    owner = connection.get("owner_user_id")
    if not owner:
        raise DriveError("not_connected", f"Google Drive is not connected on this computer. Run: {CONNECT_HINT}")
    if owner != user_id:
        raise DriveError(
            "wrong_owner",
            "The Google Drive connection on this computer belongs to a different ZANYRA Mini account, "
            "so this account cannot use it.",
        )
    return connection


# ---- the Drive API ----------------------------------------------------------

def service():
    import google_auth_httplib2
    import httplib2
    from googleapiclient.discovery import build

    http = google_auth_httplib2.AuthorizedHttp(load_credentials(), http=httplib2.Http(timeout=HTTP_TIMEOUT_SECONDS))
    # The Drive API description ships with the library: no extra download.
    return build("drive", "v3", http=http, cache_discovery=False)


def _call(request, what: str):
    from googleapiclient.errors import HttpError

    try:
        return request.execute(num_retries=2)
    except HttpError as exc:
        status = getattr(exc.resp, "status", 0)
        if status == 401:
            raise _needs_reconnect("Google no longer accepts the saved permission.") from exc
        if status in (403, 404):
            raise DriveError(
                "not_found",
                f"{what}: Google Drive says it does not exist, or this app may not open it. With the drive.file "
                "permission the app only sees files it created itself. Run bootstrap to create the teaching file.",
            ) from exc
        raise DriveError("google_error", f"{what}: Google Drive returned an error ({status}). Try again.") from exc
    except (OSError, TimeoutError) as exc:
        raise DriveError("network", f"{what}: could not reach Google Drive. Check the internet.") from exc


def get_metadata(file_id: str) -> dict:
    return _call(service().files().get(fileId=file_id, fields=FILE_FIELDS), "Reading the Drive file details")


def fetch_csv(file_id: str, owner_user_id: str) -> DriveFile:
    """Fresh bytes of ONE recorded file, checked before anything uses them."""
    from googleapiclient.http import MediaIoBaseDownload

    require_owner(owner_user_id)
    drive = service()
    metadata = _call(drive.files().get(fileId=file_id, fields=FILE_FIELDS), "Reading the Drive file details")
    name, mime = metadata.get("name") or "", metadata.get("mimeType") or ""

    if metadata.get("trashed"):
        raise DriveError("not_found", f"The Drive file '{name}' is in the Drive trash. Restore it, or run bootstrap.")
    if mime.startswith("application/vnd.google-apps."):
        raise DriveError(
            "unsupported",
            f"'{name}' is a Google {mime.rsplit('.', 1)[-1].title()} document, not a CSV file. Week 12 reads CSV "
            "files only: use the update helper to put a .csv file in its place.",
        )
    if mime not in CSV_LIKE_MIMES or not name.lower().endswith(".csv"):
        raise DriveError("unsupported", f"'{name}' ({mime}) is not a .csv file. Week 12 reads CSV files only.")
    size = int(metadata.get("size") or 0)
    if size > MAX_FILE_BYTES:
        raise DriveError("too_large", f"'{name}' is {size:,} bytes; the limit is 5 MB.")

    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, drive.files().get_media(fileId=file_id), chunksize=1024 * 1024)
    done = False
    while not done:
        try:
            _, done = downloader.next_chunk(num_retries=2)
        except Exception as exc:   # HttpError or a network error
            raise DriveError("network", f"Downloading '{name}' from Google Drive failed. Try again.") from exc
        if buffer.tell() > MAX_FILE_BYTES:
            raise DriveError("too_large", f"'{name}' is larger than 5 MB.")

    content = buffer.getvalue()
    md5 = metadata.get("md5Checksum")
    if md5 and hashlib.md5(content).hexdigest() != md5:
        raise DriveError("network", f"'{name}' did not download completely (its fingerprint does not match). Try again.")
    return DriveFile(content=content, metadata=metadata)


def _media(content: bytes):
    from googleapiclient.http import MediaIoBaseUpload

    return MediaIoBaseUpload(io.BytesIO(content), mimetype=CSV_MIME, resumable=False)


def create_folder(name: str = FOLDER_NAME) -> dict:
    return _call(service().files().create(body={"name": name, "mimeType": FOLDER_MIME}, fields=FILE_FIELDS),
                 "Creating the teaching folder")


def upload_csv(folder_id: str, name: str, content: bytes) -> dict:
    # mimeType text/csv on BOTH sides: Google keeps it a CSV file and does
    # not turn it into a Google Sheet.
    return _call(service().files().create(
        body={"name": name, "mimeType": CSV_MIME, "parents": [folder_id]},
        media_body=_media(content), fields=FILE_FIELDS,
    ), "Uploading the CSV file")


def replace_csv(file_id: str, content: bytes) -> dict:
    """New contents, SAME file id (so every schedule still points at it)."""
    return _call(service().files().update(fileId=file_id, media_body=_media(content), fields=FILE_FIELDS),
                 "Replacing the CSV file's contents")


def drive_link(file_id: str | None) -> str | None:
    return f"https://drive.google.com/file/d/{file_id}/view" if file_id else None


# ---- for the dashboard (no network call) -------------------------------------

def status_for(user_id: str) -> dict:
    connection = read_connection()
    owner = connection.get("owner_user_id")
    try:
        check_client_file()
        client_problem = None
    except DriveError as exc:
        client_problem = exc.message
    file_id = connection.get("dataset_file_id")
    return {
        "client_file_ready": client_problem is None,
        "client_problem": client_problem,
        "connected": bool(owner) and token_file().exists(),
        "owner_is_you": owner == user_id,
        "owner_email": connection.get("owner_email") if owner == user_id else None,
        "connected_at": connection.get("connected_at") if owner == user_id else None,
        "reconnect_required": bool(connection.get("reconnect_required")),
        "last_error": connection.get("last_error") if owner == user_id else None,
        # Only the owner sees the file details.
        "dataset_file": {
            "id": file_id,
            "name": connection.get("dataset_file_name"),
            "link": drive_link(file_id),
            "folder_link": f"https://drive.google.com/drive/folders/{connection['folder_id']}"
            if connection.get("folder_id") else None,
        } if owner == user_id and file_id else None,
        "connect_command": CONNECT_HINT,
    }
