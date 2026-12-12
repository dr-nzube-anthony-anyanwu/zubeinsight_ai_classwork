// The ONE place that talks to the FastAPI backend. Pages and components call
// these functions; none of them builds a URL or calls fetch() itself.
//
// Week 10: every call goes to a signed-in /app/... route and carries the
// user's Supabase access token. The backend checks that token with Supabase
// and decides what this user may see. The browser never says who owns what.
import { artifactHref, describeHttpError, signedStorageHref, unreachableMessage } from "@/lib/format";
import { getAccessToken, SUPABASE_URL } from "@/lib/supabase";
import type { AnalysisSettings, Artifact, InsightResult, AgentEnvelope } from "@/types/analytics";
import type {
  AnalysisSummary,
  AutomationRun,
  AutomationStatus,
  DownloadLink,
  Me,
  Project,
  ProjectDetail,
  SavedAnalysis,
  SavedDataset,
  SavedReport,
  Schedule,
  ScheduleSettings,
  TelegramEvent,
  TelegramLinkCode,
  TelegramStatus,
} from "@/types/memory";

// Public on purpose: it is only the backend's address. Never put a secret in a
// NEXT_PUBLIC_ variable: Next.js copies those into the browser's JavaScript.
export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8041"
).replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  if (!token) {
    throw new ApiError(401, "You are signed out. Sign in again to continue.");
  }

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  } catch (error) {
    if (isAbortError(error)) throw error;
    // fetch() only throws when there is no HTTP answer at all: the backend is
    // stopped, the address is wrong, or the browser blocked it (CORS).
    throw new ApiError(0, unreachableMessage(API_BASE_URL));
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      // Not JSON: describeHttpError falls back to the status code.
    }
    throw new ApiError(response.status, describeHttpError(response.status, body));
  }

  return (await response.json()) as T;
}

function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

const id = (value: string) => encodeURIComponent(value);

// A new id for each click. If the same request reaches the backend twice
// (a double click, a retried network call), it is saved only once.
export function newRequestId(): string {
  return crypto.randomUUID();
}

// ---- Who am I -----------------------------------------------------------

export function getMe(signal?: AbortSignal): Promise<Me> {
  return request<Me>("/app/me", { signal });
}

// ---- Projects -----------------------------------------------------------

export function listProjects(signal?: AbortSignal): Promise<Project[]> {
  return request<Project[]>("/app/projects", { signal });
}

export function createProject(name: string, description: string): Promise<Project> {
  // No owner here: the backend takes the owner from the verified token.
  return postJson<Project>("/app/projects", { name, description });
}

export function getProject(projectId: string, signal?: AbortSignal): Promise<ProjectDetail> {
  return request<ProjectDetail>(`/app/projects/${id(projectId)}`, { signal });
}

// ---- Datasets -----------------------------------------------------------

// Multipart form with the field name "file", into one project.
export function uploadProjectDataset(projectId: string, file: File, signal?: AbortSignal): Promise<SavedDataset> {
  const form = new FormData();
  form.append("file", file);
  // No Content-Type header: the browser adds the multipart boundary itself.
  return request<SavedDataset>(`/app/projects/${id(projectId)}/datasets`, { method: "POST", body: form, signal });
}

export function getDataset(datasetId: string, signal?: AbortSignal): Promise<SavedDataset> {
  return request<SavedDataset>(`/app/datasets/${id(datasetId)}`, { signal });
}

// ---- Analyses -----------------------------------------------------------

// Runs the Analytics and Visualization Agents ON THE BACKEND and saves the
// results. Returns the saved record (completed, needs_clarification or failed).
export function runSavedAnalysis(
  projectId: string,
  datasetId: string,
  settings: AnalysisSettings,
  requestId: string,
  signal?: AbortSignal,
): Promise<SavedAnalysis> {
  return postJson<SavedAnalysis>(
    "/app/analyses",
    { project_id: projectId, dataset_id: datasetId, request_id: requestId, ...settings },
    signal,
  );
}

export function listAnalyses(projectId?: string, signal?: AbortSignal): Promise<AnalysisSummary[]> {
  const query = projectId ? `?project_id=${id(projectId)}` : "";
  return request<AnalysisSummary[]>(`/app/analyses${query}`, { signal });
}

// Opens a SAVED analysis. This never runs an agent.
export function getAnalysis(analysisId: string, signal?: AbortSignal): Promise<SavedAnalysis> {
  return request<SavedAnalysis>(`/app/analyses/${id(analysisId)}`, { signal });
}

