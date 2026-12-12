"""Week 10 checks: projects, saved analyses, stored reports, two users.

These are MOCKED Supabase tests: an in-memory FakeStore follows the same
ownership rules as the real Row Level Security policies, and the REAL agents
run on the classroom CSV. The real policies themselves are tested on
PostgreSQL by supabase/tests/run-local-rls-check.ps1, and against the live
Supabase project by tests/supabase_live_check.py.
"""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app import application_memory, config, main, memory_routes, storage, supabase_api
from app.config import settings
from app.supabase_api import Conflict, SignedInUser, SupabaseError


ROOT = Path(__file__).resolve().parents[2]
CLINIC_CSV = (ROOT / "sample_data" / "clinic_payments_demo.csv").read_bytes()
USER_A = "aaaaaaaa-0000-4000-8000-000000000001"
USER_B = "bbbbbbbb-0000-4000-8000-000000000002"
TOKENS = {"token-a": (USER_A, "teacher.a@example.com"), "token-b": (USER_B, "student.b@example.com")}
A = {"Authorization": "Bearer token-a"}
B = {"Authorization": "Bearer token-b"}
CLINIC_SETTINGS = {
    "value_column": "amount_paid",
    "category_column": "service",
    "date_column": "visit_date",
    "currency": "NGN",
    "remove_duplicates": False,
}


def iso(moment=None):
    return (moment or datetime.now(timezone.utc)).isoformat()


class FakeSupabase:
    """Shared "server" state: tables, private files, and injected failures."""

    def __init__(self):
        self.profiles = {
            USER_A: {"id": USER_A, "display_name": "Account A", "created_at": iso()},
            USER_B: {"id": USER_B, "display_name": "student.b", "created_at": iso()},
        }
        self.projects, self.datasets, self.analyses, self.reports = {}, {}, {}, {}
        self.objects = {}
        self.failures = {}

    def fail_once(self, method, when=lambda *args: True):
        self.failures[method] = when


class FakeUserDatabase:
    def __init__(self, user):
        self.user = user


