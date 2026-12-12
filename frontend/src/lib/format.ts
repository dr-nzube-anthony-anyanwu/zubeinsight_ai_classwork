// Display helpers. They FORMAT numbers the backend calculated; they never
// calculate business metrics. Kept free of imports so `npm test` can run them
// directly with Node's built-in test runner.

export const NOT_AVAILABLE = "Not available";

function isUsableNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

// 60000 -> "60,000"; 7500.5 -> "7,500.5". null/undefined/NaN -> "Not available".
// Zero is a real result and is shown as "0", never as "Not available".
export function formatNumber(value: number | null | undefined): string {
  if (!isUsableNumber(value)) return NOT_AVAILABLE;
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

// Only the naira is shown as a symbol, and only when the person said the
// currency is NGN (or typed ₦). Any other currency is shown as its code.
// No currency -> the plain number (the backend warns that units are unknown).
export function formatAmount(
  value: number | null | undefined,
  currency: string | null | undefined,
): string {
  if (!isUsableNumber(value)) return NOT_AVAILABLE;
  const number = formatNumber(Math.abs(value));
  const sign = value < 0 ? "-" : "";
  const code = currency?.trim();
  if (!code) return `${sign}${number}`;
  if (code.toUpperCase() === "NGN" || code === "₦") return `${sign}₦${number}`;
  return `${sign}${number} ${code}`;
}

// +10000 -> "+₦10,000"; adds an explicit + for increases.
export function formatChange(
  value: number | null | undefined,
  currency: string | null | undefined,
): string {
  if (!isUsableNumber(value)) return NOT_AVAILABLE;
  const text = formatAmount(value, currency);
  return value > 0 ? `+${text}` : text;
}

export function formatPercent(value: number | null | undefined): string {
  if (!isUsableNumber(value)) return NOT_AVAILABLE;
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatNumber(value)}%`;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!isUsableNumber(bytes)) return NOT_AVAILABLE;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Turns a FastAPI error body into one sentence a beginner can act on.
//   {"detail": "Dataset not found."}                       -> that text
//   {"detail": [{"loc": ["body","x"], "msg": "Extra ..."}]} -> "x: Extra ..."
export function describeHttpError(status: number, body: unknown): string {
  const detail =
    body && typeof body === "object" && "detail" in body
      ? (body as { detail: unknown }).detail
      : undefined;

  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }

  if (Array.isArray(detail) && detail.length) {
    const parts = detail.map((item) => {
      const entry = item as { loc?: unknown[]; msg?: string };
      const field = Array.isArray(entry.loc)
        ? entry.loc.filter((part) => part !== "body").join(".")
        : "";
      return field ? `${field}: ${entry.msg ?? "invalid"}` : entry.msg ?? "invalid";
    });
    return `The backend rejected the request (${status}). ${parts.join("; ")}`;
  }

  if (status === 404) return "Not found on the backend (404).";
  if (status >= 500) return `The backend failed (${status}). Check the backend terminal for the error.`;
  return `The backend returned an error (${status}).`;
}

// Client-side checks that mirror the backend's upload rules (backend/app/main.py
// and config.py). They catch mistakes early; the backend still validates.
export const ACCEPTED_EXTENSIONS = [".csv", ".xlsx"];
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

export function checkUploadFile(
  file: { name: string; size: number } | null | undefined,
): string | null {
  if (!file) return "Choose a file first.";
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return "Only .csv and .xlsx files are supported.";
  }
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "The file must be 5 MB or smaller.";
  return null;
}

// Only paths the backend gave us (starting with "/") become links, so a
// backend filesystem path or another site's address can never be used.
export function artifactHref(baseUrl: string, downloadUrl: string | null | undefined): string | null {
  if (!downloadUrl || !downloadUrl.startsWith("/") || downloadUrl.startsWith("//")) {
    return null;
  }
  return `${baseUrl.replace(/\/+$/, "")}${downloadUrl}`;
}

// Week 10: a short-lived link to a PRIVATE file is accepted only if it points
// at our own Supabase project's storage, never at any other site.
export function signedStorageHref(supabaseUrl: string, signedUrl: string | null | undefined): string | null {
  if (!supabaseUrl || !signedUrl) return null;
  const prefix = `${supabaseUrl.replace(/\/+$/, "")}/storage/v1/object/sign/`;
  return signedUrl.startsWith(prefix) ? signedUrl : null;
}

// Saved times are stored in UTC and always shown in the classroom's time zone,
// so everyone sees the same clock: "15 Nov 2026, 20:15 WAT".
export const CLASSROOM_TIME_ZONE = "Africa/Lagos";

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return NOT_AVAILABLE;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return NOT_AVAILABLE;
  const text = new Intl.DateTimeFormat("en-GB", {
    timeZone: CLASSROOM_TIME_ZONE,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
  return `${text} WAT`;
}

// What each saved status means, in words a beginner can act on.
export const STATUS_TEXT: Record<string, string> = {
  running: "Running",
  completed: "Completed",
  needs_clarification: "Needs a decision",
  failed: "Failed",
  generating: "Generating",
  ready: "Ready",
};

export function statusText(status: string): string {
  return STATUS_TEXT[status] ?? status;
}

// Week 13: different advice on a laptop and on the internet. A free Render
// backend falls asleep after about 15 quiet minutes and needs up to a minute
// to wake, so the first click of the day can fail and the next one works.
export function unreachableMessage(baseUrl: string): string {
  if (/^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(baseUrl)) {
    return (
      `Cannot reach the backend at ${baseUrl}. Start it with .\\start-backend.ps1, ` +
      "and open this dashboard at http://localhost:3041 (the address the backend allows)."
    );
  }
  return (
    `Cannot reach the backend at ${baseUrl}. If it was asleep it is waking up now: ` +
    "wait one minute and try again. If it still fails, check that FRONTEND_ORIGIN on Render " +
    "is exactly this dashboard's address."
  );
}
