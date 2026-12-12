"""Week 11: the Telegram Analytics Assistant's workflow.

  Telegram -> OpenClaw (plugin) -> THIS FILE -> the same Week 10 functions
  the dashboard uses -> Supabase -> back to Telegram

Two rules run through every function here:

1. WHO is asking comes from the OpenClaw plugin, which reads the Telegram
   sender id from the gateway's trusted context, never from text the AI
   wrote. That id is mapped to an account ONLY through a link made with a
   one-time code from the signed-in dashboard.
2. The backend then acts AS that account, with the account's own Telegram
   sign-in session, so Row Level Security applies exactly as on the web.
   No secret / service_role key is used anywhere.

Nothing here calculates a number. The Analytics Agent does, the result is
saved, and the Telegram summary is read back from what was saved.
"""
import hashlib
import json
import logging
import secrets
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app import application_memory as memory
from app import config, telegram_api, telegram_store
from app.config import TELEGRAM_LINK_CODE_MINUTES, settings
from app.memory_store import MemoryStore
from app.supabase_api import (
    SessionEnded,
    SignedInUser,
    SupabaseError,
    UserDatabase,
    refresh_session,
    sign_out_session,
)
from app.uploads import receive_dataset_file


logger = logging.getLogger(__name__)

# Ids made from a Telegram message (uuid5) are always the same for the same
# message, which is how a repeated message is recognised.
NAMESPACE = UUID("6f1d2a9c-1b7e-4d3a-9c55-0e7a11a5e011")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I
SEND_ATTEMPTS = 3
REFRESH_MARGIN_SECONDS = 60

NOT_LINKED = (
    "This Telegram account is not connected to a ZANYRA Mini account yet. "
    "On the dashboard, open Telegram -> Connect Telegram, then send the code here "
    "as: link ZM-XXXX-XXXX"
)


def make_store(user: SignedInUser) -> MemoryStore:
    """Replaced in the tests by an in-memory store with the same rules."""
    return MemoryStore(UserDatabase(user))


# ---- local secrets ----------------------------------------------------------

