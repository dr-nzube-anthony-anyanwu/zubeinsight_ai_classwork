# Week 6, Class 2: Building the Visualization Agent

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 6, Class 2 (Sunday) |
| Date | Sunday, 8 November 2026 (confirm) |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | The Visualization Agent: bar charts, line charts, histograms (Plotly and Matplotlib) |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A working `POST /agents/visualization` endpoint that draws three verified charts for `clinic_payments_demo.csv` as HTML and PNG, a working download route, and tests |
| Not today | The Insight Agent, the Report Agent, a dashboard, Telegram/OpenClaw changes, a model choosing the chart |

**Main message for the class:**

> "Yesterday the Analytics Agent learned to calculate. Today the Visualization Agent learns to draw, but it
> never calculates a total itself. It asks the Analytics Agent, and draws exactly the numbers that come back."

---

## 0. What our project already has (read this before class)

| Need for today | What exists | File | Can we reuse it? |
|---|---|---|---|
| Verified category and month totals | `run_analytics_agent()` → `category_totals`, `period_totals`, `definitions` | `backend/app/analytics_agent.py` | **Yes**. Call it in-process |
| The same checks (columns, numbers, dates, duplicates) | `prepare_data()` | `backend/app/analytics_agent.py` | **Yes**. The histogram uses its validated copy |
| Shared envelope | `agent_response()` | `backend/app/handoff.py` | **Yes** |
| Matplotlib on a server | `create_chart()` uses `Figure` + `FigureCanvasAgg` (no `pyplot`) | `backend/app/analytics.py` | **Yes**, the same pattern |
| Matplotlib and Plotly installed | `matplotlib>=3.9`, `plotly==6.9.0` in `requirements.txt`; the venv has 3.11.2 and 6.9.0 | `backend/requirements.txt` | **Yes**. Nothing new to install |
| The demo file | `sample_data/clinic_payments_demo.csv` (the same 8 rows ChatGPT gives) | `sample_data/` | **Yes** |
| Somewhere to save charts | Nothing yet | — | New: `CHART_DIR` and `save_chart()` |

**Corrections to the ChatGPT draft:**

1. **Use our file layout, not the suggested one.** There is no `agents/` folder and no `chart_tools.py`. Every
   agent lives directly in `backend/app/`: the agent is `visualization_agent.py` and the two renderers are
   `charts.py`. ChatGPT itself said its names were suggestions.
2. **There is no `dataset_version` or `analysis_id`.** Each upload is stored once under its UUID, and the
   Analytics Agent deliberately does not save its result (Week 6, Class 1, correction 8). So the Visualization
   Agent **runs the Analytics Agent in-process** on every request. This is the draft's own fallback ("use the
   existing analytics service in-process"). The "mismatched version" tests cannot exist yet: say so, do not fake
   them.
3. **No natural-language or model chart selection today.** The request names the chart (`chart_type`), and
   the response says `selection_mode: "explicit"`. We do not add `rule_based` or `llm` modes. That would go
   beyond this stage, and Class 1 promised not to claim model-selected tools until we build and demonstrate
   one.
4. **No `aggregation` or `output_formats` fields.** The only aggregation that exists is the Analytics Agent's
   sum. Every chart is always saved as both HTML and PNG, **both or neither**, so there is no "partial" status.
   The statuses stay as Week 5 defined them: `completed`, `needs_clarification`, or an HTTP error. There is no
   `error` field.
5. **The draft's sample request would have been silently misread.** Pydantic ignores unknown fields by default,
   so `"aggregation": "mean"` would have been dropped and the chart would have shown sums. We now reject unknown
   fields with 422 (`extra="forbid"`) on both the Analytics and Visualization requests. This was a real bug in our
   Class 1 code, and it makes a good discussion point: *an ignored field is a silent change of meaning.*
6. **Bars are highest first, not file order.** ChatGPT lists Consultation, Refraction, Glasses. Our Analytics
   Agent orders categories highest first (Glasses, Consultation, Refraction), and the chart keeps that order.
