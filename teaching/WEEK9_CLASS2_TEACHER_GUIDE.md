# Week 9, Class 2: Building the ZANYRA Mini Dashboard

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 9, Class 2 (Sunday). This one session covers all of Week 9 |
| Date | Sunday, 15 November 2026 |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | Frontend dashboard development: Next.js pages and layouts, reusable React components, and API communication |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A working dashboard in `frontend/` that uploads a dataset, runs the existing Analytics Agent, shows verified KPI cards and the Visualization Agent's real charts, and generates and downloads a real Report Agent PDF, with clear empty, loading, success, error and partial-success states |
| Not today | A database of past reports (Week 10), logins and user accounts, deployment (Week 13), Telegram delivery (Week 11), rebuilding any agent |

**Main message for the class:**

> "For eight weeks we built the kitchen. Tonight we build the dining room: the screens a person uses. The
> golden rule moves to the screen: **the frontend shows the backend's numbers; it never invents or recalculates
> them.** Formatting 60000 as ₦60,000 is the frontend's job. Calculating 60000 is not."

---

## 0. What our project already has (read this before class)

| Need for tonight | What exists | File | Can we reuse it? |
|---|---|---|---|
| Upload and dataset lookup | `POST /upload`, `GET /datasets/{id}`, `GET /history` | `backend/app/main.py` | **Yes**, unchanged |
| Verified KPIs and grouped totals | `POST /agents/analytics` | `analytics_agent.py` | **Yes**. Answers immediately (no job id to poll) |
| Charts | `POST /agents/visualization` returns a PNG and an HTML file, **plus the exact numbers drawn** (`chart_data`) | `visualization_agent.py`, `charts.py` | **Yes**. PNG shown through its `download_url` |
| Plain-language explanation | `POST /agents/insight` | `insight_agent.py` | **Yes** (optional panel) |
| PDF report | `POST /agents/report`, then `GET /agents/report/{report_id}/pdf` | `report_agent.py` | **Yes** |
| CORS for the browser | `FRONTEND_ORIGIN=http://localhost:3041` | `backend/.env`, `config.py` | **Yes**. That is why the dashboard runs on port **3041** |
| A frontend | `frontend/` folder of **empty (0-byte) placeholder files** | `frontend/` | We fill **this** folder. No second app |

**Decisions we made (and why). Discuss these with the class.**

1. **We built inside the existing `frontend/` folder.** Its files were empty placeholders, so there was nothing
   to extend, but there was a place reserved for it. We did not scaffold a second app somewhere else.
   Versions: Next.js **16.4.6** (App Router, Turbopack), React **19.3**, Tailwind CSS **4.3**, TypeScript
   **5.9**. TypeScript 7 exists, but Next.js's build still uses the classic TypeScript API, so we stayed on 5.9.
2. **No backend changes were needed.** The backend already allowed `http://localhost:3041`. Every route the
   dashboard uses existed before tonight, and all 96 backend tests still pass.
3. **"Run analysis" calls the Analytics Agent, not the old `/analyze`.** The agent returns definitions,
   warnings and *questions*, and it never guesses. It answers in one request (about a second), so there is no
   job id and no progress bar. We show "Running analysis…", never an invented percentage.
4. **The person chooses the columns.** The dashboard does not guess which column is money or a date, or the
   currency. Dropdowns are filled from the dataset's real column names, and numeric columns are marked
   "(numbers)". If the file has duplicate rows, the person must decide; "Not decided yet" lets the backend's
   question appear (a good demo).
5. **Charts are the Visualization Agent's real PNGs, shown through their `download_url`.** Under each image, a
   table prints `chart_data`: the exact labels and values the agent drew. The frontend recalculates nothing.
   The interactive HTML (Plotly) chart is offered as a **download**, never injected into the page.
6. **Each chart is its own request.** If one fails, the KPIs and the other charts stay on screen, with
   "Analysis completed. 1 chart(s) could not be generated." That is our partial-success state.
7. **The dataset id lives in the address** (`/dashboard?dataset=<id>`). A refresh or a copied link still knows
   which dataset it is, and reloads it from the backend. **Results are not saved** (the agents return results,
   they do not store them). After a refresh, the page says so and asks you to run the analysis again. We do not
   pretend there is persistence.
