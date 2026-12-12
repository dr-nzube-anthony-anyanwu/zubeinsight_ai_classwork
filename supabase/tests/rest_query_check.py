"""Runs backend/app/memory_store.py against a REAL PostgREST (the REST server
inside Supabase) on a local database with the Week 10 migration.
Started by run-local-rest-check.ps1; not part of the normal unit tests.

Checks that every query the backend sends (filters, joins such as
project:projects!analyses_project_fk(name), updates) is accepted, and that
Account B gets nothing back from Account A's rows through the REST API.
"""
import base64
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.config import settings  # noqa: E402
from app.memory_store import MemoryStore  # noqa: E402
from app.supabase_api import Conflict, SignedInUser, SupabaseError, UserDatabase  # noqa: E402

REST_URL, JWT_SECRET = sys.argv[1], sys.argv[2]
USER_A = "aaaaaaaa-0000-4000-8000-000000000001"
USER_B = "bbbbbbbb-0000-4000-8000-000000000002"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token_for(user_id: str) -> str:
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = b64(json.dumps({"sub": user_id, "role": "authenticated", "exp": int(time.time()) + 600}).encode())
    signature = hmac.new(JWT_SECRET.encode(), f"{header}.{claims}".encode(), hashlib.sha256).digest()
    return f"{header}.{claims}.{b64(signature)}"


def store_for(user_id: str) -> MemoryStore:
    settings.supabase_url = "http://unused.local"
    settings.supabase_publishable_key = "local-test"
    db = UserDatabase(SignedInUser(id=user_id, email=None, token=token_for(user_id)))
    db.rest = REST_URL   # PostgREST serves at its root; Supabase adds /rest/v1
    return MemoryStore(db)


def check(condition, message):
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"ok  {message}")


a, b = store_for(USER_A), store_for(USER_B)

check(a.profile()["display_name"] == "Account A", "profile() reads your own profile")

project = a.create_project("Fictional Clinic Payments", "Classroom data")
check(project["owner_id"] == USER_A, "create_project() saves you as the owner")
check(a.get_project(project["id"])["name"] == "Fictional Clinic Payments", "get_project()")
check([p["id"] for p in a.list_projects()] == [project["id"]], "list_projects()")

dataset_id = str(uuid4())
dataset = a.create_dataset({
    "id": dataset_id, "project_id": project["id"], "filename": "clinic_payments_demo.csv",
    "size_bytes": 300, "sha256": "a" * 64, "storage_bucket": "datasets",
    "storage_path": f"{USER_A}/{project['id']}/{dataset_id}.csv", "profile": {"rows": 8},
})
check(dataset["project_name"] == "Fictional Clinic Payments", "create_dataset() + get_dataset() join the project name")
check([d["id"] for d in a.list_datasets(project["id"])] == [dataset_id], "list_datasets()")

request_id = str(uuid4())
analysis = a.create_analysis({
    "project_id": project["id"], "dataset_id": dataset_id, "request_id": request_id,
    "status": "running", "request_config": {"value_column": "amount_paid"},
})
check(a.find_analysis(project["id"], request_id)["id"] == analysis["id"], "find_analysis() by request_id")
try:
    a.create_analysis({"project_id": project["id"], "dataset_id": dataset_id, "request_id": request_id,
                       "status": "running", "request_config": {}})
    raise SystemExit("FAIL: duplicate request_id accepted")
except Conflict:
    print("ok  the same request_id raises Conflict (HTTP 409, code 23505)")

check(a.update_analysis(analysis["id"], {"status": "failed", "error_message": "x"}, only_if_status="completed") is None,
      "update_analysis(only_if_status=...) changes nothing when the status differs")
saved = a.update_analysis(analysis["id"], {"status": "completed", "result_json": {"total": 60000},
                                           "completed_at": "2026-11-15T19:00:00+00:00"}, only_if_status="running")
check(saved["status"] == "completed", "update_analysis() saves the results")