7. **Titles use the column name, not "recorded payments" or "revenue".** The agent does not know what
   `amount_paid` means in business terms. The title is *"Total amount_paid by service"*. The unit `(NGN)`
   appears only because the request said `"currency": "NGN"`. We show the currency code, not the ₦ symbol.
8. **No authentication or dataset ownership exists**, so there is nothing to apply to downloads. The backend is
   for local use only (`127.0.0.1`).
9. **There is no logo file in the repository.** None was added, and none was recreated.
10. **A histogram of a text column is a clarification, not a 422.** The request is valid. The data cannot
    support it, which is exactly the Analytics Agent's `needs_clarification` case.
11. **Kaleido is not needed.** We agree with the draft: Plotly makes the HTML and Matplotlib makes the PNG, so
    Chrome is not involved.
12. **Each HTML file is about 5 MB.** `include_plotlyjs=True` puts all of plotly.js inside the file so it opens
    offline. `include_plotlyjs="cdn"` would make it about 10 KB, but it would need internet. We chose offline.
13. **Also fixed today: the root `.gitignore` was empty.** Before anyone makes the Git checkpoint the draft
    asks for, it now excludes `.venv/`, `backend/.env`, `frontend/.env.local` and `backend/storage/` (uploads,
    the database and charts). Note: the project folder is **not a Git repository yet**, so run `git init`
    first if you want that checkpoint.
14. **Swagger's "Try it out" box sends every field, and that is always refused.** It fills in `category_column`,
    `date_column` *and* `bin_edges` together, which no single chart type accepts, so students get
    *"date_column does not apply to a bar chart"* (422). The safety rule is right, but the first experience was
    confusing. `/docs` now has an **Examples** dropdown (Bar, Line, Histogram, Histogram with automatic bins)
    for `POST /agents/visualization`, plus a correct example for `POST /agents/analytics`. The error now says
    which line to delete. Tell students to **always start from the Examples dropdown**.

---

## 1. Learning outcomes

By the end of class, students can:

1. Explain why the Visualization Agent asks the Analytics Agent for numbers instead of calculating them.
2. Choose a bar chart for categories, a line chart for ordered months, and a histogram for a distribution.
3. Explain why a histogram needs **individual values**, and why three service totals cannot make one.
4. Explain why one `chart_data` object must feed both renderers.
5. Return a file as a **download link**, never as a server file path.
6. Test charts by checking their data and file contents, not only that a file exists.

---

## 2. Prepare before class

- [ ] Start the backend:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
  ```
- [ ] Run all tests (49 should pass):
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai\backend"
  ..\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ..\.venv\Scripts\python.exe tests\smoke_server.py
  ```
- [ ] **A reference solution is already in this repo:** `backend/app/visualization_agent.py`,
  `backend/app/charts.py`, `CHART_DIR` in `config.py`, `save_chart()` and `chart_path()` in `storage.py`,
  `default_bin_edges()` and `histogram_counts()` at the end of `analytics.py`, two routes in `main.py`, and 19
  tests in `backend/tests/test_visualization.py`. Generate all three charts in `/docs` before class and open
  them. Students build their own. This copy is for you to compare against.
- [ ] Pre-draw the three charts on paper or slides from the hand calculations in section 6.
- [ ] Work through the student handout **`teaching/WEEK6_CLASS2_SWAGGER_TESTING_GUIDE.md`** once yourself
  (about 30 minutes). It walks through every chart and 16 error tests click by click. Share it with students.

---

## 3. Timetable

| Time | Activity |
|---|---|
| 8:00–8:10 | Recap: the Analytics Agent's verified totals |
| 8:10–8:25 | Three charts, three questions. Why a histogram is different |
| 8:25–8:40 | Hand-calculate all three charts from the demo file |
| 8:40–9:10 | Build `chart_data`, the two renderers and the agent |
| 9:10–9:15 | Break |
| 9:15–9:35 | Add the two routes, save files, download them in `/docs` |
| 9:35–9:50 | Tests: right numbers, same data in both files, failures, safe downloads |
| 9:50–10:00 | Review, student demonstration, homework |

