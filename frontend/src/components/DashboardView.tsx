"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { AnalysisSettingsForm } from "@/components/AnalysisSettingsForm";
import { DatasetBanner } from "@/components/DatasetBanner";
import { StatusMessage } from "@/components/StatusMessage";
import { errorMessage, newRequestId, runSavedAnalysis } from "@/lib/api";
import { useDatasetFromUrl } from "@/lib/useDatasetFromUrl";
import { useWorkspace } from "@/lib/workspace";
import type { AnalysisSettings } from "@/types/analytics";

// Choose the columns and run. The BACKEND runs the agents and saves the run;
// then this page opens the saved analysis (/analyses/<id>), the same page
// History opens later. Every click is a new, separate saved run.
export function DashboardView() {
  const datasetId = useDatasetFromUrl();
  const router = useRouter();
  const { dataset, settings, setSettings } = useWorkspace();
  const [run, setRun] = useState<{ status: "idle" } | { status: "running" } | { status: "error"; message: string }>({
    status: "idle",
  });
  const running = useRef(false);

  if (!datasetId) {
    return (
      <StatusMessage tone="info" title="Choose a dataset to begin.">
        <p>
          Open a project and click <strong>Analyse</strong> next to a dataset, or{" "}
          <Link className="font-semibold underline" href="/upload">upload one</Link>.
        </p>
        <p><Link className="font-semibold underline" href="/projects">Go to your projects</Link></p>
      </StatusMessage>
    );
  }

  async function handleRun(chosen: AnalysisSettings) {
    if (running.current || dataset.status !== "success") return;
    running.current = true;
    setSettings(chosen);
    setRun({ status: "running" });
    try {
      const saved = await runSavedAnalysis(dataset.data.project_id, dataset.data.id, chosen, newRequestId());
      // Completed, a question, or failed: the saved record says which.
      router.push(`/analyses/${encodeURIComponent(saved.id)}`);
    } catch (error) {
      setRun({ status: "error", message: errorMessage(error) });
      running.current = false;
    }
  }

  return (
    <div className="space-y-6">
      <DatasetBanner />

      {dataset.status === "success" ? (
        <AnalysisSettingsForm
          // A new dataset gets a fresh, empty form.
          key={dataset.data.id}
          profile={dataset.data.profile}
          initial={settings}
          running={run.status === "running"}
          onRun={handleRun}
        />
      ) : null}

      {run.status === "idle" && dataset.status === "success" ? (
        <StatusMessage tone="info" title="Choose the columns, then click Run analysis.">
          <p>
            The run is <strong>saved</strong> in project <strong>{dataset.data.project_name}</strong>. You can reopen it any
            time from History, even after closing the browser.
          </p>
        </StatusMessage>
      ) : null}
      {run.status === "running" ? (
        <StatusMessage tone="loading" title="Running the agents and saving the results…">
          <p>The Analytics and Visualization Agents run on the backend; the charts are then stored privately.</p>
        </StatusMessage>
      ) : null}
      {run.status === "error" ? (
        <StatusMessage tone="error" title="The analysis was not saved">
          <p>{run.message}</p>
          <p>Check the settings above and click Run analysis to try again.</p>
        </StatusMessage>
      ) : null}
    </div>
  );
}
