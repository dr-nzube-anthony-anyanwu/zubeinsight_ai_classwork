"""Week 12: the Google Drive helper you run in PowerShell.

From the project folder (the wrapper script finds Python and the backend):

    .\\google-drive.ps1 connect --account teacher@example.com
    .\\google-drive.ps1 status
    .\\google-drive.ps1 bootstrap
    .\\google-drive.ps1 check
    .\\google-drive.ps1 update --file sample_data\\clinic_daily_visits_updated.csv
    .\\google-drive.ps1 disconnect

It never prints a token. It prints Drive ids and links, which are not secret
(a link only opens for someone who already has access to the file).
"""
import argparse
import io
from pathlib import Path
import sys

import pandas as pd

from app import google_drive as drive
from app import storage, telegram_store
from app.config import BACKEND_DIR, MAX_FILE_BYTES


PROJECT_DIR = BACKEND_DIR.parent
TEACHING_CSV = PROJECT_DIR / "sample_data" / "clinic_daily_visits.csv"


def say(text: str = "") -> None:
    print(text, flush=True)


def fail(text: str) -> int:
    print(f"PROBLEM: {text}", file=sys.stderr, flush=True)
    return 1


def account_for(email: str) -> dict:
    """The Google connection belongs to ONE ZANYRA Mini account. We find it
    through the Telegram link, because that link is also how the scheduler
    acts as you (no password is ever typed here)."""
    wanted = email.strip().casefold()
    for link in telegram_store.all_links():
        if (link.get("email") or "").casefold() == wanted:
            return link
    raise drive.DriveError(
        "not_connected",
        f"No ZANYRA Mini account with the e-mail {email} has connected Telegram on this computer. "
        "Week 12 needs Telegram first: dashboard -> Telegram -> Connect Telegram. Then run this again.",
    )


def check_local_csv(path: Path) -> bytes:
    if path.suffix.lower() != ".csv":
        raise drive.DriveError("unsupported", f"{path.name} is not a .csv file.")
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise drive.DriveError("not_found", f"Cannot read {path}.") from exc
    if not content or len(content) > MAX_FILE_BYTES:
        raise drive.DriveError("too_large", f"{path.name} must be between 1 byte and 5 MB.")
    try:
        pd.read_csv(io.BytesIO(content), dtype=str, nrows=5)
    except Exception as exc:
        raise drive.DriveError("unsupported", f"{path.name} is not a readable CSV file.") from exc
    return content


# ---- commands ----------------------------------------------------------------

def cmd_connect(args) -> int:
    link = account_for(args.account)
    say(f"Connecting Google Drive for {drive.mask_email(link['email'])} (permission: drive.file only).")
    connection = drive.connect(link["user_id"], link["email"])
    say("Connected. The permission was saved in backend\\.secrets\\google-token.json (private).")
    say(f"Owner: {connection['owner_email']}")
    say("Next: .\\google-drive.ps1 bootstrap")
    return 0


def cmd_status(args) -> int:
    connection = drive.read_connection()
    try:
        drive.check_client_file()
        say(f"Client file:      OK ({drive.client_file()})")
    except drive.DriveError as exc:
        say(f"Client file:      MISSING - {exc.message}")
    say(f"Token file:       {'present' if drive.token_file().exists() else 'not connected yet'}")
    say(f"Owner:            {connection.get('owner_email') or 'nobody'}")
    if connection.get("reconnect_required"):
        say(f"Needs reconnect:  YES - {connection.get('last_error')}")
    say(f"Teaching folder:  {connection.get('folder_id') or '-'}")
    say(f"Dataset file:     {connection.get('dataset_file_name') or '-'} ({connection.get('dataset_file_id') or '-'})")
    if connection.get("dataset_file_id"):
        say(f"Open in Drive:    {drive.drive_link(connection['dataset_file_id'])}")
    if drive.token_file().exists():
        try:
            drive.load_credentials()
            say("Live check:       Google accepted the saved permission.")
        except drive.DriveError as exc:
            say(f"Live check:       FAILED - {exc.message}")
    return 0


def _usable(file_id: str | None) -> dict | None:
    """The recorded file/folder if it still exists and is not in the trash.
    'Missing' is reported, never quietly replaced."""
    if not file_id:
        return None
    try:
        metadata = drive.get_metadata(file_id)
    except drive.DriveError as exc:
        if exc.code == "not_found":
            return {"missing": True}
        raise
    return {"missing": True} if metadata.get("trashed") else metadata