8. **Late answers cannot overwrite new data.** Each request remembers which dataset and which run it belongs to.
   If the person switches dataset while a request is running, the old request is cancelled and its answer
   ignored. We tested this with a deliberately slow request (section 12).
9. **Reports list = this session only.** The Reports page lists the PDFs made in this browser tab, each with
   its dataset, columns, mode and report id. A real report history that survives a refresh needs a database
   table: that is **Week 10**.
10. **Colours.** Navy `#0A2540`, Teal `#008C99`, Blue `#3A86FF`, Light `#F5F7FA`. Teal on white is too light for
    small text (contrast 3.9:1; 4.5:1 is needed), so text and buttons use a darker teal `#006B75`, and teal is
    used for accents.
11. **No logo yet.** There is still no ZubeVision logo file in the repo; the header shows a "Z" placeholder
    (homework).
12. **No authentication.** Local use only (`127.0.0.1` / `localhost`). CORS is not access control.

---

## 1. Learning outcomes

By the end of class, students can:

1. Explain the difference between frontend and backend responsibilities.
2. Describe how Next.js organises pages and layouts (App Router).
3. Build reusable React components with props.
4. Connect frontend actions to backend APIs through one typed API client.
5. Upload a dataset through the browser.
6. Display verified KPIs and charts.
7. Generate and download a real report.
8. Handle empty, loading, success, error and partial-success states.
9. Verify that results belong to the currently selected dataset.

---

## 2. Prepare before class

- [ ] Start the backend (terminal 1). Leave it open:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\start-backend.ps1
  ```
- [ ] Start the dashboard (terminal 2). Leave it open:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai\frontend"
  npm run dev
  ```
  Wait for `✓ Ready`, then open **http://localhost:3041**. The first page takes about 25 seconds to compile;
  after that it is fast.
  > ⚠️ Use **localhost**, not `127.0.0.1`, for the dashboard. The backend's CORS only accepts the exact origin
  > `http://localhost:3041`, and in development the Next.js server itself also refuses `127.0.0.1`: the page
  > never finishes loading (it stays on "Loading earlier uploads…"). Tested; see section 14, step 11.
