// Week 10: the SAVED records the backend returns from /app/... routes
// (backend/app/application_memory.py). Types only; nothing is computed here.
import type {
  AgentEnvelope,
  AnalysisSettings,
  AnalyticsResult,
  DatasetProfile,
  InsightResult,
  VisualizationResult,
} from "@/types/analytics";

export type Me = { id: string; email: string | null; display_name: string };

// Week 11: where a saved record came from. Telegram (Week 11) and scheduled
// automation (Week 12) work is saved in the
// same tables as web work, so it shows up everywhere on the dashboard.
export type RecordSource = "web" | "telegram" | "automation";

export type Project = {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
};

export type SavedDataset = {
  id: string;
  project_id: string;
  project_name: string | null;
  filename: string;
  size_bytes: number;
  sha256: string;
  source: RecordSource;
  created_at: string;
  profile: DatasetProfile;
};

export type AnalysisStatus = "running" | "completed" | "needs_clarification" | "failed";
export type ReportStatus = "generating" | "ready" | "failed";

export type AnalysisSummary = {
  id: string;
  project_id: string;
  project_name: string | null;
  dataset_id: string;
  dataset_filename: string | null;
  status: AnalysisStatus;
  source: RecordSource;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  ready_reports: number;
};

export type ProjectDetail = Project & {
  datasets: SavedDataset[];
  analyses: AnalysisSummary[];
};

// One chart as saved: drawn and stored, skipped (column not chosen),
// a question from the agent, or failed (with the reason).
export type ChartOutcome =
  | { status: "completed"; envelope: AgentEnvelope<VisualizationResult> }
  | { status: "needs_clarification"; envelope: AgentEnvelope<VisualizationResult> }
  | { status: "skipped"; reason: string }
  | { status: "failed"; message: string };

export type SavedReport = {
  id: string;
  analysis_id: string;
  project_id: string | null;
  project_name: string | null;
  dataset_filename: string | null;
  status: ReportStatus;
  source: RecordSource;
  title: string | null;
  filename: string | null;
  size_bytes: number | null;
  mode: "ai" | "local" | "fallback" | null;
  model: string | null;
  notice: string | null;
  fallback_reason: string | null;
  use_ai: boolean | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  // true when a repeated click returned the first record.
  reused?: boolean;
};

export type SavedAnalysis = {
  id: string;
  project_id: string;
  project_name: string | null;
  dataset_id: string;
  dataset_filename: string | null;
  dataset_profile: DatasetProfile | null;
  status: AnalysisStatus;
  source: RecordSource;
  request_config: AnalysisSettings;
  result: {
    analytics: AgentEnvelope<AnalyticsResult>;
    charts: Partial<Record<"bar" | "line" | "histogram", ChartOutcome>>;
  } | null;
  insight: AgentEnvelope<InsightResult> | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  reports: SavedReport[];
  reused: boolean;
};

export type DownloadLink = { url: string; expires_in: number; filename: string };

// ---- Week 11: Telegram assistant (backend/app/telegram_service.py) -------

export type TelegramStatus = {
  bot: { configured: boolean; username: string | null; link: string | null; error: string | null };
  gateway_running: boolean;
  bridge_configured: boolean;
  database: { ready: boolean; message: string | null };
  link: {
    telegram_user_id: string;
    telegram_username: string | null;
    linked_at: string;
    selected_project: string | null;
  } | null;
  pending_code_expires_at: string | null;
};

export type TelegramLinkCode = {
  code: string;
  expires_at: string;
  bot: TelegramStatus["bot"];
};

export type TelegramEventKind =
  | "linked" | "unlinked"
  | "message_in" | "message_out"
  | "project_selected"
  | "dataset_received" | "dataset_rejected"
  | "analysis_completed" | "analysis_needs_clarification" | "analysis_failed"
  | "report_ready" | "report_failed"
  | "report_sent" | "report_send_failed" | "report_send_unknown";

export type TelegramEvent = {
  id: string;
  kind: TelegramEventKind;
  text: string;
  project_id: string | null;
  dataset_id: string | null;
  analysis_id: string | null;
  report_id: string | null;
  telegram_message_id: number | null;
  created_at: string;
};

// ---- Week 12: autonomous analytics (backend/app/automation_routes.py) -----

export type ReportPeriod = "full_dataset" | "previous_day" | "specific_day";
export type RunStatus = "queued" | "running" | "succeeded" | "no_data" | "failed" | "skipped";
export type DeliveryStatus = "pending" | "sending" | "sent" | "failed" | "uncertain" | "not_needed";

export type AutomationStatus = {
  telegram: { linked: boolean; username: string | null };
  google: {
    client_file_ready: boolean;
    client_problem: string | null;
    connected: boolean;
    owner_is_you: boolean;
    owner_email: string | null;
    connected_at: string | null;
    reconnect_required: boolean;
    last_error: string | null;
    dataset_file: { id: string; name: string | null; link: string | null; folder_link: string | null } | null;
    connect_command: string;
  };
  scheduler: { running: boolean; last_check_at: string | null; seconds_since_check: number | null };
  database: { ready: boolean; message: string | null };
  default_time_zone: string;
};

export type AnalysisConfig = {
  value_column: string;
  category_column: string | null;
  date_column: string | null;
  currency: string | null;
  remove_duplicates: boolean | null;
};

export type Schedule = {
  id: string;
  name: string;
  project_id: string;
  project_name: string | null;
  drive_file_id: string;
  drive_file_name: string | null;
  drive_link: string | null;
  analysis_config: AnalysisConfig;
  report_period: ReportPeriod;
  period_date: string | null;
  local_time: string;
  time_zone: string;
  use_ai: boolean;
  enabled: boolean;
  next_run_at: string | null;
  next_run_local: string | null;
  created_at: string;
  updated_at: string;
};

// What the form sends. No owner and no Drive file: the backend takes the
// owner from the sign-in and the file from this computer's Google connection.
export type ScheduleSettings = AnalysisConfig & {
  name: string;
  local_time: string;
  time_zone: string;
  report_period: ReportPeriod;
  period_date: string | null;
  use_ai: boolean;
};

export type DeliveryPart = {
  status: "sending" | "sent" | "failed" | "uncertain";
  message_id?: number;
  error?: string;
};

export type AutomationRun = {
  id: string;
  reference: string;
  schedule_id: string;
  trigger: "scheduled" | "manual";
  scheduled_for: string | null;
  scheduled_for_local: string | null;
  status: RunStatus;
  stage: string;
  report_period: ReportPeriod;
  period_start: string | null;
  period_end: string | null;
  period_label: string;
  time_zone: string;
  source: { name?: string; modified_time?: string; sha256?: string; web_link?: string; unreadable_dates?: number };
  rows_in_source: number | null;
  rows_in_period: number | null;
  dataset_id: string | null;
  analysis_id: string | null;
  report_id: string | null;
  summary: {
    status: string;
    value_column?: string;
    currency?: string | null;
    record_count?: number;
    total?: number;
    average?: number;
    by_category?: { category: string; total: number }[];
  } | null;
  delivery_status: DeliveryStatus;
  delivery: { summary?: DeliveryPart; pdf?: DeliveryPart };
  attempts: number;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  stalled: boolean;
  reused?: boolean;
};
