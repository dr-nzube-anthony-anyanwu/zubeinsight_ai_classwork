import type { ReactNode } from "react";

type Tone = "info" | "loading" | "success" | "warning" | "error";

const STYLES: Record<Tone, string> = {
  info: "border-slate-300 bg-white text-slate-700",
  loading: "border-blue/40 bg-blue/5 text-navy",
  success: "border-teal/50 bg-teal/5 text-navy",
  warning: "border-amber-400 bg-amber-50 text-amber-950",
  error: "border-red-400 bg-red-50 text-red-900",
};

const ICONS: Record<Tone, string> = {
  info: "ℹ️",
  loading: "⏳",
  success: "✅",
  warning: "⚠️",
  error: "❌",
};

// One message box for every state: empty (info), loading, success, warning, error.
// Errors use role="alert" so screen readers announce them at once; the others
// use role="status" and are announced politely.
export function StatusMessage({
  tone,
  title,
  children,
}: {
  tone: Tone;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`rounded-lg border px-4 py-3 text-sm ${STYLES[tone]}`}
    >
      <p className="font-semibold">
        <span aria-hidden="true" className={tone === "loading" ? "mr-2 inline-block animate-pulse" : "mr-2"}>
          {ICONS[tone]}
        </span>
        {title}
      </p>
      {children ? <div className="mt-1 space-y-1">{children}</div> : null}
    </div>
  );
}

// Backend warnings and questions are shown word for word, as plain text.
export function AgentMessages({ warnings, questions }: { warnings?: string[]; questions?: string[] }) {
  return (
    <>
      {questions && questions.length > 0 ? (
        <StatusMessage tone="warning" title="The backend needs a decision before it can calculate">
          <ul className="list-disc space-y-1 pl-5">
            {questions.map((question) => (
              <li key={question}>{question}</li>
            ))}
          </ul>
        </StatusMessage>
      ) : null}
      {warnings && warnings.length > 0 ? (
        <StatusMessage tone="info" title="Notes from the backend">
          <ul className="list-disc space-y-1 pl-5">
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </StatusMessage>
      ) : null}
    </>
  );
}
