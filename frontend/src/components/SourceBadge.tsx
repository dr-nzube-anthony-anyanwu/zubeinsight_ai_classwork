import type { RecordSource } from "@/types/memory";

// Marks work that did not start from a click on this website:
// Telegram (Week 11) or the daily automation (Week 12). Web work gets no badge.
export function SourceBadge({ source }: { source: RecordSource | undefined }) {
  if (source === "telegram") {
    return (
      <span className="inline-block rounded-full border border-blue/40 bg-blue/10 px-2 py-0.5 text-xs font-semibold text-navy">
        <span aria-hidden="true">✈️ </span>Telegram
      </span>
    );
  }
  if (source === "automation") {
    return (
      <span className="inline-block rounded-full border border-teal/50 bg-teal/10 px-2 py-0.5 text-xs font-semibold text-navy">
        <span aria-hidden="true">⏰ </span>Automation
      </span>
    );
  }
  return null;
}
