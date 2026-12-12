"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { HistoryTable } from "@/components/HistoryTable";
import { StatusMessage } from "@/components/StatusMessage";
import { errorMessage, listAnalyses } from "@/lib/api";
import type { Loadable } from "@/lib/workspace";
import type { AnalysisSummary } from "@/types/memory";

// Every saved analysis in all of YOUR projects, newest first, including the
// failed and interrupted ones: history tells the truth about both.
export function HistoryView() {
  const [items, setItems] = useState<Loadable<AnalysisSummary[]>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    listAnalyses(undefined, controller.signal)
      .then((data) => setItems({ status: "success", data }))
      .catch((error) => {
        if (!controller.signal.aborted) setItems({ status: "error", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, []);

  if (items.status === "loading" || items.status === "idle") {
    return <StatusMessage tone="loading" title="Loading your saved analyses…" />;
  }
  if (items.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not load the history">
        <p>{items.message}</p>
      </StatusMessage>
    );
  }
  if (items.data.length === 0) {
    return (
      <StatusMessage tone="info" title="No saved analyses yet.">
        <p>
          Open a <Link className="font-semibold underline" href="/projects">project</Link>, choose a dataset and run an analysis.
        </p>
      </StatusMessage>
    );
  }
  return <HistoryTable items={items.data} />;
}
