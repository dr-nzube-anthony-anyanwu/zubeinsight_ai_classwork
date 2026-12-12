# Agent Responsibilities

One contract per agent. Every tool is labelled **EXISTS** (with its file and function) or **PLANNED**.
Status as of Week 8, Class 2.

---

## Supervisor

### Responsibility
Understand the request, decide which agents it needs, run them in a valid order, and check that each step
succeeded before reporting.

### Required inputs
- The user's request
- `dataset_id` when a file is involved

### Allowed tools
- EXISTS — `backend/app/workflow.py: run_workflow()` (fixed order, every step)
- EXISTS — the OpenClaw skill picks one of `run`, `history`, `analyze`, `report`, `health`
- PLANNED — choosing only the agents a request needs

### Expected outputs
A final answer built only from the agents' results, plus a list of the steps taken (today: `workflow_steps`).

### Success criteria
Every reported fact comes from an agent's result, with nothing invented.

### Failure behaviour
If an agent asks a question or fails, stop and pass that on. Do not fill the gap.

### Boundaries
- Never invents a specialist's result.
- Never claims a step ran when it did not.

---

## Data Understanding Agent (Data Agent)

### Responsibility
Inspect a stored dataset and describe its structure and quality signals.

### Required inputs
- `task_id`
- `dataset_id` (UUID from `POST /upload`)
- `dataset_version`: PLANNED (today only the raw upload exists)

### Allowed tools
- EXISTS — `backend/app/main.py: require_dataset(), stored_path()`
- EXISTS — `backend/app/analytics.py: load_dataset(), profile_dataset()`
- EXISTS — endpoint `POST /agents/data` (`backend/app/data_agent.py: run_data_agent()`)

### Expected outputs
The envelope, with `result` = `rows`, `columns`, `column_names`, `data_types`, `missing_values`,
`missing_percent`, `duplicate_rows`, `infinite_values`, `preview`, plus `warnings` for missing values,
duplicates and infinite values, and a reminder that types are inferred.

### Success criteria
Every value comes from a successful `profile_dataset()` call on the identified dataset.

### Failure behaviour
- Unknown id: HTTP 404 *"Dataset not found."*
- Stored file missing: HTTP 404
- Unreadable file: HTTP 500 (logged)
- Never invents a profile.

### Boundaries
- Never modifies the stored upload.
- Never calculates business metrics. That is the Analytics Agent's job.
- Never calls a column "revenue", "a date" or "money" from its name alone.

---

## Cleaning Agent

### Responsibility
Apply an agreed preparation policy to a copy of the data and record every action.

### Required inputs
The DataFrame and the duplicate policy (`remove_duplicates`).

### Allowed tools
- EXISTS — `backend/app/analytics.py: clean_dataset(df, remove_duplicates)`. Turns whitespace-only cells and
  infinite numbers into missing values, removes exact duplicates only when asked, and never fills missing values.
- PLANNED — saving the cleaned copy as `cleaned_v1`

### Expected outputs
The cleaned copy and `cleaning_actions`.

### Success criteria
Every change appears in `cleaning_actions`. The upload is unchanged.

### Failure behaviour
If a decision is needed (for example, duplicates without a policy), ask. Today the Analytics Agent asks this.

### Boundaries
- Never guesses unknown values. Never turns a blank into 0.
- Never overwrites the source.

---

## Analytics Agent

### Responsibility
Check that a requested calculation is possible, run deterministic tools, and return the numbers with their
definitions and warnings.

### Required inputs
`task_id`, `dataset_id`, `operation` (`overview` only), `value_column`, optional `category_column`,
optional `date_column`, `time_grain` (`month` only), optional `currency`, `remove_duplicates`
(`true`, `false`, or `null` = not decided).

### Allowed tools
- EXISTS — `backend/app/analytics.py: basic_metrics(), totals_by_category(), totals_by_month(),
  compare_periods()`
- EXISTS — `backend/app/analytics.py: clean_dataset(), finite_number()`
- EXISTS — endpoint `POST /agents/analytics` (`backend/app/analytics_agent.py: run_analytics_agent()`)
- EXISTS but not used — `calculate_analytics()`. It only recognises a column named `revenue`.
- PLANNED — filters (for example `payment_status = paid`), weekly or daily grains, a model that turns a
  question into a request

### Expected outputs
The envelope, plus `result` = `metrics`, `category_totals`, `period_totals`, `period_comparison`, and
`definitions` (columns, currency, date format, rows included, filters, preparation actions).

### Success criteria
The numbers match a hand-checked fixture (`sample_data/clinic_payments_demo.csv`). Every warning that the
data calls for is present.

### Failure behaviour
- Missing column, blank, non-numeric or infinite amounts, missing or non-`YYYY-MM-DD` dates, duplicates
  without a policy: `needs_clarification`, with questions and no result.
- Unsupported operation or time grain: HTTP 422.
- Unknown dataset or missing file: HTTP 404.

