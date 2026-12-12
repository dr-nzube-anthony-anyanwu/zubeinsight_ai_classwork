// Week 11: small, pure helpers for the Telegram page (tested in
// tests/telegram.test.ts). Nothing here talks to the backend.
import type { TelegramEvent, TelegramEventKind } from "../types/memory.ts";

type Tone = "neutral" | "good" | "warn" | "bad";

const EVENTS: Record<TelegramEventKind, { label: string; icon: string; tone: Tone }> = {
  linked: { label: "Telegram connected", icon: "🔗", tone: "good" },
  unlinked: { label: "Telegram disconnected", icon: "⛓️‍💥", tone: "neutral" },
  message_in: { label: "You wrote", icon: "💬", tone: "neutral" },
  message_out: { label: "Bot replied", icon: "🤖", tone: "neutral" },
  project_selected: { label: "Project selected", icon: "📁", tone: "neutral" },
  dataset_received: { label: "File saved", icon: "📄", tone: "good" },
  dataset_rejected: { label: "File refused", icon: "🚫", tone: "bad" },
  analysis_completed: { label: "Analysis completed", icon: "📊", tone: "good" },
  analysis_needs_clarification: { label: "Analysis needs a decision", icon: "❓", tone: "warn" },
  analysis_failed: { label: "Analysis failed", icon: "❌", tone: "bad" },
  report_ready: { label: "PDF report ready", icon: "📑", tone: "good" },
  report_failed: { label: "PDF report failed", icon: "❌", tone: "bad" },
  report_sent: { label: "PDF sent to Telegram", icon: "📨", tone: "good" },
  report_send_failed: { label: "PDF not sent", icon: "⚠️", tone: "bad" },
  report_send_unknown: { label: "PDF may have been sent", icon: "❔", tone: "warn" },
};

export function describeEvent(kind: string): { label: string; icon: string; tone: Tone } {
  return EVENTS[kind as TelegramEventKind] ?? { label: kind, icon: "•", tone: "neutral" };
}

// Where an activity line leads on the dashboard: the saved record itself.
export function eventLink(event: Pick<TelegramEvent, "analysis_id" | "dataset_id" | "report_id">): { href: string; label: string } | null {
  if (event.analysis_id) return { href: `/analyses/${encodeURIComponent(event.analysis_id)}`, label: "Open analysis" };
  if (event.report_id) return { href: "/reports", label: "Open reports" };
  if (event.dataset_id) return { href: `/dashboard?dataset=${encodeURIComponent(event.dataset_id)}`, label: "Open dataset" };
  return null;
}

// "ZM-ABCD-EFGH" -> "link ZM-ABCD-EFGH", exactly what to send to the bot.
export function linkMessage(code: string): string {
  return `link ${code}`;
}

// Whole seconds left until an ISO time (never negative).
export function secondsLeft(isoTime: string, now: number = Date.now()): number {
  const end = new Date(isoTime).getTime();
  if (Number.isNaN(end)) return 0;
  return Math.max(0, Math.floor((end - now) / 1000));
}

export function formatCountdown(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}