def _read_file(path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def bridge_secret() -> str:
    return settings.telegram_bridge_secret.strip() or _read_file(settings.telegram_bridge_secret_file)


def bot_token() -> str:
    return _read_file(settings.telegram_bot_token_file) or settings.telegram_bot_token.strip()


def bot_info() -> dict:
    token = bot_token()
    if not token:
        return {"configured": False, "username": None, "link": None,
                "error": "No bot token found. Run integrations\\openclaw\\configure-telegram.ps1."}
    me = telegram_api.get_me(token)
    if not me.get("ok"):
        return {"configured": True, "username": None, "link": None, "error": me.get("error")}
    username = me["username"]
    return {"configured": True, "username": username, "link": f"https://t.me/{username}", "error": None}


def gateway_reachable() -> bool:
    """Is anything listening on the OpenClaw gateway port on this computer?"""
    try:
        with socket.create_connection(("127.0.0.1", settings.openclaw_gateway_port), timeout=0.5):
            return True
    except OSError:
        return False


# ---- small helpers ----------------------------------------------------------

def now() -> datetime:
    return datetime.now(timezone.utc)


def mask_email(email: str | None) -> str:
    if not email or "@" not in email:
        return "your account"
    name, domain = email.split("@", 1)
    return f"{name[:1]}***@{domain}"


def reference(analysis_id: str) -> str:
    """A short name for an analysis that is easy to type in a chat."""
    return "A-" + analysis_id.replace("-", "")[:8]


def dashboard_link(path: str) -> str:
    return settings.dashboard_url + path


def stable_id(*parts: str) -> str:
    return str(uuid5(NAMESPACE, "|".join(parts)))


def record(store: MemoryStore, kind: str, text: str, **refs) -> None:
    """Add a line to the dashboard's Telegram activity. Failing to log never
    undoes the work itself, but it is written to the backend terminal."""
    row = {"kind": kind, "text": text[:1000], **{k: v for k, v in refs.items() if v is not None}}
    try:
        store.create_event(row)
    except SupabaseError as exc:
        logger.warning("Could not save Telegram activity (%s): %s", kind, exc.message)


# ---- sessions: acting as the linked account ---------------------------------

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def store_for(telegram_user_id: str) -> tuple[MemoryStore, dict]:
    """The linked account's store, refreshing its Telegram session if needed.

    Refresh tokens work once, so only one refresh may run at a time for each
    link, and the new pair is saved before anything else happens.

    Week 12: the scheduler is a SECOND program using the same link, so the
    thread lock is not enough. The refresh happens while holding SQLite's
    write lock (telegram_store.locked_link), which the other program must
    wait for, and the link is read again inside it."""
    with _lock(telegram_user_id):
        link = telegram_store.link_for_telegram(telegram_user_id)
        if link is None:
            raise HTTPException(status_code=403, detail=NOT_LINKED)

        token = link["access_token"]
        if link["access_expires_at"] - REFRESH_MARGIN_SECONDS <= time.time():
            with telegram_store.locked_link(telegram_user_id) as locked:
                link = locked.link
                if link is None:
                    raise HTTPException(status_code=403, detail=NOT_LINKED)
                token = link["access_token"]
                # The other program may have refreshed it while we waited.
                if link["access_expires_at"] - REFRESH_MARGIN_SECONDS <= time.time():
                    try:
                        session = refresh_session(link["refresh_token"])
                    except SessionEnded as exc:
                        locked.delete()
                        raise HTTPException(
                            status_code=401,
                            detail="The connection to your ZANYRA Mini account has ended (it was signed out or "
                                   "expired). Connect Telegram again from the dashboard.",
                        ) from exc
                    if session.user_id != link["user_id"]:
                        locked.delete()
                        raise HTTPException(status_code=401,
                                            detail="The saved session does not match this link. Connect again.")
                    locked.save_session(session)
                    token = session.access_token

    user = SignedInUser(id=link["user_id"], email=link["email"], token=token)
    return make_store(user), link


def end_session(row: dict | None) -> None:
    """Sign out a stored session for good. Its saved access token may have
    expired, so the refresh token is swapped first; failures are ignored
    because the session is forgotten locally either way."""
    if not row:
        return
    try:
        session = refresh_session(row["refresh_token"])
    except SupabaseError:
        return
    sign_out_session(session.access_token)


# ---- linking: dashboard side -----------------------------------------------

def normalise_code(text: str) -> str:
    return "".join(character for character in text.upper() if character.isalnum())


def code_hash(text: str) -> str:
    return hashlib.sha256(normalise_code(text).encode()).hexdigest()


def new_code() -> str:
    body = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"ZM-{body[:4]}-{body[4:]}"


def create_link_code(user: SignedInUser, refresh_token: str) -> dict:
    """The dashboard sends the refresh token of a NEW session it just made by
    asking for the password again. That session becomes Telegram's own, like
    signing in on a second device; the browser's session is untouched."""
    try:
        session = refresh_session(refresh_token)
    except SessionEnded as exc:
        raise HTTPException(status_code=400, detail="That confirmation did not work. Enter your password again.") from exc

    if session.user_id != user.id:
        sign_out_session(session.access_token)
        raise HTTPException(status_code=403, detail="The password you confirmed belongs to a different account.")

    code = new_code()
    expires_at = (now() + timedelta(minutes=TELEGRAM_LINK_CODE_MINUTES)).isoformat()
    for old in telegram_store.replace_code(code_hash(code), session, expires_at):
        end_session(old)

    return {"code": code, "expires_at": expires_at, "bot": bot_info()}


# ---- linking: Telegram side -------------------------------------------------

def redeem_code(telegram_user_id: str, telegram_username: str | None, text: str) -> str:
    """Returns the reply for the chat. The code is used up even when it fails."""
    code = telegram_store.take_code(code_hash(text))
    if code is None:
        return ("That code is not valid or has already been used. Make a new one on the dashboard: "
                "Telegram -> Connect Telegram.")

    if datetime.fromisoformat(code["expires_at"]) <= now():
        end_session(code)
        return (f"That code has expired (codes last {TELEGRAM_LINK_CODE_MINUTES} minutes). "
                "Make a new one on the dashboard and send it here.")

    existing = telegram_store.link_for_telegram(telegram_user_id)
    if existing and existing["user_id"] != code["user_id"]:
        end_session(code)
        return ("This Telegram account is already connected to a different ZANYRA Mini account. "
                "Send 'disconnect' here first, then link again.")

    for replaced in telegram_store.create_link(telegram_user_id, telegram_username, code):
        end_session(replaced)

    store, link = store_for(telegram_user_id)
    record(store, "linked", f"Telegram account connected{' (@' + telegram_username + ')' if telegram_username else ''}.")

    projects = store.list_projects()
    if not projects:
        nxt = "You have no projects yet. Say for example: create project Demo Clinic."
    else:
        names = ", ".join(project["name"] for project in projects[:5])
        nxt = f"Your projects: {names}. Say which one to use, for example: use project {projects[0]['name']}."
    return f"Connected. This chat now works as {mask_email(link['email'])} in ZANYRA Mini. {nxt}"


# ---- conversation context ---------------------------------------------------

def _dataset_line(dataset: dict) -> dict:
    profile = dataset.get("profile") or {}
    return {
        "dataset_id": dataset["id"],
        "filename": dataset["filename"],
        "rows": profile.get("rows"),
        "columns": profile.get("columns"),
        "source": dataset.get("source") or "web",
        "created_at": dataset["created_at"],
    }


def columns_of(profile: dict) -> list[dict]:
    types = profile.get("data_types") or {}
    missing = profile.get("missing_values") or {}
    return [
        {"name": name, "type": "number" if any(t in types.get(name, "") for t in ("int", "float")) else "text",
         "missing": missing.get(name, 0)}
        for name in profile.get("column_names", [])
    ]


def context(telegram_user_id: str) -> dict:
    store, link = store_for(telegram_user_id)
    projects = store.list_projects()
    selected = next((p for p in projects if p["id"] == link["selected_project_id"]), None)

    datasets, selected_dataset = [], None
    if selected:
        rows = store.list_datasets(selected["id"])
        datasets = [_dataset_line(row) for row in rows[:5]]
        chosen = next((row for row in rows if row["id"] == link["selected_dataset_id"]), None)
        if chosen:
            selected_dataset = {**_dataset_line(chosen), "column_details": columns_of(chosen["profile"])}

    return {
        "account": mask_email(link["email"]),
        "projects": [{"project_id": p["id"], "name": p["name"]} for p in projects],
        "selected_project": {"project_id": selected["id"], "name": selected["name"]} if selected else None,
        "recent_datasets_in_selected_project": datasets,
        "selected_dataset": selected_dataset,
        "dashboard": dashboard_link("/telegram"),
    }


def select_project(telegram_user_id: str, wanted: str, create: bool) -> dict:
    store, _ = store_for(telegram_user_id)
    wanted = wanted.strip()
    projects = store.list_projects()
    matches = [p for p in projects if p["id"] == wanted or p["name"].casefold() == wanted.casefold()]

    if not matches and create:
        if not 1 <= len(wanted) <= 100:
            raise HTTPException(status_code=422, detail="A project name must be 1 to 100 characters.")
        matches = [store.create_project(wanted, "Created from Telegram")]
    if not matches:
        names = ", ".join(p["name"] for p in projects) or "none yet"
        raise HTTPException(
            status_code=404,
            detail=f"No project called '{wanted}' in your account. Your projects: {names}. "
                   "To make a new one, ask to create it.",
        )
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail=f"More than one project is called '{wanted}'. Use its id instead.")

    project = matches[0]
    telegram_store.select(telegram_user_id, project["id"], None)
    record(store, "project_selected", f"Selected project {project['name']}.", project_id=project["id"])
    return {"project_id": project["id"], "name": project["name"], "created": project not in projects}