- [ ] Run the checks (terminal 3):
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai\frontend"
  npm test
  npm run typecheck
  npm run build
  ```
  Expect `6 passed`, no type errors, and the routes `/`, `/dashboard`, `/reports`, `/upload` listed.
- [ ] **A reference solution is already in this repo** (`frontend/`). Students build their own; this copy is for
  you to compare against and to demonstrate from.
- [ ] Work through the student handout **`teaching/WEEK9_CLASS2_DASHBOARD_TESTING_GUIDE.md`** once (about 25
  minutes), and share it.
- [ ] Check your OpenRouter credit if you will demonstrate the AI report (10–20 seconds each).
- [ ] **Backup plan without internet:** everything works except AI wording. Use "Generate report (code wording
  only)" and untick "Use AI wording" for insights. If the AI button is used offline, the report still arrives
  with `mode: fallback` and the reason.
- [ ] **New computer?** In `frontend\`, run `npm install` once (Node.js 24; about 4 minutes on the external SSD).

---

## 3. Timetable

| Time | Min | Activity | Mode |
|---|---|---|---|
| 8:00–8:10 | 10 | Recap; frontend vs backend (restaurant analogy) | Discussion |
| 8:10–8:25 | 15 | Next.js pages, layouts, components, props, state | Teach |
| 8:25–8:40 | 15 | Inspect the backend contracts; plan the screens | Live (Swagger + board) |
| 8:40–9:05 | 25 | Build Upload and connect Run analysis | Live code |
| 9:05–9:10 | 5 | Break | |
| 9:10–9:30 | 20 | KPI cards and charts | Live code |
| 9:30–9:45 | 15 | Reports page and the five states | Live code |
| 9:45–10:00 | 15 | Demonstration, testing and review | Demo + exit questions |

This is a compressed full-week walkthrough: you build, students watch and ask, then they replicate from the
recording and this guide. If you run behind, show the Insights panel only briefly. **Do not cut the Reports
download (section 10, step 5)**: it is the proof that the dashboard is connected.

---

## 4. Introduce the class (8:00–8:10)

Say:

> "We have been building the parts of our system that work behind the scenes. Today we build the screens people
> use. A user should be able to choose a dataset, click a button, and see the results without opening our code
> or sending API requests by hand."

| Restaurant | ZANYRA Mini |
|---|---|
| Customer chooses from the menu | User selects a file and the columns |
| Waiter takes the order | Frontend sends an API request |
| Kitchen prepares the food | Backend and agents calculate |
| Waiter brings the plate | Frontend displays the response |

> "A waiter who brings a beautiful empty plate has not served dinner. A dashboard full of invented numbers is
> not an analytics product."

**Who does what:**

| Frontend | Backend |
|---|---|
| Accept the file selection | Validate and store the upload |
| Send the user's request | Find the right dataset |
| Show that something is happening | Run the agents |
| Display the metrics, formatted | **Calculate** the metrics |
| Display the charts | **Draw** the charts |
| Offer the report download | **Build** and serve the PDF |
| Explain errors in plain words | Return structured errors |

Ask: *"The backend returns a total of 60000 with currency NGN. Should the frontend show a different total?"*
Expected: *"No. It shows ₦60,000: same number, formatted, with its definition."*

---

## 5. Next.js fundamentals, using tonight's screens (8:10–8:25)

| Concept | Simple explanation | In our project |
|---|---|---|
| Page | A screen reached through a URL | `src/app/upload/page.tsx` → `/upload` |
| Layout | The shared frame around every page | `src/app/layout.tsx`: header, navigation, footer |
| Component | A reusable piece of the screen | `KpiCard`, `ChartPanel`, `ReportItem` |
| Props | Information passed into a component | `<KpiCard label="Total amount_paid" value="₦60,000" definition="..." />` |
| State | What the screen remembers while it runs | the selected file; "loading"; the analysis result |
| Event handler | Code that runs when the user acts | `onSubmit` of the upload form |
| API request | A message to the backend | `uploadDataset(file)` in `src/lib/api.ts` |

**Server vs Client Components (App Router).** Pages and layouts are **Server Components** by default: they
render on the server and send HTML. Anything that needs clicks, typing or `useState` must be a **Client
Component** (first line `"use client";`). Put that boundary **around the interactive parts only**:

```text
app/dashboard/page.tsx       Server  (title + description)
 └─ <Suspense>
     └─ DashboardView         Client  ("use client": reads ?dataset=, state, clicks)
         ├─ AnalysisSettingsForm   Client
         ├─ KpiCard                (no hooks; rendered inside the client tree)
         └─ ChartPanel
