"""Insight Agent (Week 7, Sunday) checks.

The facts below were written by hand from the demo file, not copied from
the code. No test calls the real AI provider: the provider is replaced by
a fake that returns a chosen answer.
"""
import json
import unittest
from unittest.mock import patch

import httpx

import test_agents
import test_backend
from test_agents import demo_with

from app.config import settings


FACTS = [
    "The analysis included 8 records. Total amount_paid: 60,000 NGN.",
    "The average amount_paid per record is 7,500 NGN (total divided by records, not per person).",
    "There are 3 service categories. The highest total is Glasses with 30,000 NGN (50% of the total, 2 records).",
    "The lowest total is Refraction with 7,000 NGN (11.7% of the total, 2 records).",
    "Monthly totals: 2026-09 25,000 NGN (4 records); 2026-10 35,000 NGN (4 records).",
    "From 2026-09 to 2026-10 the total rose by 10,000 NGN (40%), from 25,000 NGN to 35,000 NGN.",
    "The largest category change from 2026-09 to 2026-10 was in Glasses: up 6,000 NGN, from 12,000 NGN to 18,000 NGN (60% of the overall change).",
    "Other category changes: Consultation up 3,000 NGN (30% of the overall change); Refraction up 1,000 NGN (10% of the overall change).",
]

GOOD_ANSWER = {
    "headline": "Total amount_paid rose by 10,000 NGN (40%) from 2026-09 to 2026-10.",
    "insights": [
        {
            "text": "Glasses accounted for the largest part of the rise: up 6,000 NGN, 60% of the overall change.",
            "fact_ids": ["F6", "F7"],
        },
        {
            "text": "Glasses has the highest total, 30,000 NGN, and Refraction the lowest, 7,000 NGN.",
            "fact_ids": ["F3", "F4"],
        },
    ],
    "follow_up_questions": ["Do the records cover every day of each month?"],
}


def provider_reply(content):
    """A fake OpenRouter response whose message content is `content`."""
    if not isinstance(content, str):
        content = json.dumps(content)
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}}]},
        request=httpx.Request("POST", "https://openrouter.ai"),
    )