# ---- 1. receive a dataset ---------------------------------------------------

async def save_dataset(telegram_user_id: str, file: UploadFile, event_key: str, project_id: str | None) -> dict:
    store, link = await run_in_threadpool(store_for, telegram_user_id)
    project_id = project_id or link["selected_project_id"]
    if not project_id:
        projects = await run_in_threadpool(store.list_projects)
        names = ", ".join(p["name"] for p in projects)
        raise HTTPException(
            status_code=409,
            detail="Choose a project before sending a file. "
                   + (f"Your projects: {names}." if names else "You have none yet: ask to create one."),
        )
    project = await run_in_threadpool(memory.require_project, store, project_id)

    # The same Telegram message twice gets the same dataset id: saved once.
    dataset_id = stable_id("dataset", link["user_id"], event_key)
    earlier = await run_in_threadpool(store.get_dataset, dataset_id)
    if earlier:
        telegram_store.select(telegram_user_id, project_id, dataset_id)
        return {"reused": True, **_dataset_reply(earlier)}

    try:
        received = await receive_dataset_file(file, config.UPLOAD_DIR, dataset_id)
    except HTTPException as exc:
        await run_in_threadpool(
            record, store, "dataset_rejected",
            f"Rejected {file.filename or 'a file'}: {exc.detail}", project_id=project_id,
        )
        raise

    try:
        saved = await run_in_threadpool(memory.save_uploaded_dataset, store, project_id, received, "telegram")
    except HTTPException:
        # A repeated message that arrived at the same moment may have won.
        earlier = await run_in_threadpool(store.get_dataset, dataset_id)
        if not earlier:
            raise
        saved = earlier

    telegram_store.select(telegram_user_id, project_id, dataset_id)
    await run_in_threadpool(
        record, store, "dataset_received",
        f"Saved {saved['filename']} ({saved['profile']['rows']} rows, {saved['profile']['columns']} columns) "
        f"in {project['name']}.",
        project_id=project_id, dataset_id=dataset_id,
    )
    return {"reused": False, **_dataset_reply(saved)}


