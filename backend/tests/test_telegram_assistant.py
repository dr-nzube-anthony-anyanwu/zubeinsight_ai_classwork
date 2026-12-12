"""Week 11 checks: the Telegram Analytics Assistant.

MOCKED tests: Supabase is the same in-memory FakeStore as Week 10 (with the
same ownership rules), Telegram's sendDocument is faked, and the REAL agents
run on the lesson's fixture (sample_data/clinic_payments.csv). The OpenClaw
plugin is tested separately (integrations/openclaw/plugins/zanyra-telegram).
"""
from contextlib import ExitStack
from datetime import timedelta
from itertools import count
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import config, main, memory_routes, storage, telegram_api, telegram_service, telegram_store
from app.config import settings
from app.supabase_api import Conflict, Session, SessionEnded, SupabaseError
from app.telegram_api import SendOutcome
from test_application_memory import (
    A,
    B,
    USER_A,
    USER_B,
    FakeStore,
    FakeSupabase,
    FakeUserDatabase,
    fake_verify,
)


ROOT = Path(__file__).resolve().parents[2]
LESSON_CSV = (ROOT / "sample_data" / "clinic_payments.csv").read_bytes()
SECRET = "test-bridge-secret"
BRIDGE = {"X-Zanyra-Bridge-Secret": SECRET}
TG_A, TG_B = "915000001", "915000002"
EMAILS = {USER_A: "teacher.a@example.com", USER_B: "student.b@example.com"}


class TelegramFakeStore(FakeStore):
    """FakeStore plus the two Week 11 tables, with the same RLS-like rules."""

    def create_event(self, row):
        events = self.world.__dict__.setdefault("events", [])
        for key in ("project_id",):
            if row.get(key) and not self._owns(row[key]):
                raise SupabaseError(403, "not allowed")
        if row.get("analysis_id") and not self._analysis_visible(row["analysis_id"]):
            raise SupabaseError(403, "not allowed")
        if row.get("event_key") and any(
            e["owner_id"] == self.user_id and e.get("event_key") == row["event_key"] for e in events
        ):
            raise Conflict(409, "duplicate")
        saved = {"id": str(uuid4()), "owner_id": self.user_id, "created_at": telegram_store.now_iso(), **row}
        events.append(saved)
        return saved

    def list_events(self, limit=50):
        events = [e for e in self.world.__dict__.get("events", []) if e["owner_id"] == self.user_id]
        return list(reversed(events))[:limit]

    def _deliveries(self):
        return self.world.__dict__.setdefault("deliveries", {})

    def find_delivery(self, report_id, request_key):
        for row in self._deliveries().values():
            if row["report_id"] == report_id and row["request_key"] == request_key \
                    and self._analysis_visible(row["analysis_id"]):
                return dict(row)
        return None

    def create_delivery(self, row):
        report = self.world.reports.get(row["report_id"])
        if not self._analysis_visible(row["analysis_id"]) or not report \
                or report["analysis_id"] != row["analysis_id"]:
            raise SupabaseError(403, "not allowed")
        saved = {"id": str(uuid4()), "attempts": 0, "telegram_message_id": None, "error_message": None,
                 "sent_at": None, **row}
        self._deliveries()[saved["id"]] = saved
        return dict(saved)

    def update_delivery(self, delivery_id, values):
        row = self._deliveries().get(delivery_id)
        if not row or not self._analysis_visible(row["analysis_id"]):
            return None
        row.update(values)
        return dict(row)

    def list_deliveries(self, analysis_id):
        return [dict(r) for r in self._deliveries().values()
                if r["analysis_id"] == analysis_id and self._analysis_visible(analysis_id)]


class FakeAuth:
    """Supabase Auth sessions: a refresh token works ONCE (like the real one)."""

    def __init__(self):
        self.valid = {}          # refresh token -> user id
        self.signed_out = []     # access tokens that were signed out
        self.numbers = count(1)

    def new_session(self, user_id):
        n = next(self.numbers)
        token = f"refresh-{user_id[:8]}-{n}"
        self.valid[token] = user_id
        return token

    def refresh(self, refresh_token):
        user_id = self.valid.pop(refresh_token, None)
        if user_id is None:
            raise SessionEnded(401, "ended")
        n = next(self.numbers)
        new = f"refresh-{user_id[:8]}-{n}"
        self.valid[new] = user_id
        return Session(user_id=user_id, email=EMAILS[user_id], access_token=f"at-{n}",
                       refresh_token=new, expires_at=int(telegram_service.time.time()) + 3600)

    def sign_out(self, access_token):
        self.signed_out.append(access_token)


class TelegramAssistantTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.uploads = root / "uploads"
        self.world = FakeSupabase()
        self.auth = FakeAuth()
        self.sent = []
        self.send_results = []
        make = lambda db: TelegramFakeStore(self.world, db)  # noqa: E731

        def fake_send(token, chat_id, filename, content, caption):
            self.sent.append({"token": token, "chat_id": chat_id, "filename": filename,
                              "content": content, "caption": caption})
            if self.send_results:
                return self.send_results.pop(0)
            return SendOutcome("sent", "Telegram accepted the PDF.", message_id=700 + len(self.sent))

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
            (memory_routes, "verify_token", fake_verify),
            (memory_routes, "UserDatabase", FakeUserDatabase),
            (memory_routes, "MemoryStore", make),
            (telegram_service, "make_store", lambda user: make(FakeUserDatabase(user))),
            (telegram_service, "refresh_session", self.auth.refresh),
            (telegram_service, "sign_out_session", self.auth.sign_out),
            (telegram_service, "gateway_reachable", lambda: True),
            (telegram_api, "send_document", fake_send),
            (telegram_api, "get_me", lambda token: {"ok": True, "username": "zubeinsight_bot"}),
            (telegram_service.time, "sleep", lambda seconds: None),
        ):
            self.stack.enter_context(patch.object(module, name, value))
        self.client = self.stack.enter_context(TestClient(main.app))

    # ---- helpers ----------------------------------------------------------

    def bridge(self, path, body, expected=200):
        response = self.client.post(f"/telegram{path}", json=body, headers=BRIDGE)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def link(self, headers=A, user_id=USER_A, telegram_id=TG_A):
        response = self.client.post("/app/telegram/link-code",
                                    json={"refresh_token": self.auth.new_session(user_id)}, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        code = response.json()["code"]
        self.assertRegex(code, r"^ZM-[A-Z2-9]{4}-[A-Z2-9]{4}$")
        reply = self.bridge("/link", {"telegram_user_id": telegram_id, "code": code.lower(),
                                      "telegram_username": "teacher_a"})["reply"]
        self.assertTrue(reply.startswith("Connected."), reply)
        return code

    def upload(self, telegram_id=TG_A, event_key="msg-101", content=LESSON_CSV,
               filename="clinic_payments.csv", expected=201, project_id=None):
        data = {"telegram_user_id": telegram_id, "event_key": event_key}
        if project_id:
            data["project_id"] = project_id
        response = self.client.post("/telegram/datasets", data=data,
                                    files={"file": (filename, content)}, headers=BRIDGE)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def analyse(self, telegram_id=TG_A, event_key="msg-102", expected=200, **settings_used):
        body = {"telegram_user_id": telegram_id, "event_key": event_key,
                "value_column": "amount_paid_ngn", "category_column": "service", "currency": "NGN",
                **settings_used}
        return self.bridge("/analyses", body, expected)

    def ready_analysis(self):
        self.link()
        self.bridge("/projects/select", {"telegram_user_id": TG_A, "project": "Demo Clinic", "create": True})
        self.upload()
        return self.analyse()

    def kinds(self, user_id=USER_A):
        return [e["kind"] for e in self.world.__dict__.get("events", []) if e["owner_id"] == user_id]

    # ---- the bridge is only for our plugin -----------------------------------

    def test_bridge_routes_need_the_shared_secret(self):
        body = {"telegram_user_id": TG_A}
        self.assertEqual(self.client.post("/telegram/context", json=body).status_code, 401)
        self.assertEqual(self.client.post("/telegram/context", json=body,
                                          headers={"X-Zanyra-Bridge-Secret": "guess"}).status_code, 401)
        with patch.object(settings, "telegram_bridge_secret", ""), \
             patch.object(settings, "telegram_bridge_secret_file", Path("missing-secret.txt")):
            response = self.client.post("/telegram/context", json=body, headers=BRIDGE)
        self.assertEqual(response.status_code, 503)
        self.assertIn("install-week11-plugin.ps1", response.json()["detail"])
        # The sender id must be a Telegram number, not a name or an e-mail.
        self.bridge("/context", {"telegram_user_id": "teacher.a@example.com"}, 422)

    def test_an_unlinked_telegram_user_is_refused(self):
        detail = self.bridge("/context", {"telegram_user_id": TG_A}, 403)["detail"]
        self.assertIn("not connected", detail)
        self.assertIn("link ZM-", detail)

    # ---- linking -----------------------------------------------------------

    def test_linking_code_works_once_and_only_for_the_confirmed_account(self):
        # A password confirmed for a DIFFERENT account is refused, and that
        # extra session is signed out straight away.
        response = self.client.post("/app/telegram/link-code",
                                    json={"refresh_token": self.auth.new_session(USER_B)}, headers=A)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.auth.signed_out), 1)
        # A made-up refresh token is refused.
        response = self.client.post("/app/telegram/link-code", json={"refresh_token": "refresh-made-up-token"}, headers=A)
        self.assertEqual(response.status_code, 400)

        code = self.link()
        # Only a hash is stored, never the code itself.
        with storage.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM telegram_link_codes").fetchone()[0], 0)
            row = dict(connection.execute("SELECT * FROM telegram_links").fetchone())
        self.assertEqual(row["user_id"], USER_A)
        self.assertNotIn(code, str(row))

        # Used once: the same code does nothing the second time.
        reply = self.bridge("/link", {"telegram_user_id": TG_B, "code": code})["reply"]
        self.assertIn("not valid", reply)
        self.bridge("/context", {"telegram_user_id": TG_B}, 403)
        self.assertEqual(self.bridge("/context", {"telegram_user_id": TG_A})["account"], "t***@example.com")
        self.assertIn("linked", self.kinds())

    def test_an_expired_code_is_refused(self):
        response = self.client.post("/app/telegram/link-code",
                                    json={"refresh_token": self.auth.new_session(USER_A)}, headers=A)
        code = response.json()["code"]
        later = telegram_service.now() + timedelta(minutes=11)
        with patch.object(telegram_service, "now", lambda: later):
            reply = self.bridge("/link", {"telegram_user_id": TG_A, "code": code})["reply"]
        self.assertIn("expired", reply)
        self.bridge("/context", {"telegram_user_id": TG_A}, 403)

    def test_one_telegram_account_cannot_be_taken_over_by_another_account(self):
        self.link()
        response = self.client.post("/app/telegram/link-code",
                                    json={"refresh_token": self.auth.new_session(USER_B)}, headers=B)
        reply = self.bridge("/link", {"telegram_user_id": TG_A, "code": response.json()["code"]})["reply"]
        self.assertIn("already connected to a different", reply)
        self.assertEqual(telegram_store.link_for_telegram(TG_A)["user_id"], USER_A)

    def test_an_ended_session_disconnects_with_a_clear_message(self):
        self.link()
        # Make the saved access token look expired, and the session revoked.
        with storage.connect() as connection:
            connection.execute("UPDATE telegram_links SET access_expires_at = 0")
        self.auth.valid.clear()
        detail = self.bridge("/context", {"telegram_user_id": TG_A}, 401)["detail"]
        self.assertIn("Connect Telegram again", detail)
        self.assertIsNone(telegram_store.link_for_telegram(TG_A))

    def test_an_expired_access_token_is_refreshed_and_the_new_pair_saved(self):
        self.link()
        with storage.connect() as connection:
            connection.execute("UPDATE telegram_links SET access_expires_at = 0")
        before = telegram_store.link_for_telegram(TG_A)["refresh_token"]
        self.bridge("/context", {"telegram_user_id": TG_A})
        after = telegram_store.link_for_telegram(TG_A)
        self.assertNotEqual(after["refresh_token"], before)
        self.assertGreater(after["access_expires_at"], 0)

    # ---- the classroom workflow ----------------------------------------------

    def test_lesson_workflow_file_question_summary_pdf_and_web_history(self):
        self.link()
        selected = self.bridge("/projects/select", {"telegram_user_id": TG_A, "project": "Demo Clinic", "create": True})
        self.assertTrue(selected["created"])

        dataset = self.upload()
        self.assertEqual((dataset["rows"], dataset["columns"]), (8, 3))
        self.assertEqual(dataset["source"], "telegram")
        self.assertEqual([c["name"] for c in dataset["column_details"]], ["visit_id", "service", "amount_paid_ngn"])
        self.assertEqual(dataset["column_details"][2]["type"], "number")

        view = self.analyse()
        self.assertEqual(view["analysis_status"], "completed")
        self.assertRegex(view["reference"], r"^A-[0-9a-f]{8}$")
        summary = view["summary_text"]
        for expected in ("Demo Clinic | clinic_payments.csv", "8 records analysed",
                         "Total amount_paid_ngn: NGN 60,000.", "Average amount_paid_ngn per record: NGN 7,500.",
                         "Glasses NGN 30,000 (50.0% of the total)", "Consultation NGN 23,000",
                         "Refraction NGN 7,000", "does not show any change over time", view["reference"]):
            self.assertIn(expected, summary)
        for word in ("profit", "revenue", "patient", "growth"):
            self.assertNotIn(word, summary.lower())

        # The SAME work is in the web application's saved history.
        history = self.client.get("/app/analyses", headers=A).json()
        self.assertEqual([(h["id"], h["source"]) for h in history], [(view["analysis_id"], "telegram")])
        project = self.client.get(f"/app/projects/{history[0]['project_id']}", headers=A).json()
        self.assertEqual(project["datasets"][0]["source"], "telegram")
        saved = self.client.get(f"/app/analyses/{view['analysis_id']}", headers=A).json()
        self.assertEqual(saved["result"]["analytics"]["result"]["metrics"]["total"], 60000.0)

        # The PDF from the SAME analysis goes to the linked chat.
        delivery = self.bridge("/reports/deliver", {"telegram_user_id": TG_A, "analysis": view["reference"],
                                                    "event_key": "msg-103", "use_ai": False})
        self.assertEqual(delivery["delivery_status"], "sent")
        self.assertEqual(delivery["telegram_message_id"], 701)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["chat_id"], int(TG_A))
        self.assertTrue(self.sent[0]["content"].startswith(b"%PDF"))
        self.assertIn(view["reference"], self.sent[0]["caption"])
        reports = self.client.get("/app/reports", headers=A).json()
        self.assertEqual((reports[0]["analysis_id"], reports[0]["source"]), (view["analysis_id"], "telegram"))

        self.assertEqual(self.kinds(), ["linked", "project_selected", "dataset_received",
                                        "analysis_completed", "report_ready", "report_sent"])
        activity = self.client.get("/app/telegram/activity", headers=A).json()
        self.assertEqual(activity[0]["kind"], "report_sent")

    def test_repeated_events_are_saved_once_but_run_again_is_new(self):
        first = self.ready_analysis()
        self.assertEqual(self.upload()["reused"], True)                     # same file message again
        again = self.analyse()                                               # same question message again
        self.assertEqual((again["analysis_id"], again["reused"]), (first["analysis_id"], True))
        rerun = self.analyse(event_key="msg-200", run_again=True)
        self.assertNotEqual(rerun["analysis_id"], first["analysis_id"])
        self.assertEqual(len(self.client.get("/app/analyses", headers=A).json()), 2)
        self.assertEqual(self.kinds().count("dataset_received"), 1)

        body = {"telegram_user_id": TG_A, "analysis": first["analysis_id"], "event_key": "msg-300", "use_ai": False}
        self.bridge("/reports/deliver", body)
        repeat = self.bridge("/reports/deliver", body)
        self.assertTrue(repeat["already_handled"])
        self.assertEqual(len(self.sent), 1)

    def test_wrong_columns_and_missing_dates_are_explained_not_guessed(self):
        self.ready_analysis()
        detail = self.analyse(event_key="m2", value_column="service", expected=422)["detail"]
        self.assertIn("does not hold numbers", detail)
        detail = self.analyse(event_key="m3", date_column="visit_date", expected=422)["detail"]
        self.assertIn("not in clinic_payments.csv", detail)
        self.assertIn("amount_paid_ngn (number)", detail)

    def test_without_a_dataset_or_project_the_assistant_asks(self):
        self.link()
        self.client.post("/app/projects", json={"name": "Demo Clinic"}, headers=A)
        detail = self.upload(expected=409)["detail"]
        self.assertIn("Choose a project", detail)
        self.assertIn("Demo Clinic", detail)
        self.bridge("/projects/select", {"telegram_user_id": TG_A, "project": "demo clinic"})
        self.assertIn("Send a CSV file first", self.analyse(expected=409)["detail"])
        self.assertIn("No project called", self.bridge(
            "/projects/select", {"telegram_user_id": TG_A, "project": "Nope"}, 404)["detail"])

    def test_invalid_and_oversized_files_are_refused_without_a_success_claim(self):
        self.link()
        self.bridge("/projects/select", {"telegram_user_id": TG_A, "project": "Demo Clinic", "create": True})
        self.upload(filename="notes.txt", content=b"hello", expected=400)
        self.upload(event_key="m2", content=b"a,b\n" + b"1,2\n" * 1_400_000, expected=413)
        self.upload(event_key="m3", content=b"", expected=400)
        self.assertEqual(self.kinds().count("dataset_rejected"), 3)
        self.assertEqual(self.world.datasets, {})

    def test_duplicates_lead_to_a_question_not_numbers(self):
        self.link()
        self.bridge("/projects/select", {"telegram_user_id": TG_A, "project": "Demo Clinic", "create": True})
        self.upload(content=LESSON_CSV + b"V008,Glasses,8000\n")
        view = self.analyse()
        self.assertEqual(view["analysis_status"], "needs_clarification")
        self.assertIn("No numbers were calculated", view["summary_text"])
        self.assertTrue(view["questions"])
        detail = self.bridge("/reports/deliver", {"telegram_user_id": TG_A, "analysis": view["analysis_id"],
                                                  "event_key": "m9"}, 409)["detail"]
        self.assertIn("no report", detail)

    # ---- two users -----------------------------------------------------------

    def test_account_b_cannot_reach_account_a_work_even_with_its_ids(self):
        view = self.ready_analysis()
        project_a = self.client.get("/app/projects", headers=A).json()[0]["id"]
        self.link(headers=B, user_id=USER_B, telegram_id=TG_B)

        for wanted in (view["analysis_id"], view["reference"]):
            self.assertEqual(self.bridge("/analyses/status", {"telegram_user_id": TG_B, "analysis": wanted}, 404),
                             {"detail": "Analysis not found."})
            self.bridge("/reports/deliver", {"telegram_user_id": TG_B, "analysis": wanted, "event_key": "x"}, 404)
        self.upload(telegram_id=TG_B, event_key="b1", project_id=project_a, expected=404)
        self.assertEqual(self.bridge("/context", {"telegram_user_id": TG_B})["projects"], [])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.client.get("/app/telegram/activity", headers=B).json()[0]["kind"], "linked")
        self.assertEqual(len(self.client.get("/app/telegram/activity", headers=B).json()), 1)

    # ---- delivery failures ---------------------------------------------------

    def test_a_failed_send_keeps_the_work_and_is_retried_separately(self):
        view = self.ready_analysis()
        self.send_results = [SendOutcome("retry", "Could not reach Telegram (no connection).")] * 3
        body = {"telegram_user_id": TG_A, "analysis": view["reference"], "event_key": "m5", "use_ai": False}
        failed = self.bridge("/reports/deliver", body)
        self.assertEqual((failed["delivery_status"], failed["attempts"]), ("failed", 3))
        self.assertIn("tried 3 times", failed["message"])

        saved = self.client.get(f"/app/analyses/{view['analysis_id']}", headers=A).json()
        self.assertEqual(saved["status"], "completed")
        self.assertEqual([r["status"] for r in saved["reports"]], ["ready"])

        # Retrying the SAME request sends only; no agent runs again.
        with patch.object(telegram_service.memory, "run_saved_analysis") as rerun, \
             patch.object(telegram_service.memory, "create_saved_report") as remake:
            sent = self.bridge("/reports/deliver", body)
        rerun.assert_not_called()
        remake.assert_not_called()
        self.assertEqual((sent["delivery_status"], sent["attempts"]), ("sent", 4))
        self.assertIn("report_send_failed", self.kinds())

    def test_an_unknown_outcome_is_not_sent_again_automatically(self):
        view = self.ready_analysis()
        self.send_results = [SendOutcome("unknown", "Telegram did not answer after the file was sent.")]
        body = {"telegram_user_id": TG_A, "analysis": view["reference"], "event_key": "m6", "use_ai": False}
        self.assertEqual(self.bridge("/reports/deliver", body)["delivery_status"], "unknown")
        again = self.bridge("/reports/deliver", body)
        self.assertTrue(again["already_handled"])
        self.assertIn("may already have arrived", again["message"])
        self.assertEqual(len(self.sent), 1)
        resend = self.bridge("/reports/deliver", {**body, "send_again": True})
        self.assertEqual(resend["delivery_status"], "sent")
        self.assertEqual(len(self.sent), 2)

    def test_a_refused_send_is_not_retried(self):
        view = self.ready_analysis()
        self.send_results = [SendOutcome("failed", "Telegram refused: Forbidden: bot was blocked by the user.")]
        result = self.bridge("/reports/deliver", {"telegram_user_id": TG_A, "analysis": view["reference"],
                                                  "event_key": "m7", "use_ai": False})
        self.assertEqual((result["delivery_status"], result["attempts"]), ("failed", 1))
        self.assertIn("blocked", result["message"])

    # ---- chat log, status and disconnecting ----------------------------------

    def test_chat_messages_are_logged_only_for_linked_accounts_and_once(self):
        message = {"telegram_user_id": TG_A, "direction": "in", "text": "Hello ZANYRA Mini.", "message_id": 5}
        self.assertEqual(self.bridge("/messages", message), {"logged": False})
        self.link()
        self.assertEqual(self.bridge("/messages", message), {"logged": True})
        self.bridge("/messages", message)
        self.bridge("/messages", {**message, "direction": "out", "text": "Hi!", "message_id": 6})
        self.assertEqual(self.kinds(), ["linked", "message_in", "message_out"])

    def test_dashboard_status_and_disconnect(self):
        status = self.client.get("/app/telegram/status", headers=A).json()
        self.assertEqual(status["bot"]["link"], "https://t.me/zubeinsight_bot")
        self.assertEqual((status["gateway_running"], status["bridge_configured"], status["link"]),
                         (True, True, None))
        self.assertTrue(status["database"]["ready"])

        self.link()
        status = self.client.get("/app/telegram/status", headers=A).json()
        self.assertEqual((status["link"]["telegram_user_id"], status["link"]["telegram_username"]),
                         (TG_A, "teacher_a"))
        self.assertNotIn("refresh_token", str(status))
        self.assertIsNone(self.client.get("/app/telegram/status", headers=B).json()["link"])

        self.assertEqual(self.client.post("/app/telegram/unlink", headers=A).json(), {"unlinked": True})
        self.assertGreaterEqual(len(self.auth.signed_out), 1)
        self.bridge("/context", {"telegram_user_id": TG_A}, 403)
        self.assertEqual(self.kinds()[-1], "unlinked")

    def test_disconnect_from_the_chat(self):
        self.link()
        reply = self.bridge("/unlink", {"telegram_user_id": TG_A})["reply"]
        self.assertIn("Disconnected", reply)
        self.assertEqual(len(self.auth.signed_out), 1)
        self.bridge("/context", {"telegram_user_id": TG_A}, 403)

    def test_web_upload_and_history_still_work(self):
        project = self.client.post("/app/projects", json={"name": "Web"}, headers=A).json()
        response = self.client.post(f"/app/projects/{project['id']}/datasets",
                                    files={"file": ("clinic_payments.csv", LESSON_CSV)}, headers=A)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["source"], "web")
        self.assertNotIn("source", self.world.datasets[response.json()["id"]])   # database default used


class SummaryWordingTests(unittest.TestCase):
    def test_amounts_without_a_currency_and_with_decimals(self):
        self.assertEqual(telegram_service.amount(60000.0, None), "60,000")
        self.assertEqual(telegram_service.amount(12.5, "NGN"), "NGN 12.50")

    def test_codes_are_normalised(self):
        self.assertEqual(telegram_service.code_hash("zm-abcd-efgh "), telegram_service.code_hash("ZMABCDEFGH"))


if __name__ == "__main__":
    unittest.main()
