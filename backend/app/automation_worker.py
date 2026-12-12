"""Week 12: carry out ONE automation run, step by step.

    retrieve (Google Drive) -> check -> analyse -> report -> notify (Telegram)

Nothing here calculates a number or draws a chart. It calls the SAME Week 10
functions as the website (save_uploaded_dataset, run_saved_analysis,
create_saved_report) and the SAME Week 11 Telegram delivery (deliver_report).

Who it works as: the schedule's owner, through that owner's Telegram link
session (Week 11). No secret / service_role key, so Row Level Security still
applies. No Telegram link = the automation cannot act for that account.

Three rules that make it reliable:
  1. Claim before working. A run is taken in ONE database step that only
     succeeds if it is still waiting; two schedulers cannot both take it.
  2. Save every step's result on the run row before the next step. A run
     that stopped halfway continues from the last saved step, and the ids
     made from the run id (stable_id) mean "do it again" finds the earlier
     dataset / analysis / report instead of making a second one.
  3. Delivery is tracked separately. A failed Telegram send never undoes
     the saved report, and retrying it never runs the agents again.
"""
from datetime import datetime, timedelta, timezone
import io
import logging
import os
import socket
import time
from types import SimpleNamespace

from fastapi import HTTPException
import pandas as pd

from app import application_memory as memory
from app import automation_time as clock
from app import google_drive, telegram_api, telegram_service, telegram_store
from app.memory_store import MemoryStore
from app.supabase_api import Conflict, SupabaseError
from app.uploads import receive_dataset_bytes


logger = logging.getLogger(__name__)

LEASE = timedelta(minutes=10)          # a claim lasts this long unless renewed
MAX_ATTEMPTS = 3                       # a run that keeps stopping is given up
RUN_TIME_LIMIT = timedelta(minutes=20) # a run taking longer is stopped
SEND_ATTEMPTS = 3

FINISHED = ("succeeded", "no_data", "failed", "skipped")


class StepFailed(Exception):
    """A step failed in a way the owner should read about."""


class LostClaim(Exception):
    """Another worker took this run over (our lease ran out)."""


class StopRequested(Exception):
    """The scheduler is shutting down (Ctrl+C): hand the run back."""


def worker_name(kind: str) -> str:
    return f"{kind}@{socket.gethostname()}:{os.getpid()}"[:100]


def now() -> datetime:
    return datetime.now(timezone.utc)


def run_reference(run_id: str) -> str:
    return "R-" + run_id.replace("-", "")[:8]


# ---- acting as the owner ------------------------------------------------------

def acting_store(user_id: str) -> tuple[MemoryStore, dict]:
    """The owner's store, through their Telegram link (refreshed if needed)."""
    link = telegram_store.link_for_user(user_id)
    if link is None:
        raise StepFailed("Telegram is not connected for this account, so the automation cannot work for it. "
                         "Dashboard -> Telegram -> Connect Telegram.")
    return telegram_service.store_for(link["telegram_user_id"])


# ---- creating run rows --------------------------------------------------------

def frozen_period(schedule: dict, moment: datetime) -> dict:
    period_date = schedule.get("period_date")
    period = clock.reporting_period(
        schedule["report_period"], schedule["time_zone"], moment,
        datetime.fromisoformat(period_date).date() if period_date else None,
    )
    return {
        "report_period": period.kind,
        "period_start": clock.iso_z(period.start) if period.start else None,
        "period_end": clock.iso_z(period.end) if period.end else None,
        "period_label": period.label,
        "time_zone": schedule["time_zone"],
    }


def create_scheduled_run(store: MemoryStore, schedule: dict, occurrence: datetime,
                         skipped_reason: str | None = None) -> dict | None:
    """One row per planned occurrence. None = it already had a row (the
    database's unique rule said so), which is not an error."""
    row = {
        "schedule_id": schedule["id"],
        "trigger": "scheduled",
        "scheduled_for": clock.iso_z(occurrence),
        **frozen_period(schedule, occurrence),
    }
    if skipped_reason:
        row.update(status="skipped", stage="skipped", error_message=skipped_reason,
                   delivery_status="not_needed", finished_at=clock.iso_z(now()))
    try:
        return store.create_run(row)
    except Conflict:
        return None


def create_manual_run(store: MemoryStore, schedule: dict, request_key: str) -> tuple[dict, bool]:
    """(run, created). The same click twice returns the first run."""
    earlier = store.find_run(schedule["id"], request_key=request_key)
    if earlier:
        return earlier, False
    row = {"schedule_id": schedule["id"], "trigger": "manual", "request_key": request_key,
           **frozen_period(schedule, now())}
    try:
        return store.create_run(row), True
    except Conflict:
        earlier = store.find_run(schedule["id"], request_key=request_key)
        if earlier is None:
            raise
        return earlier, False