```

> "The page provides the screen. Components provide the pieces. State remembers what is happening. Event
> handlers respond when the user acts."

Why the `<Suspense>`? `DashboardView` reads the address (`?dataset=...`) with `useSearchParams()`. The address is
only known in the browser, so Next.js asks us to wrap that part in `Suspense` with a fallback ("Loading…").

---

## 6. Plan the screens, then inspect the real contracts (8:25–8:40)

**Three pages, one journey:** `/upload` → `/dashboard?dataset=<id>` → `/reports?dataset=<id>`
(`/` redirects to `/upload`). Keep the dataset visible on every page:
*"Current dataset: clinic_payments_demo.csv"*.

**Open http://127.0.0.1:8041/docs and fill this table on the board with the class.** Do not guess routes.

| User action | Route | Request | What comes back |
|---|---|---|---|
| Upload a file | `POST /upload` | multipart form, field **`file`**; `.csv` or `.xlsx`, ≤ 5 MB | `dataset_id`, `filename`, `profile` (rows, columns, `column_names`, `data_types`, `duplicate_rows`, `missing_values`) |
| Reopen a dataset | `GET /datasets/{id}` | — | `id`, `filename`, `created_at`, `profile` |
| List earlier uploads | `GET /history` | — | `[{id, filename, created_at}]` |
| Run analysis | `POST /agents/analytics` | JSON: `task_id`, `dataset_id`, `operation: "overview"`, `value_column`, `category_column`, `date_column`, `time_grain: "month"`, `currency`, `remove_duplicates` | envelope: `status`, `result.metrics {record_count, total, average_per_record}`, `category_totals`, `period_totals`, `period_comparison`, `warnings`, `questions`, `definitions` |
| Draw a chart | `POST /agents/visualization` | `chart_type` bar/line/histogram + **only that type's field** | `result.chart_data {labels, values, unit, footnote}`, `result.artifacts[]` with `download_url` |
| Show a chart | `GET /charts/{chart_id}/png` | — | the PNG (shown inline) |
| Explain | `POST /agents/insight` | analysis fields + `use_ai` | `headline`, `insights[]`, `mode` |
| Generate report | `POST /agents/report` | analysis fields + `use_ai` | `result.report_id`, `title`, `mode`, `notice`, `artifacts[0].download_url` |
| Download report | `GET /agents/report/{report_id}/pdf` | — | the PDF file |

Point out three things:

- **Synchronous:** every agent answers in the same request. No job id, no polling.
- **`needs_clarification`** is a normal 200 answer with `result: null` and `questions`. The screen must show the
  question, not a blank page.
- **`download_url` is a URL path** (`/charts/<id>/png`), not a disk path such as
  `D:\...\storage\charts\x.png`. The browser can only open the first. We join it to the backend address in
  one place (`artifactUrl()`), and we refuse anything that does not start with `/`.

---

## 7. How the frontend is organised

| File | Responsibility |
|---|---|
| `src/app/layout.tsx` | Shared layout: skip link, header, `<main>`, footer, `WorkspaceProvider` |
| `src/app/page.tsx` | `/` → redirect to `/upload` |
| `src/app/upload/page.tsx` | Upload screen |
| `src/app/dashboard/page.tsx` | Results screen (Suspense around `DashboardView`) |
| `src/app/reports/page.tsx` | Reports screen (Suspense around `ReportsView`) |
| `src/components/AppHeader.tsx` | Navigation; Dashboard/Reports links carry `?dataset=` |
| `src/components/UploadForm.tsx`, `UploadPanel.tsx`, `RecentDatasets.tsx` | File choice, upload, earlier uploads |
| `src/components/DatasetBanner.tsx` | "Current dataset: …" |
| `src/components/AnalysisSettingsForm.tsx` | Column choices, currency, duplicates decision |
| `src/components/DashboardView.tsx` | Dashboard states, KPI section, grouped results |
| `src/components/KpiCard.tsx` | One metric: value, label, definition |
| `src/components/ChartPanel.tsx` | One chart: PNG, values table, notes, downloads, unavailable state |
| `src/components/InsightPanel.tsx` | Insight Agent explanation |
| `src/components/ReportsView.tsx`, `ReportItem.tsx` | Generate, status, download |
| `src/components/StatusMessage.tsx` | The five states, and backend warnings/questions word for word |
| `src/lib/api.ts` | **The only file that calls the backend** (typed functions) |
| `src/lib/format.ts` | Formatting and checks: ₦60,000, "Not available", error sentences, safe links |
| `src/lib/workspace.tsx` | Shared state: current dataset, results, stale-response protection |
| `src/lib/useDatasetFromUrl.ts` | Reads `?dataset=` and loads that dataset |
| `src/types/analytics.ts` | Types that mirror the real API responses |
| `tests/format.test.ts` | Unit tests (Node's built-in runner) |
| `.env.local` / `.env.example` | `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8041` |

> "We separate responsibilities so that changing how we send requests does not mean rewriting every page.
> If the backend moves to a new address in Week 13, we change one line in `.env.local`."

---

## 8. Upload, step by step (8:40–8:50)

Walk through `UploadForm.tsx`:

1. The user selects a file → `setFile(file)`. The screen says **"Selected: … Not uploaded yet."**
   *Choosing a file is not uploading it.*
2. The user clicks **Upload** → `handleSubmit`.
3. Browser checks first (`checkUploadFile()`): no file, wrong extension, empty, over 5 MB. These mirror the
   backend's rules, **and the backend still checks** (show this with a broken `.csv`: the browser lets it
   through, and the backend rejects it with "Could not read this dataset…").
4. `uploadDataset(file)` sends `FormData` with the field **`file`**. No `Content-Type` header: the browser adds
   the multipart boundary itself (a classic bug if you set it by hand).
5. **Only after the backend answers** do we show "Uploaded clinic_payments_demo.csv", the `dataset_id`, the
   rows, columns and duplicates, and the **Continue to the dashboard →** button.
6. The returned `dataset_id` is stored in the workspace and put in the address.

---

## 9. Run analysis (8:50–9:05)

Walk through `AnalysisSettingsForm.tsx` and `runAnalysis()` in `workspace.tsx`:

- The button is disabled until an amount column is chosen, and **while a run is in progress** (no double
  submissions). Its label changes to "Running analysis…".
- The request sends the real `dataset_id` and the chosen fields. Show it in the browser: **F12 → Network →
  `analytics` → Payload**.
- Three possible answers:

| Answer | Screen |
|---|---|
| 200 `completed` | KPIs, notes, charts |
| 200 `needs_clarification` | The backend's question, word for word (e.g. the duplicate-row question). No numbers |
| Error (4xx/5xx, or no answer) | "The analysis failed" + the backend's message + "click Run analysis to try again" |

**Stale responses (explain on the board):**

```text
run #1 for clinic ──────────────(slow)────────────► answer arrives: epoch 1 ≠ current epoch 2 → ignored
                  user switches to shop (epoch 2): old request aborted, screen cleared
