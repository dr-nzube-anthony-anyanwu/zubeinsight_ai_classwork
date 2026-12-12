"""Backend regression checks using isolated storage and no external API calls."""
import base64
from contextlib import ExitStack, closing
from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
import pandas as pd
from fastapi.testclient import TestClient

from app import main, storage
from app.config import MAX_FILE_BYTES, settings


CSV = b"service,revenue,notes\nConsultation,100,ok\nLab,50, \nConsultation,100,ok\nLab,inf,missing\n"


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.uploads = root / "uploads"
        for module, name, value in (
            (storage, "STORAGE_DIR", root),
            (storage, "UPLOAD_DIR", self.uploads),
            (storage, "CHART_DIR", root / "charts"),
            (storage, "REPORT_DIR", root / "reports"),
            (storage, "DATABASE_PATH", root / "test.db"),
            (main, "UPLOAD_DIR", self.uploads),
            (settings, "openrouter_api_key", ""),
            (settings, "openrouter_model", ""),
        ):
            self.stack.enter_context(patch.object(module, name, value))
        self.client = self.stack.enter_context(TestClient(main.app))

    def upload(self, content=CSV, filename="clinic.csv"):
        return self.client.post("/upload", files={"file": (filename, content)})

    def test_health_and_docs(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")
        self.assertEqual(self.client.get("/docs").status_code, 200)
        self.assertIn("/analyze", self.client.get("/openapi.json").json()["paths"])

    def test_csv_analysis_chart_pdf_and_persistence(self):
        upload = self.upload()
        self.assertEqual(upload.status_code, 200, upload.text)
        data = upload.json()
        dataset_id = data["dataset_id"]
        self.assertEqual(data["profile"]["duplicate_rows"], 1)
        self.assertEqual(data["profile"]["infinite_values"], 1)
        self.assertEqual(self.client.get(f"/reports/{dataset_id}").status_code, 400)
        response = self.client.post("/analyze", json={"dataset_id": dataset_id, "remove_duplicates": True})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["analytics"]["total_revenue"], 150)
        self.assertEqual(result["analytics"]["rows_analyzed"], 3)
        self.assertEqual(result["analyzed_profile"]["infinite_values"], 0)
        self.assertEqual(result["insights"]["mode"], "local")
        self.assertTrue(base64.b64decode(result["chart_png_base64"]).startswith(b"\x89PNG"))
        report = self.client.get(f"/reports/{dataset_id}")
        self.assertEqual(report.status_code, 200, report.text[:100])
        self.assertEqual(report.headers["content-type"], "application/pdf")
        self.assertTrue(report.content.startswith(b"%PDF-"))
        self.assertTrue(report.content.rstrip().endswith(b"%%EOF"))
        saved = self.client.get(f"/datasets/{dataset_id}").json()
        self.assertEqual(saved["result"]["analytics"], result["analytics"])
        self.assertTrue(self.client.get("/history").json()[0]["analyzed"])
        with closing(sqlite3.connect(storage.DATABASE_PATH)) as connection:
            self.assertIsNotNone(connection.execute("SELECT result_json FROM datasets").fetchone()[0])

    def test_duplicates_retained_by_default(self):
        dataset_id = self.upload().json()["dataset_id"]
        response = self.client.post("/analyze", json={"dataset_id": dataset_id})
        self.assertEqual(response.json()["analytics"]["total_revenue"], 250)
        self.assertEqual(response.json()["analytics"]["rows_analyzed"], 4)

    def test_excel_upload_and_analysis(self):
        buffer = BytesIO()
        pd.DataFrame({"service": ["Lab"], "revenue": [75]}).to_excel(buffer, index=False)
        response = self.upload(buffer.getvalue(), "clinic.xlsx")
        self.assertEqual(response.status_code, 200, response.text)
        analyzed = self.client.post("/analyze", json={"dataset_id": response.json()["dataset_id"]})
        self.assertEqual(analyzed.json()["analytics"]["total_revenue"], 75)

    def test_text_only_data_and_pdf(self):
        dataset_id = self.upload(b"service,notes\nLab,hello\n", "text.csv").json()["dataset_id"]
        result = self.client.post("/analyze", json={"dataset_id": dataset_id}).json()
        self.assertIsNone(result["chart_png_base64"])
        self.assertIsNone(result["analytics"]["total_revenue"])
        self.assertEqual(self.client.get(f"/reports/{dataset_id}").status_code, 200)

    def test_invalid_uploads_leave_no_files_or_records(self):
        cases = [(b"", "empty.csv"), (b"a,b\n", "headers.csv"), (b"no", "bad.xlsx"),
                 (b"a\n1", "bad.txt"), (b" a,a \n1,2", "duplicate.csv"),
                 (b"\xff\xfe", "encoding.csv"), (CSV, "x" * 151 + ".csv")]
        for content, filename in cases:
            with self.subTest(filename=filename):
                self.assertEqual(self.upload(content, filename).status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])
        self.assertEqual(self.client.get("/history").json(), [])

    def test_upload_limits(self):
        self.assertEqual(self.upload(b"x" * (MAX_FILE_BYTES + 1)).status_code, 413)
        self.assertEqual(self.upload(b"a\n" + b"1\n" * 20001).status_code, 400)
        wide = (",".join(f"c{i}" for i in range(61)) + "\n" + ",".join("1" for _ in range(61))).encode()
        self.assertEqual(self.upload(wide).status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_missing_and_invalid_dataset_ids(self):
        for route in ("datasets", "reports"):
            self.assertEqual(self.client.get(f"/{route}/{uuid4()}").status_code, 404)
            self.assertEqual(self.client.get(f"/{route}/invalid").status_code, 422)
        self.assertEqual(self.client.post("/analyze", json={"dataset_id": str(uuid4())}).status_code, 404)
        self.assertEqual(self.client.post("/analyze", json={"dataset_id": "bad"}).status_code, 422)

    def test_missing_stored_file(self):
        dataset_id = self.upload().json()["dataset_id"]
        (self.uploads / f"{dataset_id}.csv").unlink()
        self.assertEqual(self.client.post("/analyze", json={"dataset_id": dataset_id}).status_code, 404)

    def test_filename_cannot_escape_upload_directory(self):
        result = self.upload(filename="../../clinic.csv").json()
        self.assertEqual(result["filename"], "clinic.csv")
        self.assertTrue((self.uploads / f"{result['dataset_id']}.csv").exists())

    def test_cors(self):
        response = self.client.options("/upload", headers={"Origin": settings.frontend_origin, "Access-Control-Request-Method": "POST"})
        self.assertEqual(response.headers["access-control-allow-origin"], settings.frontend_origin)
        denied = self.client.options("/upload", headers={"Origin": "https://unrelated.example", "Access-Control-Request-Method": "POST"})
        self.assertEqual(denied.status_code, 400)

    def test_frontend_origin_accepts_a_comma_separated_list(self):
        # Week 13: the Vercel dashboard and localhost can both be allowed.
        from app.config import Settings
        configured = Settings(_env_file=None, frontend_origin=" https://zanyra.vercel.app/ , http://localhost:3041 ,")
        self.assertEqual(configured.frontend_origins, ["https://zanyra.vercel.app", "http://localhost:3041"])
        self.assertEqual(configured.dashboard_url, "https://zanyra.vercel.app")
        self.assertEqual(Settings(_env_file=None, frontend_origin=" , ").frontend_origins, ["http://localhost:3041"])

    def test_open_demo_routes_can_be_switched_off_for_production(self):
        # Week 13: on Render the routes without a sign-in answer 404; /health stays.
        dataset_id = self.upload().json()["dataset_id"]
        with patch.object(settings, "open_demo_routes", False):
            for method, path in [("post", "/analyze"), ("get", "/history"), ("get", f"/datasets/{dataset_id}")]:
                response = getattr(self.client, method)(path, **({"json": {"dataset_id": dataset_id}} if method == "post" else {}))
                self.assertEqual(response.status_code, 404, path)
                self.assertIn("switched off", response.json()["detail"])
            self.assertEqual(self.upload().status_code, 404)
            self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/history").status_code, 200)

    def test_ai_failure_falls_back_without_losing_analysis(self):
        dataset_id = self.upload().json()["dataset_id"]
        with patch.object(settings, "openrouter_api_key", "test"), patch.object(settings, "openrouter_model", "test"), patch("app.insights.httpx.Client") as provider:
            provider.return_value.__enter__.return_value.post.side_effect = httpx.ConnectError("offline")
            result = self.client.post("/analyze", json={"dataset_id": dataset_id})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["insights"]["mode"], "fallback")

    def test_storage_connections_close(self):
        with storage.connect() as connection:
            connection.execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
