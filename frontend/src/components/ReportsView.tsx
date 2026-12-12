"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ReportItem } from "@/components/ReportItem";
import { StatusMessage } from "@/components/StatusMessage";
import { errorMessage, listReports } from "@/lib/api";
import type { Loadable } from "@/lib/workspace";
import type { SavedReport } from "@/types/memory";

// Every report saved in your account. The PDFs are in private storage; each
// download gets a fresh one-minute link after the backend checks ownership.
export function ReportsView() {
  const [reports, setReports] = useState<Loadable<SavedReport[]>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    listReports(controller.signal)
      .then((data) => setReports({ status: "success", data }))
      .catch((error) => {
        if (!controller.signal.aborted) setReports({ status: "error", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, []);

  if (reports.status === "loading" || reports.status === "idle") {
    return <StatusMessage tone="loading" title="Loading your saved reports…" />;
  }
  if (reports.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not load your reports">
        <p>{reports.message}</p>
      </StatusMessage>
    );
  }
  if (reports.data.length === 0) {
    return (
      <StatusMessage tone="info" title="No saved reports yet.">
        <p>
          Open an analysis from <Link className="font-semibold underline" href="/history">History</Link> and click Generate
          report.
        </p>
      </StatusMessage>
    );
  }
  return (
    <ul className="space-y-3">
      {reports.data.map((report) => (
        <ReportItem key={report.id} report={report} showContext />
      ))}
    </ul>
  );
}
