// Week 12: small, pure helpers for the Automation page (tested in
// tests/automation.test.ts). Nothing here talks to the backend.
import type { AutomationRun, DeliveryStatus, ReportPeriod, RunStatus, ScheduleSettings } from "../types/memory.ts";

type Tone = "neutral" | "good" | "warn" | "bad";

export const RUN_STATUS: Record<RunStatus, { label: string; icon: string; tone: Tone }> = {
  queued: { label: "Waiting to start", icon: "⏳", tone: "neutral" },
  running: { label: "Running", icon: "⚙️", tone: "neutral" },
  succeeded: { label: "Succeeded", icon: "✅", tone: "good" },
  no_data: { label: "No data for this period", icon: "📭", tone: "warn" },
  failed: { label: "Failed", icon: "❌", tone: "bad" },
  skipped: { label: "Skipped (missed)", icon: "⏭️", tone: "warn" },
};

export const DELIVERY_STATUS: Record<DeliveryStatus, { label: string; tone: Tone }> = {
  pending: { label: "Not sent yet", tone: "neutral" },
  sending: { label: "Sending…", tone: "neutral" },
  sent: { label: "Sent to Telegram", tone: "good" },
  failed: { label: "Not sent", tone: "bad" },
  uncertain: { label: "May have arrived", tone: "warn" },
  not_needed: { label: "Nothing to send", tone: "neutral" },
};

export const PERIOD_LABELS: Record<ReportPeriod, string> = {
  full_dataset: "Full dataset (every row in the file)",
  previous_day: "Previous local calendar day",
  specific_day: "One chosen day",
};

// The classroom file sample_data/clinic_daily_visits.csv, mapped to the
// pipeline's settings. Its columns: visit_id, visit_date, service, amount_ngn.
export const CLASSROOM_SETTINGS: ScheduleSettings = {
  name: "Demo Clinic Daily Analytics",
  local_time: "09:00",
  time_zone: "Africa/Lagos",
  report_period: "full_dataset",
  period_date: null,
  value_column: "amount_ngn",
  category_column: "service",
  date_column: "visit_date",
  currency: "NGN",
  remove_duplicates: null,
  use_ai: false,
};

export function describeRunStatus(status: string) {
  return RUN_STATUS[status as RunStatus] ?? { label: status, icon: "•", tone: "neutral" as Tone };
}

export function describeDelivery(status: string) {
  return DELIVERY_STATUS[status as DeliveryStatus] ?? { label: status, tone: "neutral" as Tone };
}

export function isFinished(run: Pick<AutomationRun, "status">): boolean {
  return ["succeeded", "no_data", "failed", "skipped"].includes(run.status);
}

// What the "deliver" button should offer for a finished run.
//   retry      something failed and nothing can have arrived: safe to send
//   send_again it MAY have arrived: only after the person checks Telegram
export function deliveryAction(run: Pick<AutomationRun, "status" | "delivery_status">): "retry" | "send_again" | null {
  if (!["succeeded", "no_data", "failed"].includes(run.status)) return null;
  if (run.delivery_status === "failed" || run.delivery_status === "pending") return "retry";
  if (run.delivery_status === "uncertain") return "send_again";
  return null;
}

const STEPS = [
  { key: "retrieve", label: "Fetch from Google Drive" },
  { key: "analyse", label: "Analyse" },
  { key: "report", label: "Make the PDF" },
  { key: "notify", label: "Send to Telegram" },
] as const;

export type StepState = "done" | "current" | "todo" | "failed" | "skipped";

// The four steps with where this run is, for the progress list.
export function runSteps(run: Pick<AutomationRun, "status" | "stage">): { label: string; state: StepState }[] {
  const index = STEPS.findIndex((step) => step.key === run.stage);
  return STEPS.map((step, position) => {
    let state: StepState;
    if (run.status === "succeeded") state = "done";
    else if (run.status === "no_data") state = position === 0 ? "done" : position === 3 ? "done" : "skipped";
    else if (run.status === "skipped") state = "skipped";
    else if (index < 0) state = "todo";
    else if (position < index) state = "done";
    else if (position === index) state = run.status === "failed" ? "failed" : "current";
    else state = run.status === "failed" ? "skipped" : "todo";
    return { label: step.label, state };
  });
}

// Checks the browser can make before sending (the backend checks again).
export function checkSettings(settings: ScheduleSettings): string | null {
  if (!settings.name.trim()) return "Give the schedule a name.";
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(settings.local_time)) return "Use a 24-hour time such as 09:00.";
  if (!settings.value_column.trim()) return "Choose the value column (for the classroom file: amount_ngn).";
  if (settings.report_period !== "full_dataset" && !settings.date_column?.trim()) {
    return "A day-by-day period needs the date column (for the classroom file: visit_date).";
  }
  if (settings.report_period === "specific_day" && !settings.period_date) return "Choose the day to analyse.";
  return null;
}

// "HH:MM" a few minutes from now in a time zone: for testing the clock
// without waiting until tomorrow morning.
export function timeFromNow(minutes: number, timeZone: string, now: number = Date.now()): string {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(now + minutes * 60_000));
  const hour = parts.find((part) => part.type === "hour")?.value ?? "00";
  const minute = parts.find((part) => part.type === "minute")?.value ?? "00";
  return `${hour}:${minute}`;
}

export function formatAmountShort(value: number | undefined, currency: string | null | undefined): string {
  if (value === undefined || value === null) return "—";
  const text = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 }).format(value);
  return currency ? `${currency} ${text}` : text;
}
