import { statusText } from "@/lib/format";

const STYLES: Record<string, string> = {
  completed: "bg-teal/10 text-teal-dark border-teal/40",
  ready: "bg-teal/10 text-teal-dark border-teal/40",
  running: "bg-blue/10 text-navy border-blue/40",
  generating: "bg-blue/10 text-navy border-blue/40",
  needs_clarification: "bg-amber-50 text-amber-900 border-amber-400",
  failed: "bg-red-50 text-red-900 border-red-400",
};

// The saved status, in words (never colour alone).
export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-block rounded-full border px-2 py-0.5 text-xs font-semibold ${STYLES[status] ?? "border-slate-300 text-slate-700"}`}>
      {statusText(status)}
    </span>
  );
}
