// Types that mirror the ZANYRA Mini backend's real responses (backend/app).
// They describe what the backend returns; they never add or compute values.

export type DatasetProfile = {
  rows: number;
  columns: number;
  column_names: string[];
  data_types: Record<string, string>;
  missing_values: Record<string, number>;
  missing_percent: Record<string, number>;
  duplicate_rows: number;
  infinite_values: number;
  preview: Record<string, unknown>[];
};

// POST /upload
export type UploadResponse = {
  dataset_id: string;
  filename: string;
  profile: DatasetProfile;
};

// GET /history (one item)
export type DatasetSummary = {
  id: string;
  filename: string;
  created_at: string;
  analyzed: boolean;
};

// GET /datasets/{dataset_id}
export type DatasetRecord = {
  id: string;
  filename: string;
  // Missing when the record comes straight from POST /upload.
  created_at?: string;
  profile: DatasetProfile;
};

// The shared envelope every agent returns (backend/app/handoff.py).
// A request that needs clarification has result = null and one or more questions.
export type AgentEnvelope<R> = {
  agent: string;
  task_id: string;
  status: "completed" | "needs_clarification";
  dataset_id: string;
  filename: string;
  result: R | null;
  warnings: string[];
  questions: string[];
  definitions?: AnalyticsDefinitions | Record<string, unknown> | null;
};

// What the person chose on the dashboard. Sent to the agents unchanged.
export type AnalysisSettings = {
  value_column: string;
  category_column: string | null;
  date_column: string | null;
  currency: string | null;
  // null = not decided yet (the backend asks if the file has duplicate rows).
  remove_duplicates: boolean | null;
};

export type AnalyticsDefinitions = {
  operation: string;
  value_column: string;
  currency: string | null;
  category_column: string | null;
  date_column: string | null;
  date_format: string | null;
  time_grain: string | null;
  rows_in_file: number;
  rows_included: number;
  filters: string[];
  average: string;
  preparation_actions: string[];
};

// POST /agents/analytics -> result
export type AnalyticsResult = {
  metrics: {
    record_count: number | null;
    total: number | null;
    average_per_record: number | null;
  };
  category_totals?: { category: string; total: number; records: number }[];
  period_totals?: {
    period: string;
    total: number;
    records: number;
    first_date: string;
    last_date: string;
  }[];
  period_comparison?: {
    previous_period: string;
    current_period: string;
    absolute_change: number | null;
    percentage_change: number | null;
  } | null;
  category_changes?: {
    category: string;
    change: number;
    share_of_change_percent: number | null;
  }[];
};

export type ChartType = "bar" | "line" | "histogram";

export type Artifact = {
  format: string;
  media_type: string;
  filename: string;
  size_bytes: number;
  download_url: string;
  // Week 10, saved analyses only: where the file is kept in the private
  // bucket, and a fresh short-lived link made for this page view.
  storage_path?: string;
  signed_url?: string | null;
  missing?: boolean;
};

// POST /agents/visualization -> result
export type VisualizationResult = {
  chart_id: string;
  chart_type: ChartType;
  title: string;
  chart_data: {
    chart_type: ChartType;
    title: string;
    label_axis: string;
    value_axis: string;
    labels: string[];
    values: number[];
    source: string;
    unit: string | null;
    footnote: string;
  };
  artifacts: Artifact[];
};

// POST /agents/insight -> result
export type InsightResult = {
  mode: "ai" | "local" | "fallback";
  model: string | null;
  notice: string;
  fallback_reason: string | null;
  headline: string;
  insights: { text: string; fact_ids: string[] }[];
  follow_up_questions: string[];
  facts: { id: string; text: string }[];
};

// POST /agents/report -> result (only the fields the dashboard shows)
export type ReportResult = {
  report_id: string;
  mode: "ai" | "local" | "fallback";
  model: string | null;
  notice: string;
  fallback_reason: string | null;
  title: string;
  kpis: { metric: string; value: string }[];
  artifacts: Artifact[];
};