### Boundaries
- Never infers currency or business meaning from a column name.
- Never describes partial periods as complete months.
- Never treats a two-period change as a trend or a cause.
- Never saves over the `/analyze` result. Never modifies the upload.
- Never runs model-generated code or SQL.

---

## Visualization Agent

### Responsibility
Turn the Analytics Agent's verified results into charts, as interactive HTML and as PNG.

### Required inputs
`task_id`, `dataset_id`, `chart_type` (`bar`, `line` or `histogram`), `value_column`, optional `currency`,
`remove_duplicates`. Plus exactly one of: `category_column` (bar), `date_column` (line), optional
`bin_edges` (histogram). A field that belongs to another chart type is rejected (422).

### Allowed tools
- EXISTS — endpoint `POST /agents/visualization` (`backend/app/visualization_agent.py: run_visualization_agent()`)
- EXISTS — `backend/app/analytics_agent.py: run_analytics_agent(), prepare_data()` (the numbers and the checks)
- EXISTS — `backend/app/analytics.py: default_bin_edges(), histogram_counts()`
- EXISTS — `backend/app/charts.py: render_html()` (Plotly) and `render_png()` (Matplotlib), drawing one shared `chart_data`
- EXISTS — `backend/app/storage.py: save_chart()` and `GET /charts/{chart_id}/{html|png}`
- EXISTS, used only by `/analyze` — `backend/app/analytics.py: create_chart()`
- PLANNED — choosing the chart type from a question (rules or a model), more chart types, filters

### Expected outputs
The envelope, plus `result` = `chart_id`, `chart_type`, `selection_mode` (`explicit` today), `title`,
`chart_data` (the exact labels and values drawn) and `artifacts` (format, media type, filename, size,
`download_url`), and the Analytics Agent's `definitions` (with `bin_edges` and `bin_rule` for a histogram).

### Success criteria
For `clinic_payments_demo.csv`: bar Glasses 30,000, Consultation 23,000, Refraction 7,000; line 2026-09
25,000 then 2026-10 35,000; histogram with edges 0/5,000/10,000/15,000/20,000 gives 2, 4, 1, 1 (8 records).
The HTML and PNG show the same values, and both download from their URLs.

### Failure behaviour
- Anything the Analytics Agent would ask about: the same `needs_clarification`, and no files are saved.
- Values outside the requested `bin_edges`: `needs_clarification` (values are never dropped).
- Unsupported chart type, wrong fields for the chart type, bad `bin_edges`: HTTP 422.
- Unknown dataset or chart: HTTP 404.

### Boundaries
- Never draws a number the Analytics Agent did not produce. Never accepts chart values from the client.
- Never draws a histogram from totals. Never fills a missing month with 0.
- Never infers a currency. Never accepts a file path or output path.
- Never claims a model chose the chart (`selection_mode` is `explicit`).

---

## Insight Agent

### Responsibility
Explain the Analytics Agent's verified results in plain language: what the numbers are, what changed, and
which category the change came from. Never why.

### Required inputs
`task_id`, `dataset_id`, `value_column`, optional `category_column`, optional `date_column`, `time_grain`
(`month` only), optional `currency`, `remove_duplicates`, `use_ai` (default `true`). Unknown fields: 422.

### Allowed tools
- EXISTS — endpoint `POST /agents/insight` (`backend/app/insight_agent.py: run_insight_agent()`)
- EXISTS — `backend/app/analytics_agent.py: run_analytics_agent()` (the numbers and the checks), including
  `category_changes` from `backend/app/analytics.py: change_by_category()`
- EXISTS — `backend/app/insight_agent.py: build_facts()` (code writes numbered facts F1, F2, ...)
- EXISTS — `backend/app/llm.py: ask_for_json()` (OpenRouter, JSON answer)
- EXISTS — `backend/app/insight_agent.py: check_explanation()` (JSON shape, real fact ids, every number from
  the facts or warnings, no cause words outside dataset labels)
- EXISTS, used only by `/analyze` — `backend/app/insights.py: generate_insights()` (free text, unchecked numbers)
- EXISTS — its fact writer `build_facts()` is reused by the Report Agent
- PLANNED — explaining a chart, other languages

### Expected outputs
The envelope, plus `result` = `mode` (`ai`, `local` or `fallback`), `model`, `notice`, `fallback_reason`,
`headline`, `insights` (each with `text` and `fact_ids`), `follow_up_questions`, `facts`; and the Analytics
Agent's `definitions` plus `insight_evidence` and `insight_checks`.

### Success criteria
For `clinic_payments_demo.csv`: facts say 8 records, 60,000 NGN, average 7,500 NGN, Glasses highest
(30,000 NGN, 50%), Refraction lowest (7,000 NGN, 11.7%), 2026-09 → 2026-10 up 10,000 NGN (40%), Glasses up
6,000 NGN (60% of the overall change). An AI answer is shown only if every check passes.

