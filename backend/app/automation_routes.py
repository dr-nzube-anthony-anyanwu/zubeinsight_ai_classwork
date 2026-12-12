"""Week 12 routes for the dashboard's Automation page (signed in, as Week 10).

    GET  /app/automation/status                  is everything ready?
    GET  /app/automation/schedules               your schedules
    POST /app/automation/schedules               make one
    POST /app/automation/schedules/{id}          change its settings
    POST /app/automation/schedules/{id}/enabled  pause / resume
    POST /app/automation/schedules/{id}/delete   delete it (and its run history)
    POST /app/automation/schedules/{id}/run      Run now
    GET  /app/automation/runs                    run history (?schedule_id=)
    GET  /app/automation/runs/{id}               one run (the page polls this)
    POST /app/automation/runs/{id}/deliver       retry / send again on Telegram

The owner always comes from the verified sign-in. The Drive file comes from
this computer's Google connection, and the Telegram destination from your
Telegram link: neither can be typed into a request.
"""
from datetime import date, datetime, timezone
import json
import logging
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app import application_memory as memory
from app import automation_time as clock
from app import automation_worker as worker
from app import google_drive, telegram_store
from app.config import SCHEDULER_HEARTBEAT_FILE, settings
from app.memory_routes import Store
from app.memory_store import MemoryStore
from app.supabase_api import SupabaseError


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/app/automation", tags=["Week 12: autonomous analytics"])


# ---- request bodies (unknown fields are rejected) -------------------------------

class ScheduleSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    local_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="24-hour HH:MM, e.g. 09:00")
    time_zone: str = Field(default="Africa/Lagos", max_length=64)
    report_period: Literal["full_dataset", "previous_day", "specific_day"] = "full_dataset"
    period_date: date | None = None
    value_column: str = Field(min_length=1, max_length=100)
    category_column: str | None = Field(default=None, max_length=100)
    date_column: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, min_length=1, max_length=10)
    remove_duplicates: bool | None = None
    use_ai: bool = False

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Give the schedule a name.")
        return value.strip()

    @field_validator("category_column", "date_column", "currency")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("time_zone")
    @classmethod
    def real_zone(cls, value: str) -> str:
        clock.zone(value)
        return value

    @model_validator(mode="after")
    def period_rules(self):
        if self.report_period != "full_dataset" and not self.date_column:
            raise ValueError("A day-by-day reporting period needs the date column (for the classroom file: visit_date).")
        if self.report_period == "specific_day" and self.period_date is None:
            raise ValueError("Choose the date to analyse.")
        if self.report_period != "specific_day":
            self.period_date = None
        return self

    def analysis_config(self) -> dict:
        return {"value_column": self.value_column, "category_column": self.category_column,
                "date_column": self.date_column, "currency": self.currency,
                "remove_duplicates": self.remove_duplicates}


class ScheduleCreate(ScheduleSettings):
    project_id: UUID
    enabled: bool = False


class EnabledBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class RunNowBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Made fresh by the browser for each click: the same click twice = one run.
    request_key: UUID


class DeliverBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    send_again: bool = False


# ---- how things are shown ---------------------------------------------------------