detail = a.get_analysis(analysis["id"])
check(detail["project_name"] == "Fictional Clinic Payments" and detail["dataset_filename"] == "clinic_payments_demo.csv"
      and detail["dataset_profile"] == {"rows": 8} and detail["result_json"] == {"total": 60000},
      "get_analysis() joins project and dataset")

report = a.create_report({"analysis_id": analysis["id"], "request_id": str(uuid4()), "status": "generating",
                          "options": {"use_ai": False}})
path = f"{USER_A}/{project['id']}/{analysis['id']}/reports/{report['id']}.pdf"
a.update_report(report["id"], {"status": "ready", "title": "T", "storage_path": path, "filename": "r.pdf",
                               "size_bytes": 10}, only_if_status="generating")
full = a.get_report(report["id"])
check(full["status"] == "ready" and full["project_name"] == "Fictional Clinic Payments"
      and full["dataset_filename"] == "clinic_payments_demo.csv" and full["project_id"] == project["id"],
      "get_report() joins report -> analysis -> project/dataset")
check([r["id"] for r in a.list_reports()] == [report["id"]] and a.list_reports(analysis["id"])[0]["id"] == report["id"],
      "list_reports()")
history = a.list_analyses()
check(history[0]["reports"] == [{"id": report["id"], "status": "ready"}] and history[0]["project_name"] is not None,
      "list_analyses() embeds report statuses")
check(a.list_analyses(project["id"])[0]["id"] == analysis["id"], "list_analyses(project_id)")

# Account B, through the same REST API.
check(b.list_projects() == [] and b.list_analyses() == [] and b.list_reports() == [], "B lists nothing of A's")
check(b.get_project(project["id"]) is None and b.get_dataset(dataset_id) is None
      and b.get_analysis(analysis["id"]) is None and b.get_report(report["id"]) is None,
      "B cannot open A's records even with their ids")
check(b.update_analysis(analysis["id"], {"status": "failed", "error_message": "x"}) is None,
      "B's update of A's analysis changes nothing")
try:
    b.create_analysis({"project_id": project["id"], "dataset_id": dataset_id, "request_id": str(uuid4()),
                       "status": "running", "request_config": {}})
    raise SystemExit("FAIL: B attached an analysis to A's project")
except SupabaseError as exc:
    check(exc.status == 403, "B attaching an analysis to A's project is refused (403)")

# ---- Week 12: schedules and runs ------------------------------------------------
schedule_id = str(uuid4())
schedule = a.create_schedule({
    "id": schedule_id, "owner_id": USER_A, "project_id": project["id"], "name": "Demo Clinic Daily Analytics",
    "drive_file_id": "1ZanyraTeachingCsvFileId_abc123", "drive_file_name": "clinic_daily_visits.csv",
    "analysis_config": {"value_column": "amount_ngn"}, "report_period": "full_dataset", "local_time": "09:00",
    "time_zone": "Africa/Lagos", "enabled": True, "next_run_at": "2026-11-29T08:00:00Z",
})
check(schedule["project"]["name"] == "Fictional Clinic Payments" and schedule["local_time"] == "09:00:00",
      "create_schedule() + get_schedule() join the project name")
check(a.due_schedules("2026-11-29T07:59:59Z") == [], "due_schedules() ignores a schedule that is not due yet")
check([s["id"] for s in a.due_schedules("2026-11-29T08:00:00Z")] == [schedule_id], "due_schedules() finds a due one")
check(a.update_schedule(schedule_id, {"next_run_at": "2026-11-30T08:00:00Z"},
                        only_if_next_run_at="2026-11-28T08:00:00Z") is None,
      "update_schedule(only_if_next_run_at=...) changes nothing when someone moved the clock first")
check(a.update_schedule(schedule_id, {"next_run_at": "2026-11-30T08:00:00Z"},
                        only_if_next_run_at="2026-11-29T08:00:00Z") is not None,
      "update_schedule(only_if_next_run_at=...) moves the clock (timestamp filter with a Z)")

period = {"report_period": "full_dataset", "period_label": "Full dataset", "time_zone": "Africa/Lagos"}
run = a.create_run({"schedule_id": schedule_id, "trigger": "scheduled", "scheduled_for": "2026-11-29T08:00:00Z", **period})
try:
    a.create_run({"schedule_id": schedule_id, "trigger": "scheduled", "scheduled_for": "2026-11-29T08:00:00+00:00", **period})
    raise SystemExit("FAIL: a second run row for the same occurrence was accepted")