# ---- claiming -----------------------------------------------------------------

def is_claimable(run: dict, moment: datetime) -> bool:
    if run["status"] == "queued":
        return True
    if run["status"] == "running" and run.get("lease_expires_at"):
        return clock.parse_instant(run["lease_expires_at"]) < moment
    return False


def claim(store: MemoryStore, run: dict, worker: str) -> dict | None:
    """Take the run in one database step, or return None (someone else has it)."""
    moment = now()
    if not is_claimable(run, moment):
        return None
    if run["attempts"] >= MAX_ATTEMPTS:
        # It was started 3 times and never finished: stop trying.
        store.claim_run(run["id"], run["status"], run["attempts"], clock.iso_z(moment), {
            "status": "failed", "claimed_by": None, "lease_expires_at": None,
            "error_message": f"Stopped after {MAX_ATTEMPTS} attempts that did not finish (the program was "
                             "closed or crashed each time). Use Run now to try again.",
            "finished_at": clock.iso_z(moment), "updated_at": clock.iso_z(moment),
        })
        return None
    return store.claim_run(run["id"], run["status"], run["attempts"], clock.iso_z(moment), {
        "status": "running",
        "claimed_by": worker,
        "lease_expires_at": clock.iso_z(moment + LEASE),
        "attempts": run["attempts"] + 1,
        "started_at": run.get("started_at") or clock.iso_z(moment),
        "updated_at": clock.iso_z(moment),
    })


# ---- one run -----------------------------------------------------------------

class Run:
    """The run being worked on, and the small helpers every step uses."""

    def __init__(self, store: MemoryStore, link: dict, row: dict, schedule: dict, worker: str, should_stop):
        self.store, self.link, self.row, self.schedule = store, link, row, schedule
        self.worker, self.should_stop = worker, should_stop
        self.id = row["id"]

    def save(self, **values) -> dict:
        """Save progress AND renew the claim. If the claim was lost, stop."""
        moment = now()
        values.update(lease_expires_at=clock.iso_z(moment + LEASE), updated_at=clock.iso_z(moment))
        saved = self.store.update_run(self.id, values, expect={"claimed_by": self.worker})
        if saved is None:
            raise LostClaim()
        self.row = saved
        return saved

    def checkpoint(self, stage: str) -> None:
        """Between steps: stop politely, or give up if it is taking too long."""
        if self.should_stop():
            raise StopRequested()
        started = self.row.get("started_at")
        if started and now() - clock.parse_instant(started) > RUN_TIME_LIMIT:
            raise StepFailed(f"The run took longer than {int(RUN_TIME_LIMIT.total_seconds() // 60)} minutes and "
                             "was stopped.")
        self.save(stage=stage)

    def stable_id(self, what: str) -> str:
        return telegram_service.stable_id("automation", what, self.id)


def execute(store: MemoryStore, link: dict, run_id: str, worker: str, should_stop=lambda: False) -> dict:
    """Do one run if it can be claimed. Returns the run as saved."""
    row = store.get_run(run_id)
    if row is None or row["status"] in FINISHED:
        return row
    claimed = claim(store, row, worker)
    if claimed is None:
        return store.get_run(run_id)

    schedule = store.get_schedule(claimed["schedule_id"])
    if schedule is None:
        return _finish(store, claimed, worker, "failed", "The schedule was deleted before the run started.")

    run = Run(store, link, claimed, schedule, worker, should_stop)
    try:
        if run.row.get("dataset_id") is None:
            run.checkpoint("retrieve")
            if not retrieve(run):
                notify(run, "no_data")
                return _finish(store, run.row, worker, "no_data")
        if run.row.get("analysis_id") is None or (run.row.get("summary") or {}).get("status") != "completed":
            run.checkpoint("analyse")
            analyse(run)
        if run.row.get("report_id") is None:
            run.checkpoint("report")
            make_report(run)
        run.checkpoint("notify")
        notify(run, "succeeded")
        return _finish(store, run.row, worker, "succeeded")
    except StepFailed as failure:
        message = str(failure)[:500]
        try:
            run.save(error_message=message)
            notify(run, "failed")
        except (LostClaim, SupabaseError, StepFailed):
            pass
        return _finish(store, run.row, worker, "failed", message)
    except StopRequested:
        # Hand it back: another start of the scheduler continues it.
        store.update_run(run.id, {"status": "queued", "claimed_by": None, "lease_expires_at": None,
                                  "updated_at": clock.iso_z(now())}, expect={"claimed_by": worker})
        raise
    except LostClaim:
        logger.warning("Run %s was taken over by another worker; stopping here.", run_reference(run.id))
        return store.get_run(run.id)
    except Exception:
        logger.exception("Automation run %s failed unexpectedly", run_reference(run.id))
        return _finish(store, run.row, worker, "failed",
                       "An unexpected error stopped the run. Inspect the scheduler or backend terminal.")


