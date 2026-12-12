"""Application memory: the questions the app asks Supabase, one method each.

Every method runs as the signed-in user (see supabase_api.UserDatabase), so a
row that belongs to someone else is simply not found: get_* returns None and
list_* leaves it out. The tests use an in-memory copy of this class with the
same rules (tests/test_application_memory.py).
"""
from app.supabase_api import Conflict, UserDatabase


PROJECT_COLUMNS = "id,owner_id,name,description,created_at,updated_at"
DATASET_COLUMNS = (
    "id,project_id,filename,size_bytes,sha256,storage_bucket,storage_path,"
    "profile,source,created_at,project:projects!datasets_project_fk(name)"
)
ANALYSIS_LIST_COLUMNS = (
    "id,project_id,dataset_id,status,source,error_message,created_at,completed_at,"
    "project:projects!analyses_project_fk(name),"
    "dataset:datasets!analyses_dataset_fk(filename),"
    "reports:reports!reports_analysis_fk(id,status)"
)
ANALYSIS_DETAIL_COLUMNS = (
    "*,project:projects!analyses_project_fk(name),"
    "dataset:datasets!analyses_dataset_fk(filename,profile)"
)
REPORT_COLUMNS = (
    "*,analysis:analyses!reports_analysis_fk(project_id,dataset_id,"
    "project:projects!analyses_project_fk(name),"
    "dataset:datasets!analyses_dataset_fk(filename))"
)


SCHEDULE_COLUMNS = "*,project:projects!automation_schedules_project_fk(name)"


def _eq(value) -> str:
    return f"eq.{value}"


def _first(rows: list[dict]) -> dict | None:
    return rows[0] if rows else None


def _flatten(row: dict | None) -> dict | None:
    """Turn embedded {"project": {"name": ...}} into project_name, etc."""
    if row is None:
        return None
    row = dict(row)
    project = row.pop("project", None) or {}
    dataset = row.pop("dataset", None) or {}
    analysis = row.pop("analysis", None)
    if analysis:
        row["project_id"] = analysis.get("project_id")
        row["dataset_id"] = analysis.get("dataset_id")
        project = analysis.get("project") or {}
        dataset = analysis.get("dataset") or {}
    if project or "project_id" in row:
        row["project_name"] = project.get("name")
    if dataset or "dataset_id" in row:
        row["dataset_filename"] = dataset.get("filename")
        if "profile" in dataset:
            row["dataset_profile"] = dataset["profile"]
    return row


