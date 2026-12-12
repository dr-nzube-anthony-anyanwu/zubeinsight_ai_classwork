"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import { createProject, errorMessage, listProjects } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Loadable } from "@/lib/workspace";
import type { Project } from "@/types/memory";

export function ProjectsView() {
  const [projects, setProjects] = useState<Loadable<Project[]>>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setProjects({ status: "loading" });
    // Always read from the database: a project counts as saved only when it comes back from there.
    listProjects(controller.signal)
      .then((items) => setProjects({ status: "success", data: items }))
      .catch((error) => {
        if (!controller.signal.aborted) setProjects({ status: "error", message: errorMessage(error) });
      });
    return () => controller.abort();
  }, [reloadKey]);

  const reload = useCallback(() => setReloadKey((key) => key + 1), []);

  return (
    <div className="grid gap-8 lg:grid-cols-[2fr_3fr]">
      <NewProjectForm onCreated={reload} />

      <section aria-labelledby="projects-heading" className="space-y-3">
        <h2 id="projects-heading" className="text-lg font-semibold text-navy">Your projects</h2>
        {projects.status === "loading" ? <StatusMessage tone="loading" title="Loading your projects…" /> : null}
        {projects.status === "error" ? (
          <StatusMessage tone="error" title="Could not load your projects">
            <p>{projects.message}</p>
          </StatusMessage>
        ) : null}
        {projects.status === "success" && projects.data.length === 0 ? (
          <StatusMessage tone="info" title="No projects yet.">
            <p>Create your first project with the form.</p>
          </StatusMessage>
        ) : null}
        {projects.status === "success" && projects.data.length > 0 ? (
          <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
            {projects.data.map((project) => (
              <li key={project.id}>
                <Link href={`/projects/${encodeURIComponent(project.id)}`} className="block px-4 py-3 hover:bg-surface">
                  <span className="block font-semibold text-navy">{project.name}</span>
                  {project.description ? <span className="block text-sm text-slate-600">{project.description}</span> : null}
                  <span className="block text-xs text-slate-500">Last updated {formatDateTime(project.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}

function NewProjectForm({ onCreated }: { onCreated: () => void }) {
  const id = useId();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [state, setState] = useState<
    { status: "idle" } | { status: "saving" } | { status: "saved"; project: Project } | { status: "error"; message: string }
  >({ status: "idle" });
  const saving = state.status === "saving";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    if (!name.trim()) {
      setState({ status: "error", message: "Give the project a name." });
      return;
    }
    setState({ status: "saving" });
    try {
      const project = await createProject(name.trim(), description.trim());
      setState({ status: "saved", project });
      setName("");
      setDescription("");
      onCreated();
    } catch (error) {
      setState({ status: "error", message: errorMessage(error) });
    }
  }

  const inputClass = "mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800";

  return (
    <div className="space-y-3">
      <form onSubmit={handleSubmit} noValidate className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-navy">New project</h2>
        <div>
          <label htmlFor={`${id}-name`} className="text-sm font-semibold text-navy">Project name (required)</label>
          <input id={`${id}-name`} className={inputClass} value={name} maxLength={100} placeholder="Fictional Clinic Payments"
            onChange={(event) => setName(event.target.value)} />
        </div>
        <div>
          <label htmlFor={`${id}-description`} className="text-sm font-semibold text-navy">Description (optional)</label>
          <textarea id={`${id}-description`} className={inputClass} value={description} maxLength={500} rows={2}
            placeholder="Exploring payments in the classroom dataset."
            onChange={(event) => setDescription(event.target.value)} />
        </div>
        <button type="submit" className="btn-primary" disabled={saving} aria-busy={saving}>
          {saving ? "Saving…" : "Create project"}
        </button>
      </form>
      {state.status === "saved" ? (
        <StatusMessage tone="success" title={`Saved "${state.project.name}"`}>
          <p>
            Project id <code className="break-all">{state.project.id}</code>.{" "}
            <Link className="font-semibold underline" href={`/projects/${encodeURIComponent(state.project.id)}`}>Open it</Link>
          </p>
        </StatusMessage>
      ) : null}
      {state.status === "error" ? (
        <StatusMessage tone="error" title="The project was not saved">
          <p>{state.message}</p>
        </StatusMessage>
      ) : null}
    </div>
  );
}
