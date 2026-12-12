"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { GroupedResults, KpiSection } from "@/components/AnalysisResults";
import { ChartPanel, slotFromOutcome } from "@/components/ChartPanel";
import { InsightPanel } from "@/components/InsightPanel";
import { ReportsPanel } from "@/components/ReportsPanel";
import { SourceBadge } from "@/components/SourceBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { AgentMessages, StatusMessage } from "@/components/StatusMessage";
import { ApiError, errorMessage, getAnalysis } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Loadable } from "@/lib/workspace";
import type { SavedAnalysis } from "@/types/memory";

const CHART_TYPES = ["bar", "line", "histogram"] as const;

// One SAVED analysis, read from the database by its id. Opening this page
// never runs an agent: it shows what was saved when the analysis ran.
export function AnalysisView() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const [analysis, setAnalysis] = useState<Loadable<SavedAnalysis>>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setAnalysis({ status: "loading" });
    getAnalysis(analysisId, controller.signal)
      .then((data) => setAnalysis({ status: "success", data }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        const message =
          error instanceof ApiError && (error.status === 404 || error.status === 422)
            ? "This analysis does not exist in your account."
            : errorMessage(error);
        setAnalysis({ status: "error", message });
      });
    return () => controller.abort();
  }, [analysisId, reloadKey]);

  if (analysis.status === "loading" || analysis.status === "idle") {
    return <StatusMessage tone="loading" title="Opening the saved analysis…" />;
  }
  if (analysis.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not open this analysis">
        <p>{analysis.message}</p>
        <p><Link className="font-semibold underline" href="/history">Back to History</Link></p>
      </StatusMessage>
    );
  }

  const data = analysis.data;
  const config = data.request_config;
  const analytics = data.result?.analytics ?? null;
  const dashboardHref = `/dashboard?dataset=${encodeURIComponent(data.dataset_id)}`;
  const failedCharts = CHART_TYPES.filter((type) => data.result?.charts[type]?.status === "failed").length;

  return (
    <div className="space-y-6">
      <p className="text-sm">
        <Link className="link" href="/history">← History</Link>
        {" · "}
        <Link className="link" href={`/projects/${encodeURIComponent(data.project_id)}`}>{data.project_name ?? "Project"}</Link>
      </p>

      <section aria-label="About this analysis" className="space-y-2 rounded-xl border-l-4 border-teal bg-white px-4 py-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="break-all text-xl font-bold text-navy sm:text-2xl">{data.dataset_filename}</h1>
          <StatusBadge status={data.status} />
          <SourceBadge source={data.source} />
        </div>
        <p className="text-sm text-slate-700">
          Amount: <strong>{config.value_column}</strong>
          {config.category_column ? <> · Category: <strong>{config.category_column}</strong></> : null}
          {config.date_column ? <> · Date: <strong>{config.date_column}</strong></> : null}
          {" "}· Currency: <strong>{config.currency ?? "not given"}</strong>
          {" "}· Duplicates: <strong>{config.remove_duplicates === null ? "not decided" : config.remove_duplicates ? "removed" : "kept"}</strong>
        </p>
        <p className="text-xs text-slate-500">
          Started {formatDateTime(data.created_at)}
          {data.completed_at ? ` · finished ${formatDateTime(data.completed_at)}` : ""} · analysis id{" "}
          <code className="break-all">{data.id}</code>
        </p>
        <p className="text-xs text-slate-500">Opened from saved results. No agent was run to show this page.</p>
      </section>

      {data.reused ? (
        <StatusMessage tone="info" title="This request was already saved, so the first result is shown (no duplicate was made)." />
      ) : null}

      {data.status === "running" ? (
        <StatusMessage tone="loading" title="This run is still in progress.">
          <p>
            <button type="button" className="font-semibold underline" onClick={() => setReloadKey((key) => key + 1)}>
              Refresh
            </button>{" "}
            in a moment. A run that never finishes is marked as interrupted after 10 minutes.
          </p>
        </StatusMessage>
      ) : null}
      {data.status === "failed" ? (
        <StatusMessage tone="error" title="This analysis failed. No results were saved.">
          <p>{data.error_message}</p>
          <p><Link className="font-semibold underline" href={dashboardHref}>Run it again on the Dashboard</Link></p>
        </StatusMessage>
      ) : null}
      {data.status === "needs_clarification" && analytics ? (
        <>
          <AgentMessages questions={analytics.questions} warnings={analytics.warnings} />
          <p><Link className="btn-secondary inline-block" href={dashboardHref}>Choose on the Dashboard and run again</Link></p>
        </>
      ) : null}

      {data.status === "completed" && analytics?.result ? (
        <>
          {failedCharts > 0 ? (
            <StatusMessage tone="warning" title={`Analysis completed. ${failedCharts} chart(s) could not be generated or stored.`}>
              <p>The metrics below are still valid. Details are shown on each chart.</p>
            </StatusMessage>
          ) : null}

          <KpiSection envelope={analytics} result={analytics.result} />
          <AgentMessages warnings={analytics.warnings} />

          <section aria-labelledby="charts-heading" className="space-y-3">
            <h2 id="charts-heading" className="text-lg font-semibold text-navy">Charts</h2>
            <div className="grid gap-4 lg:grid-cols-2">
              {CHART_TYPES.map((type) => (
                <ChartPanel key={type} type={type} slot={slotFromOutcome(data.result?.charts[type])} />
              ))}
            </div>
          </section>

          <GroupedResults result={analytics.result} currency={config.currency} />
          <InsightPanel analysisId={data.id} saved={data.insight} />
          <ReportsPanel analysisId={data.id} initial={data.reports} />

          <p>
            <Link className="btn-secondary inline-block" href={dashboardHref}>
              Run a new analysis of this dataset →
            </Link>
          </p>
        </>
      ) : null}
    </div>
  );
}
