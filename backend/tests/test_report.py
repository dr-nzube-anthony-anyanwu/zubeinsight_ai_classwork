"""Report Agent (Week 8, Sunday) checks.

The key metrics below were written by hand from the demo file, not copied
from the code. No test calls the real AI provider: the provider is replaced
by a fake that returns a chosen answer.
"""
import json
import re
import unittest
from unittest.mock import patch

import httpx

import test_agents
import test_backend
import test_insight
from test_agents import DEMO, demo_with
from test_insight import FACTS, provider_reply

from app import report_agent, storage
from app.report_pdf import build_story, render_pdf


KPIS = [
    {"metric": "Records included", "value": "8 records"},
    {"metric": "Total amount_paid", "value": "60,000 NGN"},
    {"metric": "Average per record", "value": "7,500 NGN"},
    {"metric": "Categories (service)", "value": "3"},
    {"metric": "Highest category", "value": "Glasses: 30,000 NGN"},
    {"metric": "Lowest category", "value": "Refraction: 7,000 NGN"},
    {"metric": "Months with records", "value": "2026-09 to 2026-10 (2)"},
    {"metric": "Change 2026-09 to 2026-10", "value": "+10,000 NGN (+40%)"},
]

GOOD_NARRATIVE = {
    "report_title": "Clinic payments review: 60,000 NGN across 8 records",
    "executive_summary": (
        "Total amount_paid rose by 10,000 NGN (40%) from 2026-09 to 2026-10. "
        "Glasses accounted for 6,000 NGN of the rise, 60% of the overall change. "
        "First, confirm that the file covers every day of both months."
    ),
    "findings": [
        {"title": "The total rose 40%", "explanation": "From 25,000 NGN to 35,000 NGN.", "fact_ids": ["F6"]},
        {"title": "Glasses accounts for most of the change", "explanation": "Up 6,000 NGN, 60% of the overall change.", "fact_ids": ["F7"]},
        {"title": "Glasses is the largest service", "explanation": "30,000 NGN, 50% of the total.", "fact_ids": ["F3"]},
    ],
    "recommendations": [
        {"action": "Confirm that the file covers every day of 2026-09 and 2026-10.",
         "reason": "The months are only partly covered.", "priority": "High", "fact_ids": ["F5"]},
        {"action": "Review the Glasses records for 2026-10.",
         "reason": "Glasses is 60% of the overall change.", "priority": "Medium"},
    ],
    "conclusion": "Payments rose between the two months, and Glasses accounts for most of the change. Check coverage before acting.",
}

HEADINGS = [
    "Executive Summary", "Key Metrics", "Key Findings", "Charts", "Recommendations",
    "Data Quality Notes", "Conclusion", "How This Report Was Made",
]


def narrative(**changes):
    return {**GOOD_NARRATIVE, **changes}


def story_text(flowables) -> list:
    """Every piece of text in a ReportLab story, in order."""
    texts = []

    for item in flowables:
        if hasattr(item, "getPlainText"):
            texts.append(item.getPlainText())
        elif hasattr(item, "_content"):
            texts += story_text(item._content)
        elif hasattr(item, "_cellvalues"):
            for row in item._cellvalues:
                texts += story_text(row)

    return texts


