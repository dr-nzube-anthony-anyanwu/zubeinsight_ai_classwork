"use client";

import Link from "next/link";

import { StatusMessage } from "@/components/StatusMessage";
import { useWorkspace } from "@/lib/workspace";

// Keeps the active dataset (and its project) visible, so every number on the
// page can be traced to the file that produced it.
export function DatasetBanner() {
  const { dataset, datasetId } = useWorkspace();

  if (dataset.status === "loading") {
    return <StatusMessage tone="loading" title="Loading the dataset…" />;
  }

  if (dataset.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not load this dataset">
        <p>{dataset.message}</p>
        <p>
          <Link className="font-semibold underline" href="/projects">
            Go to your projects
          </Link>
        </p>
      </StatusMessage>
    );
  }

  if (dataset.status !== "success") return null;

  const { filename, profile, project_id, project_name } = dataset.data;
  return (
    <section
      aria-label="Current dataset"
      className="flex flex-col gap-1 rounded-xl border-l-4 border-teal bg-white px-4 py-3 shadow-sm sm:flex-row sm:items-center sm:justify-between"
    >
      <p className="text-sm text-slate-600">
        Current dataset: <strong className="break-all text-base text-navy">{filename}</strong> in project{" "}
        <Link className="link" href={`/projects/${encodeURIComponent(project_id)}`}>{project_name}</Link>
      </p>
      <p className="text-xs text-slate-500">
        {profile.rows} rows · {profile.columns} columns · id <code className="break-all">{datasetId}</code>
      </p>
    </section>
  );
}