```

> "Every request carries a ticket: which dataset and which run. When the answer comes back, we check the ticket.
> An old ticket goes in the bin."

---

## 10. KPI cards, charts and reports (9:10–9:45)

### Step 1: KPI cards (`KpiCard.tsx`)

A card has a **label**, a **value** and a **definition**. The values come straight from `result.metrics`:

| KPI | Fixture value | Where it comes from |
|---|---|---|
| Included records | 8 | `metrics.record_count`; definition from `definitions.rows_included` / `rows_in_file` |
| Total amount_paid | ₦60,000 | `metrics.total`, formatted with the currency the person typed |
| Average per record | ₦7,500 | `metrics.average_per_record`; definition text from `definitions.average` |
| Change 2026-09 → 2026-10 | +₦10,000 (+40%) | `period_comparison.absolute_change` and `percentage_change` |

These are **test expectations, not values in the code**. Search the frontend for `60000`: you will find it only
in `tests/format.test.ts` and in one explanatory comment in `format.ts`, never in a component.

| Backend value | Display |
|---|---|
| `0` | `0` (a real result) |
| `null` / missing | "Not available" |
| request running | "Running analysis…" |
| request failed | error message |

> "Zero means the calculation produced zero. 'Not available' means we have no valid result. They are not
> interchangeable." `formatNumber(0)` → `"0"`; `formatNumber(null)` → `"Not available"`. Both are unit-tested.

Only NGN (or a typed ₦) is shown as the symbol ₦. Other currencies keep their code (`1,234.5 USD`). No
currency: a plain number, and the card says units are the file's own.

### Step 2: Charts (`ChartPanel.tsx`)

| Visualization Agent output | What the dashboard does |
|---|---|
| PNG artifact | `<img src="http://127.0.0.1:8041/charts/<id>/png">` (an image is not blocked by CORS) |
| `chart_data` | A table of the exact values drawn, with the agent's axis labels and footnote |
| HTML (Plotly, about 4.6 MB) | "Download interactive chart" link. Never inserted into our page |

Expected for the fixture: **bar** Glasses ₦30,000, Consultation ₦23,000, Refraction ₦7,000; **line** 2026-09
₦25,000, 2026-10 ₦35,000; **histogram** of the 8 individual payments (counts 5, 1, 1, 1 with the agent's
automatic edges). Keep the coverage warning visible: *"Period totals cover only the supplied records…"*. Eight
records are not a month of business.

The bar chart needs a category column and the line chart a date column; without them, the panel says **why**
the chart was not drawn.

### Step 3: Reports (`ReportsView.tsx`, `ReportItem.tsx`)

- The Reports page uses **the same settings as the analysis on the Dashboard**. No analysis yet → "Run the
  analysis on the Dashboard first."
- Two buttons: **AI wording, checked** (`use_ai: true`) and **code wording only** (`use_ai: false`).
- States: "No report yet. Generate a report for this analysis." → "Preparing your report…" → "Your report is
  ready." (with the backend's `notice`) or "Report generation failed. Try again."
- Each report shows its title, dataset, columns, wording mode (and model), the time requested (this browser's
  clock, labelled as such), its `report_id`, and **Download PDF (157 KB)**.
- **Click it during the demo and open the PDF.** Its cover shows the dataset name, and its Key Metrics must
  match the KPI cards.

> "A button labelled 'Download report' is not proof. The file must download, open, and describe this analysis."

### Step 4: The five states, everywhere

| State | Example on our screens |
|---|---|
| Empty | `/dashboard` with no dataset: "Upload a dataset to begin." |
| Loading | "Uploading…", "Running analysis…", "Drawing the chart…", "Preparing your report…" |
| Success | Verified results |
| Error | The backend's own message + what to do next |
| Partial success | "Analysis completed. 1 chart(s) could not be generated." KPIs stay visible |

---

## 11. Configuration and basic security

- The backend address is configured once: `frontend/.env.local` → `NEXT_PUBLIC_API_BASE_URL`. Restart `npm run
  dev` after changing it.
- **`NEXT_PUBLIC_` variables are copied into the browser's JavaScript.** That is fine for an address and fatal
  for a key. The OpenRouter key stays in `backend/.env` and never reaches the frontend.
- **CORS:** the browser asks the backend "may `http://localhost:3041` read your answers?" The backend allows
  exactly that origin (protocol + host + port). We did **not** use `allow_origins=["*"]`. CORS is a browser rule,
  not security: `curl` ignores it. Authentication is still missing (local use only).
