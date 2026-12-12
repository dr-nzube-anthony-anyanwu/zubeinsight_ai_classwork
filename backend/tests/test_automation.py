"""Week 12 checks: autonomous analytics (schedule -> Drive -> agents -> PDF -> Telegram).

MOCKED tests. Supabase is the Week 10/11 in-memory FakeStore with the same
ownership rules, extended here with the two Week 12 tables and their unique
rules. Google Drive's download and Telegram's sendMessage/sendDocument are
faked. The REAL agents run on sample_data/clinic_daily_visits.csv, and the
REAL Google sign-in code is used for the reconnect test (only Google's
refresh call is faked). Nothing here proves the live Google Drive or
Telegram connection: that is the manual checklist in the testing guide.
"""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from datetime import datetime, time, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
import pandas as pd

from app import automation_time as clock
from app import automation_worker as worker
from app import config, google_drive, google_drive_cli, main, memory_routes, scheduler, storage
from app import telegram_api, telegram_service, telegram_store
from app.config import settings
from app.supabase_api import Conflict, SupabaseError
from app.telegram_api import SendOutcome
from test_application_memory import A, B, USER_A, USER_B, FakeSupabase, FakeUserDatabase, fake_verify
from test_telegram_assistant import BRIDGE, SECRET, TG_A, FakeAuth, TelegramFakeStore


ROOT = Path(__file__).resolve().parents[2]
DAILY_CSV = (ROOT / "sample_data" / "clinic_daily_visits.csv").read_bytes()
UPDATED_CSV = (ROOT / "sample_data" / "clinic_daily_visits_updated.csv").read_bytes()
FILE_ID = "1ZanyraTeachingCsvFileId_abc123"
FIXTURE_SETTINGS = {"value_column": "amount_ngn", "category_column": "service", "date_column": "visit_date",
                    "currency": "NGN"}