def _dataset_reply(dataset: dict) -> dict:
    profile = dataset["profile"]
    return {
        **_dataset_line(dataset),
        "project_name": dataset.get("project_name"),
        "duplicate_rows": profile.get("duplicate_rows"),
        "column_details": columns_of(profile),
        "open_on_dashboard": dashboard_link(f"/dashboard?dataset={dataset['id']}"),
    }


# ---- 2. run an analysis -----------------------------------------------------

def _check_columns(dataset: dict, body) -> None:
    columns = {item["name"]: item for item in columns_of(dataset["profile"])}
    listed = ", ".join(f"{name} ({item['type']})" for name, item in columns.items())
    for label, name in (("value", body.value_column), ("category", body.category_column), ("date", body.date_column)):
        if name is not None and name not in columns:
            raise HTTPException(
                status_code=422,
                detail=f"The {label} column '{name}' is not in {dataset['filename']}. Its columns: {listed}.",
            )
    if columns[body.value_column]["type"] != "number":
        numbers = ", ".join(n for n, item in columns.items() if item["type"] == "number") or "none"
        raise HTTPException(
            status_code=422,
            detail=f"'{body.value_column}' does not hold numbers, so it cannot be totalled. Number columns: {numbers}.",
        )


def analyse(telegram_user_id: str, body) -> dict:
    store, link = store_for(telegram_user_id)
    dataset_id = str(body.dataset_id) if body.dataset_id else link["selected_dataset_id"]
    if not dataset_id:
        raise HTTPException(status_code=409, detail="There is no dataset in this conversation yet. Send a CSV file first.")
    dataset = memory.require_dataset(store, dataset_id)
    _check_columns(dataset, body)

    settings_used = {
        "value_column": body.value_column,
        "category_column": body.category_column,
        "date_column": body.date_column,
        "currency": body.currency,
        "remove_duplicates": body.remove_duplicates,
    }
    # The same Telegram message (and settings) twice = the same request_id,
    # so Week 10's unique (project_id, request_id) rule returns the first
    # run. "Run it again" is a NEW request on purpose.
    request_id = str(uuid4()) if body.run_again else stable_id(
        "analysis", link["user_id"], body.event_key, dataset_id, json.dumps(settings_used, sort_keys=True)
    )
    detail = memory.run_saved_analysis(
        store,
        SimpleNamespace(project_id=dataset["project_id"], dataset_id=dataset_id, request_id=request_id, **settings_used),
        source="telegram",
    )
    telegram_store.select(telegram_user_id, dataset["project_id"], dataset_id)

    view = telegram_view(detail)
    if not detail["reused"]:
        kind = {"completed": "analysis_completed", "needs_clarification": "analysis_needs_clarification"}.get(
            detail["status"], "analysis_failed")
        record(store, kind, f"{view['reference']} on {detail['dataset_filename']}: {detail['status'].replace('_', ' ')}.",
               project_id=detail["project_id"], dataset_id=dataset_id, analysis_id=detail["id"])
    return view