---

## 4. Recap (8:00–8:10)

Run `POST /agents/analytics` on the demo file and point at two parts of the result:

- `category_totals`: Glasses 30,000, Consultation 23,000, Refraction 7,000
- `period_totals`: 2026-09 25,000, 2026-10 35,000

Ask: *"If we want a chart of these, who should calculate the bar heights?"*

> "Nobody new. The Analytics Agent has already calculated them and checked them. If the Visualization Agent
> calculated them again, we would have two answers that could disagree."

---

## 5. Three charts, three questions (8:10–8:25)

| Question | Chart | Data it needs | Where it comes from |
|---|---|---|---|
| Which service has the highest total? | Bar | One total per category | `category_totals` |
| How did the total change by month? | Line | One total per month, in date order | `period_totals` |
| How are individual payments spread out? | Histogram | **Every individual payment** | The validated rows from `prepare_data()` |

**The key teaching point:**

> "A histogram counts how many *records* fall in each range. The service totals are three numbers, not eight
> payments. A histogram made from them would show three bars of one record each, which is a wrong picture."

**Rules the agent follows:**

- Bar: the value axis starts at 0. Long labels are wrapped onto several lines.
- Line: months stay in calendar order. A missing month is **not** filled with 0. The line joins the
  months that have records, and a warning names the missing months.
- Histogram: the bin edges are recorded and reported. A value outside the edges is **never dropped**. The
  agent asks for wider edges instead.

---

## 6. The demonstration dataset (8:25–8:40)

Same file and definitions as yesterday (`sample_data/clinic_payments_demo.csv`, fictional, amounts in naira
because *we* defined it, and covering 1–4 September and 1–4 October only).

### Calculate the answers by hand first

**Bar: total by service (highest first)**

| Service | Total |
|---|---|
| Glasses | 30,000 |
| Consultation | 23,000 |
| Refraction | 7,000 |

**Line: total by month**

| Month | Total |
|---|---|
| Sep 2026 | 25,000 |
| Oct 2026 | 35,000 |

*Two points show a change between two periods. They are not a trend.*

**Histogram: individual payments** `5000, 3000, 12000, 5000, 6000, 4000, 18000, 7000`

Edges `[0, 5000, 10000, 15000, 20000]`. Each interval includes its lower edge and excludes its upper edge,
except that the last one includes both.

| Interval | Payments | Count |
|---|---|---|
| 0 to under 5,000 | 3000, 4000 | 2 |
| 5,000 to under 10,000 | 5000, 5000, 6000, 7000 | 4 |
| 10,000 to under 15,000 | 12000 | 1 |
| 15,000 to 20,000 (inclusive) | 18000 | 1 |
| **Total** | | **8** |

Ask: *"Which interval does 5,000 go in?"* (The second, because the lower edge is included.) *"And 20,000?"* (The
last, because the final edge is included.)

---

## 7. The Visualization Agent contract

### Request: `POST /agents/visualization`

Send **one** chart type and only that type's field. A field from another chart type, or an unknown field, is
rejected with 422.

```json
{"task_id": "chart_bar_001", "dataset_id": "paste-the-UUID",
 "chart_type": "bar", "value_column": "amount_paid",
 "category_column": "service", "currency": "NGN"}
```
```json
{"task_id": "chart_line_001", "dataset_id": "paste-the-UUID",
 "chart_type": "line", "value_column": "amount_paid",
 "date_column": "visit_date", "time_grain": "month", "currency": "NGN"}
```
```json
{"task_id": "chart_hist_001", "dataset_id": "paste-the-UUID",
 "chart_type": "histogram", "value_column": "amount_paid",
 "bin_edges": [0, 5000, 10000, 15000, 20000], "currency": "NGN"}
```