def parse(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class AutomationFakeStore(TelegramFakeStore):
    """FakeStore + automation_schedules / automation_runs, with RLS-like
    rules and the SAME unique rules as the migration."""

    def _schedules(self):
        return self.world.__dict__.setdefault("schedules", {})

    def _runs(self):
        return self.world.__dict__.setdefault("runs", {})

    def _schedule_out(self, row):
        return {**row, "project": {"name": self.world.projects[row["project_id"]]["name"]}}

    def list_schedules(self):
        return [self._schedule_out(r) for r in self._schedules().values() if r["owner_id"] == self.user_id]

    def get_schedule(self, schedule_id):
        row = self._schedules().get(schedule_id)
        return self._schedule_out(row) if row and row["owner_id"] == self.user_id else None

    def due_schedules(self, now_iso):
        return [self._schedule_out(r) for r in self._schedules().values()
                if r["owner_id"] == self.user_id and r["enabled"] and r["next_run_at"]
                and parse(r["next_run_at"]) <= parse(now_iso)]

    def create_schedule(self, row):
        if row["owner_id"] != self.user_id or not self._owns(row["project_id"]):
            raise SupabaseError(403, "not allowed")
        stamp = telegram_store.now_iso()
        self._schedules()[row["id"]] = {"created_at": stamp, "updated_at": stamp, **row}
        return self.get_schedule(row["id"])

    def update_schedule(self, schedule_id, values, only_if_next_run_at=None):
        row = self._schedules().get(schedule_id)
        if not row or row["owner_id"] != self.user_id:
            return None
        if only_if_next_run_at is not None and (
                not row["next_run_at"] or parse(row["next_run_at"]) != parse(only_if_next_run_at)):
            return None
        row.update(values, updated_at=telegram_store.now_iso())
        return dict(row)

    def delete_schedule(self, schedule_id):
        row = self._schedules().get(schedule_id)
        if not row or row["owner_id"] != self.user_id:
            return False
        del self._schedules()[schedule_id]
        for run_id in [k for k, r in self._runs().items() if r["schedule_id"] == schedule_id]:
            del self._runs()[run_id]
        return True

    def create_run(self, row):
        schedule = self._schedules().get(row["schedule_id"])
        if not schedule or schedule["owner_id"] != self.user_id:
            raise SupabaseError(403, "not allowed")
        for other in self._runs().values():
            if other["schedule_id"] != row["schedule_id"]:
                continue
            if row.get("scheduled_for") and other.get("scheduled_for") \
                    and parse(other["scheduled_for"]) == parse(row["scheduled_for"]):
                raise Conflict(409, "duplicate occurrence")
            if row.get("request_key") and other.get("request_key") == row["request_key"]:
                raise Conflict(409, "duplicate request")
        saved = {"id": str(uuid4()), "owner_id": self.user_id, "status": "queued", "stage": "queued",
                 "scheduled_for": None, "request_key": None, "source": {}, "rows_in_source": None,
                 "rows_in_period": None, "dataset_id": None, "analysis_id": None, "report_id": None,
                 "summary": None, "delivery_status": "pending", "delivery": {}, "claimed_by": None,
                 "lease_expires_at": None, "attempts": 0, "error_message": None,
                 "created_at": telegram_store.now_iso(), "started_at": None, "finished_at": None,
                 "updated_at": telegram_store.now_iso(), **row}
        self._runs()[saved["id"]] = saved
        return dict(saved)

    def _run_visible(self, row):
        return row and row["owner_id"] == self.user_id

    def get_run(self, run_id):
        row = self._runs().get(run_id)
        return dict(row) if self._run_visible(row) else None

    def find_run(self, schedule_id, *, scheduled_for=None, request_key=None):
        for row in self._runs().values():
            if row["schedule_id"] == schedule_id and self._run_visible(row) \
                    and (request_key is None or row["request_key"] == request_key) \
                    and (scheduled_for is None or (row["scheduled_for"] and parse(row["scheduled_for"]) == parse(scheduled_for))):
                return dict(row)
        return None

    def list_runs(self, schedule_id=None, limit=30):
        rows = [dict(r) for r in self._runs().values() if self._run_visible(r)
                and (schedule_id is None or r["schedule_id"] == schedule_id)]
        return list(reversed(rows))[:limit]

    def open_runs(self):
        return [dict(r) for r in self._runs().values() if self._run_visible(r) and r["status"] in ("queued", "running")]

    def claim_run(self, run_id, status, attempts, now_iso, values):
        """The same condition as the real one-step PATCH."""
        row = self._runs().get(run_id)
        if not self._run_visible(row) or row["attempts"] != attempts or row["status"] != status:
            return None
        waiting = row["status"] == "queued" or (
            row["status"] == "running" and row["lease_expires_at"] and parse(row["lease_expires_at"]) < parse(now_iso))
        if not waiting:
            return None
        row.update(values)
        return dict(row)

    def update_run(self, run_id, values, expect=None):
        row = self._runs().get(run_id)
        if not self._run_visible(row):
            return None
        if any(row.get(column) != value for column, value in (expect or {}).items()):
            return None
        for key in ("dataset_id",):
            if values.get(key) and not self.get_dataset(values[key]):
                raise SupabaseError(403, "not allowed")
        row.update(values)
        return dict(row)


class Clock:
    def __init__(self, moment):
        self.moment = moment

    def __call__(self):
        return self.moment


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.uploads = root / "uploads"
        self.secrets = root / "secrets"
        self.world = FakeSupabase()
        self.auth = FakeAuth()
        self.texts, self.documents = [], []
        self.text_results, self.document_results = [], []
        self.drive = {FILE_ID: {"content": DAILY_CSV, "name": "clinic_daily_visits.csv", "mimeType": "text/csv",
                                "modifiedTime": "2026-11-28T07:00:00.000Z"}}
        self.drive_error = None
        self.clock = Clock(datetime(2026, 11, 28, 19, 0, tzinfo=timezone.utc))   # 20:00 in Lagos
        make = lambda db: AutomationFakeStore(self.world, db)  # noqa: E731

        def fake_text(token, chat_id, text):
            self.texts.append({"chat_id": chat_id, "text": text})
            if self.text_results:
                return self.text_results.pop(0)
            return SendOutcome("sent", "Telegram accepted the message.", message_id=500 + len(self.texts))

        def fake_document(token, chat_id, filename, content, caption):
            self.documents.append({"chat_id": chat_id, "filename": filename, "caption": caption, "content": content})
            if self.document_results:
                return self.document_results.pop(0)
            return SendOutcome("sent", "Telegram accepted the PDF.", message_id=900 + len(self.documents))

        def fake_fetch(file_id, owner_user_id):
            google_drive.require_owner(owner_user_id)      # the REAL ownership rule
            if self.drive_error:
                raise self.drive_error
            item = self.drive.get(file_id)
            if item is None:
                raise google_drive.DriveError("not_found", "Google Drive says it does not exist.")
            return google_drive.DriveFile(item["content"], {
                "id": file_id, "name": item["name"], "mimeType": item["mimeType"],
                "modifiedTime": item["modifiedTime"], "md5Checksum": hashlib.md5(item["content"]).hexdigest()})

        for module, name, value in (
            (storage, "STORAGE_DIR", root),
            (storage, "UPLOAD_DIR", self.uploads),
            (storage, "CHART_DIR", root / "charts"),
            (storage, "REPORT_DIR", root / "reports"),
            (storage, "DATABASE_PATH", root / "test.db"),
            (main, "UPLOAD_DIR", self.uploads),
            (config, "UPLOAD_DIR", self.uploads),
            (settings, "openrouter_api_key", ""),
            (settings, "openrouter_model", ""),
            (settings, "telegram_bridge_secret", SECRET),
            (settings, "telegram_bot_token", "123456:test-token"),
            (settings, "telegram_bot_token_file", root / "no-token-file.txt"),
            (settings, "google_oauth_client_file", self.secrets / "google-oauth-client.json"),
            (settings, "google_oauth_token_file", self.secrets / "google-token.json"),
            (settings, "google_connection_file", self.secrets / "google-connection.json"),
            (memory_routes, "verify_token", fake_verify),
            (memory_routes, "UserDatabase", FakeUserDatabase),
            (memory_routes, "MemoryStore", make),
            (telegram_service, "make_store", lambda user: make(FakeUserDatabase(user))),
            (telegram_service, "refresh_session", self.auth.refresh),
            (telegram_service, "sign_out_session", self.auth.sign_out),
            (telegram_service, "gateway_reachable", lambda: True),
            (telegram_service.time, "sleep", lambda seconds: None),
            (telegram_api, "send_document", fake_document),
            (telegram_api, "send_message", fake_text),
            (telegram_api, "get_me", lambda token: {"ok": True, "username": "zubeinsight_bot"}),
            (worker.time, "sleep", lambda seconds: None),
            (worker, "now", self.clock),
            (google_drive, "fetch_csv", fake_fetch),
            (scheduler, "SCHEDULER_HEARTBEAT_FILE", root / "heartbeat.json"),
        ):
            self.stack.enter_context(patch.object(module, name, value))
        self.client = self.stack.enter_context(TestClient(main.app))

    # ---- helpers ------------------------------------------------------------------

    def link(self, headers=A, user_id=USER_A, telegram_id=TG_A):
        response = self.client.post("/app/telegram/link-code",
                                    json={"refresh_token": self.auth.new_session(user_id)}, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        reply = self.client.post("/telegram/link", headers=BRIDGE, json={
            "telegram_user_id": telegram_id, "code": response.json()["code"]}).json()["reply"]
        self.assertTrue(reply.startswith("Connected."), reply)

    def connect_drive(self, owner=USER_A):
        google_drive.write_connection({"owner_user_id": owner, "owner_email": "t***@example.com",
                                       "folder_id": "1ZanyraFolderId_xyz", "dataset_file_id": FILE_ID,
                                       "dataset_file_name": "clinic_daily_visits.csv"})
        google_drive.token_file().parent.mkdir(parents=True, exist_ok=True)
        google_drive.token_file().write_text("{}", encoding="utf-8")

    def project(self, headers=A, name="Demo Clinic"):
        response = self.client.post("/app/projects", json={"name": name}, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def schedule(self, expected=201, headers=A, **overrides):
        body = {"name": "Demo Clinic Daily Analytics", "project_id": self.project_id, "local_time": "09:00",
                "time_zone": "Africa/Lagos", "report_period": "full_dataset", **FIXTURE_SETTINGS, **overrides}
        response = self.client.post("/app/automation/schedules", json=body, headers=headers)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def ready(self, **overrides):
        self.link()
        self.connect_drive()
        self.project_id = self.project()
        return self.schedule(**overrides)

    def run_now(self, schedule_id, key=None, headers=A, expected=202):
        response = self.client.post(f"/app/automation/schedules/{schedule_id}/run",
                                    json={"request_key": key or str(uuid4())}, headers=headers)
        self.assertEqual(response.status_code, expected, response.text)
        if expected != 202:
            return response.json()
        # TestClient finishes background tasks before returning.
        return self.client.get(f"/app/automation/runs/{response.json()['id']}", headers=headers).json()

    def store_a(self):
        store, link = telegram_service.store_for(TG_A)
        return store, link

    def runs(self):
        return list(self.world.__dict__.get("runs", {}).values())

    # ---- the whole workflow ---------------------------------------------------------

    def test_run_now_fetches_analyses_reports_and_delivers_the_fixture(self):
        schedule = self.ready()
        self.assertFalse(schedule["enabled"])
        self.assertIsNone(schedule["next_run_at"])
        self.assertEqual(schedule["drive_file_id"], FILE_ID)   # from bootstrap, not from the browser

        run = self.run_now(schedule["id"])
        self.assertEqual(run["status"], "succeeded", run.get("error_message"))
        self.assertEqual(run["stage"], "done")
        self.assertEqual(run["trigger"], "manual")
        self.assertEqual(run["delivery_status"], "sent")
        self.assertEqual(run["rows_in_source"], 8)
        self.assertEqual(run["rows_in_period"], 8)
        self.assertEqual(run["source"]["sha256"], hashlib.sha256(DAILY_CSV).hexdigest())
        self.assertNotIn("claimed_by", run)

        # Every number comes from the real Analytics Agent's SAVED result.
        summary = run["summary"]
        self.assertEqual((summary["record_count"], summary["total"], summary["average"]), (8, 60000, 7500))
        self.assertEqual({c["category"]: c["total"] for c in summary["by_category"]},
                         {"Consultation": 23000, "Refraction": 7000, "Glasses": 30000})

        analysis = self.client.get(f"/app/analyses/{run['analysis_id']}", headers=A).json()
        self.assertEqual(analysis["source"], "automation")
        self.assertEqual(analysis["result"]["analytics"]["result"]["metrics"]["total"], 60000)
        reports = self.client.get("/app/reports", headers=A).json()
        self.assertEqual([(r["id"], r["source"], r["status"]) for r in reports],
                         [(run["report_id"], "automation", "ready")])

        # Telegram: one summary to the LINKED chat, then the matching PDF.
        self.assertEqual(len(self.texts), 1)
        text = self.texts[0]["text"]
        self.assertEqual(self.texts[0]["chat_id"], int(TG_A))
        for expected in ("Demo Clinic Daily Analytics", run["reference"], "Period: Full dataset",
                         "Africa/Lagos", "Total amount_ngn: NGN 60,000", "NGN 7,500",
                         "Glasses NGN 30,000 (50.0% of the total)", "clinic_daily_visits.csv"):
            self.assertIn(expected, text)
        self.assertEqual(len(self.documents), 1)
        self.assertEqual(self.documents[0]["chat_id"], int(TG_A))
        self.assertTrue(self.documents[0]["content"].startswith(b"%PDF"))
        self.assertIn(telegram_service.reference(run["analysis_id"]), self.documents[0]["caption"])
        self.assertEqual(run["delivery"]["summary"]["message_id"], 501)
        self.assertEqual(run["delivery"]["pdf"]["message_id"], 901)

    def test_each_run_reads_fresh_file_contents(self):
        schedule = self.ready()
        first = self.run_now(schedule["id"])
        self.drive[FILE_ID]["content"] = UPDATED_CSV      # the update helper replaced it (same id)
        second = self.run_now(schedule["id"])
        self.assertEqual(second["status"], "succeeded")
        self.assertEqual((second["summary"]["total"], second["summary"]["average"]), (65000, 8125))
        self.assertEqual({c["category"]: c["total"] for c in second["summary"]["by_category"]}["Glasses"], 35000)
        self.assertNotEqual(first["dataset_id"], second["dataset_id"])
        self.assertNotEqual(first["source"]["sha256"], second["source"]["sha256"])
        self.assertIn("NGN 65,000", self.texts[-1]["text"])

    def test_manual_run_does_not_use_up_the_daily_run_and_a_repeated_click_is_one_run(self):
        schedule = self.ready(enabled=True)
        self.assertEqual(schedule["next_run_at"], "2026-11-29T08:00:00Z")   # tomorrow 09:00 Lagos
        self.assertEqual(schedule["next_run_local"], "Sun 29 Nov 2026, 09:00 (Africa/Lagos)")
        key = str(uuid4())
        first = self.run_now(schedule["id"], key)
        again = self.client.post(f"/app/automation/schedules/{schedule['id']}/run",
                                 json={"request_key": key}, headers=A).json()
        self.assertEqual(again["id"], first["id"])
        self.assertTrue(again["reused"])
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(len(self.texts), 1)
        after = self.client.get("/app/automation/schedules", headers=A).json()[0]
        self.assertEqual(after["next_run_at"], "2026-11-29T08:00:00Z")

    # ---- the clock ---------------------------------------------------------------------

    def test_the_scheduler_runs_a_due_schedule_once_even_with_two_schedulers(self):
        schedule = self.ready(enabled=True)
        self.clock.moment = datetime(2026, 11, 29, 8, 0, 20, tzinfo=timezone.utc)   # 09:00:20 Lagos
        store, link = self.store_a()
        # Two scheduler programs look at the clock at the same moment.
        self.assertEqual(scheduler.plan_schedules(store, self.clock.moment), 1)
        self.assertEqual(scheduler.plan_schedules(store, self.clock.moment), 0)
        runs = self.runs()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["scheduled_for"], "2026-11-29T08:00:00Z")
        self.assertEqual(self.client.get("/app/automation/schedules", headers=A).json()[0]["next_run_at"],
                         "2026-11-30T08:00:00Z")

        # The database refuses a second row for the same occurrence.
        with self.assertRaises(Conflict):
            store.create_run({"schedule_id": schedule["id"], "trigger": "scheduled",
                              "scheduled_for": "2026-11-29T08:00:00Z", **worker.frozen_period(
                                  store.get_schedule(schedule["id"]), self.clock.moment)})

        # Both try to claim it: exactly one wins.
        row = store.get_run(runs[0]["id"])
        self.assertIsNotNone(worker.claim(store, row, "scheduler-1"))
        self.assertIsNone(worker.claim(store, row, "scheduler-2"))
        # The loser's execute() does nothing while the winner holds the claim.
        self.assertEqual(worker.execute(store, link, row["id"], "scheduler-2")["status"], "running")
        self.assertEqual(self.texts, [])

    def test_a_scheduler_tick_does_the_whole_run(self):
        self.ready(enabled=True)
        self.clock.moment = datetime(2026, 11, 29, 8, 0, 20, tzinfo=timezone.utc)
        scheduler.tick("scheduler-test", lambda: False)
        [run] = self.runs()
        self.assertEqual((run["trigger"], run["status"], run["delivery_status"]), ("scheduled", "succeeded", "sent"))
        self.assertIn("planned for Sun 29 Nov 2026, 09:00 (Africa/Lagos)", self.texts[0]["text"])
        scheduler.tick("scheduler-test", lambda: False)      # nothing more to do
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(len(self.documents), 1)

    def test_a_paused_schedule_never_runs(self):
        schedule = self.ready(enabled=True)
        paused = self.client.post(f"/app/automation/schedules/{schedule['id']}/enabled",
                                  json={"enabled": False}, headers=A).json()
        self.assertEqual((paused["enabled"], paused["next_run_at"]), (False, None))
        self.clock.moment = datetime(2026, 11, 29, 8, 0, 20, tzinfo=timezone.utc)
        scheduler.tick("scheduler-test", lambda: False)
        self.assertEqual(self.runs(), [])
        resumed = self.client.post(f"/app/automation/schedules/{schedule['id']}/enabled",
                                   json={"enabled": True}, headers=A).json()
        self.assertEqual(resumed["next_run_at"], "2026-11-30T08:00:00Z")   # from NOW, not the missed one

    def test_missed_runs_policy(self):
        schedule = self.ready(enabled=True)
        store, _ = self.store_a()
        # 30 minutes late: still run once.
        self.clock.moment = datetime(2026, 11, 29, 8, 30, tzinfo=timezone.utc)
        self.assertEqual(scheduler.plan_schedules(store, self.clock.moment), 1)
        # The computer slept 3 days; it wakes up 2 hours after the 09:00 run.
        self.clock.moment = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
        self.assertEqual(scheduler.plan_schedules(store, self.clock.moment), 0)
        skipped = [r for r in self.runs() if r["status"] == "skipped"]
        self.assertEqual(sorted(r["scheduled_for"] for r in skipped),
                         ["2026-11-30T08:00:00Z", "2026-12-01T08:00:00Z", "2026-12-02T08:00:00Z",
                          "2026-12-03T08:00:00Z"])
        self.assertIn("more than 60 minutes late", skipped[0]["error_message"])
        self.assertEqual(store.get_schedule(schedule["id"])["next_run_at"], "2026-12-04T08:00:00Z")

    def test_time_zone_rules(self):
        lagos = "Africa/Lagos"
        # 09:00 in Lagos (UTC+1) is 08:00 UTC; just after it, the next one is tomorrow.
        self.assertEqual(clock.next_occurrence(time(9), lagos, datetime(2026, 11, 29, 7, 59, tzinfo=timezone.utc)),
                         datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc))
        self.assertEqual(clock.next_occurrence(time(9), lagos, datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)),
                         datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc))
        # The 09:00 run on 29 Nov analyses 28 Nov, 00:00 Lagos to 29 Nov, 00:00 Lagos.
        period = clock.reporting_period("previous_day", lagos, datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc))
        self.assertEqual((period.start, period.end), (datetime(2026, 11, 27, 23, 0, tzinfo=timezone.utc),
                                                      datetime(2026, 11, 28, 23, 0, tzinfo=timezone.utc)))
        self.assertEqual(period.label, "Previous day: Sat 28 Nov 2026")
        # Edge cells: start included, end excluded, UTC instants converted.
        cells = pd.Series(["2026-11-28", "2026-11-28 00:00", "2026-11-27 23:59", "2026-11-29",
                           "2026-11-27T23:30:00Z", "2026-11-28T23:00:00Z", "2026-11-28T23:59:59+01:00", "soon"])
        mask, unreadable = clock.rows_in_period(cells, period.start, period.end, lagos)
        self.assertEqual(list(mask), [True, True, False, False, True, False, True, False])
        self.assertEqual(unreadable, 1)
        with self.assertRaises(ValueError):
            clock.zone("Lagos/Nigeria")

    # ---- reporting periods ---------------------------------------------------------------

    def test_a_chosen_day_with_records_and_an_empty_day(self):
        schedule = self.ready(report_period="specific_day", period_date="2026-11-21")
        run = self.run_now(schedule["id"])
        self.assertEqual((run["status"], run["rows_in_period"]), ("succeeded", 8))
        self.assertEqual(run["period_label"], "Chosen day: Sat 21 Nov 2026")
        dataset = self.client.get(f"/app/datasets/{run['dataset_id']}", headers=A).json()
        self.assertEqual(dataset["filename"], "clinic_daily_visits_2026-11-21.csv")
        self.assertEqual(dataset["source"], "automation")

        self.client.post(f"/app/automation/schedules/{schedule['id']}", headers=A, json={
            "name": schedule["name"], "local_time": "09:00", "report_period": "specific_day",
            "period_date": "2026-11-22", **FIXTURE_SETTINGS})
        empty = self.run_now(schedule["id"])
        self.assertEqual((empty["status"], empty["rows_in_period"], empty["rows_in_source"]), ("no_data", 0, 8))
        self.assertIsNone(empty["analysis_id"])
        self.assertEqual(empty["delivery_status"], "sent")
        text = self.texts[-1]["text"]
        self.assertIn("No matching records were found for the selected reporting period.", text)
        self.assertNotIn("NGN 0", text)
        self.assertEqual(len(self.documents), 1)            # no PDF for an empty period
        self.assertEqual(len(self.client.get("/app/analyses", headers=A).json()), 1)

    def test_the_period_is_frozen_on_the_run(self):
        schedule = self.ready(report_period="previous_day")
        self.clock.moment = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)
        run = self.run_now(schedule["id"])
        self.assertEqual(run["period_start"], "2026-11-27T23:00:00Z")
        self.assertEqual(run["status"], "no_data")             # the fixture is dated 21 Nov
        # A retry days later still describes the same day.
        self.clock.moment = datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc)
        self.assertEqual(self.client.get(f"/app/automation/runs/{run['id']}", headers=A).json()["period_label"],
                         "Previous day: Sat 28 Nov 2026")

    # ---- recovering from stops -------------------------------------------------------------

    def test_a_stale_claim_is_taken_over_and_finished_without_redoing_steps(self):
        schedule = self.ready()
        store, link = self.store_a()
        run, _ = worker.create_manual_run(store, store.get_schedule(schedule["id"]), str(uuid4()))
        # A worker claimed it, saved the analysis, then its program was closed.
        claimed = worker.claim(store, run, "dead-worker")
        living = worker.Run(store, link, claimed, store.get_schedule(schedule["id"]), "dead-worker", lambda: False)
        worker.retrieve(living)
        worker.analyse(living)
        self.assertEqual(len(self.world.analyses), 1)
        self.assertIsNone(worker.claim(store, store.get_run(run["id"]), "scheduler"))   # lease still valid

        self.clock.moment += worker.LEASE + timedelta(seconds=1)
        done = worker.execute(store, link, run["id"], "scheduler")
        self.assertEqual((done["status"], done["attempts"]), ("succeeded", 2))
        self.assertEqual(len(self.world.analyses), 1)            # not analysed twice
        self.assertEqual(len(self.world.reports), 1)
        self.assertEqual(len(self.documents), 1)

    def test_a_run_that_keeps_stopping_is_given_up(self):
        schedule = self.ready()
        store, link = self.store_a()
        run, _ = worker.create_manual_run(store, store.get_schedule(schedule["id"]), str(uuid4()))
        store.update_run(run["id"], {"status": "running", "attempts": 3, "claimed_by": "dead",
                                     "lease_expires_at": "2026-11-28T18:00:00Z"})
        done = worker.execute(store, link, run["id"], "scheduler")
        self.assertEqual(done["status"], "failed")
        self.assertIn("Stopped after 3 attempts", done["error_message"])

    def test_ctrl_c_hands_the_run_back(self):
        schedule = self.ready()
        store, link = self.store_a()
        run, _ = worker.create_manual_run(store, store.get_schedule(schedule["id"]), str(uuid4()))
        with self.assertRaises(worker.StopRequested):
            worker.execute(store, link, run["id"], "scheduler", should_stop=lambda: True)
        back = store.get_run(run["id"])
        self.assertEqual((back["status"], back["claimed_by"], back["lease_expires_at"]), ("queued", None, None))
        self.assertEqual(worker.execute(store, link, run["id"], "scheduler")["status"], "succeeded")

    # ---- failures ----------------------------------------------------------------------------

    def test_invalid_csv_and_unsupported_files_fail_clearly(self):
        schedule = self.ready()
        self.drive[FILE_ID]["content"] = b"visit_id,day,amount\nV1,2026-11-21,5\n"
        run = self.run_now(schedule["id"])
        self.assertEqual((run["status"], run["stage"]), ("failed", "retrieve"))
        self.assertIn("has no column amount_ngn, service, visit_date", run["error_message"])
        self.assertIn("FAILED at the 'retrieve' step", self.texts[-1]["text"])
        self.assertEqual(run["delivery_status"], "sent")       # the failure notice arrived

        self.drive_error = google_drive.DriveError("unsupported", "'clinic' is a Google Spreadsheet document, not a CSV file.")
        run = self.run_now(schedule["id"])
        self.assertEqual(run["status"], "failed")
        self.assertIn("not a CSV file", run["error_message"])
        self.assertEqual(self.world.analyses, {})
        self.assertEqual(self.documents, [])

    def test_google_needs_reconnecting_and_never_opens_a_browser(self):
        from google.auth.exceptions import RefreshError
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow

        self.connect_drive()
        google_drive.token_file().write_text(json.dumps({
            "token": "old-access", "refresh_token": "revoked-refresh", "client_id": "x.apps.googleusercontent.com",
            "client_secret": "placeholder", "token_uri": "https://oauth2.googleapis.com/token",
            "scopes": google_drive.SCOPES, "expiry": "2026-11-01T00:00:00Z"}), encoding="utf-8")

        def no_browser(*args, **kwargs):
            raise AssertionError("the scheduler must never open a browser")

        with patch.object(Credentials, "refresh", side_effect=RefreshError("invalid_grant")), \
             patch.object(InstalledAppFlow, "run_local_server", no_browser):
            with self.assertRaises(google_drive.DriveError) as caught:
                google_drive.load_credentials()
        self.assertEqual(caught.exception.code, "reconnect_required")
        self.assertIn("7 days", caught.exception.message)
        self.assertIn("google-drive.ps1 connect", caught.exception.message)
        self.assertTrue(google_drive.read_connection()["reconnect_required"])

        google_drive.token_file().unlink()
        with self.assertRaises(google_drive.DriveError) as caught:
            google_drive.load_credentials()
        self.assertEqual(caught.exception.code, "not_connected")

        # A run with Google refusing: failed, with the reconnect instruction.
        self.link()
        self.project_id = self.project()
        schedule = self.schedule()
        self.drive_error = google_drive.DriveError("reconnect_required", "Google refused to renew the permission.")
        run = self.run_now(schedule["id"])
        self.assertEqual(run["status"], "failed")
        self.assertIn("renew the permission", run["error_message"])

    def test_report_is_kept_when_telegram_fails_and_the_retry_does_not_rerun_agents(self):
        schedule = self.ready()
        self.document_results = [SendOutcome("failed", "Telegram refused: bot was blocked by the user. Open the bot and press Start.")]
        run = self.run_now(schedule["id"])
        self.assertEqual((run["status"], run["delivery_status"]), ("succeeded", "failed"))
        self.assertEqual(run["delivery"]["summary"]["status"], "sent")
        self.assertIn("blocked", run["delivery"]["pdf"]["error"])
        report = self.client.get("/app/reports", headers=A).json()[0]
        self.assertEqual(report["status"], "ready")

        retried = self.client.post(f"/app/automation/runs/{run['id']}/deliver", json={}, headers=A).json()
        self.assertEqual(retried["delivery_status"], "sent")
        self.assertEqual(len(self.world.analyses), 1)       # no second analysis
        self.assertEqual(len(self.world.reports), 1)        # no second PDF
        self.assertEqual(len(self.texts), 1)                # the summary was not sent twice
        self.assertEqual(len(self.documents), 2)            # failed try + successful retry

    def test_an_uncertain_send_is_not_repeated_automatically(self):
        schedule = self.ready()
        self.text_results = [SendOutcome("unknown", "Telegram did not answer after the message was sent. It may have arrived.")]
        run = self.run_now(schedule["id"])
        self.assertEqual((run["status"], run["delivery_status"]), ("succeeded", "uncertain"))
        self.assertEqual(run["delivery"]["pdf"]["status"], "sent")
        response = self.client.post(f"/app/automation/runs/{run['id']}/deliver", json={}, headers=A)
        self.assertEqual(response.status_code, 409)
        self.assertIn("may already have arrived", response.json()["detail"])
        self.assertEqual(len(self.texts), 1)

        again = self.client.post(f"/app/automation/runs/{run['id']}/deliver", json={"send_again": True}, headers=A).json()
        self.assertEqual(again["delivery_status"], "sent")
        self.assertEqual(len(self.texts), 2)
        self.assertEqual(len(self.world.analyses), 1)

    def test_transient_telegram_errors_are_retried_a_few_times(self):
        schedule = self.ready()
        self.text_results = [SendOutcome("retry", "Could not reach Telegram (no connection).")] * 3
        run = self.run_now(schedule["id"])
        self.assertEqual(run["delivery"]["summary"]["status"], "failed")
        self.assertIn("tried 3 times", run["delivery"]["summary"]["error"])
        self.assertEqual(len(self.texts), 3)

    # ---- who may do what -------------------------------------------------------------------

    def test_another_account_cannot_see_change_or_run_a_schedule(self):
        schedule = self.ready()
        run = self.run_now(schedule["id"])
        sid, rid = schedule["id"], run["id"]
        self.assertEqual(self.client.get("/app/automation/schedules", headers=B).json(), [])
        self.assertEqual(self.client.get("/app/automation/runs", headers=B).json(), [])
        self.assertEqual(self.client.get(f"/app/automation/runs/{rid}", headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/automation/schedules/{sid}/run",
                                          json={"request_key": str(uuid4())}, headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/automation/schedules/{sid}/enabled",
                                          json={"enabled": True}, headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/automation/schedules/{sid}/delete", headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/automation/runs/{rid}/deliver", json={}, headers=B).status_code, 404)

        # B links their own Telegram, but this computer's Google connection is A's.
        self.link(headers=B, user_id=USER_B, telegram_id="915000002")
        project_b = self.project(headers=B, name="B project")
        response = self.client.post("/app/automation/schedules", headers=B, json={
            "name": "B", "project_id": project_b, "local_time": "09:00", **FIXTURE_SETTINGS})
        self.assertEqual(response.status_code, 409)
        self.assertIn("not connected for your account", response.json()["detail"])
        # ...and A's project cannot be used by B either.
        with self.assertRaises(google_drive.DriveError) as caught:
            google_drive.require_owner(USER_B)
        self.assertEqual(caught.exception.code, "wrong_owner")
        self.assertEqual(self.client.get("/app/automation/schedules", headers=A).json()[0]["id"], sid)

    def test_schedules_need_telegram_drive_and_valid_settings(self):
        self.project_id = self.project()
        detail = self.schedule(expected=409)["detail"]
        self.assertIn("Connect Telegram first", detail)
        self.link()
        self.assertIn("Google Drive is not connected", self.schedule(expected=409)["detail"])
        self.connect_drive()
        self.schedule(expected=422, report_period="previous_day", date_column=None)
        self.schedule(expected=422, report_period="specific_day")
        self.schedule(expected=422, time_zone="Lagos/Nigeria")
        self.schedule(expected=422, local_time="9am")
        self.schedule(expected=422, owner_id=USER_B)               # unknown field: refused
        self.schedule(expected=404, project_id=str(uuid4()))
        self.assertEqual(self.client.get("/app/automation/schedules", headers=A).json(), [])

    def test_status_shows_each_part_and_never_a_token(self):
        self.link()
        self.connect_drive()
        google_drive.client_file().write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "s"}}),
                                              encoding="utf-8")
        # The test's own heartbeat file, never the one a real scheduler on this computer writes.
        scheduler.SCHEDULER_HEARTBEAT_FILE.unlink(missing_ok=True)
        with patch("app.automation_routes.SCHEDULER_HEARTBEAT_FILE", scheduler.SCHEDULER_HEARTBEAT_FILE):
            status = self.client.get("/app/automation/status", headers=A).json()
        self.assertTrue(status["telegram"]["linked"])
        self.assertTrue(status["google"]["client_file_ready"])
        self.assertTrue(status["google"]["connected"])
        self.assertTrue(status["google"]["owner_is_you"])
        self.assertEqual(status["google"]["dataset_file"]["id"], FILE_ID)
        self.assertFalse(status["scheduler"]["running"])
        self.assertTrue(status["database"]["ready"])
        scheduler.write_heartbeat("scheduler-test")
        with patch("app.automation_routes.SCHEDULER_HEARTBEAT_FILE", scheduler.SCHEDULER_HEARTBEAT_FILE):
            self.assertTrue(self.client.get("/app/automation/status", headers=A).json()["scheduler"]["running"])
        # B sees that a connection exists, but not A's file.
        status_b = self.client.get("/app/automation/status", headers=B).json()
        self.assertFalse(status_b["google"]["owner_is_you"])
        self.assertIsNone(status_b["google"]["dataset_file"])
        for text in (json.dumps(status), json.dumps(status_b)):
            self.assertNotIn("refresh", text)
            self.assertNotIn("client_secret", text)

    def test_a_web_client_file_is_refused(self):
        google_drive.client_file().parent.mkdir(parents=True, exist_ok=True)
        google_drive.client_file().write_text(json.dumps({"web": {"client_id": "x"}}), encoding="utf-8")
        with self.assertRaises(google_drive.DriveError) as caught:
            google_drive.check_client_file()
        self.assertIn("Desktop app", caught.exception.message)

    def test_one_refresh_even_when_two_programs_ask_at_once(self):
        self.link()
        with storage.connect() as connection:
            connection.execute("UPDATE telegram_links SET access_expires_at = 0")
        before = len(self.auth.valid)
        refreshed = []
        original = self.auth.refresh

        def counting(token):
            refreshed.append(token)
            return original(token)

        with patch.object(telegram_service, "refresh_session", counting):
            telegram_service.store_for(TG_A)
            telegram_service.store_for(TG_A)
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(len(self.auth.valid), before)


