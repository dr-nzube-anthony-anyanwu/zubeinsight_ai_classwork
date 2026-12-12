"""Visualization Agent (Week 6, Sunday) checks.

The demo file is the fictional classroom fixture from test_agents.py. The
expected numbers below were calculated by hand, not copied from the code.
"""
import json
import re
import unittest
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

from app import charts, storage

import test_agents
import test_backend
from test_agents import DEMO, demo_with


EDGES = [0, 5000, 10000, 15000, 20000]


def plotly_traces(page: bytes) -> list:
    """Read the chart data that the HTML file actually draws."""
    text = page.decode("utf-8")
    start = re.search(r'Plotly\.newPlot\(\s*"[^"]+",\s*', text).end()
    traces, _ = json.JSONDecoder().raw_decode(text, start)
    return traces


class VisualizationTests(unittest.TestCase):
    setUp = test_backend.BackendTests.setUp
    upload = test_backend.BackendTests.upload
    upload_demo = test_agents.AgentTests.upload_demo

    def chart(self, dataset_id, chart_type, **changes):
        request = {
            "task_id": "chart_001",
            "dataset_id": dataset_id,
            "chart_type": chart_type,
            "value_column": "amount_paid",
            "currency": "NGN",
            **{
                "bar": {"category_column": "service"},
                "line": {"date_column": "visit_date"},
                "histogram": {"bin_edges": EDGES},
            }[chart_type],
            **changes,
        }
        request = {key: value for key, value in request.items() if value is not None}
        return self.client.post("/agents/visualization", json=request)

    def completed(self, dataset_id, chart_type, **changes):
        response = self.chart(dataset_id, chart_type, **changes)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "completed", body["questions"])
        return body

    def clarification(self, dataset_id, chart_type, text, **changes):
        response = self.chart(dataset_id, chart_type, **changes)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["status"], "needs_clarification")
        self.assertIsNone(body["result"])
        self.assertIn(text, " ".join(body["questions"]))
        self.assertEqual(self.chart_files(), [])

    def chart_files(self):
        return list(storage.CHART_DIR.iterdir())

    def download(self, artifact):
        response = self.client.get(artifact["download_url"])
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertEqual(response.headers["content-type"].split(";")[0], artifact["media_type"])
        return response

    def files(self, body):
        artifacts = {item["format"]: item for item in body["result"]["artifacts"]}
        self.assertEqual(set(artifacts), {"html", "png"})
        return self.download(artifacts["html"]), self.download(artifacts["png"])

    def check_png(self, content):
        image = Image.open(BytesIO(content))
        image.verify()
        self.assertEqual(image.format, "PNG")

    # Correct charts for the classroom fixture

    def test_bar_chart_matches_hand_calculation(self):
        dataset_id = self.upload_demo()
        stored = self.uploads / f"{dataset_id}.csv"
        before = stored.read_bytes()

        body = self.completed(dataset_id, "bar")
        result = body["result"]
        self.assertEqual(body["agent"], "visualization_agent")
        self.assertEqual(result["selection_mode"], "explicit")
        self.assertEqual(result["chart_data"]["source"], "analytics_agent.category_totals")
        self.assertEqual(result["chart_data"]["labels"], ["Glasses", "Consultation", "Refraction"])
        self.assertEqual(result["chart_data"]["values"], [30000, 23000, 7000])
        self.assertEqual(result["chart_data"]["value_axis"], "Total amount_paid (NGN)")
        self.assertEqual(body["definitions"]["rows_included"], 8)

        html, png = self.files(body)
        self.check_png(png.content)
        self.assertIn("attachment", html.headers["content-disposition"])
        self.assertEqual(html.headers["x-content-type-options"], "nosniff")
        trace = plotly_traces(html.content)[0]
        self.assertEqual(trace["x"], [30000, 23000, 7000])
        self.assertEqual(trace["y"], ["Glasses", "Consultation", "Refraction"])
        # plotly.js is inside the file, so it opens without internet.
        self.assertNotIn(b'src="https://cdn.plot.ly', html.content)
        self.assertIn(b"plotly.js v", html.content)

        # The source file is unchanged and the /analyze result is not overwritten.
        self.assertEqual(stored.read_bytes(), before)
        self.assertIsNone(self.client.get(f"/datasets/{dataset_id}").json()["result"])

    def test_line_chart_is_chronological(self):
        # October rows first: the chart must still put September first.
        rows = DEMO.splitlines()
        content = b"\n".join([rows[0], *rows[5:], *rows[1:5]]) + b"\n"
        body = self.completed(self.upload_demo(content), "line")
        chart = body["result"]["chart_data"]
        self.assertEqual(chart["labels"], ["2026-09", "2026-10"])
        self.assertEqual(chart["values"], [25000, 35000])
        self.assertIn("not complete monthly totals", " ".join(body["warnings"]))
        html, png = self.files(body)
        self.check_png(png.content)
        self.assertEqual(plotly_traces(html.content)[0]["y"], [25000, 35000])

    def test_missing_months_are_not_filled_with_zero(self):
        content = b"visit_date,amount_paid\n2026-07-01,100\n2026-10-01,200\n"
        body = self.completed(self.upload_demo(content), "line")
        self.assertEqual(body["result"]["chart_data"]["labels"], ["2026-07", "2026-10"])
        self.assertIn("No records in 2026-08, 2026-09", " ".join(body["warnings"]))

    def test_histogram_uses_individual_payments(self):
        body = self.completed(self.upload_demo(), "histogram")
        chart = body["result"]["chart_data"]
        self.assertEqual(chart["bin_edges"], EDGES)
        # 5,000 falls in the second interval; 20,000 would fall in the last.
        self.assertEqual(chart["values"], [2, 4, 1, 1])
        self.assertEqual(sum(chart["values"]), 8)
        self.assertEqual(chart["value_axis"], "Number of records")
        self.assertEqual(body["definitions"]["bin_source"], "requested")
        self.assertIn("excludes its upper edge", body["definitions"]["bin_rule"])
        html, png = self.files(body)
        self.check_png(png.content)
        self.assertEqual(plotly_traces(html.content)[0]["y"], [2, 4, 1, 1])

    def test_last_bin_includes_its_upper_edge(self):
        content = demo_with(b"Glasses,18000", b"Glasses,20000")
        chart = self.completed(self.upload_demo(content), "histogram")["result"]["chart_data"]
        self.assertEqual(chart["values"], [2, 4, 1, 1])

    def test_automatic_bins_are_reported_and_keep_every_value(self):
        body = self.completed(self.upload_demo(), "histogram", bin_edges=None)
        edges = body["result"]["chart_data"]["bin_edges"]
        self.assertEqual(body["definitions"]["bin_source"], "automatic (Sturges rule)")
        self.assertEqual((edges[0], edges[-1]), (3000, 18000))
        self.assertEqual(sum(body["result"]["chart_data"]["values"]), 8)

    def test_both_files_draw_the_same_chart_data(self):
        with patch("app.visualization_agent.render_png", wraps=charts.render_png) as png, \
             patch("app.visualization_agent.render_html", wraps=charts.render_html) as html:
            self.completed(self.upload_demo(), "bar")
        self.assertIs(png.call_args.args[0], html.call_args.args[0])

    def test_missing_currency_is_not_guessed(self):
        body = self.completed(self.upload_demo(), "bar", currency=None)
        self.assertEqual(body["result"]["chart_data"]["value_axis"], "Total amount_paid")
        self.assertIn("No currency was supplied", body["warnings"][0])

    def test_missing_category_is_shown_and_warned(self):
        body = self.completed(self.upload_demo(demo_with(b"Refraction,3000", b",3000")), "bar")
        self.assertIn("(Missing category)", body["result"]["chart_data"]["labels"])
        self.assertIn("grouped as '(Missing category)'", " ".join(body["warnings"]))

    def test_long_labels_and_markup_are_plain_text(self):
        label = "Comprehensive diabetic retinopathy screening <b>$5 offer</b>"
        content = demo_with(b"Refraction,3000", label.encode() + b",3000")
        body = self.completed(self.upload_demo(content), "bar")
        self.assertIn(label, body["result"]["chart_data"]["labels"])
        html, png = self.files(body)
        self.check_png(png.content)
        labels = " ".join(plotly_traces(html.content)[0]["y"])
        self.assertIn("<br>", labels)
        self.assertIn("&lt;b&gt;", labels)

    def test_repeated_requests_never_overwrite_each_other(self):
        dataset_id = self.upload_demo()
        first = self.completed(dataset_id, "bar")
        first_png = self.files(first)[1].content
        second = self.completed(dataset_id, "bar")
        self.assertNotEqual(first["result"]["chart_id"], second["result"]["chart_id"])
        self.assertEqual(self.files(first)[1].content, first_png)
        self.assertEqual(len(self.chart_files()), 4)

    # Clarifications: the data cannot support the chart, so nothing is drawn

    def test_unknown_column(self):
        self.clarification(self.upload_demo(), "bar", "Column 'revenue' is not in this dataset", value_column="revenue")

    def test_histogram_of_a_text_column(self):
        self.clarification(self.upload_demo(), "histogram", "not plain numbers", value_column="service")

    def test_missing_amount_is_not_zero(self):
        dataset_id = self.upload_demo(demo_with(b"Refraction,3000", b"Refraction,"))
        self.clarification(dataset_id, "histogram", "Unknown amounts are never treated as 0")

    def test_ambiguous_date(self):
        dataset_id = self.upload_demo(demo_with(b"2026-09-02", b"02/09/2026"))
        self.clarification(dataset_id, "line", "not dates in YYYY-MM-DD format")

    def test_duplicates_need_a_policy(self):
        dataset_id = self.upload_demo(DEMO + b"V008,2026-10-04,Consultation,7000\n")
        self.clarification(dataset_id, "histogram", "Fully identical duplicate rows found: 1.")
        body = self.completed(dataset_id, "histogram", remove_duplicates=True)
        self.assertEqual(sum(body["result"]["chart_data"]["values"]), 8)

    def test_values_outside_the_bins_are_never_dropped(self):
        self.clarification(self.upload_demo(), "histogram", "Values outside the bin edges 0 to 15,000: 1", bin_edges=[0, 5000, 15000])

    # Rejected requests (HTTP errors)

    def test_rejected_requests(self):
        dataset_id = self.upload_demo()
        cases = [
            ("unknown dataset", 404, str(uuid4()), "bar", {}),
            ("bad dataset id", 422, "bad", "bar", {}),
            ("weekly line", 422, dataset_id, "line", {"time_grain": "week"}),
            ("bar without a category", 422, dataset_id, "bar", {"category_column": None}),
            ("field from another chart", 422, dataset_id, "bar", {"date_column": "visit_date"}),
            ("decreasing bins", 422, dataset_id, "histogram", {"bin_edges": [0, 10000, 5000]}),
            ("one bin edge", 422, dataset_id, "histogram", {"bin_edges": [0]}),
            ("unknown field", 422, dataset_id, "bar", {"aggregation": "mean"}),
        ]
        for name, status, target, chart_type, changes in cases:
            with self.subTest(name):
                self.assertEqual(self.chart(target, chart_type, **changes).status_code, status)
        pie = {"task_id": "t", "dataset_id": dataset_id, "chart_type": "pie", "value_column": "amount_paid"}
        self.assertEqual(self.client.post("/agents/visualization", json=pie).status_code, 422)
        (self.uploads / f"{dataset_id}.csv").unlink()
        self.assertEqual(self.chart(dataset_id, "bar").status_code, 404)
        self.assertEqual(self.chart_files(), [])

    def test_chart_downloads_are_safe(self):
        self.assertEqual(self.client.get(f"/charts/{uuid4()}/png").status_code, 404)
        for path in ("/charts/not-a-uuid/png", f"/charts/{uuid4()}/svg",
                     "/charts/..%2F..%2Fzanyra/db", f"/charts/{uuid4()}/..%2F..%2Fapp"):
            with self.subTest(path):
                self.assertIn(self.client.get(path).status_code, (404, 422))


if __name__ == "__main__":
    unittest.main()