| Field | Rule |
|---|---|
| `chart_type` | `bar`, `line` or `histogram`. Anything else is 422 |
| `category_column` | Required for bar. Not allowed for the others |
| `date_column` | Required for line. Not allowed for the others |
| `bin_edges` | Histogram only, optional, 2–51 strictly increasing finite numbers. Omit it and the agent chooses (Sturges rule) and reports the edges |
| `currency`, `remove_duplicates` | Passed to the Analytics Agent unchanged |

### Response (bar chart, trimmed)

```json
{
  "agent": "visualization_agent",
  "task_id": "chart_bar_001",
  "status": "completed",
  "dataset_id": "<your UUID>",
  "filename": "clinic_payments_demo.csv",
  "result": {
    "chart_id": "<server-made UUID>",
    "chart_type": "bar",
    "selection_mode": "explicit",
    "title": "Total amount_paid by service",
    "chart_data": {
      "chart_type": "bar",
      "labels": ["Glasses", "Consultation", "Refraction"],
      "values": [30000.0, 23000.0, 7000.0],
      "value_axis": "Total amount_paid (NGN)",
      "source": "analytics_agent.category_totals",
      "...": "..."
    },
    "artifacts": [
      {"format": "html", "media_type": "text/html", "filename": "zanyra-chart-<chart_id>.html",
       "size_bytes": 4824115, "download_url": "/charts/<chart_id>/html"},
      {"format": "png", "media_type": "image/png", "filename": "zanyra-chart-<chart_id>.png",
       "size_bytes": 31363, "download_url": "/charts/<chart_id>/png"}
    ]
  },
  "warnings": [],
  "questions": [],
  "definitions": {"value_column": "amount_paid", "currency": "NGN", "rows_included": 8, "...": "..."}
}
```

`chart_data` is the exact data both files draw. `definitions` is the Analytics Agent's, plus `bin_edges`,
`bin_source` and `bin_rule` for a histogram.

### Download: `GET /charts/{chart_id}/{html|png}`

| Situation | Response |
|---|---|
| PNG | 200 `image/png`, shown in the browser |
| HTML | 200 `text/html`, **downloaded** (open the saved file; it works offline) |
| Unknown chart | 404 *"Chart not found."* |
| `chart_id` not a UUID, or format not `html`/`png` | 422. So `../` can never reach another file |

### Statuses

| Situation | Response |
|---|---|
| Everything valid | 200 `completed`, both files saved |
| Anything the Analytics Agent would ask about (wrong column, blank or text amounts, bad dates, duplicates with no policy) | 200 `needs_clarification`, the same questions, **no files saved** |
| Values outside the requested `bin_edges` | 200 `needs_clarification` |
| Unknown or invalid field, wrong field for the chart type, bad edges | 422 |
| Unknown dataset or missing stored file | 404 |
| Unexpected crash | 500, logged |

---

## 8. Guided implementation (8:40–9:35)

### Step 1: Get verified numbers (`visualization_agent.py`)

Build an `AnalyticsAgentRequest` from the chart request and call `run_analytics_agent()`. If its status is
not `completed`, return its questions and stop.

> "We do not copy the Analytics Agent's checks. We call it. One set of rules, one set of numbers."

### Step 2: One `chart_data` object

Bar uses `category_totals`. Line uses `period_totals` and adds a warning for missing months. Histogram calls
`prepare_data()` for the validated individual values, then `histogram_counts(values, edges)` once. Its edges
are either requested or `default_bin_edges()`.

### Step 3: Two renderers, same data (`charts.py`)

- `render_png(chart)`: Matplotlib with `Figure` + `FigureCanvasAgg`, never `pyplot`. Each request has its own
  figure, so two requests cannot draw on each other's chart.
- `render_html(chart)`: Plotly with `include_plotlyjs=True`.
- Neither renderer recalculates anything. They only read `chart["labels"]`, `chart["values"]` and
  `chart["bin_edges"]`.
- Dataset text is **data, never markup**: `$` is escaped for Matplotlib (it means maths there) and `<b>` is
  escaped for Plotly (it reads HTML tags).

### Step 4: Save and link (`storage.py`, `main.py`)