- Everything from the backend or the dataset (warnings, AI insight text, filenames, category labels) is shown as
  **text**. React escapes it. We never use `dangerouslySetInnerHTML`, and the HTML chart is downloaded, not
  embedded.

---

## 12. Tests and verification

| Check | Command | Result tonight |
|---|---|---|
| Frontend unit tests (formatting, zero vs missing, error sentences, upload checks, safe links) | `npm test` (in `frontend\`) | **6 passed** |
| Type check | `npm run typecheck` | no errors |
| Production build | `npm run build` | compiled; 4 routes |
| Backend tests (unchanged) | `..\.venv\Scripts\python.exe -m unittest discover -s tests` (in `backend\`) | **96 passed** |
| **Real browser end to end** | Microsoft Edge driven by Playwright, real backend, temporary storage, AI off | **39 of 39 checks passed** |

The browser run was a **real integration test, not mocked**: it uploaded through the page, read the request the
page sent, compared the KPIs with the backend's JSON, loaded the three chart PNGs from the backend, and
downloaded the PDF (157 KB, starts with `%PDF-`). Only three checks deliberately *faked a failure* by intercepting
one request: the slow request (stale-response test), an unreachable backend, and one failed chart (partial
success). What it verified:

- empty states on `/dashboard` and `/reports`; `/` redirects to `/upload`
- "Choose a file first.", "Only .csv and .xlsx…", a backend rejection, "Not uploaded yet."
- upload returns a UUID; the analysis request sends **that** id
- KPIs 8 / ₦60,000 / ₦7,500 / +₦10,000 (+40%), equal to the backend response
- bar, line and histogram values; the coverage warning
- insight headline; report generated, downloaded, and a real PDF
- refresh: dataset reloaded, and the page says to run the analysis again
- shop file: the duplicate question first, then results after "Remove them" (16 of 17 rows)
- switching dataset during a slow analysis: the old results never appear
- unknown dataset id; unreachable backend; one failed chart with the KPIs kept
- no sideways scrolling at 375 px on all three pages, including the full dashboard
- the first Tab press reaches "Skip to main content"; no console errors

**Not verified in the browser:** the AI wording path (the test backend had AI switched off on purpose). The AI
report is covered by the Week 8 backend tests and should be shown live in class.

---

## 13. Prompt for the AI coding assistant

Give students this version. It is the lesson's prompt adapted to what our repository actually has:

```text
We are building ZANYRA Mini for ZubeVision Tech Academy.
Week 9: Frontend Dashboard Development (Next.js pages and layouts,
reusable React components, API communication, upload page, KPI cards,
charts, reports page).

Inspect the repository before changing anything:
- frontend/ (it may contain empty placeholder files: fill THIS folder,
  do not scaffold a second app)
- backend/app/main.py, schemas.py, handoff.py, config.py
- analytics_agent.py, visualization_agent.py, insight_agent.py,
  report_agent.py
- backend/.env.example (FRONTEND_ORIGIN = the origin CORS allows)
Do not assume endpoint names. Do not change working agents.

Real contracts to use:
- POST /upload (multipart field "file", .csv/.xlsx, 5 MB)
  -> dataset_id, filename, profile
- GET /datasets/{id}, GET /history
- POST /agents/analytics (operation "overview", value_column,
  category_column, date_column, time_grain "month", currency,
  remove_duplicates) -> envelope {status, result, warnings, questions,
  definitions}. Synchronous: no job id.
- POST /agents/visualization (bar needs category_column only, line needs
  date_column only, histogram neither) -> result.chart_data and
  result.artifacts[].download_url
- POST /agents/insight and POST /agents/report (same fields + use_ai)
- GET /agents/report/{report_id}/pdf, GET /charts/{chart_id}/png

Build with Next.js App Router, React, TypeScript and Tailwind:
1. /upload, /dashboard?dataset=<id>, /reports?dataset=<id>, / redirects
   to /upload; a shared layout with navigation; responsive.
2. src/lib/api.ts: the only place that calls fetch; base URL from
   NEXT_PUBLIC_API_BASE_URL; readable errors from FastAPI "detail".
3. Components: UploadForm, KpiCard, ChartPanel, ReportItem,
   StatusMessage, DatasetBanner.
4. The person chooses the columns and currency; never guess from names.
   Show the backend's questions and warnings word for word.
5. KPI cards from result.metrics; 0 shows "0", null shows
   "Not available". Format only; never recalculate.
6. Charts: show the PNG via its download_url and a table of chart_data.
   Offer the HTML chart as a download; never inject backend HTML.
   One failed chart must not hide the KPIs.
7. Reports: generate, show status and metadata, real download link.
   No invented report history.
8. Disable duplicate submissions. When the dataset changes, clear the old
   results and ignore late answers from old requests.
9. Colours: navy #0A2540, teal #008C99 (use a darker teal for small
   text), blue #3A86FF, background #F5F7FA. Labels, keyboard access,
   visible focus.