class BootstrapTests(unittest.TestCase):
    """The bootstrap helper: create once, reuse after, never duplicate quietly."""

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.files, self.uploads = {}, []
        for name, value in (("google_connection_file", root / "c.json"), ("google_oauth_token_file", root / "t.json"),
                            ("google_oauth_client_file", root / "client.json")):
            self.stack.enter_context(patch.object(settings, name, value))

        def get_metadata(file_id):
            item = self.files.get(file_id)
            if item is None:
                raise google_drive.DriveError("not_found", "gone")
            return item

        def create_folder(name=google_drive.FOLDER_NAME):
            item = {"id": f"folder{len(self.files)}abcdefgh", "name": name, "trashed": False}
            self.files[item["id"]] = item
            return item

        def upload_csv(folder_id, name, content):
            item = {"id": f"file{len(self.files)}abcdefghij", "name": name, "trashed": False}
            self.files[item["id"]] = item
            self.uploads.append(name)
            return item

        for name, value in (("get_metadata", get_metadata), ("create_folder", create_folder),
                            ("upload_csv", upload_csv)):
            self.stack.enter_context(patch.object(google_drive, name, value))
        google_drive.write_connection({"owner_user_id": USER_A})

    def bootstrap(self, *extra):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return google_drive_cli.cmd_bootstrap(google_drive_cli.argparse.Namespace(
                file=str(google_drive_cli.TEACHING_CSV), recreate="--recreate" in extra))

    def test_bootstrap_creates_once_then_reuses(self):
        self.assertEqual(self.bootstrap(), 0)
        first = google_drive.read_connection()
        self.assertEqual(self.bootstrap(), 0)
        self.assertEqual(google_drive.read_connection()["dataset_file_id"], first["dataset_file_id"])
        self.assertEqual(self.uploads, ["clinic_daily_visits.csv"])

    def test_a_deleted_file_is_reported_not_quietly_replaced(self):
        self.bootstrap()
        old = google_drive.read_connection()["dataset_file_id"]
        self.files[old]["trashed"] = True
        self.assertEqual(self.bootstrap(), 1)
        self.assertEqual(self.uploads, ["clinic_daily_visits.csv"])
        self.assertEqual(self.bootstrap("--recreate"), 0)
        self.assertNotEqual(google_drive.read_connection()["dataset_file_id"], old)
        self.assertEqual(len(self.uploads), 2)

    def test_only_csv_files_can_be_uploaded(self):
        with self.assertRaises(google_drive.DriveError):
            google_drive_cli.check_local_csv(ROOT / "README.md")


if __name__ == "__main__":
    unittest.main()