- The server makes the `chart_id` (`uuid4()`). The client never chooses a file name or path.
- `save_chart()` writes both files or neither.
- `GET /charts/{chart_id}/{file_format}` validates both parts before touching the disk.

> "A chart saved somewhere on the server is only half the feature. The user needs a link that works."

### Step 5: Be honest about the "agent" part

Like yesterday, this is a **constrained workflow**: the request names the chart and fixed code draws it. A
model that reads *"show me payments by service"* and proposes `chart_type: "bar"` is a later step, and the
response would then say `selection_mode: "llm"`.

---

## 9. Test correct results and failures (9:35–9:50)

Tests are in `backend/tests/test_visualization.py`. They reuse `setUp` and `upload()` from `test_backend.py`
and the `DEMO` fixture from `test_agents.py`.

| Test | Expect |
|---|---|
| Bar | Labels and values as in section 6. Valid PNG. The HTML's Plotly data has the same values. plotly.js is embedded. The upload is unchanged |
| Line, with October rows first in the file | Still Sep then Oct, 25,000 then 35,000 |
| July and October only | No zeros added. A warning names August and September |
| Histogram | Edges as requested, counts `[2, 4, 1, 1]`, sum 8 |
| 18,000 changed to 20,000 | Still `[2, 4, 1, 1]` (the last edge is included) |
| No `bin_edges` | Edges from 3,000 to 18,000 are reported. Sum is still 8 |
| Same data | Both renderers receive the **same** `chart_data` object |
| No currency | Axis has no unit, plus a warning |
| Blank service | A `(Missing category)` bar, plus a warning |
| Long label with `<b>` and `$` | Wrapped and shown as plain text. The PNG is still valid |
| Same chart twice | Two different `chart_id`s. The first files are unchanged |
| Wrong column, text histogram, blank amount, `02/09/2026`, duplicates | `needs_clarification`, no files |
| Values outside the edges | `needs_clarification`, never dropped |
| Unknown dataset, `pie`, weekly grain, wrong field, bad edges, `"aggregation"` | 404 or 422, no files |
| Download with a bad id or `../` | 404 or 422 |

`smoke_server.py` also makes a chart on a real server, restarts it, and downloads the chart again.

---

## 10. Prompt for the AI coding assistant

```text
We are building ZANYRA Mini (teaching version of ZubeInsight AI) for the
AI Agentic Data Analytics Systems Engineering programme.
Week 6, Sunday: build the Visualization Agent.

Inspect before changing anything, especially:
- backend/app/analytics_agent.py (run_analytics_agent, prepare_data)
- backend/app/analytics.py       (create_chart: Figure + FigureCanvasAgg)
- backend/app/handoff.py         (agent_response envelope)
- backend/app/main.py            (load_stored_dataset, route conventions)
- backend/app/storage.py, config.py, schemas.py
- backend/tests/test_agents.py   (DEMO fixture, setUp/upload reuse)

Do NOT change calculate_analytics(), create_chart(), run_workflow(),
/analyze, reports or OpenClaw. All existing tests must keep passing.
Put new code in backend/app/ (no agents/ folder).

Implement:
1. schemas.py: VisualizationAgentRequest with task_id, dataset_id (UUID),
   chart_type Literal["bar","line","histogram"], value_column,
   category_column (bar only, required), date_column (line only, required),
   time_grain Literal["month"], bin_edges (histogram only, optional,
   2-51 finite, strictly increasing), currency, remove_duplicates.
   Reject fields that belong to another chart type, and unknown fields
   (extra="forbid").
2. visualization_agent.py: call run_analytics_agent() in-process; on
   needs_clarification return its questions and save nothing. Bar uses
   category_totals, line uses period_totals (warn about missing months,
   never fill with 0), histogram uses prepare_data()'s validated individual
   values with recorded bin edges (left-inclusive, last bin includes its
   right edge); ask if any value is outside the edges. Build ONE chart_data
   object. selection_mode is "explicit". Never accept values from the client.
3. charts.py: render_png (Matplotlib, Figure + FigureCanvasAgg, no pyplot)
   and render_html (Plotly, include_plotlyjs=True), both drawing the same
   chart_data. Palette #0A2540, #008C99, #3A86FF, #F5F7FA. Bar axis from 0,
   wrap long labels, thousands separators, escape dataset text ($ and HTML).
4. storage.py/config.py: CHART_DIR, save both files or neither, names from
   a server-made uuid4.
5. main.py: POST /agents/visualization and GET /charts/{chart_id}/{html|png}
   (chart_id: UUID, format: Literal). HTML as attachment, PNG inline,
   404 if missing. Never return a filesystem path.

Tests in backend/tests/test_visualization.py: bar 30000/23000/7000,
line 2026-09 25000 then 2026-10 35000, histogram edges
[0,5000,10000,15000,20000] -> [2,4,1,1]; read the values back out of the
HTML and check the PNG is a real image; both renderers get the same
chart_data; clarifications save no files; repeated requests do not
overwrite; bad chart ids cannot escape the chart folder.

Finish by listing changed files, the exact test output, three sample
requests for /docs, and remaining limitations.
```