10. Run on the port the backend's CORS allows. No secrets in
    NEXT_PUBLIC_ variables. No new database, auth or deployment.

Verify with sample_data/clinic_payments_demo.csv (amount_paid, service,
visit_date, NGN): 8 records, total 60000, average 7500, services 23000 /
7000 / 30000, months 25000 / 35000. These are test expectations, not
values to hard-code.

Run the type check, build and tests. Finish with: files changed, start
commands, environment settings (no secrets), route mappings, a manual
demo procedure, test results, and what you could not verify.
```

**Remind students:** read every line the assistant writes before running it, and compare it with tonight's code.

---

## 14. Live demonstration (9:45–10:00)

The click-by-click version is the student handout `teaching/WEEK9_CLASS2_DASHBOARD_TESTING_GUIDE.md`.

1. Backend running (terminal 1), dashboard running (terminal 2). Open **http://localhost:3041**.
2. Click **Dashboard** before uploading: "Upload a dataset to begin."
3. **Upload** `sample_data\clinic_payments_demo.csv`. Point at "Not uploaded yet." before clicking, then at the
   `dataset_id` after.
4. **Continue to the dashboard →**. Choose `amount_paid`, `service`, `visit_date`, type `NGN`. Open **F12 →
   Network**, then click **Run analysis**.
5. Click the `analytics` request: **Payload** (our `dataset_id`) and **Response** (`"total": 60000.0`). Compare
   with the ₦60,000 card.
6. Scroll through the charts. Read the bar table. Click **Open PNG**.
7. **Explain these results** with AI ticked (10–20 s). While it thinks: *"Which numbers here could the AI
   change?"* (None. It only words them, and code checks it.)
8. **Make a PDF report of this analysis →** → **Generate report (AI wording, checked)** → **Download PDF**.
   Open it, and compare its Key Metrics with the cards.
9. Upload `sample_data\shop_sales_demo.csv`. The clinic numbers disappear, and the banner changes. Choose
   `revenue`, `region`, `order_date`, `NGN`, leave duplicates "Not decided yet", and Run: the backend's
   question appears. Choose **Remove them**, then Run again.
10. **One failure:** stop the backend (Ctrl+C in terminal 1) and click Run analysis: "Cannot reach the backend
    at http://127.0.0.1:8041…". Start it again.
11. **Bonus (origins):** open `http://127.0.0.1:3041/upload` instead of localhost. The page stays on "Loading
    earlier uploads…" and F12 → Console is red. *"Same computer, different origin."* Two locks only accept
    localhost: the Next.js dev server (it refuses to serve its live-reload connection to other origins) and the
    backend's CORS. To see the backend's lock alone, run the production build (`npm run build`, then
    `npm run start`) and open it on 127.0.0.1: the page loads, and every backend request fails with "Cannot
    reach the backend…", with a CORS error in the Console.