except Conflict:
    print("ok  a second row for the same occurrence raises Conflict (unique schedule_id + scheduled_for)")
key = str(uuid4())
manual = a.create_run({"schedule_id": schedule_id, "trigger": "manual", "request_key": key, **period})
try:
    a.create_run({"schedule_id": schedule_id, "trigger": "manual", "request_key": key, **period})
    raise SystemExit("FAIL: the same Run-now click made two runs")
except Conflict:
    print("ok  the same Run-now request_key raises Conflict")
a.create_run({"schedule_id": schedule_id, "trigger": "manual", "request_key": str(uuid4()), **period})
print("ok  two different manual runs are allowed (manual runs have no scheduled_for)")
check(a.find_run(schedule_id, scheduled_for="2026-11-29T08:00:00Z")["id"] == run["id"], "find_run(scheduled_for=...)")
check(a.find_run(schedule_id, request_key=key)["id"] == manual["id"], "find_run(request_key=...)")
check(len(a.open_runs()) == 3 and len(a.list_runs(schedule_id)) == 3, "open_runs() and list_runs()")

lease = {"status": "running", "claimed_by": "worker-1", "lease_expires_at": "2026-11-29T08:10:00Z", "attempts": 1}
check(a.claim_run(run["id"], "queued", 0, "2026-11-29T08:00:05Z", lease)["claimed_by"] == "worker-1", "claim_run() takes a queued run")
check(a.claim_run(run["id"], "queued", 0, "2026-11-29T08:00:05Z", {**lease, "claimed_by": "worker-2"}) is None,
      "claim_run() by a second worker with the old attempts count gets nothing")
check(a.claim_run(run["id"], "running", 1, "2026-11-29T08:05:00Z", {**lease, "claimed_by": "worker-2", "attempts": 2}) is None,
      "claim_run() cannot take a running run whose lease is still valid")
taken = a.claim_run(run["id"], "running", 1, "2026-11-29T08:11:00Z", {**lease, "claimed_by": "worker-2", "attempts": 2})
check(taken is not None and taken["claimed_by"] == "worker-2", "claim_run() takes over a run whose lease ran out (lease_expires_at=lt.now)")
check(a.update_run(run["id"], {"stage": "analyse"}, expect={"claimed_by": "worker-1"}) is None,
      "update_run(expect=...) refuses the worker that lost its claim")
check(a.update_run(run["id"], {"stage": "analyse", "delivery": {"summary": {"status": "sent"}}},
                   expect={"claimed_by": "worker-2"})["stage"] == "analyse", "update_run(expect=...) for the claim holder")
try:
    a.update_run(run["id"], {"scheduled_for": "2026-12-01T08:00:00Z"})
    raise SystemExit("FAIL: a run was moved to another occurrence")
except SupabaseError as exc:
    check(exc.status == 403, "a run's occurrence cannot be changed (column not granted)")

check(b.list_schedules() == [] and b.list_runs() == [] and b.get_run(run["id"]) is None, "B sees none of A's schedules or runs")
check(b.claim_run(manual["id"], "queued", 0, "2026-11-29T08:00:05Z", lease) is None, "B cannot claim A's run")
check(b.update_schedule(schedule_id, {"enabled": False, "next_run_at": None}) is None, "B cannot pause A's schedule")
try:
    b.create_run({"schedule_id": schedule_id, "trigger": "manual", "request_key": str(uuid4()), **period})
    raise SystemExit("FAIL: B added a run to A's schedule")
except SupabaseError as exc:
    check(exc.status in (403, 404), "B adding a run to A's schedule is refused")
check(b.delete_schedule(schedule_id) is False, "B cannot delete A's schedule")
check(a.delete_schedule(schedule_id) is True and a.list_runs() == [], "delete_schedule() removes it and its runs")

print("ALL REST QUERY CHECKS PASSED")
