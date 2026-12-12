"use client";

import Link from "next/link";
import { useState } from "react";

import { SourceBadge } from "@/components/SourceBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { errorMessage, getReportDownloadLink } from "@/lib/api";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { SavedReport } from "@/types/memory";

const MODE_TEXT = {
  ai: "AI wording, checked by code",
  local: "Written by code (AI not used)",
  fallback: "Written by code (the AI draft was rejected or failed)",
} as const;

// One SAVED report. "Download" asks the backend for a NEW one-minute link at
// the moment of the click, so an old link never needs to work.
export function ReportItem({ report, showContext = false }: { report: SavedReport; showContext?: boolean }) {
  const [download, setDownload] = useState<{ status: "idle" } | { status: "working" } | { status: "error"; message: string }>(
    { status: "idle" },
  );

  async function handleDownload() {
    setDownload({ status: "working" });
    try {
      const link = await getReportDownloadLink(report.id);
      window.location.assign(link.url);
      setDownload({ status: "idle" });
    } catch (error) {
      setDownload({ status: "error", message: errorMessage(error) });
    }
  }

  return (
    <li className="space-y-2 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold text-navy">{report.title ?? "Report"}</p>
        <StatusBadge status={report.status} />
        <SourceBadge source={report.source} />
      </div>
      <dl className="grid gap-x-4 gap-y-1 text-sm text-slate-700 sm:grid-cols-[auto_1fr]">
        {showContext ? (
          <>
            <dt className="font-medium text-slate-500">Project</dt>
            <dd>{report.project_name ?? "—"}</dd>
            <dt className="font-medium text-slate-500">Dataset</dt>
            <dd className="break-all">{report.dataset_filename ?? "—"}</dd>
          </>
        ) : null}
        {report.mode ? (
          <>
            <dt className="font-medium text-slate-500">Words</dt>
            <dd>{MODE_TEXT[report.mode]}{report.model ? ` (${report.model})` : ""}</dd>
          </>
        ) : null}
        <dt className="font-medium text-slate-500">Requested</dt>
        <dd>{formatDateTime(report.created_at)}</dd>
        <dt className="font-medium text-slate-500">Report id</dt>
        <dd className="break-all"><code>{report.id}</code></dd>
      </dl>
      {report.fallback_reason ? <p className="text-xs text-slate-500">Reason: {report.fallback_reason}</p> : null}
      {report.status === "failed" ? (
        <p className="text-sm text-red-900">{report.error_message}</p>
      ) : null}
      {report.status === "generating" ? (
        <p className="text-sm text-slate-600">Still being generated. Refresh the page in a moment.</p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {report.status === "ready" ? (
          <button type="button" className="btn-primary" onClick={handleDownload} disabled={download.status === "working"}
            aria-busy={download.status === "working"}>
            {download.status === "working" ? "Preparing download…" : `Download PDF (${formatBytes(report.size_bytes)})`}
          </button>
        ) : null}
        {showContext ? (
          <Link className="link text-sm" href={`/analyses/${encodeURIComponent(report.analysis_id)}`}>Open its analysis</Link>
        ) : null}
      </div>
      {download.status === "error" ? <p className="text-sm text-red-900" role="alert">{download.message}</p> : null}
    </li>
  );
}