def page_count(pdf: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b(?!s)", pdf))


class ReportTests(unittest.TestCase):
    setUp = test_backend.BackendTests.setUp
    upload = test_backend.BackendTests.upload
    upload_demo = test_agents.AgentTests.upload_demo
    with_ai = test_insight.InsightTests.with_ai

    def report(self, dataset_id, **changes):
        request = {
            "task_id": "report_001",
            "dataset_id": dataset_id,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "currency": "NGN",
            **changes,
        }
        request = {key: value for key, value in request.items() if value is not None}
        return self.client.post("/agents/report", json=request)

    def completed(self, dataset_id, **changes):
        """Run the agent; also keep the dict that was turned into the PDF."""
        built = []

        def capture(report):
            built.append(report)
            return render_pdf(report)

        with patch.object(report_agent, "render_pdf", side_effect=capture):
            response = self.report(dataset_id, **changes)

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["agent"], "report_agent")
        self.assertEqual(body["status"], "completed", body["questions"])
        self.pdf_text = story_text(build_story(built[0]))
        return body

    def download(self, result) -> bytes:
        artifact = result["artifacts"][0]
        response = self.client.get(artifact["download_url"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertEqual(len(response.content), artifact["size_bytes"])
        return response.content

    def answers(self, *replies):
        """AI on; the fake provider gives these answers in order."""
        post = self.with_ai(GOOD_NARRATIVE)
        post.return_value = None
        post.side_effect = [
            reply if isinstance(reply, Exception) else provider_reply(reply)
            for reply in replies
        ]
        return post

    def fallback(self, reply, reason, calls=2):
        post = self.answers(reply, reply)
        result = self.completed(self.upload_demo())["result"]
        self.assertEqual(result["mode"], "fallback")
        self.assertIn(reason, result["fallback_reason"])
        self.assertEqual(result["model_calls"], calls)
        self.assertEqual(post.call_count, calls)
        # The code-written narrative is used, and the PDF says why.
        self.assertEqual(result["title"], "Analytics report: amount_paid by service and month")
        self.assertIn(reason, result["data_quality_notes"][-1])
        self.assertIn("Written by code (the AI narrative was rejected)", " ".join(self.pdf_text))
        self.download(result)
        return result

    # Without AI: code writes every word.

    def test_local_report_matches_hand_calculation(self):
        body = self.completed(self.upload_demo())
        result = body["result"]
        self.assertEqual(result["mode"], "local")
        self.assertIn("not configured", result["notice"])
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["kpis"], KPIS)
        self.assertEqual([fact["text"] for fact in result["facts"]], FACTS)
        self.assertEqual([item["fact_ids"] for item in result["findings"]], [["F6"], ["F7"], ["F3"], ["F4"], ["F1"]])
        self.assertEqual(result["findings"][1]["evidence"], [{"id": "F7", "text": FACTS[6]}])
        self.assertEqual([item["priority"] for item in result["recommendations"]], ["High", "High", "Low"])
        self.assertEqual(result["recommendations"][0]["action"], "Find out what changed in Glasses between 2026-09 and 2026-10.")
        self.assertTrue(result["executive_summary"].startswith(FACTS[5]))
        self.assertEqual(result["data_quality_notes"][0], "No missing values or duplicate rows were found in the file.")
        self.assertIn("Period totals cover only the supplied records", result["data_quality_notes"][1])
        self.assertEqual([chart["chart_type"] for chart in result["charts"]], ["bar", "line"])

        for chart in result["charts"]:
            self.assertTrue(self.client.get(chart["download_url"]).content.startswith(b"\x89PNG"))

        self.assertGreaterEqual(page_count(self.download(result)), 4)
        self.assertIn("No data rows", body["definitions"]["report_evidence"])

    def test_pdf_has_every_section_in_order(self):
        self.completed(self.upload_demo())
        positions = [self.pdf_text.index(heading) for heading in HEADINGS]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Written by code (no AI)", " ".join(self.pdf_text))
        self.assertIn(f"Evidence F6: {FACTS[5]}", self.pdf_text)
        self.assertIn("+10,000 NGN (+40%)", self.pdf_text)
        self.assertIn("[High] Find out what changed in Glasses between 2026-09 and 2026-10.", self.pdf_text)

    def test_hand_written_report_builds_without_ai(self):
        # Week 8 checkpoint: prove the layout before connecting the model.
        pdf = render_pdf({
            "title": "Test report: R&D < 10%",
            "dataset_name": "<script>alert(1)</script>.csv",
            "generated_at": "08 November 2026, 20:00",
            "narrative_label": "Hand-written",
            "notice": "A layout test.",
            "executive_summary": "Sales of R&D kits < 10% & falling. Amounts in ₦.",
            "kpis": [{"metric": "Total", "value": "12,400,000 ₦"}],
            "findings": [{"title": "A & B", "explanation": "x < y", "evidence": [{"id": "F1", "text": "1 < 2 & 3 > 2"}]}],
            "charts": [],
            "recommendations": [{"action": "Act <now>", "reason": "R&D", "priority": "Low"}],
            "data_quality_notes": [],
            "conclusion": "Done.",
            "method": ["Hand-written."],
        })
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertEqual(page_count(pdf), 2)

    def test_use_ai_false_never_calls_provider(self):
        post = self.with_ai(GOOD_NARRATIVE)
        result = self.completed(self.upload_demo(), use_ai=False)["result"]
        self.assertEqual(result["mode"], "local")
        self.assertIn("AI was not used", result["notice"])
        post.assert_not_called()

    # With AI: the model writes, code checks, one retry, code is the safety net.

    def test_ai_narrative_accepted_when_checks_pass(self):
        post = self.answers(GOOD_NARRATIVE)
        result = self.completed(self.upload_demo())["result"]
        self.assertEqual(result["mode"], "ai")
        self.assertEqual((result["model"], result["model_calls"]), ("test/model", 1))
        self.assertIsNone(result["fallback_reason"])
        self.assertEqual(result["title"], GOOD_NARRATIVE["report_title"])
        self.assertEqual(result["recommendations"][1]["fact_ids"], [])
        self.assertEqual(result["findings"][0]["evidence"], [{"id": "F6", "text": FACTS[5]}])
        # Numbers in the table come from code, whatever the model wrote.
        self.assertEqual(result["kpis"], KPIS)
        self.assertIn("AI-written, checked against the facts", " ".join(self.pdf_text))

        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["max_tokens"], report_agent.REPORT_MAX_TOKENS)
        evidence = json.loads(sent["messages"][1]["content"])
        self.assertEqual(set(evidence), {"facts", "data_quality_notes", "context"})
        self.assertEqual([fact["text"] for fact in evidence["facts"]], FACTS)
        self.assertNotIn("V001", sent["messages"][1]["content"])
        self.assertNotIn("visit_id", sent["messages"][1]["content"])
        self.download(result)

    def test_invented_number_retried_once_then_accepted(self):
        bad = narrative(executive_summary="Total amount_paid rose by 42% from 2026-09 to 2026-10.")
        post = self.answers(bad, GOOD_NARRATIVE)
        result = self.completed(self.upload_demo())["result"]
        self.assertEqual(result["mode"], "ai")
        self.assertEqual(result["model_calls"], 2)
        retry = json.loads(post.call_args_list[1].kwargs["json"]["messages"][1]["content"])
        self.assertIn("not in the facts or notes: 42", retry["previous_answer_problem"])
        self.assertIn("first draft was rejected", result["data_quality_notes"][-1])
        self.assertIn("42", result["data_quality_notes"][-1])

    def test_invented_number_twice_falls_back(self):
        self.fallback(narrative(conclusion="Payments may reach 50,000 NGN next month."), "not in the facts or notes: 50,000")

    def test_rounded_number_rejected(self):
        bad = narrative(findings=GOOD_NARRATIVE["findings"][:2] + [
            {"title": "Refraction is small", "explanation": "About 12% of the total.", "fact_ids": ["F4"]},
        ])
        self.fallback(bad, "not in the facts or notes: 12")

    def test_cause_word_anywhere_rejected(self):
        recommendations = [
            dict(GOOD_NARRATIVE["recommendations"][0], reason="Glasses grew because of a promotion."),
            GOOD_NARRATIVE["recommendations"][1],
        ]
        self.fallback(narrative(recommendations=recommendations), "because")

    def test_unknown_priority_rejected(self):
        recommendations = [dict(GOOD_NARRATIVE["recommendations"][0], priority="Urgent"), GOOD_NARRATIVE["recommendations"][1]]
        self.fallback(narrative(recommendations=recommendations), "required JSON shape")

    def test_too_few_findings_rejected(self):
        self.fallback(narrative(findings=GOOD_NARRATIVE["findings"][:2]), "at least 3 are required")

    def test_one_recommendation_rejected(self):
        self.fallback(narrative(recommendations=GOOD_NARRATIVE["recommendations"][:1]), "required JSON shape")

    def test_unknown_fact_id_rejected(self):
        recommendations = [dict(GOOD_NARRATIVE["recommendations"][0], fact_ids=["F99"]), GOOD_NARRATIVE["recommendations"][1]]
        self.fallback(narrative(recommendations=recommendations), "do not exist")

    def test_long_summary_rejected(self):
        self.fallback(narrative(executive_summary="Up. " * 121), "121 words")

    def test_not_json_falls_back_without_retry(self):
        # A provider or format error is not a checked draft: no retry.
        self.fallback("Here is your report: payments rose by 40%.", "JSON", calls=1)

    def test_provider_error_falls_back_without_retry(self):
        error = httpx.HTTPStatusError(
            "boom",
            request=httpx.Request("POST", "https://openrouter.ai"),
            response=httpx.Response(402),
        )
        post = self.answers(error)
        result = self.completed(self.upload_demo())["result"]
        self.assertEqual(result["mode"], "fallback")
        self.assertIn("request failed", result["fallback_reason"])
        self.assertEqual(post.call_count, 1)
        self.download(result)

    # Awkward data.

    def test_markup_in_data_and_model_text_is_printed_as_text(self):
        data = demo_with(b"Refraction,3000", b"R&D <Lab>,3000").replace(b"Refraction,4000", b"R&D <Lab>,4000")
        dataset_id = self.upload_demo(data)
        findings = GOOD_NARRATIVE["findings"][:2] + [
            {"title": "R&D <Lab> is smallest", "explanation": "R&D <Lab> has 7,000 NGN & 2 records.", "fact_ids": ["F4"]},
        ]
        self.answers(narrative(findings=findings))
        result = self.completed(dataset_id)["result"]
        self.assertEqual(result["mode"], "ai")
        self.assertIn("R&D <Lab> has 7,000 NGN & 2 records.", self.pdf_text)
        self.assertIn("Lowest category", self.pdf_text)
        self.assertIn("R&D <Lab>: 7,000 NGN", self.pdf_text)
        self.download(result)

    def test_naira_sign_currency(self):
        result = self.completed(self.upload_demo(), currency="₦")["result"]
        self.assertEqual(result["kpis"][1], {"metric": "Total amount_paid", "value": "60,000 ₦"})
        self.download(result)

    def test_numbers_in_the_filename_are_not_claims(self):
        response = self.upload(DEMO, "clinic_2025_v8.csv")
        dataset_id = response.json()["dataset_id"]
        self.answers(narrative(report_title="Payments in clinic_2025_v8.csv"))
        self.assertEqual(self.completed(dataset_id)["result"]["mode"], "ai")

    def test_no_category_no_dates(self):
        dataset_id = self.upload_demo()
        result = self.completed(dataset_id, category_column=None, date_column=None, currency=None)["result"]
        self.assertEqual(result["kpis"], [
            {"metric": "Records included", "value": "8 records"},
            {"metric": "Total amount_paid", "value": "60,000"},
            {"metric": "Average per record", "value": "7,500"},
        ])
        self.assertEqual([item["fact_ids"] for item in result["findings"]], [["F1"], ["F2"]])
        self.assertEqual(result["charts"], [])
        self.assertNotIn("Charts", self.pdf_text)
        self.assertEqual(
            [item["action"] for item in result["recommendations"]],
            ["Record the currency of the amounts.", "Check these totals with the person who owns the data before acting on them."],
        )
        self.assertIn("No currency was supplied", " ".join(result["data_quality_notes"]))

        # With only two facts, two findings are enough.
        self.answers(narrative(
            report_title="Payments overview",
            executive_summary="The 8 records total 60,000, an average of 7,500 per record.",
            findings=[
                {"title": "Total", "explanation": "60,000 in total.", "fact_ids": ["F1"]},
                {"title": "Average", "explanation": "7,500 per record.", "fact_ids": ["F2"]},
            ],
            recommendations=[
                {"action": "Record the currency.", "reason": "None was given.", "priority": "Medium"},
                {"action": "Check the totals with the data owner.", "reason": "The file may be incomplete.", "priority": "Low"},
            ],
            conclusion="The file totals 60,000 across 8 records.",
        ))
        result = self.completed(dataset_id, category_column=None, date_column=None, currency=None)["result"]
        self.assertEqual(result["mode"], "ai")

    def test_duplicates_and_quality_notes(self):
        dataset_id = self.upload_demo(DEMO + b"V008,2026-10-04,Consultation,7000\n")
        response = self.report(dataset_id)
        self.assertEqual(response.json()["status"], "needs_clarification")

        result = self.completed(dataset_id, remove_duplicates=True)["result"]
        self.assertEqual(result["kpis"][0], {"metric": "Records included", "value": "8 records (of 9 rows in the file)"})
        self.assertEqual(result["data_quality_notes"][0], "Fully identical duplicate rows: 1, removed before the analysis.")
        self.assertIn("Fix missing values and duplicate rows where the data is recorded.", [item["action"] for item in result["recommendations"]])

    # Questions and failures.

    def test_clarification_makes_no_pdf_and_never_calls_provider(self):
        post = self.with_ai(GOOD_NARRATIVE)
        dataset_id = self.upload_demo(demo_with(b"Refraction,3000", b"Refraction,"))
        response = self.report(dataset_id)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "needs_clarification")
        self.assertIsNone(body["result"])
        self.assertIn("Unknown amounts are never treated as 0", body["questions"][0])
        post.assert_not_called()
        self.assertEqual(list(storage.REPORT_DIR.glob("*")), [])

    def test_invalid_requests(self):
        dataset_id = self.upload_demo()
        self.assertEqual(self.report(dataset_id, operation="overview").status_code, 422)
        self.assertEqual(self.report(dataset_id, time_grain="week").status_code, 422)
        self.assertEqual(self.report("00000000-0000-4000-8000-000000000000").status_code, 404)
        self.assertEqual(self.report("not-a-uuid").status_code, 422)
        self.assertEqual(self.client.get("/agents/report/00000000-0000-4000-8000-000000000000/pdf").status_code, 404)
        self.assertEqual(self.client.get("/agents/report/..%2F..%2Fsecret/pdf").status_code, 404)
        self.assertEqual(self.client.get("/agents/report/not-a-uuid/pdf").status_code, 422)

    def test_each_report_is_a_new_file_and_nothing_else_changes(self):
        dataset_id = self.upload_demo()
        before = (self.uploads / f"{dataset_id}.csv").read_bytes()
        first = self.completed(dataset_id)["result"]["report_id"]
        second = self.completed(dataset_id)["result"]["report_id"]
        self.assertNotEqual(first, second)
        self.assertEqual(len(list(storage.REPORT_DIR.glob("*.pdf"))), 2)
        self.assertEqual((self.uploads / f"{dataset_id}.csv").read_bytes(), before)
        self.assertIsNone(self.client.get(f"/datasets/{dataset_id}").json()["result"])
        # The old /analyze report is untouched: it still needs an analysis.
        self.assertEqual(self.client.get(f"/reports/{dataset_id}").status_code, 400)


if __name__ == "__main__":
    unittest.main()