def _finish(store: MemoryStore, row: dict, worker: str, status: str, error: str | None = None) -> dict:
    moment = clock.iso_z(now())
    values = {"status": status, "stage": "done" if status != "failed" else row.get("stage", "queued"),
              "claimed_by": None, "lease_expires_at": None, "finished_at": moment, "updated_at": moment}
    if error:
        values["error_message"] = error
    try:
        saved = store.update_run(row["id"], values, expect={"claimed_by": worker})
    except SupabaseError:
        logger.error("Could not record the end of run %s (%s).", run_reference(row["id"]), status)
        return row
    return saved or store.get_run(row["id"]) or row


# ---- step 1: retrieve and check ------------------------------------------------

def _columns_needed(schedule: dict) -> list[str]:
    config = schedule["analysis_config"]
    needed = [config["value_column"]]
    for key in ("category_column", "date_column"):
        if config.get(key):
            needed.append(config[key])
    return needed


def retrieve(run: Run) -> bool:
    """Fetch FRESH bytes from Drive, check them, keep the rows of the period,
    and save them as a dataset. False = no rows in the period (no_data)."""
    schedule = run.schedule
    try:
        fetched = google_drive.fetch_csv(schedule["drive_file_id"], owner_user_id=run.store.user_id)
    except google_drive.DriveError as exc:
        raise StepFailed(exc.message) from exc
    source = fetched.source_record()

    # Read every cell as TEXT: the file is data, never instructions or code,
    # and this keeps the period's rows exactly as they were written.
    try:
        table = pd.read_csv(io.BytesIO(fetched.content), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as exc:
        raise StepFailed(f"'{source['name']}' is not a readable CSV file (check commas and UTF-8 encoding).") from exc

    missing = [column for column in _columns_needed(schedule) if column not in table.columns]
    if missing:
        raise StepFailed(f"'{source['name']}' has no column {', '.join(missing)}. "
                         f"Its columns are: {', '.join(map(str, table.columns))}.")

    rows_in_source = len(table)
    content, filename = fetched.content, source["name"]
    if run.row["period_start"]:
        date_column = schedule["analysis_config"].get("date_column")
        if not date_column:
            raise StepFailed("A day-by-day reporting period needs a date column in the schedule.")
        mask, unreadable = clock.rows_in_period(
            table[date_column], clock.parse_instant(run.row["period_start"]),
            clock.parse_instant(run.row["period_end"]), run.row["time_zone"],
        )
        table = table[mask]
        source["unreadable_dates"] = unreadable
        day = clock.parse_instant(run.row["period_start"]).astimezone(clock.zone(run.row["time_zone"])).date()
        stem = filename[:-4] if filename.lower().endswith(".csv") else filename
        filename = f"{stem[:100]}_{day.isoformat()}.csv"
        content = table.to_csv(index=False).encode("utf-8")

    run.save(source=source, rows_in_source=rows_in_source, rows_in_period=len(table))
    if len(table) == 0:
        return False

    dataset_id = run.stable_id("dataset")
    saved = run.store.get_dataset(dataset_id)
    if saved is None:
        try:
            received = receive_dataset_bytes(content, filename, dataset_id)
            saved = memory.save_uploaded_dataset(run.store, schedule["project_id"], received, "automation")
        except HTTPException as exc:
            # A crash right after saving it last time? Then it is there now.
            saved = run.store.get_dataset(dataset_id)
            if saved is None:
                raise StepFailed(f"The file could not be saved as a dataset: {exc.detail}") from exc
    run.save(dataset_id=saved["id"])
    return True


# ---- step 2: analyse ----------------------------------------------------------

def _summary(detail: dict) -> dict:
    """The few numbers the run page shows, copied from the SAVED analysis."""
    if detail["status"] != "completed":
        return {"status": detail["status"]}
    analytics = detail["result"]["analytics"]
    metrics, definitions = analytics["result"]["metrics"], analytics["definitions"]
    return {
        "status": "completed",
        "value_column": definitions["value_column"],
        "currency": definitions.get("currency"),
        "record_count": metrics["record_count"],
        "total": metrics["total"],
        "average": metrics["average_per_record"],
        "by_category": [{"category": item["category"], "total": item["total"]}
                        for item in (analytics["result"].get("category_totals") or [])[:10]],
    }


def analyse(run: Run) -> None:
    config = run.schedule["analysis_config"]
    try:
        detail = memory.run_saved_analysis(
            run.store,
            SimpleNamespace(project_id=run.schedule["project_id"], dataset_id=run.row["dataset_id"],
                            request_id=run.stable_id("analysis"),
                            value_column=config["value_column"], category_column=config.get("category_column"),
                            date_column=config.get("date_column"), currency=config.get("currency"),
                            remove_duplicates=config.get("remove_duplicates")),
            source="automation",
        )
    except HTTPException as exc:
        raise StepFailed(f"The analysis could not be saved: {exc.detail}") from exc

    run.save(analysis_id=detail["id"], summary=_summary(detail))
    if detail["status"] == "needs_clarification":
        questions = ((detail.get("result") or {}).get("analytics") or {}).get("questions") or []
        raise StepFailed("The Analytics Agent needs a decision before it can calculate: " + " ".join(questions))
    if detail["status"] != "completed":
        raise StepFailed(f"The analysis failed: {detail.get('error_message') or 'unknown error'}")


# ---- step 3: the PDF ---------------------------------------------------------

def make_report(run: Run) -> None:
    try:
        report = memory.create_saved_report(run.store, run.row["analysis_id"], bool(run.schedule.get("use_ai")),
                                            run.stable_id("report"), source="automation")
    except HTTPException as exc:
        raise StepFailed(f"The report could not be made: {exc.detail}") from exc
    if report["status"] != "ready":
        raise StepFailed(f"The report could not be made: {report.get('error_message') or report['status']}")
    run.save(report_id=report["id"])


# ---- step 4: tell the owner on Telegram ---------------------------------------

def message_text(row: dict, schedule: dict, outcome: str, detail: dict | None = None) -> str:
    """Built by code from saved records. The numbers come from the SAVED
    analysis, through the same summary_text the Week 11 chat uses."""
    when = (f"planned for {clock.describe_local(clock.parse_instant(row['scheduled_for']), row['time_zone'])}"
            if row.get("scheduled_for") else "started with Run now")
    lines = [
        f"ZANYRA Mini automation | {schedule['name']}",
        f"Run {run_reference(row['id'])} ({when})",
        f"Period: {row['period_label']} | Time zone: {row['time_zone']}",
    ]
    source = row.get("source") or {}
    if source.get("name"):
        lines.append(f"Source: {source['name']} (Google Drive, last changed {source.get('modified_time') or 'unknown'})")
    history = telegram_service.dashboard_link("/automation")

    if outcome == "no_data":
        lines += [
            "No matching records were found for the selected reporting period.",
            f"The file has {row.get('rows_in_source') or 0} rows; none of them are dated in this period. This does "
            "not prove that nothing happened, only that the file holds no records for it.",
            f"Run history: {history}",
        ]
    elif outcome == "failed":
        lines += [
            f"The run FAILED at the '{row.get('stage')}' step: {row.get('error_message') or 'unknown error'}",
            f"No report was sent. Run history: {history}",
        ]
    else:
        lines += ["", telegram_service.summary_text(detail), "The PDF report follows."]
    return "\n".join(lines)


def send_text(token: str, chat_id: int, text: str) -> telegram_api.SendOutcome:
    """Bounded retries, ONLY when nothing can have been sent."""
    for attempt in range(1, SEND_ATTEMPTS + 1):
        outcome = telegram_api.send_message(token, chat_id, text)
        if outcome.kind != "retry":
            return outcome
        if attempt < SEND_ATTEMPTS:
            time.sleep(min(max(outcome.retry_after, 1.0) * attempt, 5.0))
    return telegram_api.SendOutcome("failed", f"{outcome.message} (tried {SEND_ATTEMPTS} times)")


def _text_part(outcome: telegram_api.SendOutcome) -> dict:
    if outcome.kind == "sent":
        return {"status": "sent", "message_id": outcome.message_id}
    if outcome.kind == "unknown":
        return {"status": "uncertain", "error": outcome.message}
    return {"status": "failed", "error": outcome.message}


def _pdf_part(run: Run, send_again: bool) -> dict:
    """The Week 11 delivery path: the same telegram_deliveries record, the
    same retry rules, the same 'unknown is never resent automatically'."""
    try:
        result = telegram_service.deliver_report(
            run.link["telegram_user_id"], run.row["analysis_id"], f"automation:{run.id}",
            send_again, bool(run.schedule.get("use_ai")),
        )
    except HTTPException as exc:
        return {"status": "failed", "error": str(exc.detail)[:300]}
    status = {"sent": "sent", "failed": "failed"}.get(result["delivery_status"], "uncertain")
    part = {"status": status, "report_id": result["report_id"], "attempts": result["attempts"]}
    if result.get("telegram_message_id"):
        part["message_id"] = result["telegram_message_id"]
    if status != "sent":
        part["error"] = result["message"]
    return part


def overall(delivery: dict) -> str:
    states = [part.get("status") for part in delivery.values()]
    if not states:
        return "pending"
    if "uncertain" in states:
        return "uncertain"
    if "failed" in states:
        return "failed"
    return "sent" if all(state == "sent" for state in states) else "pending"


def notify(run: Run, outcome: str, send_again: bool = False) -> None:
    """Send the summary text, then the PDF (when there is one). Each part's
    result is saved on the run. A Telegram problem is RECORDED, not raised:
    the analysis and the report stay saved either way."""
    delivery = dict(run.row.get("delivery") or {})
    token = telegram_service.bot_token()
    if not token:
        delivery["summary"] = {"status": "failed", "error": "The backend has no Telegram bot token."}
        run.save(delivery=delivery, delivery_status="failed")
        return
    chat_id = int(run.link["telegram_user_id"])   # the owner's own private chat, from the link

    summary = dict(delivery.get("summary") or {})
    if summary.get("status") == "sending":
        # An earlier attempt stopped in the middle of sending: it may have arrived.
        summary = {"status": "uncertain", "error": "An earlier attempt stopped while sending. It may have arrived."}
    if summary.get("status") != "sent" and (summary.get("status") != "uncertain" or send_again):
        detail = memory.analysis_detail(run.store, run.row["analysis_id"]) if outcome == "succeeded" else None
        text = message_text(run.row, run.schedule, outcome, detail)
        run.save(delivery={**delivery, "summary": {"status": "sending"}}, delivery_status="sending")
        summary = _text_part(send_text(token, chat_id, text))
    delivery["summary"] = summary

    if outcome == "succeeded" and run.row.get("report_id"):
        pdf = dict(delivery.get("pdf") or {})
        if pdf.get("status") != "sent" and (pdf.get("status") != "uncertain" or send_again):
            run.save(delivery={**delivery, "pdf": {"status": "sending"}}, delivery_status="sending")
            pdf = _pdf_part(run, send_again)
        delivery["pdf"] = pdf

    run.save(delivery=delivery, delivery_status=overall(delivery))


def retry_delivery(store: MemoryStore, link: dict, run_id: str, send_again: bool, worker: str) -> dict:
    """Send what was not sent, WITHOUT running the agents again.
    'uncertain' parts are only sent again when the owner says so."""
    row = store.get_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if row["status"] not in ("succeeded", "no_data", "failed"):
        raise HTTPException(status_code=409, detail=f"This run is {row['status']}; wait until it has finished.")
    if row["delivery_status"] == "sent" and not send_again:
        return row
    if row["delivery_status"] == "uncertain" and not send_again:
        raise HTTPException(status_code=409, detail="The message may already have arrived. Check Telegram first; "
                                                    "to send it anyway, choose 'Send again'.")
    if row["delivery_status"] in ("sending", "not_needed"):
        raise HTTPException(status_code=409, detail=f"Nothing to retry (delivery is {row['delivery_status']}).")

    # Take the delivery in one step, so two clicks cannot send twice.
    moment = now()
    claimed = store.update_run(run_id, {
        "claimed_by": worker, "lease_expires_at": clock.iso_z(moment + LEASE),
        "delivery_status": "sending", "updated_at": clock.iso_z(moment),
    }, expect={"delivery_status": row["delivery_status"]})
    if claimed is None:
        raise HTTPException(status_code=409, detail="Another retry of this delivery is already running.")

    schedule = store.get_schedule(row["schedule_id"])
    if schedule is None:
        raise HTTPException(status_code=404, detail="The schedule was deleted.")
    run = Run(store, link, claimed, schedule, worker, lambda: False)
    if send_again:
        # Forget the old parts' results: this is a deliberate new send.
        run.row = {**run.row, "delivery": {}}
    try:
        notify(run, row["status"], send_again)
    finally:
        store.update_run(run_id, {"claimed_by": None, "lease_expires_at": None,
                                  "updated_at": clock.iso_z(now())}, expect={"claimed_by": worker})
    return store.get_run(run_id)