class FakeStore:
    """Same interface as app.memory_store.MemoryStore; RLS-like rules."""

    def __init__(self, world: FakeSupabase, db: FakeUserDatabase):
        self.world, self.db, self.user_id = world, db, db.user.id

    def _maybe_fail(self, method, *args):
        when = self.world.failures.get(method)
        if when and when(*args):
            del self.world.failures[method]
            raise SupabaseError(502, f"{method}: injected failure")

    def _owns(self, project_id):
        project = self.world.projects.get(project_id)
        return bool(project and project["owner_id"] == self.user_id)

    def _analysis_visible(self, analysis_id):
        row = self.world.analyses.get(analysis_id)
        return bool(row and self._owns(row["project_id"]))

    # profile / projects
    def profile(self):
        return self.world.profiles.get(self.user_id)

    def list_projects(self):
        rows = [dict(p) for p in self.world.projects.values() if p["owner_id"] == self.user_id]
        return sorted(rows, key=lambda p: p["updated_at"], reverse=True)

    def get_project(self, project_id):
        return dict(self.world.projects[project_id]) if self._owns(project_id) else None

    def create_project(self, name, description):
        row = {"id": str(uuid4()), "owner_id": self.user_id, "name": name,
               "description": description, "created_at": iso(), "updated_at": iso()}
        self.world.projects[row["id"]] = row
        return dict(row)

    # datasets
    def _dataset_out(self, row):
        return {**row, "project_name": self.world.projects[row["project_id"]]["name"]}

    def create_dataset(self, row):
        self._maybe_fail("create_dataset", row)
        if not self._owns(row["project_id"]) or not row["storage_path"].startswith(f"{self.user_id}/"):
            raise SupabaseError(403, "not allowed")
        self.world.datasets[row["id"]] = {**row, "created_at": iso()}
        return self.get_dataset(row["id"])

    def get_dataset(self, dataset_id):
        row = self.world.datasets.get(dataset_id)
        return self._dataset_out(row) if row and self._owns(row["project_id"]) else None

    def list_datasets(self, project_id):
        return [self._dataset_out(r) for r in self.world.datasets.values()
                if r["project_id"] == project_id and self._owns(project_id)]

    # analyses
    def _analysis_out(self, row):
        dataset = self.world.datasets[row["dataset_id"]]
        return {**row, "project_name": self.world.projects[row["project_id"]]["name"],
                "dataset_filename": dataset["filename"], "dataset_profile": dataset["profile"]}

    def create_analysis(self, row):
        if not self._owns(row["project_id"]):
            raise SupabaseError(403, "not allowed")
        dataset = self.world.datasets.get(row["dataset_id"])
        if not dataset or dataset["project_id"] != row["project_id"]:
            raise SupabaseError(404, "foreign key")
        if any(a["project_id"] == row["project_id"] and a["request_id"] == row["request_id"]
               for a in self.world.analyses.values()):
            raise Conflict(409, "duplicate")
        saved = {"id": str(uuid4()), "result_json": None, "insight_json": None, "error_message": None,
                 "created_at": iso(), "completed_at": None, **row}
        self.world.analyses[saved["id"]] = saved
        return dict(saved)

    def get_analysis(self, analysis_id):
        return self._analysis_out(self.world.analyses[analysis_id]) if self._analysis_visible(analysis_id) else None

    def find_analysis(self, project_id, request_id):
        for row in self.world.analyses.values():
            if row["project_id"] == project_id and row["request_id"] == request_id and self._owns(project_id):
                return {"id": row["id"]}
        return None

    def list_analyses(self, project_id=None, limit=100):
        rows = [r for r in self.world.analyses.values()
                if self._owns(r["project_id"]) and (project_id is None or r["project_id"] == project_id)]
        out = []
        for row in sorted(rows, key=lambda r: r["created_at"], reverse=True)[:limit]:
            reports = [{"id": r["id"], "status": r["status"]} for r in self.world.reports.values()
                       if r["analysis_id"] == row["id"]]
            out.append({**self._analysis_out(row), "reports": reports})
        return out

    def update_analysis(self, analysis_id, values, only_if_status=None):
        self._maybe_fail("update_analysis", analysis_id, values)
        row = self.world.analyses.get(analysis_id)
        if not row or not self._analysis_visible(analysis_id):
            return None
        if only_if_status and row["status"] != only_if_status:
            return None
        row.update(values)
        return dict(row)

    # reports
    def _report_out(self, row):
        analysis = self.world.analyses[row["analysis_id"]]
        return {**row, "project_id": analysis["project_id"], "dataset_id": analysis["dataset_id"],
                "project_name": self.world.projects[analysis["project_id"]]["name"],
                "dataset_filename": self.world.datasets[analysis["dataset_id"]]["filename"]}

    def _report_visible(self, row):
        return self._analysis_visible(row["analysis_id"])

    def create_report(self, row):
        if not self._analysis_visible(row["analysis_id"]):
            raise SupabaseError(403, "not allowed")
        if any(r["analysis_id"] == row["analysis_id"] and r["request_id"] == row["request_id"]
               for r in self.world.reports.values()):
            raise Conflict(409, "duplicate")
        saved = {"id": str(uuid4()), "title": None, "storage_bucket": "artifacts", "storage_path": None,
                 "filename": None, "size_bytes": None, "error_message": None, "created_at": iso(),
                 "completed_at": None, **row}
        self.world.reports[saved["id"]] = saved
        return dict(saved)

    def get_report(self, report_id):
        row = self.world.reports.get(report_id)
        return self._report_out(row) if row and self._report_visible(row) else None

    def find_report(self, analysis_id, request_id):
        for row in self.world.reports.values():
            if row["analysis_id"] == analysis_id and row["request_id"] == request_id and self._report_visible(row):
                return {"id": row["id"]}
        return None

    def list_reports(self, analysis_id=None, limit=100):
        rows = [r for r in self.world.reports.values()
                if self._report_visible(r) and (analysis_id is None or r["analysis_id"] == analysis_id)]
        return [self._report_out(r) for r in sorted(rows, key=lambda r: r["created_at"], reverse=True)]

    def update_report(self, report_id, values, only_if_status=None):
        self._maybe_fail("update_report", report_id, values)
        row = self.world.reports.get(report_id)
        if not row or not self._report_visible(row):
            return None
        if only_if_status and row["status"] != only_if_status:
            return None
        row.update(values)
        return dict(row)

    # private files: only your own folder
    def _check_folder(self, path):
        if not path.startswith(f"{self.user_id}/"):
            raise SupabaseError(403, "not allowed")

    def upload(self, bucket, path, content, content_type):
        self._maybe_fail("upload", bucket, path)
        self._check_folder(path)
        if (bucket, path) in self.world.objects:
            raise SupabaseError(409, "exists")
        self.world.objects[(bucket, path)] = (content, content_type)

    def download(self, bucket, path):
        self._check_folder(path)
        if (bucket, path) not in self.world.objects:
            raise SupabaseError(404, "not found")
        return self.world.objects[(bucket, path)][0]

    def remove(self, bucket, paths):
        for path in paths:
            self._check_folder(path)
            self.world.objects.pop((bucket, path), None)

    def signed_url(self, bucket, path, expires_in, download_name=None):
        self._check_folder(path)
        if (bucket, path) not in self.world.objects:
            raise SupabaseError(404, "not found")
        url = f"https://fake.supabase.co/storage/v1/object/sign/{bucket}/{path}?token=t&expires={expires_in}"
        return url + (f"&download={quote(download_name)}" if download_name else "")


