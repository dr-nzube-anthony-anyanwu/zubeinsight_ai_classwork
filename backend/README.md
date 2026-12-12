# ZANYRA Mini backend

FastAPI backend for CSV/Excel profiling, optional duplicate removal, numerical
summaries, revenue-by-service charts, explanations, SQLite history, PDF reports,
and five agents (Data Understanding, Analytics, Visualization, Insight, Report).

## Start from PowerShell

The project now lives on the external SSD at
`D:\technologies\class technologies\zubeinsight_ai` (it moved from a USB flash
drive at `D:\zubeinsight_ai` on 14 Nov 2026). The path contains spaces, so keep
the quotes. The virtual environment was rebuilt there and contains the required
packages. From the project folder, run:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\start-backend.ps1
```

or the equivalent long form:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
```

The project root [README.md](../README.md) has the full start-up and test-it-out guide.

Keep that terminal open. Stop with Ctrl+C. No environment activation is required.
Open http://127.0.0.1:8041/docs for the interactive API or
http://127.0.0.1:8041/health for the health response. The root `/` has no route.

If startup fails with `[Errno 10048] ... only one usage of each socket address`,
a backend is already running on port 8041 (often in another terminal). Use that
one, or stop it first. To find and stop it:

```powershell
Get-NetTCPConnection -LocalPort 8041 -State Listen | Select-Object OwningProcess
Stop-Process -Id <OwningProcess number> -Force
```

Then run the start command again.

A virtual environment stores the folder it was created in, so rebuild it whenever
the project folder moves or is copied to another machine (Python 3.11 recommended).
A stale one fails with `Fatal error in launcher` or errors naming the old path:

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

## Try the API

In `/docs`, use `POST /upload` to select a nonempty CSV or XLSX file.
Copy its `dataset_id` into `POST /analyze`:

```json
{"dataset_id": "paste-the-returned-UUID-here", "remove_duplicates": false}
```

Then use `GET /history`, `GET /datasets/{dataset_id}`, and
`GET /reports/{dataset_id}`. Reports require a completed analysis.
Revenue calculations require a numeric column named `revenue`; the chart also
requires a column named `service`. Other datasets still get general summaries.
Limits: 5 MB, 20,000 rows, 60 columns; UTF-8 CSV or the first XLSX worksheet.
The existing sample CSV is empty and was left untouched.

## Agent endpoints (Weeks 5–8)

All five return the shared envelope in `app/handoff.py` (`status` is `completed` or
`needs_clarification`; failures are HTTP errors). None saves an `/analyze` result or
changes the uploaded file. Design notes are in `docs/` at the project root.

`POST /agents/data`, the Data Understanding Agent (`app/data_agent.py`):

```json
{"task_id": "data_001", "dataset_id": "paste-the-returned-UUID-here"}
```

`POST /agents/analytics`, the Analytics Agent (`app/analytics_agent.py`). It is
a constrained workflow: the request is validated, then fixed tools run. Try it
with `sample_data/clinic_payments_demo.csv`:

```json
{"task_id": "analytics_001", "dataset_id": "paste-the-returned-UUID-here",
 "operation": "overview", "value_column": "amount_paid",
 "category_column": "service", "date_column": "visit_date",
 "time_grain": "month", "currency": "NGN", "remove_duplicates": null}
```

Expected: 8 records, total 60000, average 7500, 2026-09 25000, 2026-10 35000,
a 40% change, and a warning that the months are only partly covered. Dates
must be `YYYY-MM-DD`. Blank or non-numeric amounts, unknown columns and
undecided duplicates return `needs_clarification` instead of a guess.

`POST /agents/visualization`, the Visualization Agent (`app/visualization_agent.py`,
drawing with `app/charts.py`). It runs the Analytics Agent in-process, so it
asks the same questions, and draws only the numbers that come back. Each chart is
saved as interactive HTML (Plotly) and PNG (Matplotlib) from the same data.
Pick one chart type and send only that type's field. In `/docs`, click
**Try it out**, then use the **Examples** dropdown above the request box.
Don't press Execute on Swagger's own filled-in box: it sends every field at once,
and the agent refuses that (422). A beginner's click-by-click guide, including the
error tests, is in `teaching/WEEK6_CLASS2_SWAGGER_TESTING_GUIDE.md`.