export function explainAnalysis(analysisId: string, useAi: boolean): Promise<AgentEnvelope<InsightResult>> {
  return postJson(`/app/analyses/${id(analysisId)}/insight`, { use_ai: useAi });
}

// ---- Reports ------------------------------------------------------------

export function createReport(analysisId: string, useAi: boolean, requestId: string): Promise<SavedReport> {
  return postJson<SavedReport>(`/app/analyses/${id(analysisId)}/reports`, { use_ai: useAi, request_id: requestId });
}

export function listReports(signal?: AbortSignal): Promise<SavedReport[]> {
  return request<SavedReport[]>("/app/reports", { signal });
}

// A NEW one-minute link, asked for at the moment of download.
export function getReportDownloadLink(reportId: string): Promise<DownloadLink> {
  return request<DownloadLink>(`/app/reports/${id(reportId)}/download-link`);
}

// ---- Week 11: Telegram assistant ------------------------------------------

// Bot, gateway and database checks, plus this account's link (if any).
export function getTelegramStatus(signal?: AbortSignal): Promise<TelegramStatus> {
  return request<TelegramStatus>("/app/telegram/status", { signal });
}

// refreshToken belongs to a NEW session made by confirming the password
// (see confirmPasswordForTelegram). It becomes Telegram's own session.
export function createTelegramLinkCode(refreshToken: string): Promise<TelegramLinkCode> {
  return postJson<TelegramLinkCode>("/app/telegram/link-code", { refresh_token: refreshToken });
}

export function unlinkTelegram(): Promise<{ unlinked: boolean }> {
  return postJson<{ unlinked: boolean }>("/app/telegram/unlink", {});
}

export function listTelegramActivity(limit = 50, signal?: AbortSignal): Promise<TelegramEvent[]> {
  return request<TelegramEvent[]>(`/app/telegram/activity?limit=${limit}`, { signal });
}

// ---- Week 12: autonomous analytics -----------------------------------------

// Telegram link, Google Drive connection, scheduler heartbeat, database.
export function getAutomationStatus(signal?: AbortSignal): Promise<AutomationStatus> {
  return request<AutomationStatus>("/app/automation/status", { signal });
}

export function listSchedules(signal?: AbortSignal): Promise<Schedule[]> {
  return request<Schedule[]>("/app/automation/schedules", { signal });
}

export function createSchedule(projectId: string, settings: ScheduleSettings, enabled: boolean): Promise<Schedule> {
  return postJson<Schedule>("/app/automation/schedules", { project_id: projectId, enabled, ...settings });
}

export function updateSchedule(scheduleId: string, settings: ScheduleSettings): Promise<Schedule> {
  return postJson<Schedule>(`/app/automation/schedules/${id(scheduleId)}`, settings);
}

export function setScheduleEnabled(scheduleId: string, enabled: boolean): Promise<Schedule> {
  return postJson<Schedule>(`/app/automation/schedules/${id(scheduleId)}/enabled`, { enabled });
}

export function deleteSchedule(scheduleId: string): Promise<{ deleted: boolean }> {
  return postJson<{ deleted: boolean }>(`/app/automation/schedules/${id(scheduleId)}/delete`, {});
}

// requestKey: made fresh for each click, so a double click is ONE run.
export function runScheduleNow(scheduleId: string, requestKey: string): Promise<AutomationRun> {
  return postJson<AutomationRun>(`/app/automation/schedules/${id(scheduleId)}/run`, { request_key: requestKey });
}

export function listRuns(scheduleId: string, limit = 20, signal?: AbortSignal): Promise<AutomationRun[]> {
  return request<AutomationRun[]>(`/app/automation/runs?schedule_id=${id(scheduleId)}&limit=${limit}`, { signal });
}

export function getRun(runId: string, signal?: AbortSignal): Promise<AutomationRun> {
  return request<AutomationRun>(`/app/automation/runs/${id(runId)}`, { signal });
}

// Sends what was not sent. Never runs the agents again.
export function retryRunDelivery(runId: string, sendAgain: boolean): Promise<AutomationRun> {
  return postJson<AutomationRun>(`/app/automation/runs/${id(runId)}/deliver`, { send_again: sendAgain });
}

// ---- Files --------------------------------------------------------------

// A SAVED chart (it has a storage_path) is shown only through its fresh
// short-lived link to our own Supabase storage. Anything else falls back to
// the backend's download path.
export function artifactUrl(artifact: Artifact | null | undefined): string | null {
  if (!artifact) return null;
  if (artifact.storage_path) return signedStorageHref(SUPABASE_URL, artifact.signed_url);
  return artifactHref(API_BASE_URL, artifact.download_url);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