def find_analysis(store: MemoryStore, wanted: str) -> dict:
    """By full id, or by the short reference (A-1a2b3c4d) shown in the chat.
    Another account's analysis is "not found", even with its exact id."""
    wanted = wanted.strip()
    try:
        return memory.analysis_detail(store, str(UUID(wanted)))
    except ValueError:
        pass
    prefix = wanted.upper().removeprefix("A-").replace("-", "").lower()
    if len(prefix) >= 6:
        for row in store.list_analyses():
            if row["id"].replace("-", "").startswith(prefix):
                return memory.analysis_detail(store, row["id"])
    raise memory.not_found("Analysis")


def analysis_status(telegram_user_id: str, wanted: str) -> dict:
    store, _ = store_for(telegram_user_id)
    return telegram_view(find_analysis(store, wanted))


# ---- the summary: read back from the SAVED result ---------------------------

def number(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def amount(value: float, currency: str | None) -> str:
    return f"{currency} {number(value)}" if currency else number(value)


def summary_text(detail: dict) -> str:
    """Built only from numbers the Analytics Agent saved. It uses the
    column's own name ("total amount_paid"), never words like profit,
    revenue, patients or growth that the data does not prove."""
    ref = reference(detail["id"])
    head = f"{detail.get('project_name') or 'Project'} | {detail.get('dataset_filename') or 'dataset'}"
    link = dashboard_link(f"/analyses/{detail['id']}")

    if detail["status"] != "completed":
        if detail["status"] == "needs_clarification":
            questions = ((detail.get("result") or {}).get("analytics") or {}).get("questions") or []
            ask = " ".join(questions) or "The Analytics Agent needs a decision before it can calculate."
            return f"{head}\nNo numbers were calculated yet. {ask}\nReference: {ref}."
        return f"{head}\nThe analysis failed: {detail.get('error_message') or 'unknown error'}\nReference: {ref}."

    analytics = detail["result"]["analytics"]
    result, definitions = analytics["result"], analytics["definitions"]
    currency, value = definitions.get("currency"), definitions["value_column"]
    metrics = result["metrics"]

    lines = [
        head,
        f"{metrics['record_count']} records analysed ({definitions['rows_included']} of "
        f"{definitions['rows_in_file']} rows in the file).",
        f"Total {value}: {amount(metrics['total'], currency)}.",
        f"Average {value} per record: {amount(metrics['average_per_record'], currency)}.",
    ]

    if result.get("category_totals"):
        total = metrics["total"] or 0
        parts = []
        for item in result["category_totals"][:5]:
            share = f" ({item['total'] / total * 100:.1f}% of the total)" if total else ""
            parts.append(f"{item['category']} {amount(item['total'], currency)}{share}")
        more = len(result["category_totals"]) - 5
        lines.append(f"By {definitions['category_column']}: " + "; ".join(parts)
                     + (f"; and {more} more." if more > 0 else "."))

    if result.get("period_totals"):
        months = "; ".join(f"{p['period']} {amount(p['total'], currency)}" for p in result["period_totals"][:12])
        lines.append(f"By month ({definitions['date_column']}): {months}.")
    else:
        lines.append("No date column was used, so this does not show any change over time.")

    for warning in analytics.get("warnings", [])[:3]:
        lines.append(f"Note: {warning}")

    lines.append(f"Reference: {ref}. Saved on the dashboard: {link}")
    return "\n".join(lines)


def telegram_view(detail: dict) -> dict:
    ready = [r for r in detail.get("reports", []) if r["status"] == "ready"]
    analytics = ((detail.get("result") or {}).get("analytics") or {})
    return {
        "analysis_id": detail["id"],
        "reference": reference(detail["id"]),
        "analysis_status": detail["status"],
        "reused": detail.get("reused", False),
        "project_name": detail.get("project_name"),
        "dataset_filename": detail.get("dataset_filename"),
        "settings": detail.get("request_config"),
        "questions": analytics.get("questions", []) if detail["status"] == "needs_clarification" else [],
        "error_message": detail.get("error_message"),
        "ready_reports": len(ready),
        "summary_text": summary_text(detail),
        "open_on_dashboard": dashboard_link(f"/analyses/{detail['id']}"),
    }


# ---- 3. send the report PDF -------------------------------------------------

def _delivery_view(delivery: dict, report: dict, analysis: dict, message: str, already: bool = False) -> dict:
    return {
        "delivery_status": delivery["status"],
        "attempts": delivery["attempts"],
        "telegram_message_id": delivery.get("telegram_message_id"),
        "already_handled": already,
        "message": message,
        "report_id": report["id"],
        "analysis_id": analysis["id"],
        "reference": reference(analysis["id"]),
    }


def _ready_report(store: MemoryStore, detail: dict, event_key: str, use_ai: bool) -> dict:
    """The newest READY report of this analysis (web or Telegram), else a new
    one from the Report Agent. Same analysis id = matching numbers."""
    ready = next((r for r in detail["reports"] if r["status"] == "ready"), None)
    if ready:
        return ready
    report = memory.create_saved_report(
        store, detail["id"], use_ai, stable_id("report", detail["id"], event_key), source="telegram"
    )
    if report["status"] == "ready" and not report.get("reused"):
        record(store, "report_ready", f"PDF report ready for {reference(detail['id'])}.",
               analysis_id=detail["id"], report_id=report["id"])
    elif report["status"] == "failed":
        record(store, "report_failed", f"Report for {reference(detail['id'])} failed: {report['error_message']}",
               analysis_id=detail["id"], report_id=report["id"])
    return report


def deliver_report(telegram_user_id: str, wanted: str, event_key: str, send_again: bool, use_ai: bool) -> dict:
    store, link = store_for(telegram_user_id)
    detail = find_analysis(store, wanted)
    if detail["status"] != "completed":
        raise HTTPException(
            status_code=409,
            detail=f"{reference(detail['id'])} is {detail['status'].replace('_', ' ')}, so it has no report.",
        )

    report = _ready_report(store, detail, event_key, use_ai)
    if report["status"] != "ready":
        raise HTTPException(
            status_code=502,
            detail=f"The report could not be made, so nothing was sent: {report.get('error_message')}",
        )

    request_key = str(uuid4()) if send_again else stable_id("delivery", report["id"], event_key)
    delivery = store.find_delivery(report["id"], request_key)
    if delivery and delivery["status"] == "sent":
        return _delivery_view(delivery, report, detail, "This PDF was already sent for this request.", already=True)
    if delivery and delivery["status"] in ("sending", "unknown"):
        return _delivery_view(
            delivery, report, detail,
            "An earlier send may already have arrived. Check the chat; to send it again, ask to send it again.",
            already=True,
        )

    if delivery and delivery["attempts"] + SEND_ATTEMPTS > 10:
        raise HTTPException(status_code=409, detail="This delivery has been tried too many times. Ask to send it again.")

    # The destination is the linked Telegram account's private chat, chosen
    # here from the link. Never a chat id written by the AI.
    chat_id = int(link["telegram_user_id"])
    delivery = delivery or store.create_delivery({
        "report_id": report["id"],
        "analysis_id": detail["id"],
        "request_key": request_key,
        "telegram_chat_id": chat_id,
        "status": "pending",
    })

    stored = store.get_report(report["id"])
    try:
        pdf = store.download(stored["storage_bucket"], stored["storage_path"])
    except SupabaseError as exc:
        store.update_delivery(delivery["id"], {"status": "failed", "error_message": "The stored PDF could not be read.",
                                               "updated_at": now().isoformat()})
        raise HTTPException(status_code=502, detail="The stored PDF could not be read. Make the report again.") from exc

    token = bot_token()
    if not token:
        raise HTTPException(status_code=503, detail="The backend has no bot token, so it cannot send the PDF.")

    caption = f"ZANYRA Mini report | {reference(detail['id'])} | {detail.get('dataset_filename') or ''}"
    # Bounded retries, ONLY for failures where nothing can have been sent.
    attempts = delivery["attempts"]
    for attempt in range(1, SEND_ATTEMPTS + 1):
        attempts += 1
        store.update_delivery(delivery["id"], {"status": "sending", "attempts": attempts,
                                               "updated_at": now().isoformat()})
        outcome = telegram_api.send_document(token, chat_id, stored["filename"], pdf, caption)
        if outcome.kind != "retry":
            break
        if attempt < SEND_ATTEMPTS:
            time.sleep(min(max(outcome.retry_after, 1.0) * attempt, 5.0))

    if outcome.kind == "sent":
        values = {"status": "sent", "telegram_message_id": outcome.message_id, "error_message": None,
                  "sent_at": now().isoformat()}
        kind, text = "report_sent", f"PDF for {reference(detail['id'])} sent to Telegram."
    elif outcome.kind == "unknown":
        values = {"status": "unknown", "error_message": outcome.message}
        kind, text = "report_send_unknown", f"PDF for {reference(detail['id'])}: {outcome.message}"
    else:
        reason = outcome.message if outcome.kind == "failed" else f"{outcome.message} (tried {SEND_ATTEMPTS} times)"
        values = {"status": "failed", "error_message": reason}
        kind, text = "report_send_failed", f"PDF for {reference(detail['id'])} not sent: {reason}"

    delivery = store.update_delivery(delivery["id"], {**values, "updated_at": now().isoformat()}) or {
        **delivery, **values, "attempts": attempts}
    record(store, kind, text, analysis_id=detail["id"], report_id=report["id"],
           telegram_message_id=outcome.message_id)
    return _delivery_view(delivery, report, detail, values["error_message"] or outcome.message)


# ---- chat messages for the dashboard's activity list -----------------------

def log_message(telegram_user_id: str, direction: str, text: str, message_id: int | None) -> bool:
    if telegram_store.link_for_telegram(telegram_user_id) is None:
        return False   # unlinked chats are not recorded anywhere
    store, _ = store_for(telegram_user_id)
    kind = "message_in" if direction == "in" else "message_out"
    record(store, kind, text[:500], telegram_message_id=message_id,
           event_key=f"msg:{direction}:{message_id}" if message_id is not None else None)
    return True


# ---- disconnecting ----------------------------------------------------------

def unlink_from_telegram(telegram_user_id: str) -> str:
    store, link = store_for(telegram_user_id)
    record(store, "unlinked", "Telegram account disconnected from the chat.")
    telegram_store.delete_link(telegram_user_id=telegram_user_id)
    # store_for() has just made sure this token is current.
    sign_out_session(store.db.user.token)
    return "Disconnected. This chat can no longer see or change your ZANYRA Mini work."


def unlink_from_dashboard(store: MemoryStore) -> dict:
    link = telegram_store.delete_link(user_id=store.user_id)
    for item in [link, *telegram_store.delete_codes(store.user_id)]:
        end_session(item)
    if link:
        record(store, "unlinked", "Telegram account disconnected from the dashboard.")
    return {"unlinked": bool(link)}


# ---- the dashboard's view ---------------------------------------------------

def dashboard_status(store: MemoryStore) -> dict:
    link = telegram_store.link_for_user(store.user_id)
    try:
        store.list_events(limit=1)
        database = {"ready": True, "message": None}
    except SupabaseError as exc:
        database = {"ready": False, "message": exc.message}

    selected = None
    if link and link["selected_project_id"]:
        project = store.get_project(link["selected_project_id"])
        selected = project["name"] if project else None

    return {
        "bot": bot_info(),
        "gateway_running": gateway_reachable(),
        "bridge_configured": bool(bridge_secret()),
        "database": database,
        "link": {
            "telegram_user_id": link["telegram_user_id"],
            "telegram_username": link["telegram_username"],
            "linked_at": link["linked_at"],
            "selected_project": selected,
        } if link else None,
        "pending_code_expires_at": (telegram_store.pending_code(store.user_id) or {}).get("expires_at"),
    }