```json
{"task_id": "chart_bar_001", "dataset_id": "paste-the-returned-UUID-here",
 "chart_type": "bar", "value_column": "amount_paid",
 "category_column": "service", "currency": "NGN"}
```

```json
{"task_id": "chart_line_001", "dataset_id": "paste-the-returned-UUID-here",
 "chart_type": "line", "value_column": "amount_paid",
 "date_column": "visit_date", "time_grain": "month", "currency": "NGN"}
```

```json
{"task_id": "chart_hist_001", "dataset_id": "paste-the-returned-UUID-here",
 "chart_type": "histogram", "value_column": "amount_paid",
 "bin_edges": [0, 5000, 10000, 15000, 20000], "currency": "NGN"}
```

Expected: bar Glasses 30000, Consultation 23000, Refraction 7000; line 2026-09
25000 then 2026-10 35000; histogram counts 2, 4, 1, 1 (each interval includes
its lower edge, and the last also includes 20000). Omit `bin_edges` to let the
agent choose them; the response reports the edges it used.

The response's `result.artifacts` lists two `download_url` values. Open them on
the backend address, for example
`http://127.0.0.1:8041/charts/<chart_id>/png` (shown in the browser) and
`http://127.0.0.1:8041/charts/<chart_id>/html` (downloads; open the file, which
works offline). Each HTML file is about 5 MB because plotly.js is inside it.

`POST /agents/insight`, the Insight Agent (`app/insight_agent.py`, calling the
model through `app/llm.py`). It runs the Analytics Agent in-process (same
questions), turns the verified numbers into numbered facts (F1, F2, ...), and
asks the OpenRouter model to explain them as JSON that cites the fact ids.
Code then checks the answer: the JSON shape, that each cited fact exists, that
every number appears in the facts or warnings, and that the headline and
insights claim no cause ("because", "due to", "driven by"...). If any check
fails, or AI is not configured, the facts themselves are returned. The model
receives facts and warnings only, never data rows. Use the **Examples**
dropdown in `/docs`:

```json
{"task_id": "insight_001", "dataset_id": "paste-the-returned-UUID-here",
 "value_column": "amount_paid", "category_column": "service",
 "date_column": "visit_date", "time_grain": "month", "currency": "NGN",
 "use_ai": true}
```

`result.mode` is `ai` (the model's answer passed every check), `local` (AI off,
or `"use_ai": false`) or `fallback` (the model failed or was rejected;
`fallback_reason` says why). Expected facts for the demo file include
"From 2026-09 to 2026-10 the total rose by 10,000 NGN (40%)" and "The largest
category change ... was in Glasses: up 6,000 NGN ... (60% of the overall
change)". The Analytics Agent now also returns `category_changes` for this.
An AI answer takes about 10–20 seconds. A student guide is in
`teaching/WEEK7_CLASS2_SWAGGER_TESTING_GUIDE.md`.

`POST /agents/report`, the Report Agent (`app/report_agent.py`, PDF layout in
`app/report_pdf.py`). It is an orchestrator: it runs the Analytics Agent
in-process (same questions), reuses the Insight Agent's facts as printed
evidence, asks the Visualization Agent for a bar and a line chart (PNG only),
and writes data quality notes from the profile and warnings. The model writes
the narrative (title, executive summary, 3–5 findings citing fact ids, 2–4
recommendations with priority High/Medium/Low, conclusion). Code checks it:
shape, priorities, findings count, real fact ids, a summary of at most 120
words, every number from the facts or notes, and no cause words. A rejected
draft is retried once with the reason; if it fails again (or AI is off), code
writes the narrative. Use the **Examples** dropdown in `/docs`:

```json
{"task_id": "report_001", "dataset_id": "paste-the-returned-UUID-here",
 "value_column": "amount_paid", "category_column": "service",
 "date_column": "visit_date", "time_grain": "month", "currency": "NGN",
 "use_ai": true}
```

