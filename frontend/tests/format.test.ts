// Run with: npm test   (Node's built-in test runner; no extra packages)
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  NOT_AVAILABLE,
  artifactHref,
  checkUploadFile,
  describeHttpError,
  formatAmount,
  formatChange,
  formatNumber,
  formatPercent,
  unreachableMessage,
} from "../src/lib/format.ts";

test("classroom fixture values are formatted, not changed", () => {
  assert.equal(formatNumber(8), "8");
  assert.equal(formatAmount(60000, "NGN"), "₦60,000");
  assert.equal(formatAmount(7500, "NGN"), "₦7,500");
  assert.equal(formatAmount(23000, "₦"), "₦23,000");
  assert.equal(formatChange(10000, "NGN"), "+₦10,000");
  assert.equal(formatPercent(40), "+40%");
});

test("zero is a real result; missing values are 'Not available'", () => {
  assert.equal(formatNumber(0), "0");
  assert.equal(formatAmount(0, "NGN"), "₦0");
  assert.equal(formatNumber(null), NOT_AVAILABLE);
  assert.equal(formatNumber(undefined), NOT_AVAILABLE);
  assert.equal(formatNumber(Number.NaN), NOT_AVAILABLE);
  assert.equal(formatAmount(null, "NGN"), NOT_AVAILABLE);
  assert.equal(formatPercent(null), NOT_AVAILABLE);
});

test("other currencies keep their code; no currency shows the plain number", () => {
  assert.equal(formatAmount(1234.5, "USD"), "1,234.5 USD");
  assert.equal(formatAmount(1234.5, null), "1,234.5");
  assert.equal(formatAmount(-500, "NGN"), "-₦500");
  assert.equal(formatChange(-500, "NGN"), "-₦500");
});

test("backend errors become one readable sentence", () => {
  assert.equal(describeHttpError(404, { detail: "Dataset not found." }), "Dataset not found.");
  assert.equal(
    describeHttpError(422, { detail: [{ loc: ["body", "x"], msg: "Extra inputs are not permitted" }] }),
    "The backend rejected the request (422). x: Extra inputs are not permitted",
  );
  assert.match(describeHttpError(500, null), /backend terminal/);
});

test("upload checks mirror the backend's rules", () => {
  assert.equal(checkUploadFile(null), "Choose a file first.");
  assert.equal(checkUploadFile({ name: "notes.txt", size: 10 }), "Only .csv and .xlsx files are supported.");
  assert.equal(checkUploadFile({ name: "empty.csv", size: 0 }), "This file is empty.");
  assert.equal(checkUploadFile({ name: "big.xlsx", size: 6 * 1024 * 1024 }), "The file must be 5 MB or smaller.");
  assert.equal(checkUploadFile({ name: "Clinic.CSV", size: 300 }), null);
});

test("only backend paths become links, never file paths or other sites", () => {
  const base = "http://127.0.0.1:8041/";
  assert.equal(artifactHref(base, "/charts/abc/png"), "http://127.0.0.1:8041/charts/abc/png");
  assert.equal(artifactHref(base, "outputs/chart.png"), null);
  assert.equal(artifactHref(base, "D:\\storage\\charts\\x.png"), null);
  assert.equal(artifactHref(base, "//evil.example/x.pdf"), null);
  assert.equal(artifactHref(base, null), null);
});

// ---- Week 10 -------------------------------------------------------------

import { formatDateTime, signedStorageHref, statusText } from "../src/lib/format.ts";

test("saved times are shown in the classroom time zone (WAT)", () => {
  // 19:15 UTC is 20:15 in Lagos (UTC+1, no daylight saving).
  assert.equal(formatDateTime("2026-11-15T19:15:00+00:00"), "15 Nov 2026, 20:15 WAT");
  assert.equal(formatDateTime("2026-11-15T23:30:00Z"), "16 Nov 2026, 00:30 WAT");
  assert.equal(formatDateTime(null), NOT_AVAILABLE);
  assert.equal(formatDateTime("not a date"), NOT_AVAILABLE);
});

test("only signed links to OUR Supabase storage are used", () => {
  const supabase = "https://abcd.supabase.co";
  const good = "https://abcd.supabase.co/storage/v1/object/sign/artifacts/u/p/a/charts/c.png?token=x";
  assert.equal(signedStorageHref(supabase, good), good);
  assert.equal(signedStorageHref(`${supabase}/`, good), good);
  assert.equal(signedStorageHref(supabase, "https://evil.example/storage/v1/object/sign/x"), null);
  assert.equal(signedStorageHref(supabase, "https://abcd.supabase.co.evil.example/storage/v1/object/sign/x"), null);
  assert.equal(signedStorageHref(supabase, "https://abcd.supabase.co/rest/v1/projects"), null);
  assert.equal(signedStorageHref(supabase, null), null);
  assert.equal(signedStorageHref("", good), null);
});

test("saved statuses are shown in words", () => {
  assert.equal(statusText("completed"), "Completed");
  assert.equal(statusText("needs_clarification"), "Needs a decision");
  assert.equal(statusText("ready"), "Ready");
  assert.equal(statusText("failed"), "Failed");
});

test("unreachable backend: laptop advice locally, wake-up advice on the internet", () => {
  assert.match(unreachableMessage("http://127.0.0.1:8041"), /start-backend\.ps1/);
  assert.match(unreachableMessage("http://localhost:8041"), /start-backend\.ps1/);
  const online = unreachableMessage("https://zanyra-mini-api.onrender.com");
  assert.match(online, /wait one minute/);
  assert.doesNotMatch(online, /start-backend/);
});