def fake_verify(token):
    if token not in TOKENS:
        raise SupabaseError(401, "Your sign-in has expired or is not valid. Sign in again.")
    user_id, email = TOKENS[token]
    return SignedInUser(id=user_id, email=email, token=token)


class ApplicationMemoryTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.uploads = root / "uploads"
        self.world = FakeSupabase()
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
            (memory_routes, "verify_token", fake_verify),
            (memory_routes, "UserDatabase", FakeUserDatabase),
            (memory_routes, "MemoryStore", lambda db: FakeStore(self.world, db)),
        ):
            self.stack.enter_context(patch.object(module, name, value))
        self.client = self.stack.enter_context(TestClient(main.app))

    # helpers
    def project(self, headers=A, name="Fictional Clinic Payments"):
        response = self.client.post("/app/projects", json={"name": name, "description": "Classroom data"}, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def dataset(self, project_id, headers=A, content=CLINIC_CSV, filename="clinic_payments_demo.csv"):
        response = self.client.post(f"/app/projects/{project_id}/datasets",
                                    files={"file": (filename, content)}, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def analyse(self, project_id, dataset_id, headers=A, request_id=None, **overrides):
        body = {"project_id": project_id, "dataset_id": dataset_id,
                "request_id": request_id or str(uuid4()), **CLINIC_SETTINGS, **overrides}
        return self.client.post("/app/analyses", json=body, headers=headers)

    def completed_analysis(self):
        project = self.project()
        dataset = self.dataset(project["id"])
        response = self.analyse(project["id"], dataset["id"])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "completed", response.json())
        return project, dataset, response.json()

    # ---- sign-in ---------------------------------------------------------

    def test_routes_need_a_verified_sign_in(self):
        self.assertEqual(self.client.get("/app/projects").status_code, 401)
        self.assertEqual(self.client.get("/app/projects", headers={"Authorization": "Bearer forged"}).status_code, 401)
        self.assertEqual(self.client.get("/app/projects", headers={"Authorization": "token-a"}).status_code, 401)
        me = self.client.get("/app/me", headers=A).json()
        self.assertEqual(me, {"id": USER_A, "email": "teacher.a@example.com", "display_name": "Account A"})

    def test_supabase_not_configured_is_explained(self):
        # The REAL token check, with no Supabase settings: no network call is made.
        with patch.object(memory_routes, "verify_token", supabase_api.verify_token), \
             patch.object(settings, "supabase_url", ""), patch.object(settings, "supabase_publishable_key", ""):
            response = self.client.get("/app/projects", headers=A)
        self.assertEqual(response.status_code, 503)
        self.assertIn("SUPABASE_URL", response.json()["detail"])

    def test_owner_comes_from_the_token_not_the_browser(self):
        response = self.client.post("/app/projects", json={"name": "X", "owner_id": USER_B}, headers=A)
        self.assertEqual(response.status_code, 422)
        project = self.project()
        self.assertEqual(project["owner_id"], USER_A)
        self.assertEqual(self.client.post("/app/projects", json={"name": "   "}, headers=A).status_code, 422)

    # ---- the classroom demonstration A ----------------------------------

    def test_saved_analysis_has_the_classroom_numbers_and_stored_charts(self):
        project, dataset, analysis = self.completed_analysis()

        stored = self.world.datasets[dataset["id"]]
        self.assertTrue(stored["storage_path"].startswith(f"{USER_A}/{project['id']}/"))
        self.assertNotIn("preview", stored["profile"])
        self.assertEqual(len(stored["sha256"]), 64)
        self.assertIn(("datasets", stored["storage_path"]), self.world.objects)

        result = analysis["result"]["analytics"]["result"]
        self.assertEqual(result["metrics"], {"record_count": 8, "total": 60000.0, "average_per_record": 7500.0})
        totals = {row["category"]: row["total"] for row in result["category_totals"]}
        self.assertEqual(totals, {"Consultation": 23000.0, "Refraction": 7000.0, "Glasses": 30000.0})
        self.assertEqual(analysis["result"]["analytics"]["definitions"]["currency"], "NGN")
        self.assertEqual(analysis["project_name"], "Fictional Clinic Payments")
        self.assertEqual(analysis["dataset_filename"], "clinic_payments_demo.csv")
        self.assertEqual(analysis["request_config"], CLINIC_SETTINGS)

        for chart_type in ("bar", "line", "histogram"):
            outcome = analysis["result"]["charts"][chart_type]
            self.assertEqual(outcome["status"], "completed", outcome)
            artifacts = outcome["envelope"]["result"]["artifacts"]
            self.assertEqual([artifact["format"] for artifact in artifacts], ["png"])
            for artifact in artifacts:
                self.assertTrue(artifact["storage_path"].startswith(f"{USER_A}/{project['id']}/{analysis['id']}/charts/"))
                self.assertIn(("artifacts", artifact["storage_path"]), self.world.objects)
                self.assertTrue(artifact["signed_url"].startswith("https://fake.supabase.co/"))
        # The signed links are made per response, never saved in the record.
        saved_chart = self.world.analyses[analysis["id"]]["result_json"]["charts"]["bar"]["envelope"]["result"]
        self.assertNotIn("signed_url", saved_chart["artifacts"][0])

        history = self.client.get("/app/analyses", headers=A).json()
        self.assertEqual([item["id"] for item in history], [analysis["id"]])
        self.assertEqual(history[0]["status"], "completed")

    def test_charts_are_skipped_honestly_without_their_columns(self):
        project = self.project()
        dataset = self.dataset(project["id"])
        response = self.analyse(project["id"], dataset["id"], category_column=None, date_column=None)
        charts = response.json()["result"]["charts"]
        self.assertEqual(charts["bar"]["status"], "skipped")
        self.assertEqual(charts["line"]["status"], "skipped")
        self.assertEqual(charts["histogram"]["status"], "completed")

    def test_opening_history_never_reruns_the_agents(self):
        _, _, analysis = self.completed_analysis()
        boom = AssertionError("an agent ran while opening a saved analysis")
        with patch.object(application_memory, "run_analytics_agent", side_effect=boom), \
             patch.object(application_memory, "run_visualization_agent", side_effect=boom):
            reopened = self.client.get(f"/app/analyses/{analysis['id']}", headers=A)
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertEqual(reopened.json()["result"]["analytics"]["result"]["metrics"]["total"], 60000.0)

    def test_saved_work_survives_a_restart_and_a_lost_local_copy(self):
        project, dataset, analysis = self.completed_analysis()
        self.client.__exit__(None, None, None)                      # stop the backend
        for file in self.uploads.iterdir():
            file.unlink()                                           # the local working copy is gone
        self.client = self.stack.enter_context(TestClient(main.app))  # start it again

        reopened = self.client.get(f"/app/analyses/{analysis['id']}", headers=A).json()
        self.assertEqual(reopened["result"]["analytics"]["result"]["metrics"]["record_count"], 8)
        rerun = self.analyse(project["id"], dataset["id"]).json()     # needs the dataset file
        self.assertEqual(rerun["status"], "completed")
        self.assertNotEqual(rerun["id"], analysis["id"])            # an intentional rerun is a NEW record
        self.assertTrue((self.uploads / f"{dataset['id']}.csv").exists())  # restored from storage

    def test_a_double_click_does_not_create_a_duplicate(self):
        project = self.project()
        dataset = self.dataset(project["id"])
        request_id = str(uuid4())
        first = self.analyse(project["id"], dataset["id"], request_id=request_id).json()
        second = self.analyse(project["id"], dataset["id"], request_id=request_id).json()
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(second["reused"])
        self.assertEqual(len(self.world.analyses), 1)

    def test_a_question_from_the_agent_is_saved_as_needs_clarification(self):
        project = self.project()
        duplicated = CLINIC_CSV + b"V008,2026-10-04,Consultation,7000\n"
        dataset = self.dataset(project["id"], content=duplicated)
        analysis = self.analyse(project["id"], dataset["id"], remove_duplicates=None).json()
        self.assertEqual(analysis["status"], "needs_clarification")
        self.assertTrue(analysis["result"]["analytics"]["questions"])
        self.assertEqual(analysis["result"]["charts"], {})

    def test_insight_is_saved_with_the_analysis(self):
        _, _, analysis = self.completed_analysis()
        response = self.client.post(f"/app/analyses/{analysis['id']}/insight", json={"use_ai": False}, headers=A)
        self.assertEqual(response.status_code, 200, response.text)
        reopened = self.client.get(f"/app/analyses/{analysis['id']}", headers=A).json()
        self.assertEqual(reopened["insight"]["result"]["mode"], "local")

    def test_report_is_stored_privately_and_downloaded_through_a_fresh_link(self):
        project, _, analysis = self.completed_analysis()
        request_id = str(uuid4())
        report = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                  json={"use_ai": False, "request_id": request_id}, headers=A).json()
        self.assertEqual(report["status"], "ready", report)
        saved = self.world.reports[report["id"]]
        self.assertEqual(saved["storage_path"],
                         f"{USER_A}/{project['id']}/{analysis['id']}/reports/{report['id']}.pdf")
        content, content_type = self.world.objects[("artifacts", saved["storage_path"])]
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertEqual(content_type, "application/pdf")
        self.assertNotIn("url", saved)                        # no expiring link is ever saved

        again = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                 json={"use_ai": False, "request_id": request_id}, headers=A).json()
        self.assertEqual(again["id"], report["id"])
        self.assertEqual(len(self.world.reports), 1)

        link = self.client.get(f"/app/reports/{report['id']}/download-link", headers=A).json()
        self.assertEqual(link["expires_in"], 60)
        self.assertIn(f"download=zanyra-report-{report['id']}.pdf", link["url"])

        listed = self.client.get("/app/reports", headers=A).json()
        self.assertEqual([item["id"] for item in listed], [report["id"]])
        self.assertEqual(listed[0]["project_name"], "Fictional Clinic Payments")
        reopened = self.client.get(f"/app/analyses/{analysis['id']}", headers=A).json()
        self.assertEqual([item["status"] for item in reopened["reports"]], ["ready"])

    # ---- the classroom demonstration B ----------------------------------

    def test_account_b_cannot_see_or_touch_account_a_work(self):
        project, dataset, analysis = self.completed_analysis()
        report = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                  json={"use_ai": False, "request_id": str(uuid4())}, headers=A).json()

        self.assertEqual(self.client.get("/app/projects", headers=B).json(), [])
        self.assertEqual(self.client.get("/app/analyses", headers=B).json(), [])
        self.assertEqual(self.client.get("/app/reports", headers=B).json(), [])
        for path in (f"/app/projects/{project['id']}", f"/app/datasets/{dataset['id']}",
                     f"/app/analyses/{analysis['id']}", f"/app/reports/{report['id']}/download-link"):
            self.assertEqual(self.client.get(path, headers=B).status_code, 404, path)

        # B tries to attach a new analysis to A's project, and to add work to A's analysis.
        self.assertEqual(self.analyse(project["id"], dataset["id"], headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                          json={"use_ai": False, "request_id": str(uuid4())}, headers=B).status_code, 404)
        self.assertEqual(self.client.post(f"/app/analyses/{analysis['id']}/insight",
                                          json={"use_ai": False}, headers=B).status_code, 404)
        upload = self.client.post(f"/app/projects/{project['id']}/datasets",
                                  files={"file": ("x.csv", CLINIC_CSV)}, headers=B)
        self.assertEqual(upload.status_code, 404)
        self.assertEqual(len(self.world.analyses), 1)
        self.assertEqual(len(self.world.datasets), 1)

        # B's own dataset cannot be analysed inside A's project either.
        b_project = self.project(headers=B, name="B's work")
        b_dataset = self.dataset(b_project["id"], headers=B)
        self.assertEqual(self.analyse(project["id"], b_dataset["id"], headers=B).status_code, 404)
        self.assertEqual(self.analyse(b_project["id"], dataset["id"], headers=B).status_code, 404)

    # ---- partial failures, interruptions ---------------------------------

    def test_results_that_cannot_be_saved_are_not_called_completed(self):
        project = self.project()
        dataset = self.dataset(project["id"])
        self.world.fail_once("update_analysis", lambda _id, values: values.get("status") == "completed")
        response = self.analyse(project["id"], dataset["id"])
        self.assertEqual(response.status_code, 502)
        self.assertIn("NOT stored as completed", response.json()["detail"])
        [saved] = self.world.analyses.values()
        self.assertEqual(saved["status"], "failed")
        self.assertFalse([key for key in self.world.objects if key[0] == "artifacts"])  # charts cleaned up

    def test_report_upload_failure_is_shown_as_failed(self):
        _, _, analysis = self.completed_analysis()
        self.world.fail_once("upload", lambda bucket, path: path.endswith(".pdf"))
        report = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                  json={"use_ai": False, "request_id": str(uuid4())}, headers=A).json()
        self.assertEqual(report["status"], "failed")
        self.assertIn("could not be stored", report["error_message"])
        link = self.client.get(f"/app/reports/{report['id']}/download-link", headers=A)
        self.assertEqual(link.status_code, 409)

    def test_report_record_failure_removes_the_orphan_file(self):
        _, _, analysis = self.completed_analysis()
        self.world.fail_once("update_report", lambda _id, values: values.get("status") == "ready")
        report = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                  json={"use_ai": False, "request_id": str(uuid4())}, headers=A).json()
        self.assertEqual(report["status"], "failed")
        self.assertIn("file was removed", report["error_message"])
        self.assertFalse([key for key in self.world.objects if key[1].endswith(".pdf")])

    def test_dataset_record_failure_removes_the_stored_file(self):
        project = self.project()
        self.world.fail_once("create_dataset")
        response = self.client.post(f"/app/projects/{project['id']}/datasets",
                                    files={"file": ("clinic.csv", CLINIC_CSV)}, headers=A)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.world.objects, {})
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_missing_stored_pdf_is_reported(self):
        _, _, analysis = self.completed_analysis()
        report = self.client.post(f"/app/analyses/{analysis['id']}/reports",
                                  json={"use_ai": False, "request_id": str(uuid4())}, headers=A).json()
        self.world.objects.pop(("artifacts", self.world.reports[report["id"]]["storage_path"]))
        response = self.client.get(f"/app/reports/{report['id']}/download-link", headers=A)
        self.assertEqual(response.status_code, 410)

    def test_interrupted_runs_are_shown_as_failed(self):
        project = self.project()
        dataset = self.dataset(project["id"])
        old = iso(datetime.now(timezone.utc) - timedelta(minutes=30))
        stuck = FakeStore(self.world, FakeUserDatabase(fake_verify("token-a"))).create_analysis({
            "project_id": project["id"], "dataset_id": dataset["id"], "request_id": str(uuid4()),
            "status": "running", "request_config": CLINIC_SETTINGS})
        self.world.analyses[stuck["id"]]["created_at"] = old
        fresh = FakeStore(self.world, FakeUserDatabase(fake_verify("token-a"))).create_analysis({
            "project_id": project["id"], "dataset_id": dataset["id"], "request_id": str(uuid4()),
            "status": "running", "request_config": CLINIC_SETTINGS})

        history = {item["id"]: item for item in self.client.get("/app/analyses", headers=A).json()}
        self.assertEqual(history[stuck["id"]]["status"], "failed")
        self.assertIn("Interrupted", history[stuck["id"]]["error_message"])
        self.assertEqual(history[fresh["id"]]["status"], "running")   # still genuinely running

    def test_the_original_routes_still_work(self):
        upload = self.client.post("/upload", files={"file": ("clinic.csv", CLINIC_CSV)})
        self.assertEqual(upload.status_code, 200, upload.text)
        self.assertEqual(upload.json()["profile"]["rows"], 8)