Open `result.artifacts[0].download_url` on the backend address, for example
`http://127.0.0.1:8041/agents/report/<report_id>/pdf`. Every request makes a new
PDF under `storage/reports/`. Expected Key Metrics for the demo file: 8 records,
60,000 NGN, average 7,500 NGN, Glasses highest (30,000 NGN), Refraction lowest
(7,000 NGN), 2026-09 to 2026-10 +10,000 NGN (+40%). `result.mode` is `ai`,
`local` or `fallback` as for the Insight Agent. An AI report takes about 10–20
seconds (up to twice that if a draft is retried). The older
`GET /reports/{dataset_id}` PDF (from `/analyze`) is unchanged. Reference
reports are in `docs/week8/`; a second demo file is
`sample_data/shop_sales_demo.csv` (use `revenue`, `region`, `order_date` and
`"remove_duplicates": true`). A student guide is in
`teaching/WEEK8_CLASS2_SWAGGER_TESTING_GUIDE.md`.

## Signed-in application memory (Week 10)

Routes under `/app/...` need `Authorization: Bearer <Supabase access token>`
(the dashboard sends it after you sign in). The backend checks the token with
Supabase Auth, then calls Supabase **as that user** with the publishable key, so
Row Level Security applies to every query and file. There is no secret /
`service_role` key in this project.

| Route | What it does |
|---|---|
| `GET /app/me` | The signed-in user (id, e-mail, display name) |
| `GET`/`POST /app/projects`, `GET /app/projects/{id}` | Your projects; one project with its datasets and analyses |
| `POST /app/projects/{id}/datasets` | Upload (same checks as `/upload`) into a project; the file goes to the private `datasets` bucket |
| `GET /app/datasets/{id}` | A saved dataset |
| `POST /app/analyses` | Runs the Analytics + Visualization Agents and **saves** the run (`project_id`, `dataset_id`, `request_id`, settings) |
| `GET /app/analyses`, `GET /app/analyses/{id}` | History; one saved analysis (never re-runs an agent) |
| `POST /app/analyses/{id}/insight` | Insight Agent, saved with the analysis |
| `POST /app/analyses/{id}/reports` | Report Agent; the PDF goes to the private `artifacts` bucket; `ready` only after file + record are saved |
| `GET /app/reports`, `GET /app/reports/{id}/download-link` | Your reports; a fresh 60-second signed link |

Code: `app/memory_routes.py` (routes), `app/application_memory.py` (the
workflow, statuses, clean-up, interrupted runs), `app/memory_store.py` (each
database question), `app/supabase_api.py` (HTTP calls to Supabase),
`app/uploads.py` (shared upload checks). Schema:
`../supabase/migrations/`. Settings: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`
in `backend/.env`. Full lesson: `teaching/WEEK10_CLASS2_TEACHER_GUIDE.md`.

## Telegram Analytics Assistant (Week 11)

Telegram work runs through the **same** Week 10 functions and is saved in the
same tables with `source: "telegram"`, so it appears in History, Projects and
Reports. OpenClaw receives Telegram messages; this backend only *sends* the
report PDF (`sendDocument`).

**Bridge routes** (called only by the OpenClaw plugin
`integrations/openclaw/plugins/zanyra-telegram`): every call needs the header
`X-Zanyra-Bridge-Secret` (from `%LOCALAPPDATA%\zanyra-mini\openclaw\state\zanyra-bridge-secret.txt`,
created by `install-week11-plugin.ps1`) and a `telegram_user_id` that the plugin
takes from OpenClaw's trusted context. The backend maps it to an account only
through a link made with a one-time code, then acts **as that account** with the
account's own Telegram sign-in session, so RLS still applies.

| Route | What it does |
|---|---|
| `POST /telegram/link` | Use a one-time code from the dashboard |
| `POST /telegram/context` | Masked account, projects, selected project and dataset |
| `POST /telegram/projects/select` | Select (or `create`) an owned project |
| `POST /telegram/datasets` | Multipart `file` + `event_key`: the same upload checks; repeated message = same dataset |
| `POST /telegram/analyses` | Columns + `event_key` (+ `run_again`): a saved analysis and its `summary_text` |
| `POST /telegram/analyses/status` | By reference (`A-1a2b3c4d`) or id |
| `POST /telegram/reports/deliver` | Reuse or make the PDF, send it to the linked chat, record the delivery |
| `POST /telegram/messages`, `POST /telegram/unlink` | Chat lines for the activity list; disconnect |

**Dashboard routes** (signed in): `GET /app/telegram/status`,
`POST /app/telegram/link-code` (body `{"refresh_token": ...}` of a session the
browser just made by confirming the password), `POST /app/telegram/unlink`,
`GET /app/telegram/activity`.

Code: `app/telegram_routes.py`, `app/telegram_service.py` (linking, sessions,
summary, delivery), `app/telegram_store.py` (the private local link table in
`storage/zanyra.db`), `app/telegram_api.py` (Bot API). Schema:
`../supabase/migrations/20261121120000_week11_telegram_assistant.sql`. The bot
token is read from OpenClaw's `telegram-token.txt` (fallback: `TELEGRAM_BOT_TOKEN`).
Tests: `tests/test_telegram_assistant.py`. Full lesson:
`teaching/WEEK11_CLASS1_TEACHER_GUIDE.md`.

## Autonomous analytics (Week 12)

A schedule (saved in Supabase) says WHEN to run (local time + IANA zone, default
09:00 Africa/Lagos) and WHICH rows to analyse (full dataset, previous local day,
or one chosen day). A separate program, the scheduler (`app/scheduler.py`,
started with `..\start-scheduler.ps1`), checks every 30 seconds, writes one
`automation_runs` row per planned occurrence (a unique rule in the database) and
does the run with `app/automation_worker.py`:

    claim -> fetch the CSV from Google Drive (app/google_drive.py) -> check
    -> save the period's rows as a dataset -> run_saved_analysis
    -> create_saved_report -> Telegram summary + deliver_report

It works for an account through that account's Week 11 Telegram link session
(still no service_role key). Google access is a Desktop-app OAuth sign-in with
the `drive.file` scope, made once by `..\google-drive.ps1 connect`; its private
files live in `backend/.secrets/` (ignored by Git). Dashboard routes are under
`/app/automation/...` (`app/automation_routes.py`). Setup, step by step:
[../teaching/WEEK12_SETUP_GUIDE.md](../teaching/WEEK12_SETUP_GUIDE.md).

## Configuration and storage

Settings load from `backend/.env`, independent of your terminal directory.
Process environment variables override that file. `FRONTEND_ORIGIN` defaults to
`http://localhost:3041`; since Week 13 it may list several addresses separated by
commas (the first is used in links), e.g. `https://your-app.vercel.app,http://localhost:3041`. AI explanations require both `OPENROUTER_API_KEY` and
`OPENROUTER_MODEL`; without them the app produces a local factual summary.
Provider failures also fall back to a local summary.