Ask: *"What evidence shows that this dashboard is connected to our system?"*
Expected: *"The browser sends real requests, receives ids and results from the backend, and downloads the
actual generated files."*

---

## 15. Common problems

| Problem | What to inspect |
|---|---|
| Every request says "Cannot reach the backend" | Is the backend running? Is the dashboard opened at **localhost**:3041 (not 127.0.0.1)? F12 → Console for a CORS error |
| Page stuck on "Loading…", buttons do nothing | Opened at `127.0.0.1:3041` in dev mode. Use `localhost:3041` |
| Red "hydrated but some attributes … didn't match" error naming `<body>` with `data-gr-…` or `cz-shortcut-listen` | A browser extension (Grammarly, ColorZilla) changed `<body>` before React loaded. Not a bug in our code; `suppressHydrationWarning` on `<body>` in `layout.tsx` ignores it. A mismatch *inside* the page is a real bug (e.g. `Date.now()` during render) |
| Upload button does nothing | Was a file chosen? F12 → Console; the `onSubmit` handler |
| 404 | The route in `api.ts` vs `/docs`; `NEXT_PUBLIC_API_BASE_URL` (restart `npm run dev` after editing `.env.local`) |
| 422 | The message names the field: e.g. a `date_column` sent with a bar chart, or an extra field |
| KPI shows "Not available" | The response had `null`: look at the Network → Response |
| Chart image broken | Its `download_url`, opened directly on port 8041; was the backend restarted with different storage? |
| Download gives JSON instead of a PDF | You opened `POST /agents/report` (generation) instead of `GET .../pdf` (retrieval) |
| Old dataset's numbers still visible | State reset on dataset change; the epoch/run check |
| Refresh loses the results | Expected: results are not saved (Week 10). The dataset itself reloads from `?dataset=` |
| Sideways scrolling on a phone | Long filenames or ids need `break-all`; tables need `overflow-x-auto` |
| `npm run dev` is slow the first time | Turbopack compiles each page on first visit (about 25 s on the external SSD) |
| `'next' is not recognized` | Run `npm install` in `frontend\` first |

Teach students to keep **F12 → Network** open next to the backend terminal: it tells you whether a request
failed or the screen displayed it wrongly.

---

## 16. Exit questions (answer in the class chat)

| Question | Expected answer |
|---|---|
| Name one frontend job and one backend job | Frontend: format and display ₦60,000. Backend: calculate 60000 |
| Why is a dashboard page a Server Component but the upload form a Client Component? | The form needs state and click events, which only run in the browser |
| What is the difference between `0` and "Not available"? | 0 is a real result; "Not available" means no valid result |
| Why can't the browser show `D:\...\charts\x.png`? | It is a path on the server's disk, not a URL. Use the `download_url` |
| What happens if an old request answers after you switched datasets? | It is ignored (its epoch/run no longer matches), and it was aborted |
| Why must an API key never be in `NEXT_PUBLIC_...`? | Next.js copies those values into JavaScript that every visitor can read |
| Does CORS protect our API? | No. It controls which web pages may read the answers in a browser; it is not authentication |

---

## 17. Homework

1. Build your own dashboard from this guide (or with the assistant prompt), and pass every step of the testing
   handout.
2. Add the ZubeVision logo: save it as `frontend/public/logo.png` and replace the "Z" placeholder in
   `AppHeader.tsx` with `<Image src="/logo.png" alt="ZubeVision Tech Academy" width={36} height={36} />` (from
   `next/image`).
3. Add a KPI card for the **highest category** using `category_totals[0]` (the backend already sorts it).
   Format it; do not sort or add anything yourself.
4. Make one deliberate failure and screenshot the message: a wrong `NEXT_PUBLIC_API_BASE_URL`, or a stopped
   backend.
5. Write three lines: which state (empty, loading, success, error, partial) was hardest to get right, and why.

**Bridge to Week 10:** tonight's report list and results disappear on refresh, and the page says so honestly.
Week 10 gives ZANYRA Mini a memory: a database of analyses and reports, so the Reports page can show real
history.
