"use client";

import { useId, useState } from "react";

import { AgentMessages, StatusMessage } from "@/components/StatusMessage";
import { errorMessage, explainAnalysis } from "@/lib/api";
import type { AgentEnvelope, InsightResult } from "@/types/analytics";

const MODE_TEXT = {
  ai: "Written by the AI model and checked by code.",
  local: "Written by code from the checked facts (AI not used).",
  fallback: "The AI answer was rejected or failed, so code wrote these from the checked facts.",
} as const;

// Plain-language explanation from the Insight Agent, SAVED with the analysis.
// Opening the analysis later shows the saved explanation; only the button
// runs the agent again. Every piece of text is rendered as text, never HTML.
export function InsightPanel({ analysisId, saved }: { analysisId: string; saved: AgentEnvelope<InsightResult> | null }) {
  // The saved explanation stays on screen even if a new attempt fails.
  const [envelope, setEnvelope] = useState<AgentEnvelope<InsightResult> | null>(saved);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [useAi, setUseAi] = useState(true);
  const checkboxId = useId();
  const result = envelope?.result ?? null;

  async function explain() {
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      setEnvelope(await explainAnalysis(analysisId, useAi));
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-labelledby="insight-heading" className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 id="insight-heading" className="text-lg font-semibold text-navy">
        Insights
      </h2>

      <div className="flex flex-wrap items-center gap-4">
        <button type="button" className="btn-secondary" disabled={loading} aria-busy={loading} onClick={explain}>
          {loading ? "Explaining…" : result ? "Explain again (replaces the saved explanation)" : "Explain these results"}
        </button>
        <label htmlFor={checkboxId} className="flex items-center gap-2 text-sm text-slate-700">
          <input id={checkboxId} type="checkbox" checked={useAi} onChange={(event) => setUseAi(event.target.checked)} />
          Use AI wording (needs internet, about 10–20 seconds)
        </label>
      </div>

      {loading ? <StatusMessage tone="loading" title="The Insight Agent is writing the explanation…" /> : null}
      {error ? (
        <StatusMessage tone="error" title="The explanation was not saved. The numbers above are still valid.">
          <p>{error}</p>
        </StatusMessage>
      ) : null}
      {envelope && envelope.status !== "completed" ? <AgentMessages questions={envelope.questions} /> : null}

      {result ? (
        <div className="space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-teal-dark">Saved with this analysis</p>
          <p className="text-base font-semibold text-navy">{result.headline}</p>
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-800">
            {result.insights.map((item, index) => (
              <li key={index}>
                {item.text}{" "}
                {item.fact_ids.length ? <span className="text-xs text-slate-500">[{item.fact_ids.join(", ")}]</span> : null}
              </li>
            ))}
          </ul>
          {result.follow_up_questions.length ? (
            <div>
              <p className="text-sm font-semibold text-navy">Questions worth checking</p>
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                {result.follow_up_questions.map((question) => (
                  <li key={question}>{question}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="text-xs text-slate-500">
            {MODE_TEXT[result.mode]} {result.model ? `Model: ${result.model}.` : ""}
            {result.fallback_reason ? ` Reason: ${result.fallback_reason}` : ""}
          </p>
        </div>
      ) : null}
    </section>
  );
}