def cmd_bootstrap(args) -> int:
    connection = drive.read_connection()
    if not connection.get("owner_user_id"):
        return fail(f"Connect first: {drive.CONNECT_HINT}")
    content = check_local_csv(Path(args.file))
    name = Path(args.file).name

    folder = _usable(connection.get("folder_id"))
    dataset = _usable(connection.get("dataset_file_id"))
    if (folder and folder.get("missing")) or (dataset and dataset.get("missing")):
        if not args.recreate:
            return fail(
                "The folder or CSV recorded earlier was deleted (or is in the Drive trash). Restore it from the "
                "Drive trash, or run: .\\google-drive.ps1 bootstrap --recreate   (makes NEW ones; schedules that "
                "used the old file must be deleted and made again)."
            )
        folder = None if folder and folder.get("missing") else folder
        dataset = None

    if folder:
        say(f"Teaching folder already exists (reused): {folder['name']}")
    else:
        folder = drive.create_folder()
        drive.update_connection(folder_id=folder["id"])
        say(f"Created the folder '{folder['name']}'.")

    if dataset:
        say(f"Dataset file already exists (reused, NOT uploaded again): {dataset['name']}")
    else:
        dataset = drive.upload_csv(folder["id"], name, content)
        drive.update_connection(dataset_file_id=dataset["id"], dataset_file_name=dataset["name"])
        say(f"Uploaded {name} as a CSV file (not converted to a Google Sheet).")

    say()
    say(f"Folder id:  {folder['id']}")
    say(f"File id:    {dataset['id']}   <- saved in backend\\.secrets\\google-connection.json")
    say(f"Open it:    {drive.drive_link(dataset['id'])}")
    say("Next: .\\google-drive.ps1 check")
    return 0


def cmd_check(args) -> int:
    connection = drive.read_connection()
    file_id = connection.get("dataset_file_id")
    if not file_id:
        return fail("No dataset file recorded yet. Run: .\\google-drive.ps1 bootstrap")
    fetched = drive.fetch_csv(file_id, connection.get("owner_user_id") or "")
    frame = pd.read_csv(io.BytesIO(fetched.content), dtype=str)
    source = fetched.source_record()
    say(f"Downloaded {source['name']} through the Drive API (the file is NOT public).")
    say(f"Modified in Drive: {source['modified_time']}")
    say(f"Rows: {len(frame)}   Columns: {', '.join(frame.columns)}")
    say(f"Fingerprint (sha256): {source['sha256'][:16]}...")
    return 0


def cmd_update(args) -> int:
    connection = drive.read_connection()
    file_id = connection.get("dataset_file_id")
    if not file_id:
        return fail("No dataset file recorded yet. Run: .\\google-drive.ps1 bootstrap")
    drive.require_owner(connection.get("owner_user_id") or "")
    content = check_local_csv(Path(args.file))
    updated = drive.replace_csv(file_id, content)
    say(f"Replaced the contents of {updated['name']} with {Path(args.file).name}.")
    say(f"Same file id as before: {updated['id']}")
    say(f"Modified in Drive: {updated.get('modifiedTime')}")
    return 0


def cmd_disconnect(args) -> int:
    if drive.disconnect():
        say("Disconnected: the permission was revoked at Google and deleted from this computer.")
    else:
        say("Google Drive was not connected on this computer.")
    say("The recorded folder and file ids were kept, so connect + bootstrap will find the same file again.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="google-drive.ps1", description="ZANYRA Mini Week 12: Google Drive helper")
    commands = parser.add_subparsers(dest="command", required=True)

    connect = commands.add_parser("connect", help="sign in to Google once (opens the browser)")
    connect.add_argument("--account", required=True, help="the e-mail you sign in to ZANYRA Mini with")
    connect.set_defaults(run=cmd_connect)

    commands.add_parser("status", help="show what is set up").set_defaults(run=cmd_status)

    bootstrap = commands.add_parser("bootstrap", help="create the teaching folder and upload the CSV (once)")
    bootstrap.add_argument("--file", default=str(TEACHING_CSV), help="the CSV to upload the first time")
    bootstrap.add_argument("--recreate", action="store_true", help="make new ones if the recorded ones were deleted")
    bootstrap.set_defaults(run=cmd_bootstrap)

    commands.add_parser("check", help="download the recorded CSV through the API").set_defaults(run=cmd_check)

    update = commands.add_parser("update", help="replace the CSV's contents, keeping the same file id")
    update.add_argument("--file", required=True, help="the local .csv file with the new contents")
    update.set_defaults(run=cmd_update)

    commands.add_parser("disconnect", help="revoke and forget the Google permission").set_defaults(run=cmd_disconnect)

    args = parser.parse_args(argv)
    storage.initialize_storage()
    telegram_store.initialize()
    try:
        return args.run(args)
    except drive.DriveError as exc:
        return fail(exc.message)


if __name__ == "__main__":
    sys.exit(main())