def public_schedule(row: dict) -> dict:
    next_run = clock.parse_instant(row["next_run_at"]) if row.get("next_run_at") else None
    return {
        "id": row["id"],
        "name": row["name"],
        "project_id": row["project_id"],
        "project_name": (row.get("project") or {}).get("name"),
        "drive_file_id": row["drive_file_id"],
        "drive_file_name": row.get("drive_file_name"),
        "drive_link": google_drive.drive_link(row["drive_file_id"]),
        "analysis_config": row["analysis_config"],
        "report_period": row["report_period"],
        "period_date": row.get("period_date"),
        "local_time": row["local_time"][:5],
        "time_zone": row["time_zone"],
        "use_ai": row["use_ai"],
        "enabled": row["enabled"],
        "next_run_at": row.get("next_run_at"),
        "next_run_local": clock.describe_local(next_run, row["time_zone"]) if next_run else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def public_run(row: dict) -> dict:
    # "running" but its worker stopped renewing the claim: the program that
    # was doing it was closed. The scheduler continues it when it next runs.
    stalled = (row["status"] == "running" and bool(row.get("lease_expires_at"))
               and clock.parse_instant(row["lease_expires_at"]) < worker.now())
    return {
        **{key: value for key, value in row.items() if key not in ("claimed_by", "owner_id")},
        "reference": worker.run_reference(row["id"]),
        "scheduled_for_local": clock.describe_local(clock.parse_instant(row["scheduled_for"]), row["time_zone"])
        if row.get("scheduled_for") else None,
        "stalled": bool(stalled),
    }


def require_schedule(store: MemoryStore, schedule_id: UUID) -> dict:
    row = store.get_schedule(str(schedule_id))
    if row is None:
        raise memory.not_found("Schedule")
    return row


def require_telegram(user_id: str) -> dict:
    link = telegram_store.link_for_user(user_id)
    if link is None:
        raise HTTPException(
            status_code=409,
            detail="Connect Telegram first (Telegram page). The automation sends its reports there, and works "
                   "for your account through that connection.",
        )
    return link


def require_drive_file(user_id: str) -> dict:
    connection = google_drive.read_connection()
    if connection.get("owner_user_id") != user_id:
        raise HTTPException(
            status_code=409,
            detail="Google Drive is not connected for your account on this computer. Run "
                   f"{google_drive.CONNECT_HINT} in PowerShell (see the Week 12 setup guide).",
        )
    if not connection.get("dataset_file_id"):
        raise HTTPException(status_code=409, detail="No Drive dataset file yet. Run .\\google-drive.ps1 bootstrap first.")
    return connection


def scheduler_status() -> dict:
    try:
        data = json.loads(SCHEDULER_HEARTBEAT_FILE.read_text(encoding="utf-8"))
        last = datetime.fromisoformat(data["last_tick_at"])
    except (OSError, ValueError, KeyError):
        return {"running": False, "last_check_at": None, "seconds_since_check": None}
    age = (datetime.now(timezone.utc) - last).total_seconds()
    limit = max(3 * int(data.get("poll_seconds") or settings.scheduler_poll_seconds), 90)
    return {"running": age <= limit, "last_check_at": data["last_tick_at"], "seconds_since_check": int(age)}


# ---- routes ---------------------------------------------------------------------------

@router.get("/status")
def status(store: Store):
    link = telegram_store.link_for_user(store.user_id)
    try:
        store.list_schedules()
        database = {"ready": True, "message": None}
    except SupabaseError as exc:
        database = {"ready": False, "message": exc.message}
    return {
        "telegram": {"linked": link is not None, "username": link.get("telegram_username") if link else None},
        "google": google_drive.status_for(store.user_id),
        "scheduler": scheduler_status(),
        "database": database,
        "default_time_zone": settings.automation_timezone,
    }


@router.get("/schedules")
def list_schedules(store: Store):
    return [public_schedule(row) for row in store.list_schedules()]


def _next_run(local_time: str, time_zone: str) -> str:
    return clock.iso_z(clock.next_occurrence(clock.parse_local_time(local_time), time_zone, worker.now()))


@router.post("/schedules", status_code=201)
def create_schedule(body: ScheduleCreate, store: Store):
    require_telegram(store.user_id)
    connection = require_drive_file(store.user_id)
    memory.require_project(store, str(body.project_id))
    row = store.create_schedule({
        "id": str(uuid4()),
        # The owner is the VERIFIED user; the file is the one recorded on
        # this computer by bootstrap. Neither comes from the browser.
        "owner_id": store.user_id,
        "project_id": str(body.project_id),
        "name": body.name,
        "drive_file_id": connection["dataset_file_id"],
        "drive_file_name": connection.get("dataset_file_name"),
        "analysis_config": body.analysis_config(),
        "report_period": body.report_period,
        "period_date": body.period_date.isoformat() if body.period_date else None,
        "local_time": body.local_time,
        "time_zone": body.time_zone,
        "use_ai": body.use_ai,
        "enabled": body.enabled,
        "next_run_at": _next_run(body.local_time, body.time_zone) if body.enabled else None,
    })
    return public_schedule(row)


@router.post("/schedules/{schedule_id}")
def update_schedule(schedule_id: UUID, body: ScheduleSettings, store: Store):
    current = require_schedule(store, schedule_id)
    values = {
        "name": body.name,
        "analysis_config": body.analysis_config(),
        "report_period": body.report_period,
        "period_date": body.period_date.isoformat() if body.period_date else None,
        "local_time": body.local_time,
        "time_zone": body.time_zone,
        "use_ai": body.use_ai,
    }
    if current["enabled"]:
        # A new time means a new next run, counted from now.
        values["next_run_at"] = _next_run(body.local_time, body.time_zone)
    row = store.update_schedule(str(schedule_id), values)
    if row is None:
        raise memory.not_found("Schedule")
    return public_schedule(store.get_schedule(str(schedule_id)))


@router.post("/schedules/{schedule_id}/enabled")
def set_enabled(schedule_id: UUID, body: EnabledBody, store: Store):
    current = require_schedule(store, schedule_id)
    if body.enabled:
        require_telegram(store.user_id)
    values = {"enabled": body.enabled,
              "next_run_at": _next_run(current["local_time"], current["time_zone"]) if body.enabled else None}
    if store.update_schedule(str(schedule_id), values) is None:
        raise memory.not_found("Schedule")
    return public_schedule(store.get_schedule(str(schedule_id)))


@router.post("/schedules/{schedule_id}/delete")
def delete_schedule(schedule_id: UUID, store: Store):
    require_schedule(store, schedule_id)
    if not store.delete_schedule(str(schedule_id)):
        raise memory.not_found("Schedule")
    return {"deleted": True}


def run_in_background(user_id: str, run_id: str) -> None:
    """Run now: done by the backend straight away (no need to wait for the
    scheduler's next check). The same claim rule applies, so if a scheduler
    picks the same run up, only one of them does it."""
    try:
        store, link = worker.acting_store(user_id)
        done = worker.execute(store, link, run_id, worker.worker_name("backend"))
        logger.info("Run now %s finished: %s", worker.run_reference(run_id), (done or {}).get("status"))
    except Exception:
        logger.exception("Run now %s could not be carried out", worker.run_reference(run_id))


@router.post("/schedules/{schedule_id}/run", status_code=202)
def run_now(schedule_id: UUID, body: RunNowBody, store: Store, background: BackgroundTasks):
    schedule = require_schedule(store, schedule_id)
    require_telegram(store.user_id)
    run, created = worker.create_manual_run(store, schedule, str(body.request_key))
    if created:
        background.add_task(run_in_background, store.user_id, run["id"])
    return {**public_run(run), "reused": not created}


@router.get("/runs")
def list_runs(store: Store, schedule_id: UUID | None = None,
              limit: Annotated[int, Query(ge=1, le=100)] = 30):
    return [public_run(row) for row in store.list_runs(str(schedule_id) if schedule_id else None, limit)]


@router.get("/runs/{run_id}")
def get_run(run_id: UUID, store: Store):
    row = store.get_run(str(run_id))
    if row is None:
        raise memory.not_found("Run")
    return public_run(row)


@router.post("/runs/{run_id}/deliver")
def deliver(run_id: UUID, body: DeliverBody, store: Store):
    if store.get_run(str(run_id)) is None:
        raise memory.not_found("Run")
    require_telegram(store.user_id)
    try:
        acting, link = worker.acting_store(store.user_id)
    except worker.StepFailed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    row = worker.retry_delivery(acting, link, str(run_id), body.send_again, worker.worker_name("backend"))
    return public_run(row)
