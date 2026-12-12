"use client";

import { useRef, useState } from "react";

import { ReportItem } from "@/components/ReportItem";
import { StatusMessage } from "@/components/StatusMessage";
import { createReport, errorMessage, newRequestId } from "@/lib/api";
import type { SavedReport } from "@/types/memory";

// Reports saved for ONE analysis, and the buttons to make a new one.
// "Your report is ready" is shown only when the backend says the PDF is
// stored AND its record is saved (status "ready").
export function ReportsPanel({ analysisId, initial }: { analysisId: string; initial: SavedReport[] }) {
  const [reports, setReports] = useState<SavedReport[]>(initial);
  const [job, setJob] = useState<
    { status: "idle" } | { status: "working"; useAi: boolean } | { status: "done"; report: SavedReport } | { status: "error"; message: string }
  >({ status: "idle" });
  // A second click while the first is still running is ignored.
  const busy = useRef(false);

  async function generate(useAi: boolean) {
    if (busy.current) return;
    busy.current = true;
    setJob({ status: "working", useAi });
    try {
      const report = await createReport(analysisId, useAi, newRequestId());
      setReports((previous) => [report, ...previous.filter((item) => item.id !== report.id)]);
      setJob({ status: "done", report });
    } catch (error) {
      setJob({ status: "error", message: errorMessage(error) });
    } finally {
      busy.current = false;
    }
  }

  const working = job.status === "working";

  return (
    <section aria-labelledby="reports-heading" className="space-y-3">
      <h2 id="reports-heading" className="text-lg font-semibold text-navy">Reports for this analysis</h2>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn-primary" disabled={working} aria-busy={working} onClick={() => generate(true)}>
          Generate report (AI wording, checked)
        </button>
        <button type="button" className="btn-secondary" disabled={working} onClick={() => generate(false)}>
          Generate report (code wording only)
        </button>
      </div>

      {working ? (
        <StatusMessage tone="loading" title="Preparing and storing your report…">
          <p>
            {job.useAi ? "With AI wording this takes about 10–20 seconds (up to twice that if a draft is retried). " : ""}
            The PDF is then stored privately in your account.
          </p>
        </StatusMessage>
      ) : null}
      {job.status === "error" ? (
        <StatusMessage tone="error" title="The report request failed. Try again.">
          <p>{job.message}</p>
        </StatusMessage>
      ) : null}
      {job.status === "done" && job.report.status === "ready" ? (
        <StatusMessage tone="success" title="Your report is ready and saved.">
          <p>{job.report.notice}</p>
        </StatusMessage>
      ) : null}
      {job.status === "done" && job.report.status === "failed" ? (
        <StatusMessage tone="error" title="The report was not saved.">
          <p>{job.report.error_message}</p>
        </StatusMessage>
      ) : null}

      {reports.length === 0 ? (
        <StatusMessage tone="info" title="No saved report yet." />
      ) : (
        <ul className="space-y-3">
          {reports.map((report) => (
            <ReportItem key={report.id} report={report} />
          ))}
        </ul>
      )}
    </section>
  );
}