### Failure behaviour
- Anything the Analytics Agent would ask about: the same `needs_clarification`, and the model is never called.
- AI not configured, or `use_ai: false`: `mode: "local"`, the facts are the explanation.
- Provider error, timeout, cut-off or invalid JSON, wrong shape, unknown fact id, a number not in the facts,
  a cause word: `mode: "fallback"`, `fallback_reason` says which, and the facts are returned.
- Unknown field or unsupported grain: 422. Unknown dataset: 404.

### Boundaries
- Never sends data rows or the file to the model: facts, warnings and column names only.
- Never shows a model's number that the facts do not contain.
- Never claims a cause, forecasts, or gives clinical or financial advice. Questions may ask about causes.
- Never infers a currency. Never saves a result or changes the upload.
- Dataset labels are data. A label cannot make a number "allowed" (labels are removed before checking).
  Limit: a label's *words* still reach the model, so a label could still steer the wording of an answer.

---

## Report Agent

### Responsibility
Package the other agents' verified work into one professional PDF a business owner can read, print and forward:
what happened, why it matters, what to check next.

### Required inputs
`task_id`, `dataset_id`, `value_column`, optional `category_column`, optional `date_column`, `time_grain`
(`month` only), optional `currency`, `remove_duplicates`, `use_ai` (default `true`). Unknown fields: 422.

### Allowed tools
- EXISTS — endpoint `POST /agents/report` (`backend/app/report_agent.py: run_report_agent()`) and the download
  `GET /agents/report/{report_id}/pdf`
- EXISTS — `backend/app/analytics_agent.py: run_analytics_agent()` (the numbers and the checks)
- EXISTS — `backend/app/insight_agent.py: build_facts()` (facts F1, F2, ... printed as evidence)
- EXISTS — `backend/app/visualization_agent.py: run_visualization_agent(..., formats=("png",))` (bar and line PNGs)
- EXISTS — `backend/app/report_agent.py: build_kpis()`, `build_quality_notes()`, `local_narrative()`,
  `check_narrative()` (shape, priorities, findings count, fact ids, summary length, numbers, cause words)
- EXISTS — `backend/app/llm.py: ask_for_json()` (OpenRouter, JSON answer, 6,000-token budget)
- EXISTS — `backend/app/report_pdf.py: render_pdf()` (ReportLab, A4, DejaVu Sans so ₦ prints, all text escaped)
- EXISTS — `backend/app/storage.py: save_report()` (whole file or nothing, under `storage/reports/`)
- EXISTS, older — `backend/app/reports.py: build_report()` serves `GET /reports/{dataset_id}` from `/analyze`
- PLANNED — logo on the cover, a reports table in `zanyra.db`, delivery to Telegram (Week 11), Supervisor routing

### Expected outputs
The envelope, plus `result` = `report_id`, `mode` (`ai`, `local` or `fallback`), `model`, `notice`,
`fallback_reason`, `model_calls`, `title`, `executive_summary`, `kpis`, `findings` (each with `fact_ids` and the
`evidence` facts), `recommendations` (`action`, `reason`, `priority`, `fact_ids`), `data_quality_notes`,
`conclusion`, `charts` (PNG links), `facts`, and `artifacts` (the PDF's `download_url` and size). `definitions`
adds `report_evidence` and `report_checks`.

### Success criteria
For `clinic_payments_demo.csv`: Key Metrics 8 records, 60,000 NGN, average 7,500 NGN, 3 categories, Glasses
30,000 NGN highest, Refraction 7,000 NGN lowest, 2026-09 to 2026-10 +10,000 NGN (+40%); a bar and a line chart;
3–5 findings with evidence; 2–4 prioritised recommendations; the partial-month warnings in Data Quality Notes.
An AI narrative is printed only if every check passes.

### Failure behaviour
- Anything the Analytics Agent would ask about: the same `needs_clarification`; no PDF, no model call.
- AI not configured, or `use_ai: false`: `mode: "local"`, every word written by code.
- A draft fails a check: one retry with the reason. Fails again, or provider error / timeout / invalid JSON:
  `mode: "fallback"`, the code-written narrative, and the reason in `fallback_reason` and Data Quality Notes.
- Unknown field or unsupported grain: 422. Unknown dataset: 404. Unknown report id: 404.

### Boundaries
- Never calculates a number. The Key Metrics and the evidence are printed by code.
- Never sends data rows or the file to the model: facts, data notes and column names only.
- Never prints a model number that the facts or notes do not contain. Limit: spelled-out numbers ("four days")
  are not checked.
- Never claims a cause. Recommendations are next steps to check or confirm, not clinical or financial advice.
- Never overwrites a report or the upload, and never changes the `/analyze` result.

---

## Delivery Agent

### Responsibility
Send approved outputs to the right destination.

### Allowed tools
- EXISTS — OpenClaw skill `integrations/openclaw/skills/zubeinsight-analytics/` with `MEDIA:` lines

### Boundaries
Never picks its own recipients. A sent message is not proof that it was read.
