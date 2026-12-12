// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";

import { describeEvent, eventLink, formatCountdown, linkMessage, secondsLeft } from "../src/lib/telegram.ts";

test("activity lines have a label, and unknown kinds still show", () => {
  assert.equal(describeEvent("report_sent").label, "PDF sent to Telegram");
  assert.equal(describeEvent("report_send_unknown").tone, "warn");
  assert.equal(describeEvent("something_new").label, "something_new");
});

test("activity links open the saved record", () => {
  assert.deepEqual(eventLink({ analysis_id: "a 1", dataset_id: "d", report_id: "r" }),
    { href: "/analyses/a%201", label: "Open analysis" });
  assert.deepEqual(eventLink({ analysis_id: null, dataset_id: "d1", report_id: null }),
    { href: "/dashboard?dataset=d1", label: "Open dataset" });
  assert.equal(eventLink({ analysis_id: null, dataset_id: null, report_id: null }), null);
});

test("linking code helpers", () => {
  assert.equal(linkMessage("ZM-ABCD-EFGH"), "link ZM-ABCD-EFGH");
  const now = Date.parse("2026-11-21T20:00:00Z");
  assert.equal(secondsLeft("2026-11-21T20:10:00Z", now), 600);
  assert.equal(secondsLeft("2026-11-21T19:00:00Z", now), 0);
  assert.equal(secondsLeft("not a date", now), 0);
  assert.equal(formatCountdown(600), "10:00");
  assert.equal(formatCountdown(65), "1:05");
});
