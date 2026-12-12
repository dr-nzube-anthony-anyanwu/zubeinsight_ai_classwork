// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  CLASSROOM_SETTINGS,
  checkSettings,
  deliveryAction,
  describeDelivery,
  describeRunStatus,
  formatAmountShort,
  runSteps,
  timeFromNow,
} from "../src/lib/automation.ts";

test("run and delivery statuses have words, and unknown ones still show", () => {
  assert.equal(describeRunStatus("no_data").label, "No data for this period");
  assert.equal(describeRunStatus("something_new").label, "something_new");
  assert.equal(describeDelivery("uncertain").label, "May have arrived");
});

test("the deliver button: retry is safe, 'may have arrived' needs a decision", () => {
  assert.equal(deliveryAction({ status: "succeeded", delivery_status: "failed" }), "retry");
  assert.equal(deliveryAction({ status: "succeeded", delivery_status: "uncertain" }), "send_again");
  assert.equal(deliveryAction({ status: "succeeded", delivery_status: "sent" }), null);
  assert.equal(deliveryAction({ status: "running", delivery_status: "failed" }), null);
  assert.equal(deliveryAction({ status: "skipped", delivery_status: "not_needed" }), null);
});

test("progress steps follow the saved stage", () => {
  const states = (status: string, stage: string) =>
    runSteps({ status: status as never, stage }).map((step) => step.state).join(",");
  assert.equal(states("running", "analyse"), "done,current,todo,todo");
  assert.equal(states("failed", "retrieve"), "failed,skipped,skipped,skipped");
  assert.equal(states("succeeded", "done"), "done,done,done,done");
  assert.equal(states("no_data", "done"), "done,skipped,skipped,done");
  assert.equal(states("queued", "queued"), "todo,todo,todo,todo");
});

test("settings checks", () => {
  assert.equal(checkSettings(CLASSROOM_SETTINGS), null);
  assert.match(checkSettings({ ...CLASSROOM_SETTINGS, local_time: "9am" }) ?? "", /24-hour/);
  assert.match(checkSettings({ ...CLASSROOM_SETTINGS, report_period: "previous_day", date_column: null }) ?? "", /date column/);
  assert.match(checkSettings({ ...CLASSROOM_SETTINGS, report_period: "specific_day" }) ?? "", /day to analyse/);
});

test("a time a few minutes ahead, in Lagos time", () => {
  const now = Date.parse("2026-11-28T19:20:00Z");   // 20:20 in Lagos (UTC+1)
  assert.equal(timeFromNow(4, "Africa/Lagos", now), "20:24");
  assert.equal(timeFromNow(45, "Africa/Lagos", now), "21:05");
  assert.equal(timeFromNow(4, "UTC", now), "19:24");
});

test("amounts", () => {
  assert.equal(formatAmountShort(60000, "NGN"), "NGN 60,000");
  assert.equal(formatAmountShort(8125, null), "8,125");
  assert.equal(formatAmountShort(undefined, "NGN"), "—");
});