class MemoryStore:
    def __init__(self, db: UserDatabase):
        self.db = db
        self.user_id = db.user.id

    # ---- profile ------------------------------------------------------------

    def profile(self) -> dict | None:
        return _first(self.db.select(
            "profiles",
            {"select": "id,display_name,created_at", "id": _eq(self.user_id)},
            "Loading your profile",
        ))

    # ---- projects -----------------------------------------------------------

    def list_projects(self) -> list[dict]:
        return self.db.select(
            "projects",
            {"select": PROJECT_COLUMNS, "order": "updated_at.desc"},
            "Loading your projects",
        )

    def get_project(self, project_id: str) -> dict | None:
        return _first(self.db.select(
            "projects",
            {"select": PROJECT_COLUMNS, "id": _eq(project_id)},
            "Loading the project",
        ))

    def create_project(self, name: str, description: str) -> dict:
        return self.db.insert(
            "projects",
            # The owner is the VERIFIED user, never a value from the browser.
            {"owner_id": self.user_id, "name": name, "description": description},
            "Saving the project",
        )

    # ---- datasets -----------------------------------------------------------

    def create_dataset(self, row: dict) -> dict:
        self.db.insert("datasets", row, "Saving the dataset record")
        return self.get_dataset(row["id"])

    def get_dataset(self, dataset_id: str) -> dict | None:
        return _flatten(_first(self.db.select(
            "datasets",
            {"select": DATASET_COLUMNS, "id": _eq(dataset_id)},
            "Loading the dataset",
        )))

    def list_datasets(self, project_id: str) -> list[dict]:
        rows = self.db.select(
            "datasets",
            {"select": DATASET_COLUMNS, "project_id": _eq(project_id), "order": "created_at.desc"},
            "Loading the project's datasets",
        )
        return [_flatten(row) for row in rows]

    # ---- analyses -----------------------------------------------------------

    def create_analysis(self, row: dict) -> dict:
        return self.db.insert("analyses", row, "Saving the analysis record")

    def get_analysis(self, analysis_id: str) -> dict | None:
        return _flatten(_first(self.db.select(
            "analyses",
            {"select": ANALYSIS_DETAIL_COLUMNS, "id": _eq(analysis_id)},
            "Loading the analysis",
        )))

    def find_analysis(self, project_id: str, request_id: str) -> dict | None:
        return _first(self.db.select(
            "analyses",
            {"select": "id", "project_id": _eq(project_id), "request_id": _eq(request_id)},
            "Checking for an earlier request",
        ))

    def list_analyses(self, project_id: str | None = None, limit: int = 100) -> list[dict]:
        params = {"select": ANALYSIS_LIST_COLUMNS, "order": "created_at.desc", "limit": str(limit)}
        if project_id:
            params["project_id"] = _eq(project_id)
        rows = self.db.select("analyses", params, "Loading the analysis history")
        return [_flatten(row) for row in rows]

    def update_analysis(self, analysis_id: str, values: dict, only_if_status: str | None = None) -> dict | None:
        filters = {"id": _eq(analysis_id)}
        if only_if_status:
            # Change it only if nobody else finished it first.
            filters["status"] = _eq(only_if_status)
        return _first(self.db.update("analyses", filters, values, "Saving the analysis"))

    # ---- reports ------------------------------------------------------------

    def create_report(self, row: dict) -> dict:
        return self.db.insert("reports", row, "Saving the report record")

    def get_report(self, report_id: str) -> dict | None:
        return _flatten(_first(self.db.select(
            "reports",
            {"select": REPORT_COLUMNS, "id": _eq(report_id)},
            "Loading the report",
        )))

    def find_report(self, analysis_id: str, request_id: str) -> dict | None:
        return _first(self.db.select(
            "reports",
            {"select": "id", "analysis_id": _eq(analysis_id), "request_id": _eq(request_id)},
            "Checking for an earlier request",
        ))

    def list_reports(self, analysis_id: str | None = None, limit: int = 100) -> list[dict]:
        params = {"select": REPORT_COLUMNS, "order": "created_at.desc", "limit": str(limit)}
        if analysis_id:
            params["analysis_id"] = _eq(analysis_id)
        rows = self.db.select("reports", params, "Loading your reports")
        return [_flatten(row) for row in rows]

    def update_report(self, report_id: str, values: dict, only_if_status: str | None = None) -> dict | None:
        filters = {"id": _eq(report_id)}
        if only_if_status:
            filters["status"] = _eq(only_if_status)
        return _first(self.db.update("reports", filters, values, "Saving the report"))

    # ---- Week 11: Telegram activity and report deliveries --------------------

    def create_event(self, row: dict) -> dict | None:
        """Saves one activity entry. The same event_key twice is saved once."""
        try:
            return self.db.insert("telegram_events", row, "Saving the Telegram activity")
        except Conflict:
            return None

    def list_events(self, limit: int = 50) -> list[dict]:
        return self.db.select(
            "telegram_events",
            {"select": "*", "order": "created_at.desc", "limit": str(limit)},
            "Loading the Telegram activity",
        )

    def find_delivery(self, report_id: str, request_key: str) -> dict | None:
        return _first(self.db.select(
            "telegram_deliveries",
            {"select": "*", "report_id": _eq(report_id), "request_key": _eq(request_key)},
            "Checking for an earlier delivery",
        ))

    def create_delivery(self, row: dict) -> dict:
        return self.db.insert("telegram_deliveries", row, "Saving the delivery record")

    def update_delivery(self, delivery_id: str, values: dict) -> dict | None:
        return _first(self.db.update(
            "telegram_deliveries", {"id": _eq(delivery_id)}, values, "Saving the delivery record"
        ))

    def list_deliveries(self, analysis_id: str) -> list[dict]:
        return self.db.select(
            "telegram_deliveries",
            {"select": "*", "analysis_id": _eq(analysis_id), "order": "created_at.desc"},
            "Loading the Telegram deliveries",
        )

    # ---- Week 12: automation schedules and runs ------------------------------

    def list_schedules(self) -> list[dict]:
        return self.db.select(
            "automation_schedules",
            {"select": SCHEDULE_COLUMNS, "order": "created_at.asc"},
            "Loading your schedules",
        )

    def get_schedule(self, schedule_id: str) -> dict | None:
        return _first(self.db.select(
            "automation_schedules",
            {"select": SCHEDULE_COLUMNS, "id": _eq(schedule_id)},
            "Loading the schedule",
        ))

    def due_schedules(self, now_iso: str) -> list[dict]:
        """Enabled schedules whose next planned time has arrived."""
        return self.db.select(
            "automation_schedules",
            {"select": SCHEDULE_COLUMNS, "enabled": "is.true", "next_run_at": f"lte.{now_iso}",
             "order": "next_run_at.asc"},
            "Looking for due schedules",
        )

    def create_schedule(self, row: dict) -> dict:
        # The id is always made by the backend, so the saved row is read back by it.
        self.db.insert("automation_schedules", row, "Saving the schedule")
        return self.get_schedule(row["id"])

    def update_schedule(self, schedule_id: str, values: dict, only_if_next_run_at: str | None = None) -> dict | None:
        """only_if_next_run_at: change it only if nobody moved the clock first
        (two schedulers must not both advance the same schedule)."""
        filters = {"id": _eq(schedule_id)}
        if only_if_next_run_at is not None:
            filters["next_run_at"] = _eq(only_if_next_run_at)
        return _first(self.db.update("automation_schedules", filters, values, "Saving the schedule"))

    def delete_schedule(self, schedule_id: str) -> bool:
        return bool(self.db.delete("automation_schedules", {"id": _eq(schedule_id)}, "Deleting the schedule"))

    def create_run(self, row: dict) -> dict:
        """Raises Conflict when this occurrence (or this Run-now click) already
        has a row: the database's unique rule, not Python, stops duplicates."""
        return self.db.insert("automation_runs", row, "Saving the automation run")

    def get_run(self, run_id: str) -> dict | None:
        return _first(self.db.select(
            "automation_runs", {"select": "*", "id": _eq(run_id)}, "Loading the automation run"
        ))

    def find_run(self, schedule_id: str, *, scheduled_for: str | None = None, request_key: str | None = None) -> dict | None:
        params = {"select": "*", "schedule_id": _eq(schedule_id)}
        if scheduled_for is not None:
            params["scheduled_for"] = _eq(scheduled_for)
        if request_key is not None:
            params["request_key"] = _eq(request_key)
        return _first(self.db.select("automation_runs", params, "Checking for an earlier run"))

    def list_runs(self, schedule_id: str | None = None, limit: int = 30) -> list[dict]:
        params = {"select": "*", "order": "created_at.desc", "limit": str(limit)}
        if schedule_id:
            params["schedule_id"] = _eq(schedule_id)
        return self.db.select("automation_runs", params, "Loading the run history")

    def open_runs(self) -> list[dict]:
        """Runs waiting to start, or started (maybe by a program that stopped)."""
        return self.db.select(
            "automation_runs",
            {"select": "*", "status": "in.(queued,running)", "order": "created_at.asc", "limit": "20"},
            "Looking for waiting runs",
        )

    def claim_run(self, run_id: str, status: str, attempts: int, now_iso: str, values: dict) -> dict | None:
        """Take a run, in ONE database step, only if it is still exactly as we
        read it: same status, same attempts count, and (for a "running" run)
        its previous worker's lease has run out. Two schedulers racing:
        exactly one gets a row back.

        Plain filters only, on purpose: PostgREST checks an or=(...) filter
        AGAIN on the returned row, so a claim written with or=(...) changes
        the row but returns nothing (found by supabase/tests/run-local-rest-check.ps1)."""
        filters = {"id": _eq(run_id), "status": _eq(status), "attempts": _eq(attempts)}
        if status == "running":
            filters["lease_expires_at"] = f"lt.{now_iso}"
        elif status != "queued":
            return None
        return _first(self.db.update("automation_runs", filters, values, "Claiming the automation run"))

    def update_run(self, run_id: str, values: dict, expect: dict | None = None) -> dict | None:
        """expect: change it only if these columns still hold these values,
        e.g. {"claimed_by": me} = only while this worker still holds the claim.
        None = no row changed (someone else got there first)."""
        filters = {"id": _eq(run_id)}
        for column, value in (expect or {}).items():
            filters[column] = _eq(value)
        return _first(self.db.update("automation_runs", filters, values, "Saving the automation run"))

    # ---- files in the private buckets ---------------------------------------

    def upload(self, bucket: str, path: str, content: bytes, content_type: str) -> None:
        self.db.upload(bucket, path, content, content_type)

    def download(self, bucket: str, path: str) -> bytes:
        return self.db.download(bucket, path)

    def remove(self, bucket: str, paths: list[str]) -> None:
        self.db.remove(bucket, paths)

    def signed_url(self, bucket: str, path: str, expires_in: int, download_name: str | None = None) -> str:
        return self.db.signed_url(bucket, path, expires_in, download_name)
