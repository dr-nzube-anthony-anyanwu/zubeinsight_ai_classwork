"""Data Understanding Agent (Week 5) and Analytics Agent (Week 6) checks."""
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

import test_backend


DEMO = b"""visit_id,visit_date,service,amount_paid
V001,2026-09-01,Consultation,5000
V002,2026-09-02,Refraction,3000
V003,2026-09-03,Glasses,12000
V004,2026-09-04,Consultation,5000
V005,2026-10-01,Consultation,6000
V006,2026-10-02,Refraction,4000
V007,2026-10-03,Glasses,18000
V008,2026-10-04,Consultation,7000
"""


def demo_with(old: bytes, new: bytes) -> bytes:
    assert old in DEMO
    return DEMO.replace(old, new, 1)


class AgentTests(unittest.TestCase):
    # Reuse the isolated storage and upload helper from the backend tests.
    setUp = test_backend.BackendTests.setUp
    upload = test_backend.BackendTests.upload

    def upload_demo(self, content=DEMO):
        response = self.upload(content, "clinic_payments_demo.csv")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["dataset_id"]

    def analytics(self, dataset_id, **changes):
        request = {
            "task_id": "analytics_001",
            "dataset_id": dataset_id,
            "operation": "overview",
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "time_grain": "month",
            "currency": "NGN",
            **changes,
        }
        return self.client.post("/agents/analytics", json=request)

    def clarification(self, dataset_id, text, **changes):
        response = self.analytics(dataset_id, **changes)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "needs_clarification")
        self.assertIsNone(body["result"])
        self.assertIn(text, " ".join(body["questions"]))
        return body

    # Data Understanding Agent

    def test_data_agent_profiles_without_changing_data(self):
        dataset_id = self.upload_demo()
        response = self.client.post("/agents/data", json={"task_id": "data_001", "dataset_id": dataset_id})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["agent"], "data_agent")
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["result"]["rows"], 8)
        self.assertEqual(body["result"]["data_types"]["visit_date"], "object")
        self.assertEqual(len(body["warnings"]), 1)
        self.assertIsNone(self.client.get(f"/datasets/{dataset_id}").json()["result"])

    def test_data_agent_warns_about_quality(self):
        content = demo_with(b"Refraction,3000", b"Refraction,") + b"V008,2026-10-04,Consultation,7000\n"
        dataset_id = self.upload_demo(content)
        warnings = " ".join(self.client.post("/agents/data", json={"task_id": "t", "dataset_id": dataset_id}).json()["warnings"])
        self.assertIn("'amount_paid' has no value in 1 of 9 rows", warnings)
        self.assertIn("Fully identical duplicate rows found: 1.", warnings)

    def test_data_agent_unknown_dataset(self):
        self.assertEqual(self.client.post("/agents/data", json={"task_id": "t", "dataset_id": str(uuid4())}).status_code, 404)

    # Analytics Agent

    def test_demo_fixture_matches_hand_calculation(self):
        dataset_id = self.upload_demo()
        stored = self.uploads / f"{dataset_id}.csv"
        before = stored.read_bytes()
        response = self.analytics(dataset_id)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "completed")
        result = body["result"]
        self.assertEqual(result["metrics"], {"record_count": 8, "total": 60000, "average_per_record": 7500})
        self.assertEqual(
            [(item["category"], item["total"], item["records"]) for item in result["category_totals"]],
            [("Glasses", 30000, 2), ("Consultation", 23000, 4), ("Refraction", 7000, 2)],
        )
        self.assertEqual(
            [(item["period"], item["total"], item["first_date"], item["last_date"]) for item in result["period_totals"]],
            [("2026-09", 25000, "2026-09-01", "2026-09-04"), ("2026-10", 35000, "2026-10-01", "2026-10-04")],
        )
        self.assertEqual(result["period_comparison"], {
            "previous_period": "2026-09", "current_period": "2026-10",
            "absolute_change": 10000, "percentage_change": 40,
        })
        self.assertEqual(body["definitions"]["currency"], "NGN")
        self.assertEqual(body["definitions"]["rows_included"], 8)
        self.assertEqual(len(body["warnings"]), 2)
        self.assertIn("not complete monthly totals", body["warnings"][0])
        # The source file is unchanged and the /analyze result is not overwritten.
        self.assertEqual(stored.read_bytes(), before)
        self.assertIsNone(self.client.get(f"/datasets/{dataset_id}").json()["result"])

    def test_old_analytics_cannot_read_amount_paid(self):
        dataset_id = self.upload_demo()
        analytics = self.client.post("/analyze", json={"dataset_id": dataset_id}).json()["analytics"]
        self.assertIsNone(analytics["total_revenue"])

    def test_missing_currency_is_warned_not_inferred(self):
        body = self.analytics(self.upload_demo(), currency=None).json()
        self.assertEqual(body["status"], "completed")
        self.assertIn("No currency was supplied", body["warnings"][0])

    def test_metrics_only(self):
        body = self.analytics(self.upload_demo(), category_column=None, date_column=None).json()
        self.assertEqual(body["result"]["metrics"]["total"], 60000)
        self.assertIsNone(body["result"]["period_totals"])
        self.assertEqual(body["warnings"], [])

    def test_wrong_column_asks_and_lists_columns(self):
        self.clarification(self.upload_demo(), "Available columns: visit_id, visit_date, service, amount_paid", value_column="revenue")

    def test_missing_amount_is_not_zero(self):
        dataset_id = self.upload_demo(demo_with(b"Refraction,3000", b"Refraction,"))
        self.clarification(dataset_id, "Rows with no usable value in 'amount_paid' (blank or infinite): 1.")

    def test_text_amount(self):
        dataset_id = self.upload_demo(demo_with(b"Refraction,3000", b'Refraction,"3,000"'))
        self.clarification(dataset_id, "for example '3,000'")

    def test_ambiguous_date(self):
        dataset_id = self.upload_demo(demo_with(b"2026-09-02", b"02/09/2026"))
        self.clarification(dataset_id, "not dates in YYYY-MM-DD format: 1, for example '02/09/2026'")

    def test_duplicates_need_a_policy(self):
        dataset_id = self.upload_demo(DEMO + b"V008,2026-10-04,Consultation,7000\n")
        self.clarification(dataset_id, "Fully identical duplicate rows found: 1.")
        removed = self.analytics(dataset_id, remove_duplicates=True).json()
        self.assertEqual(removed["status"], "completed")
        self.assertEqual(removed["result"]["metrics"]["total"], 60000)
        self.assertIn("Removed 1 fully identical duplicate rows.", removed["definitions"]["preparation_actions"])
        kept = self.analytics(dataset_id, remove_duplicates=False).json()
        self.assertEqual(kept["result"]["metrics"]["total"], 67000)

    def test_zero_baseline_has_no_percentage(self):
        content = b"visit_date,service,amount_paid\n2026-09-01,A,0\n2026-10-01,A,5000\n"
        body = self.analytics(self.upload_demo(content)).json()
        self.assertEqual(body["result"]["period_comparison"]["absolute_change"], 5000)
        self.assertIsNone(body["result"]["period_comparison"]["percentage_change"])
        self.assertIn("zero or negative", " ".join(body["warnings"]))

    def test_single_month_has_no_comparison(self):
        content = b"visit_date,service,amount_paid\n2026-09-01,A,100\n2026-09-02,B,200\n"
        body = self.analytics(self.upload_demo(content)).json()
        self.assertIsNone(body["result"]["period_comparison"])
        self.assertIn("Only one period", " ".join(body["warnings"]))

    def test_non_consecutive_months_are_flagged(self):
        content = b"visit_date,service,amount_paid\n2026-07-01,A,100\n2026-10-01,A,200\n"
        body = self.analytics(self.upload_demo(content)).json()
        self.assertIn("not consecutive", " ".join(body["warnings"]))

    def test_rejected_requests(self):
        dataset_id = self.upload_demo()
        self.assertEqual(self.analytics(str(uuid4())).status_code, 404)
        self.assertEqual(self.analytics("bad").status_code, 422)
        self.assertEqual(self.analytics(dataset_id, operation="forecast").status_code, 422)
        self.assertEqual(self.analytics(dataset_id, time_grain="week").status_code, 422)
        self.assertEqual(self.analytics(dataset_id, aggregation="mean").status_code, 422)
        (self.uploads / f"{dataset_id}.csv").unlink()
        self.assertEqual(self.analytics(dataset_id).status_code, 404)

    def test_empty_file_is_rejected_at_upload(self):
        self.assertEqual(self.upload(b"visit_date,amount_paid\n", "empty.csv").status_code, 400)


if __name__ == "__main__":
    unittest.main()
