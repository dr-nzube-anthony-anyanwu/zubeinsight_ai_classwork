"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { HistoryTable } from "@/components/HistoryTable";
import { SourceBadge } from "@/components/SourceBadge";
import { StatusMessage } from "@/components/StatusMessage";
import { UploadForm } from "@/components/UploadForm";
import { ApiError, errorMessage, getProject } from "@/lib/api";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { Loadable } from "@/lib/workspace";
import type { ProjectDetail } from "@/types/memory";

// One project: its datasets, its saved analyses, and an upload form.
export function ProjectView() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<Loadable<ProjectDetail>>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getProject(projectId, controller.signal)
      .then((data) => setProject({ status: "success", data }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        const message =
          error instanceof ApiError && (error.status === 404 || error.status === 422)
            ? "This project does not exist in your account."
            : errorMessage(error);
        setProject({ status: "error", message });
      });
    return () => controller.abort();
  }, [projectId, reloadKey]);

  if (project.status === "loading" || project.status === "idle") {
    return <StatusMessage tone="loading" title="Loading the project…" />;
  }
  if (project.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not open this project">
        <p>{project.message}</p>
        <p><Link className="font-semibold underline" href="/projects">Back to your projects</Link></p>
      </StatusMessage>
    );
  }

  const { data } = project;
  return (
    <div className="space-y-8">
      <div>
        <p className="text-sm"><Link className="link" href="/projects">← All projects</Link></p>
        <h1 className="mt-1 text-2xl font-bold text-navy sm:text-3xl">{data.name}</h1>
        {data.description ? <p className="mt-1 text-slate-600">{data.description}</p> : null}
        <p className="mt-1 text-xs text-slate-500">
          Created {formatDateTime(data.created_at)} · last updated {formatDateTime(data.updated_at)} · id <code className="break-all">{data.id}</code>
        </p>
      </div>

      <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
        <section aria-labelledby="upload-heading" className="space-y-3">
          <h2 id="upload-heading" className="text-lg font-semibold text-navy">Upload a dataset to this project</h2>
          <UploadForm projectId={data.id} onUploaded={() => setReloadKey((key) => key + 1)} />
        </section>

        <section aria-labelledby="datasets-heading" className="space-y-3">
          <h2 id="datasets-heading" className="text-lg font-semibold text-navy">Datasets</h2>
          {data.datasets.length === 0 ? (
            <StatusMessage tone="info" title="No datasets in this project yet." />
          ) : (
            <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
              {data.datasets.map((dataset) => (
                <li key={dataset.id} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <span>
                    <span className="block break-all font-medium text-navy">{dataset.filename} <SourceBadge source={dataset.source} /></span>
                    <span className="block text-xs text-slate-500">
                      {dataset.profile.rows} rows · {formatBytes(dataset.size_bytes)} · uploaded {formatDateTime(dataset.created_at)}
                    </span>
                  </span>
                  <Link className="link whitespace-nowrap" href={`/dashboard?dataset=${encodeURIComponent(dataset.id)}`}>
                    Analyse →
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <section aria-labelledby="analyses-heading" className="space-y-3">
        <h2 id="analyses-heading" className="text-lg font-semibold text-navy">Saved analyses in this project</h2>
        {data.analyses.length === 0 ? (
          <StatusMessage tone="info" title="No analyses yet. Choose a dataset and click Analyse." />
        ) : (
          <HistoryTable items={data.analyses} showProject={false} />
        )}
      </section>
    </div>
  );
}