class SupabaseApiTests(unittest.TestCase):
    """The HTTP layer, with Supabase's answers simulated (no network)."""

    def setUp(self):
        self.calls = []
        self.answers = []
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(settings, "supabase_url", "https://demo.supabase.co/"))
        stack.enter_context(patch.object(settings, "supabase_publishable_key", "sb_publishable_test"))
        stack.enter_context(patch.object(supabase_api, "_request", self.fake_request))

    def fake_request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        status, body = self.answers.pop(0)
        return httpx.Response(status, json=body, request=httpx.Request(method, url))

    def db(self):
        return supabase_api.UserDatabase(SignedInUser(id=USER_A, email=None, token="user-token"))

    def test_every_call_sends_the_publishable_key_and_the_user_token(self):
        self.answers.append((200, {"id": USER_A, "email": "teacher.a@example.com"}))
        user = supabase_api.verify_token("user-token")
        self.assertEqual(user.id, USER_A)
        method, url, kwargs = self.calls[0]
        self.assertEqual(url, "https://demo.supabase.co/auth/v1/user")
        self.assertEqual(kwargs["headers"], {"apikey": "sb_publishable_test", "Authorization": "Bearer user-token"})

    def test_a_refused_token_is_401(self):
        self.answers.append((401, {"msg": "invalid JWT"}))
        with self.assertRaises(SupabaseError) as caught:
            supabase_api.verify_token("old-token")
        self.assertEqual(caught.exception.status, 401)

    def test_errors_become_short_safe_messages(self):
        self.answers.append((409, {"code": "23505", "message": 'duplicate key value violates unique constraint "analyses_request_key"'}))
        with self.assertRaises(Conflict):
            self.db().insert("analyses", {}, "Saving the analysis record")
        self.answers.append((403, {"code": "42501", "message": 'new row violates row-level security policy for table "analyses"'}))
        with self.assertRaises(SupabaseError) as caught:
            self.db().insert("analyses", {}, "Saving the analysis record")
        self.assertEqual(caught.exception.status, 403)
        self.assertNotIn("analyses", caught.exception.message.replace("Saving the analysis record", ""))
        self.assertNotIn("policy", caught.exception.message)

    def test_signed_link_is_absolute_and_forces_a_download(self):
        self.answers.append((200, {"signedURL": "/object/sign/artifacts/a/b.pdf?token=xyz"}))
        url = self.db().signed_url("artifacts", "a/b.pdf", 60, "zanyra report.pdf")
        self.assertEqual(url, "https://demo.supabase.co/storage/v1/object/sign/artifacts/a/b.pdf?token=xyz&download=zanyra%20report.pdf")
        self.assertEqual(self.calls[0][2]["json"], {"expiresIn": 60})

    def test_a_missing_file_is_404(self):
        self.answers.append((400, {"statusCode": "404", "error": "not_found", "message": "Object not found"}))
        with self.assertRaises(SupabaseError) as caught:
            self.db().signed_url("artifacts", "a/missing.pdf", 60)
        self.assertEqual(caught.exception.status, 404)

    def test_uploads_never_overwrite(self):
        self.answers.append((200, {"Key": "datasets/a/b.csv"}))
        self.db().upload("datasets", "a/b.csv", b"x", "text/csv")
        headers = self.calls[0][2]["headers"]
        self.assertEqual(headers["x-upsert"], "false")
        self.assertEqual(headers["Content-Type"], "text/csv")


if __name__ == "__main__":
    unittest.main()