**After it finishes:** students open both files for every chart and check each value against section 6.
Passing tests do not prove that a chart *looks* right. Someone has to look.

---

## 11. Live demonstration (in `/docs`)

The full click-by-click version, with the expected result of every step, is the student handout
`teaching/WEEK6_CLASS2_SWAGGER_TESTING_GUIDE.md`.

0. **First show the mistake on purpose:** open `POST /agents/visualization` → **Try it out** → **Execute**
   on Swagger's own `"string"` box. Read the 422 aloud: *"date_column does not apply to a bar chart."*
   Ask: *"Why is refusing better than ignoring it?"*
1. `POST /upload` with `clinic_payments_demo.csv`. Copy the `dataset_id`.
2. `POST /agents/visualization`: choose **Examples → "Bar chart: total by service"**, paste the
   `dataset_id`, **Execute**. Copy `result.artifacts[1].download_url`.
3. Open `http://127.0.0.1:8041/charts/<chart_id>/png` in the browser. Compare it with the board.
4. Open `.../html`. It downloads. Open the file: hover over the bars, then switch Wi-Fi off and reload. It
   still works.
5. Repeat with the **Line** and **Histogram** examples (paste the `dataset_id` again each time).
6. Send the histogram request with `"value_column": "service"`. *"It asks. It does not draw nonsense."*
7. Send `"bin_edges": [0, 5000, 15000]`. *"18,000 doesn't fit. It asks instead of silently dropping it."*
8. Send the bar request again and show that it gets a new `chart_id`, while the first link still works.

---

## 12. Questions to ask during class

| Question | Expected answer |
|---|---|
| Who calculated the 30,000 bar? | The Analytics Agent (`totals_by_category`), not the Visualization Agent |
| Why not let the browser send the values to draw? | Then anyone could draw any number and call it verified |
| Can we draw a payment histogram from the service totals? | No. A histogram needs the 8 individual payments |
| Why does one `chart_data` feed both files? | So the HTML and the PNG can never disagree |
| Why is the HTML 5 MB? | plotly.js is inside it, so it works offline |
| Why return a URL and not `D:\...\charts\x.png`? | The user's computer cannot open the server's disk, and paths leak server details |
| Did a model choose "bar"? | No. The request named it (`selection_mode: "explicit"`) |

---

## 13. Homework

1. Add a `sort` option for bar charts (`total` or `label`) with a test. Where should the sorting happen, in
   the Analytics Agent or in the Visualization Agent? Defend your answer.
2. Update the Visualization Agent contract in `docs/agent_responsibilities.md` to match your own build.
3. Write the rules (no model) that would turn *"compare payments by service"*, *"payments by month"* and
   *"how are payments spread"* into `chart_type`. Which questions would your rules have to send back as a
   clarification?

**Preview:** the Insight Agent explains these verified results in plain language. Like this agent, it may use
only the numbers the Analytics Agent returned.