Startup initializes SQLite at `backend/storage/zanyra.db` and creates
`backend/storage/uploads`, `backend/storage/charts` and `backend/storage/reports`.
Uploaded files, results, charts and reports persist after restarting. Nothing
deletes old charts or reports automatically.
Optional `STORAGE_DIR` selects a different directory; use an absolute path.
Tests use temporary storage and never use your configured AI credentials.
`telegram_bot.py` stays empty on purpose: OpenClaw receives Telegram messages (Week 11).
This startup command binds locally. The Weeks 6–9 routes (`/upload`,
`/agents/...`, `/history`, `/charts/...`) have no sign-in and use the local
SQLite store; the Week 10 `/app/...` routes require a Supabase sign-in.
Week 13: `OPEN_DEMO_ROUTES=false` (set in `../render.yaml` for Render) makes those
no-sign-in routes answer 404, so strangers cannot spend the OpenRouter credit on the
internet; `/health` and the `/app/...` routes are unaffected. Render starts the app with
`uvicorn app.main:app --host 0.0.0.0 --port $PORT` (no `--reload`).

## Repeat the checks

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\backend"
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe tests\smoke_server.py
```

The first command checks valid/invalid uploads, data cleaning, charts, reports,
storage, CORS, AI failure handling, the Data and Analytics Agents
(`tests/test_agents.py`), the Visualization Agent (`tests/test_visualization.py`),
the Insight Agent (`tests/test_insight.py`) and the Report Agent
(`tests/test_report.py`), both with a fake AI provider, and the Week 10
saved-work rules (`tests/test_application_memory.py`, with an in-memory
stand-in for Supabase and two users; the real policies are checked by
`../supabase/tests/run-local-rls-check.ps1` and, against your live project,
`tests/supabase_live_check.py`), and the Week 11 Telegram assistant
(`tests/test_telegram_assistant.py`, with a fake Telegram), and the Week 12
automation (`tests/test_automation.py`, with a fake Google Drive and Telegram).
The second starts a real local server, tests the upload-to-report flow, a
chart download, the Insight Agent and the Report Agent's PDF (AI off), restarts it
to check persistence, and stops it.
