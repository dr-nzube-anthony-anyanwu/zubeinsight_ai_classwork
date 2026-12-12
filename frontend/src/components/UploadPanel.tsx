"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useState } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import { UploadForm } from "@/components/UploadForm";
import { errorMessage, getProject, listProjects } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Loadable } from "@/lib/workspace";
import type { Project, SavedDataset } from "@/types/memory";

// Every upload belongs to a project, so the page starts by asking which one.
// The choice lives in the address (/upload?project=<id>).
export function UploadPanel() {
  const router = useRouter();
  const chosen = useSearchParams().get("project");
  const selectId = useId();
  const [projects, setProjects] = useState<Loadable<Project[]>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    listProjects(controller.signal)
      .then((items) => setProjects({ status: "success", data: items }))
      .catch((error) => {
        if (!controller.signal.aborted) setProjects({ status: "error", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, []);

  if (projects.status === "loading" || projects.status === "idle") {
    return <StatusMessage tone="loading" title="Loading your projects…" />;
  }
  if (projects.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not load your projects">
        <p>{projects.message}</p>
      </StatusMessage>
    );
  }
  if (projects.data.length === 0) {
    return (
      <StatusMessage tone="info" title="Create a project first.">
        <p>A project keeps a dataset together with its analyses and reports.</p>
        <p><Link className="btn-primary mt-2 inline-block" href="/projects">Go to Projects</Link></p>
      </StatusMessage>
    );
  }

  const projectId = projects.data.some((project) => project.id === chosen) ? chosen : null;

  return (
    <div className="space-y-6">
      <div className="max-w-md">
        <label htmlFor={selectId} className="text-sm font-semibold text-navy">Project</label>
        <select
          id={selectId}
          value={projectId ?? ""}
          onChange={(event) =>
            router.replace(event.target.value ? `/upload?project=${encodeURIComponent(event.target.value)}` : "/upload")
          }
          className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
        >
          <option value="">Choose a project…</option>
          {projects.data.map((project) => (
            <option key={project.id} value={project.id}>{project.name}</option>
          ))}
        </select>
      </div>

      {projectId ? (
        <ProjectUpload key={projectId} projectId={projectId} />
      ) : (
        <StatusMessage tone="info" title="Choose the project this dataset belongs to." />
      )}
    </div>
  );
}

function ProjectUpload({ projectId }: { projectId: string }) {
  const [refreshKey, setRefreshKey] = useState(0);
  const [datasets, setDatasets] = useState<Loadable<SavedDataset[]>>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    getProject(projectId, controller.signal)
      .then((project) => setDatasets({ status: "success", data: project.datasets.slice(0, 8) }))
      .catch((error) => {
        if (!controller.signal.aborted) setDatasets({ status: "error", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, [projectId, refreshKey]);

  return (
    <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
      <UploadForm projectId={projectId} onUploaded={() => setRefreshKey((key) => key + 1)} />
      <section aria-labelledby="recent-heading" className="space-y-3">
        <h2 id="recent-heading" className="text-lg font-semibold text-navy">Or open an earlier upload</h2>
        {datasets.status === "loading" ? <StatusMessage tone="loading" title="Loading this project's uploads…" /> : null}
        {datasets.status === "error" ? (
          <StatusMessage tone="error" title="Could not load earlier uploads"><p>{datasets.message}</p></StatusMessage>
        ) : null}
        {datasets.status === "success" && datasets.data.length === 0 ? (
          <StatusMessage tone="info" title="No uploads in this project yet." />
        ) : null}
        {datasets.status === "success" && datasets.data.length > 0 ? (
          <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {datasets.data.map((item) => (
              <li key={item.id}>
                <Link
                  href={`/dashboard?dataset=${encodeURIComponent(item.id)}`}
                  className="flex flex-col gap-0.5 px-4 py-3 hover:bg-surface sm:flex-row sm:items-center sm:justify-between"
                >
                  <span className="break-all font-medium text-navy">{item.filename}</span>
                  <span className="text-xs text-slate-500">uploaded {formatDateTime(item.created_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
