"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import {
  createSchedule,
  deleteSchedule,
  errorMessage,
  getAutomationStatus,
  getRun,
  listProjects,
  listRuns,
  listSchedules,
  newRequestId,
  retryRunDelivery,
  runScheduleNow,
  setScheduleEnabled,
  updateSchedule,
} from "@/lib/api";
import {
  CLASSROOM_SETTINGS,
  PERIOD_LABELS,
  checkSettings,
  deliveryAction,
  describeDelivery,
  describeRunStatus,
  formatAmountShort,
  isFinished,
  runSteps,
  timeFromNow,
} from "@/lib/automation";
import { formatDateTime } from "@/lib/format";
import type { Loadable } from "@/lib/workspace";
import type { AutomationRun, AutomationStatus, Project, ReportPeriod, Schedule, ScheduleSettings } from "@/types/memory";

const STATUS_POLL_MS = 15_000;
const RUNS_POLL_MS = 5_000;
const RUN_POLL_MS = 2_000;

// Week 12: the dashboard's view of the automation.
//   1. Is everything ready?   2. The schedule (settings, Run now, pause).   3. Run history.
// The work itself is done by the backend (Run now) or by the separate
// scheduler program (the daily run). This page only asks and shows.
export function AutomationView() {
  const [status, setStatus] = useState<Loadable<AutomationStatus>>({ status: "loading" });
  const [schedules, setSchedules] = useState<Loadable<Schedule[]>>({ status: "loading" });
  const [adding, setAdding] = useState(false);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    try {
      setStatus({ status: "success", data: await getAutomationStatus(signal) });
    } catch (error) {
      if (!signal?.aborted) setStatus({ status: "error", message: errorMessage(error) });
    }
  }, []);

  const loadSchedules = useCallback(async (signal?: AbortSignal) => {
    try {
      setSchedules({ status: "success", data: await listSchedules(signal) });
    } catch (error) {
      if (!signal?.aborted) setSchedules({ status: "error", message: errorMessage(error) });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadStatus(controller.signal);
    loadSchedules(controller.signal);
    const timer = window.setInterval(() => loadStatus(controller.signal), STATUS_POLL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [loadStatus, loadSchedules]);

  if (status.status === "loading" || status.status === "idle") {
    return <StatusMessage tone="loading" title="Checking the automation…" />;
  }
  if (status.status === "error") {
    return (
      <StatusMessage tone="error" title="Could not check the automation">
        <p>{status.message}</p>
      </StatusMessage>
    );
  }

  const ready = status.data.telegram.linked && Boolean(status.data.google.dataset_file) && status.data.database.ready;
  return (
    <div className="space-y-8">
      <Checklist status={status.data} />
      {schedules.status === "error" ? (
        <StatusMessage tone="error" title="Could not load your schedules"><p>{schedules.message}</p></StatusMessage>
      ) : schedules.status !== "success" ? (
        <StatusMessage tone="loading" title="Loading your schedules…" />
      ) : (
        <>
          {schedules.data.map((schedule) => (
            <ScheduleCard
              key={schedule.id}
              schedule={schedule}
              schedulerRunning={status.data.scheduler.running}
              onChanged={() => loadSchedules()}
            />
          ))}
          {schedules.data.length === 0 || adding ? (
            ready ? (
              <ScheduleForm
                fileName={status.data.google.dataset_file?.name ?? null}
                onSaved={() => { setAdding(false); loadSchedules(); }}
                onCancel={schedules.data.length > 0 ? () => setAdding(false) : undefined}
              />
            ) : (
              <StatusMessage tone="info" title="Finish the checklist above, then make your first schedule here." />
            )
          ) : (
            <button type="button" className="btn-secondary" onClick={() => setAdding(true)}>Add another schedule</button>
          )}
        </>
      )}
    </div>
  );
}

// ---- 1. Is everything ready? ----------------------------------------------------------

function Check({ ok, title, children }: { ok: boolean; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3 px-4 py-3">
      <span aria-hidden="true" className="text-lg">{ok ? "✅" : "⚠️"}</span>
      <span className="min-w-0">
        <span className="block font-medium text-navy">
          {title} <span className="sr-only">{ok ? "(ready)" : "(needs attention)"}</span>
        </span>
        {children ? <span className="block break-words text-sm text-slate-600">{children}</span> : null}
      </span>
    </li>
  );
}

function Checklist({ status }: { status: AutomationStatus }) {
  const google = status.google;
  const scheduler = status.scheduler;
  return (
    <section aria-labelledby="checks-heading" className="space-y-3">
      <h2 id="checks-heading" className="text-lg font-semibold text-navy">Is everything ready?</h2>
      <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
        <Check ok={status.telegram.linked} title="Telegram connected (where reports are sent)">
          {status.telegram.linked
            ? `Reports go to your own chat${status.telegram.username ? ` (@${status.telegram.username})` : ""}.`
            : <>Open the <Link className="link" href="/telegram">Telegram page</Link> and connect first.</>}
        </Check>
        <Check ok={google.client_file_ready} title="Google client file on this computer">
          {google.client_file_ready ? "backend\\.secrets\\google-oauth-client.json found." : google.client_problem}
        </Check>
        <Check ok={google.connected && google.owner_is_you && !google.reconnect_required} title="Google Drive connected">
          {google.reconnect_required ? (
            <>Google needs you to sign in again{google.last_error ? ` (${google.last_error})` : ""}. Run{" "}
              <code>{google.connect_command}</code></>
          ) : google.connected && google.owner_is_you ? (
            `Connected as ${google.owner_email ?? "you"} with the drive.file permission only.`
          ) : google.connected ? (
            "Connected for a DIFFERENT account on this computer, so you cannot use it."
          ) : (
            <>Run <code>{google.connect_command}</code> in PowerShell.</>
          )}
        </Check>
        <Check ok={Boolean(google.dataset_file)} title="Dataset file in Google Drive">
          {google.dataset_file ? (
            <>
              {google.dataset_file.name}{" "}
              {google.dataset_file.link ? (
                <a className="link" href={google.dataset_file.link} target="_blank" rel="noreferrer">Open in Drive</a>
              ) : null}
            </>
          ) : (
            <>Run <code>.\google-drive.ps1 bootstrap</code> after connecting.</>
          )}
        </Check>
        <Check ok={scheduler.running} title={`Scheduler (the alarm clock) ${scheduler.running ? "is running" : "is not running"}`}>
          {scheduler.running
            ? `Last checked ${scheduler.seconds_since_check ?? 0} seconds ago.`
            : <>Daily runs only happen while it runs. Start it in a new window: <code>.\start-scheduler.ps1</code>. Run now works without it.</>}
        </Check>
        <Check ok={status.database.ready} title="Database (Week 12 tables)">
          {status.database.ready ? "Ready." : status.database.message}
        </Check>
      </ul>
    </section>
  );
}

// ---- 2. Making and changing a schedule ---------------------------------------------------

function settingsOf(schedule: Schedule): ScheduleSettings {
  return {
    name: schedule.name,
    local_time: schedule.local_time,
    time_zone: schedule.time_zone,
    report_period: schedule.report_period,
    period_date: schedule.period_date,
    use_ai: schedule.use_ai,
    ...schedule.analysis_config,
  };
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block text-sm font-medium text-navy">
      {label}
      {children}
      {hint ? <span className="mt-0.5 block text-xs font-normal text-slate-500">{hint}</span> : null}
    </label>
  );
}

const INPUT = "mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2";

function ScheduleForm({ schedule, fileName, onSaved, onCancel }: {
  schedule?: Schedule;
  fileName: string | null;
  onSaved: () => void;
  onCancel?: () => void;
}) {
  const [settings, setSettings] = useState<ScheduleSettings>(schedule ? settingsOf(schedule) : CLASSROOM_SETTINGS);
  const [projects, setProjects] = useState<Loadable<Project[]>>({ status: schedule ? "idle" : "loading" });
  const [projectId, setProjectId] = useState("");
  const [enabled, setEnabled] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (schedule) return;
    const controller = new AbortController();
    listProjects(controller.signal)
      .then((data) => {
        setProjects({ status: "success", data });
        setProjectId((current) => current || data[0]?.id || "");
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setProjects({ status: "error", message: errorMessage(failure) });
      });
    return () => controller.abort();
  }, [schedule]);

  function set<K extends keyof ScheduleSettings>(key: K, value: ScheduleSettings[K]) {
    setSettings((current) => ({ ...current, [key]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem = checkSettings(settings) ?? (!schedule && !projectId ? "Choose a project." : null);
    if (problem) {
      setError(problem);
      return;
    }
    setWorking(true);
    setError(null);
    try {
      if (schedule) await updateSchedule(schedule.id, settings);
      else await createSchedule(projectId, settings, enabled);
      onSaved();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-navy">{schedule ? "Change the schedule" : "Make a schedule"}</h2>
      <p className="text-sm text-slate-600">
        Source: <strong>{schedule?.drive_file_name ?? fileName ?? "the Drive file"}</strong> in Google Drive (the file
        recorded by <code>.\google-drive.ps1 bootstrap</code>). The boxes are filled in for the classroom file.
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name">
          <input className={INPUT} value={settings.name} maxLength={100} onChange={(e) => set("name", e.target.value)} />
        </Field>
        {schedule ? null : (
          <Field label="Project" hint="The analyses and reports are saved in this project.">
            {projects.status === "success" && projects.data.length === 0 ? (
              <span className="mt-1 block text-sm font-normal">
                You have no projects yet. <Link className="link" href="/projects">Make one first</Link>.
              </span>
            ) : (
              <select className={INPUT} value={projectId} onChange={(e) => setProjectId(e.target.value)}>
                {projects.status === "success"
                  ? projects.data.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)
                  : <option value="">Loading…</option>}
              </select>
            )}
          </Field>
        )}
        <Field label="Time of day (24-hour)" hint="When to START the work.">
          <span className="mt-1 flex gap-2">
            <input className="block w-28 rounded-lg border border-slate-300 px-3 py-2" value={settings.local_time}
              inputMode="numeric" placeholder="09:00" onChange={(e) => set("local_time", e.target.value)} />
            <button type="button" className="btn-secondary text-xs"
              onClick={() => set("local_time", timeFromNow(4, settings.time_zone || "Africa/Lagos"))}>
              In 4 minutes (for testing)
            </button>
          </span>
        </Field>
        <Field label="Time zone" hint="A named zone. Lagos time = West Africa Time (WAT).">
          <input className={INPUT} value={settings.time_zone} onChange={(e) => set("time_zone", e.target.value)} />
        </Field>
        <Field label="Which rows to analyse" hint="Separate from WHEN to run.">
          <select className={INPUT} value={settings.report_period}
            onChange={(e) => set("report_period", e.target.value as ReportPeriod)}>
            {(Object.keys(PERIOD_LABELS) as ReportPeriod[]).map((kind) => (
              <option key={kind} value={kind}>{PERIOD_LABELS[kind]}</option>
            ))}
          </select>
        </Field>
        {settings.report_period === "specific_day" ? (
          <Field label="The day" hint="The classroom file's records are all on 21 Nov 2026.">
            <input type="date" className={INPUT} value={settings.period_date ?? ""}
              onChange={(e) => set("period_date", e.target.value || null)} />
          </Field>
        ) : null}
      </div>

      <fieldset className="grid gap-4 rounded-lg border border-slate-200 p-4 sm:grid-cols-4">
        <legend className="px-1 text-sm font-semibold text-navy">Columns in the file</legend>
        <Field label="Value (numbers)">
          <input className={INPUT} value={settings.value_column} onChange={(e) => set("value_column", e.target.value)} />
        </Field>
        <Field label="Category">
          <input className={INPUT} value={settings.category_column ?? ""} onChange={(e) => set("category_column", e.target.value || null)} />
        </Field>
        <Field label="Date">
          <input className={INPUT} value={settings.date_column ?? ""} onChange={(e) => set("date_column", e.target.value || null)} />
        </Field>
        <Field label="Currency">
          <input className={INPUT} value={settings.currency ?? ""} onChange={(e) => set("currency", e.target.value || null)} />
        </Field>
      </fieldset>

      <label className="flex items-center gap-2 text-sm text-slate-700">
        <input type="checkbox" checked={settings.use_ai} onChange={(e) => set("use_ai", e.target.checked)} />
        Write the PDF&apos;s words with AI (if the model fails, the report uses the template and says so)
      </label>
      {schedule ? null : (
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          Turn the daily run on now (leave it off until <strong>Run now</strong> works)
        </label>
      )}

      <div className="flex flex-wrap gap-3">
        <button type="submit" className="btn-primary" disabled={working} aria-busy={working}>
          {working ? "Saving…" : schedule ? "Save changes" : "Save the schedule"}
        </button>
        {onCancel ? <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button> : null}
      </div>
      {error ? <p className="text-sm text-red-900" role="alert">{error}</p> : null}
    </form>
  );
}

// ---- one schedule: settings, buttons, Run now, history ------------------------------------

function ScheduleCard({ schedule, schedulerRunning, onChanged }: {
  schedule: Schedule;
  schedulerRunning: boolean;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [working, setWorking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [current, setCurrent] = useState<AutomationRun | null>(null);
  const [runs, setRuns] = useState<Loadable<AutomationRun[]>>({ status: "loading" });

  const loadRuns = useCallback(async (signal?: AbortSignal) => {
    try {
      setRuns({ status: "success", data: await listRuns(schedule.id, 20, signal) });
    } catch (failure) {
      if (!signal?.aborted) setRuns({ status: "error", message: errorMessage(failure) });
    }
  }, [schedule.id]);

  useEffect(() => {
    const controller = new AbortController();
    loadRuns(controller.signal);
    const timer = window.setInterval(() => loadRuns(controller.signal), RUNS_POLL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [loadRuns]);

  // Follow the run started with Run now until it has finished.
  useEffect(() => {
    if (!current || isFinished(current)) return;
    const timer = window.setTimeout(async () => {
      try {
        setCurrent(await getRun(current.id));
      } catch (failure) {
        setError(errorMessage(failure));
      }
    }, RUN_POLL_MS);
    return () => window.clearTimeout(timer);
  }, [current]);

  async function act(name: string, action: () => Promise<unknown>) {
    setWorking(name);
    setError(null);
    try {
      await action();
      onChanged();
      loadRuns();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setWorking(null);
    }
  }

  if (editing) {
    return (
      <ScheduleForm schedule={schedule} fileName={schedule.drive_file_name}
        onSaved={() => { setEditing(false); onChanged(); }} onCancel={() => setEditing(false)} />
    );
  }

  const config = schedule.analysis_config;
  return (
    <section aria-labelledby={`schedule-${schedule.id}`}
      className={`space-y-4 rounded-xl border-l-4 bg-white p-5 shadow-sm ${schedule.enabled ? "border-teal" : "border-slate-300"}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`schedule-${schedule.id}`} className="text-lg font-semibold text-navy">{schedule.name}</h2>
        <span className={`rounded-full px-3 py-0.5 text-xs font-semibold ${schedule.enabled ? "bg-teal/10 text-navy" : "bg-slate-100 text-slate-600"}`}>
          {schedule.enabled ? "On: runs every day" : "Paused"}
        </span>
      </div>

      <dl className="grid gap-x-4 gap-y-1 text-sm text-slate-700 sm:grid-cols-[auto_1fr]">
        <dt className="font-medium text-slate-500">Every day at</dt>
        <dd>{schedule.local_time} ({schedule.time_zone})</dd>
        <dt className="font-medium text-slate-500">Next run</dt>
        <dd>
          {schedule.enabled ? schedule.next_run_local : "none (paused)"}
          {schedule.enabled && !schedulerRunning ? (
            <span className="block text-amber-900">⚠️ The scheduler is not running, so this will be missed unless you start it.</span>
          ) : null}
        </dd>
        <dt className="font-medium text-slate-500">Rows analysed</dt>
        <dd>{PERIOD_LABELS[schedule.report_period]}{schedule.period_date ? `: ${schedule.period_date}` : ""}</dd>
        <dt className="font-medium text-slate-500">Source</dt>
        <dd>
          {schedule.drive_file_name ?? schedule.drive_file_id}{" "}
          {schedule.drive_link ? <a className="link" href={schedule.drive_link} target="_blank" rel="noreferrer">Open in Drive</a> : null}
        </dd>
        <dt className="font-medium text-slate-500">Columns</dt>
        <dd>
          value <code>{config.value_column}</code>
          {config.category_column ? <>, category <code>{config.category_column}</code></> : null}
          {config.date_column ? <>, date <code>{config.date_column}</code></> : null}
          {config.currency ? <>, currency {config.currency}</> : null}
        </dd>
        <dt className="font-medium text-slate-500">Project</dt>
        <dd>{schedule.project_name ?? "—"}</dd>
        <dt className="font-medium text-slate-500">Sent to</dt>
        <dd>Your connected Telegram chat</dd>
      </dl>

      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn-primary" disabled={working !== null}
          aria-busy={working === "run"}
          onClick={() => act("run", async () => setCurrent(await runScheduleNow(schedule.id, newRequestId())))}>
          {working === "run" ? "Starting…" : "Run now"}
        </button>
        <button type="button" className="btn-secondary" disabled={working !== null}
          onClick={() => act("enable", () => setScheduleEnabled(schedule.id, !schedule.enabled))}>
          {schedule.enabled ? "Pause" : "Turn the daily run on"}
        </button>
        <button type="button" className="btn-secondary" disabled={working !== null} onClick={() => setEditing(true)}>
          Change settings
        </button>
        <button type="button" className="btn-secondary" disabled={working !== null}
          onClick={() => {
            if (window.confirm(`Delete "${schedule.name}" and its run history? Saved analyses and reports stay.`)) {
              act("delete", () => deleteSchedule(schedule.id));
            }
          }}>
          Delete
        </button>
      </div>
      {error ? <p className="text-sm text-red-900" role="alert">{error}</p> : null}
      {current ? <RunProgress run={current} /> : null}

      <RunHistory runs={runs} onChanged={() => loadRuns()} />
    </section>
  );
}

const STEP_ICON = { done: "✅", current: "⚙️", todo: "○", failed: "❌", skipped: "–" } as const;

function RunProgress({ run }: { run: AutomationRun }) {
  const about = describeRunStatus(run.status);
  return (
    <div className="rounded-lg bg-surface p-4" role="status" aria-live="polite">
      <p className="font-semibold text-navy">
        Run now {run.reference}: {about.icon} {about.label}
        {run.reused ? " (this click was already received)" : ""}
      </p>
      <ol className="mt-2 grid gap-1 text-sm sm:grid-cols-4">
        {runSteps(run).map((step) => (
          <li key={step.label} className={step.state === "todo" || step.state === "skipped" ? "text-slate-400" : "text-navy"}>
            <span aria-hidden="true">{STEP_ICON[step.state]}</span> {step.label}
            <span className="sr-only"> ({step.state})</span>
          </li>
        ))}
      </ol>
      {run.error_message ? <p className="mt-2 text-sm text-red-900">{run.error_message}</p> : null}
    </div>
  );
}

// ---- 3. Run history ------------------------------------------------------------------------

const TONES = { neutral: "text-slate-700", good: "text-teal-dark", warn: "text-amber-900", bad: "text-red-900" } as const;

function RunHistory({ runs, onChanged }: { runs: Loadable<AutomationRun[]>; onChanged: () => void }) {
  return (
    <div className="space-y-2">
      <h3 className="font-semibold text-navy">Run history</h3>
      {runs.status === "error" ? (
        <StatusMessage tone="error" title="Could not load the run history"><p>{runs.message}</p></StatusMessage>
      ) : runs.status !== "success" ? (
        <StatusMessage tone="loading" title="Loading the run history…" />
      ) : runs.data.length === 0 ? (
        <p className="text-sm text-slate-600">No runs yet. Press <strong>Run now</strong> to try it.</p>
      ) : (
        <ol className="space-y-2">
          {runs.data.map((run) => <RunRow key={run.id} run={run} onChanged={onChanged} />)}
        </ol>
      )}
    </div>
  );
}

function RunRow({ run, onChanged }: { run: AutomationRun; onChanged: () => void }) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const status = describeRunStatus(run.status);
  const delivery = describeDelivery(run.delivery_status);
  const action = deliveryAction(run);
  const summary = run.summary;

  async function deliver(sendAgain: boolean) {
    if (sendAgain && !window.confirm("It may already be in your Telegram chat. Check first. Send it again anyway?")) return;
    setWorking(true);
    setError(null);
    try {
      await retryRunDelivery(run.id, sendAgain);
      onChanged();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  return (
    <li className="rounded-lg border border-slate-200 px-4 py-3 text-sm">
      <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <strong className={TONES[status.tone]}><span aria-hidden="true">{status.icon}</span> {status.label}</strong>
        <span className="text-slate-500">{run.reference}</span>
        <span className="text-slate-600">
          {run.trigger === "scheduled" ? `Scheduled: ${run.scheduled_for_local}` : `Run now: ${formatDateTime(run.created_at)}`}
        </span>
        {run.stalled ? <span className="text-amber-900">Stopped part-way; the scheduler will continue it.</span> : null}
      </p>
      <p className="text-slate-600">{run.period_label}
        {run.rows_in_source !== null ? ` · ${run.rows_in_period ?? "?"} of ${run.rows_in_source} rows` : ""}
        {run.source?.unreadable_dates ? ` · ${run.source.unreadable_dates} unreadable dates` : ""}
      </p>
      {summary?.status === "completed" ? (
        <p className="text-navy">
          {summary.record_count} records · total {formatAmountShort(summary.total, summary.currency)} · average{" "}
          {formatAmountShort(summary.average, summary.currency)}
          {summary.by_category?.length ? ` · ${summary.by_category.map((c) => `${c.category} ${formatAmountShort(c.total, summary.currency)}`).join(", ")}` : ""}
        </p>
      ) : null}
      {run.error_message ? <p className="text-red-900">{run.error_message}</p> : null}
      <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className={TONES[delivery.tone]}>Telegram: {delivery.label}</span>
        {run.analysis_id ? <Link className="link" href={`/analyses/${encodeURIComponent(run.analysis_id)}`}>Open analysis</Link> : null}
        {run.report_id ? <Link className="link" href="/reports">Open reports</Link> : null}
        {action === "retry" ? (
          <button type="button" className="btn-secondary text-xs" disabled={working} onClick={() => deliver(false)}>
            {working ? "Sending…" : "Retry sending"}
          </button>
        ) : action === "send_again" ? (
          <button type="button" className="btn-secondary text-xs" disabled={working} onClick={() => deliver(true)}>
            {working ? "Sending…" : "Send again"}
          </button>
        ) : null}
      </p>
      {[run.delivery.summary?.error, run.delivery.pdf?.error].filter(Boolean).map((text) => (
        <p key={text} className="text-xs text-slate-600">{text}</p>
      ))}
      {error ? <p className="text-red-900" role="alert">{error}</p> : null}
    </li>
  );
}