class InsightTests(unittest.TestCase):
    setUp = test_backend.BackendTests.setUp
    upload = test_backend.BackendTests.upload
    upload_demo = test_agents.AgentTests.upload_demo

    def insight(self, dataset_id, **changes):
        request = {
            "task_id": "insight_001",
            "dataset_id": dataset_id,
            "value_column": "amount_paid",
            "category_column": "service",
            "date_column": "visit_date",
            "currency": "NGN",
            **changes,
        }
        request = {key: value for key, value in request.items() if value is not None}
        return self.client.post("/agents/insight", json=request)

    def completed(self, dataset_id, **changes):
        response = self.insight(dataset_id, **changes)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["agent"], "insight_agent")
        self.assertEqual(body["status"], "completed", body["questions"])
        return body

    def with_ai(self, reply):
        """Turn the AI on with a fake provider. Returns the fake client."""
        self.stack.enter_context(patch.object(settings, "openrouter_api_key", "test-key"))
        self.stack.enter_context(patch.object(settings, "openrouter_model", "test/model"))
        provider = self.stack.enter_context(patch("app.llm.httpx.Client"))
        post = provider.return_value.__enter__.return_value.post
        if isinstance(reply, Exception):
            post.side_effect = reply
        else:
            post.return_value = provider_reply(reply)
        return post

    def fallback(self, reply, reason):
        post = self.with_ai(reply)
        body = self.completed(self.upload_demo())
        result = body["result"]
        self.assertEqual(result["mode"], "fallback")
        self.assertIn(reason, result["fallback_reason"])
        # The checked facts are still returned in full.
        self.assertEqual([fact["text"] for fact in result["facts"]], FACTS)
        self.assertEqual(result["headline"], FACTS[5])
        post.assert_called_once()
        return result

    # Without AI: the facts are the explanation.

    def test_facts_match_hand_calculation(self):
        body = self.completed(self.upload_demo())
        result = body["result"]
        self.assertEqual(result["mode"], "local")
        self.assertIsNone(result["model"])
        self.assertIn("not configured", result["notice"])
        self.assertEqual([fact["id"] for fact in result["facts"]], [f"F{n}" for n in range(1, 9)])
        self.assertEqual([fact["text"] for fact in result["facts"]], FACTS)
        # The change between the periods leads; every other fact follows.
        self.assertEqual(result["headline"], FACTS[5])
        self.assertEqual([item["fact_ids"] for item in result["insights"]], [["F1"], ["F2"], ["F3"], ["F4"], ["F5"], ["F7"], ["F8"]])
        self.assertIn("not why", result["follow_up_questions"][0])
        self.assertIn("Facts and warnings only", body["definitions"]["insight_evidence"])

    def test_change_by_category_from_analytics_agent(self):
        response = test_agents.AgentTests.analytics(self, self.upload_demo())
        changes = response.json()["result"]["category_changes"]
        self.assertEqual(
            [(item["category"], item["change"], item["share_of_change_percent"]) for item in changes],
            [("Glasses", 6000, 60.0), ("Consultation", 3000, 30.0), ("Refraction", 1000, 10.0)],
        )
        self.assertEqual((changes[1]["previous_total"], changes[1]["current_total"]), (10000, 13000))

    def test_new_category_and_fall(self):
        # Glasses is missing in September; Consultation falls.
        data = demo_with(b"V003,2026-09-03,Glasses,12000", b"V003,2026-09-03,Consultation,12000")
        texts = [fact["text"] for fact in self.completed(self.upload_demo(data))["result"]["facts"]]
        self.assertIn(
            "The largest category change from 2026-09 to 2026-10 was in Glasses: up 18,000 NGN, "
            "from 0 NGN to 18,000 NGN (180% of the overall change).",
            texts,
        )
        self.assertIn("Consultation down 9,000 NGN (-90% of the overall change)", texts[-1])

    def test_no_currency_no_category_no_dates(self):
        body = self.completed(self.upload_demo(), currency=None, category_column=None, date_column=None)
        result = body["result"]
        self.assertEqual([fact["text"] for fact in result["facts"]], [
            "The analysis included 8 records. Total amount_paid: 60,000.",
            "The average amount_paid per record is 7,500 (total divided by records, not per person).",
        ])
        self.assertEqual(result["headline"], result["facts"][0]["text"])
        self.assertEqual(result["follow_up_questions"], ["Which currency are these amounts in?"])
        self.assertIn("No currency was supplied", body["warnings"][0])

    def test_use_ai_false_never_calls_provider(self):
        post = self.with_ai(GOOD_ANSWER)
        result = self.completed(self.upload_demo(), use_ai=False)["result"]
        self.assertEqual(result["mode"], "local")
        self.assertIn("AI was not used", result["notice"])
        post.assert_not_called()

    # With AI: the model writes, code checks.

    def test_ai_answer_accepted_when_checks_pass(self):
        post = self.with_ai(GOOD_ANSWER)
        body = self.completed(self.upload_demo())
        result = body["result"]
        self.assertEqual(result["mode"], "ai")
        self.assertEqual(result["model"], "test/model")
        self.assertIsNone(result["fallback_reason"])
        self.assertEqual(result["headline"], GOOD_ANSWER["headline"])
        self.assertEqual(result["insights"], GOOD_ANSWER["insights"])
        self.assertEqual([fact["text"] for fact in result["facts"]], FACTS)

        # Only facts, warnings and context are sent: no rows, no file.
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["model"], "test/model")
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        evidence = json.loads(sent["messages"][1]["content"])
        self.assertEqual(set(evidence), {"facts", "warnings", "context"})
        self.assertEqual([fact["text"] for fact in evidence["facts"]], FACTS)
        self.assertNotIn("V001", sent["messages"][1]["content"])
        self.assertNotIn("visit_id", sent["messages"][1]["content"])
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_answer_in_code_fences_is_read(self):
        self.with_ai("```json\n" + json.dumps(GOOD_ANSWER) + "\n```")
        self.assertEqual(self.completed(self.upload_demo())["result"]["mode"], "ai")

    def test_invented_number_rejected(self):
        answer = dict(GOOD_ANSWER, headline="Total amount_paid rose by 10,000 NGN (42%).")
        self.fallback(answer, "not in the facts: 42")

    def test_rounded_number_rejected(self):
        answer = dict(GOOD_ANSWER, headline="Refraction is about 12% of the total.")
        self.fallback(answer, "not in the facts: 12")

    def test_cause_rejected(self):
        answer = dict(GOOD_ANSWER, headline="Total amount_paid rose 40%, mainly driven by repeat customers.")
        self.fallback(answer, "driven by")

    def test_cause_allowed_as_a_question(self):
        answer = dict(GOOD_ANSWER, follow_up_questions=["Was the rise due to more patients?"])
        self.with_ai(answer)
        self.assertEqual(self.completed(self.upload_demo())["result"]["mode"], "ai")

    def test_unknown_fact_id_rejected(self):
        answer = dict(GOOD_ANSWER, insights=[{"text": "Glasses is highest.", "fact_ids": ["F99"]}])
        self.fallback(answer, "do not exist")

    def test_wrong_shape_rejected(self):
        self.fallback({"headline": "Payments rose."}, "required JSON shape")

    def test_uncited_insight_rejected(self):
        answer = dict(GOOD_ANSWER, insights=[{"text": "Glasses is highest.", "fact_ids": []}])
        self.fallback(answer, "required JSON shape")

    def test_not_json_rejected(self):
        self.fallback("Payments rose by 40% in October.", "JSON")

    def test_provider_error_falls_back(self):
        error = httpx.HTTPStatusError(
            "boom",
            request=httpx.Request("POST", "https://openrouter.ai"),
            response=httpx.Response(402),
        )
        self.fallback(error, "request failed")

    def test_cut_off_answer_falls_back(self):
        # Reasoning models can use up the token limit before finishing.
        post = self.with_ai(GOOD_ANSWER)
        post.return_value = httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"headline": "Total'}, "finish_reason": "length"}]},
            request=httpx.Request("POST", "https://openrouter.ai"),
        )
        result = self.completed(self.upload_demo())["result"]
        self.assertEqual(result["mode"], "fallback")
        self.assertIn("cut off", result["fallback_reason"])
        self.assertEqual([fact["text"] for fact in result["facts"]], FACTS)

    def test_provider_timeout_falls_back(self):
        self.fallback(httpx.ReadTimeout("slow"), "request failed")

    def test_numbers_inside_labels_are_not_allowed_numbers(self):
        # A category name cannot smuggle in a number for the model to use.
        data = demo_with(b"Refraction,3000", b"Room 999,3000").replace(b"Refraction,4000", b"Room 999,4000")
        dataset_id = self.upload_demo(data)
        self.with_ai(dict(GOOD_ANSWER, headline="Room 999 has the lowest total, 7,000 NGN."))
        self.assertEqual(self.completed(dataset_id)["result"]["mode"], "ai")
        self.stack.enter_context(patch("app.llm.httpx.Client")).return_value.__enter__.return_value.post.return_value = (
            provider_reply(dict(GOOD_ANSWER, headline="Total amount_paid is 999 NGN."))
        )
        result = self.completed(dataset_id)["result"]
        self.assertEqual(result["mode"], "fallback")
        self.assertIn("999", result["fallback_reason"])

    def test_label_text_is_not_a_claimed_cause(self):
        data = demo_with(b"Refraction,3000", b"Paid because insured,3000").replace(b"Refraction,4000", b"Paid because insured,4000")
        dataset_id = self.upload_demo(data)
        self.with_ai(dict(GOOD_ANSWER, headline="Paid because insured has the lowest total, 7,000 NGN (1 record each month)."))
        self.assertEqual(self.completed(dataset_id)["result"]["mode"], "ai")

    # Questions and failures.

    def test_clarification_never_calls_provider(self):
        post = self.with_ai(GOOD_ANSWER)
        dataset_id = self.upload_demo(demo_with(b"Refraction,3000", b"Refraction,"))
        response = self.insight(dataset_id)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "needs_clarification")
        self.assertIsNone(body["result"])
        self.assertIn("Unknown amounts are never treated as 0", body["questions"][0])
        post.assert_not_called()

    def test_invalid_requests(self):
        dataset_id = self.upload_demo()
        self.assertEqual(self.insight(dataset_id, operation="forecast").status_code, 422)
        self.assertEqual(self.insight(dataset_id, time_grain="week").status_code, 422)
        self.assertEqual(self.insight("00000000-0000-4000-8000-000000000000").status_code, 404)
        self.assertEqual(self.insight("not-a-uuid").status_code, 422)

    def test_does_not_save_or_change_anything(self):
        dataset_id = self.upload_demo()
        before = (self.uploads / f"{dataset_id}.csv").read_bytes()
        self.completed(dataset_id)
        self.assertEqual((self.uploads / f"{dataset_id}.csv").read_bytes(), before)
        self.assertIsNone(self.client.get(f"/datasets/{dataset_id}").json()["result"])


if __name__ == "__main__":
    unittest.main()
