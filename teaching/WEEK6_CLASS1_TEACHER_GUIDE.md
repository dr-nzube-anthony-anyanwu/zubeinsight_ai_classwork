# Week 6, Class 1: Building the Analytics Agent

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 6, Class 1 (Saturday) |
| Date | Saturday, 7 November 2026 (confirm) |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | The Analytics Agent: metrics, category comparisons, time comparisons |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A working `POST /agents/analytics` endpoint that returns verified results for `clinic_payments_demo.csv`, with tests |
| Not today | Charts (Sunday's class), reports, Telegram/OpenClaw changes, AI-written numbers |

**Main message for the class:**

> "Last week we decided who does each job. Today the Analytics Agent gets real tools.
> The code calculates the numbers. The agent checks that a calculation is possible, runs the right tools,
> and says exactly how each number was produced."

---

## 0. What our project already has (read this before class)

| Need for today | What exists | File | Can we reuse it? |
|---|---|---|---|
| Find an uploaded dataset by ID | `require_dataset()`, `stored_path()`, `get_dataset()` | `backend/app/main.py`, `backend/app/storage.py` | **Yes**, as it is |
| Read the file safely | `load_dataset()`: CSV/XLSX, 20,000 rows, 60 columns, rejects empty files | `backend/app/analytics.py` | **Yes** |
| The dataset profile (the Data Understanding output) | `profile_dataset()`, saved at upload and returned by `GET /datasets/{id}` | `backend/app/analytics.py` | **Yes**. Use `profile["column_names"]` to check the requested columns |
| Data Understanding Agent (Week 5) | `POST /agents/data` → `run_data_agent()`, returning the shared envelope | `backend/app/data_agent.py`, `backend/app/handoff.py` | **Yes**. Same envelope |
| Agent design docs (Week 5) | Architecture, contracts, handoff rules | `docs/agent_*.md` | Update the Analytics Agent contract at the end of class |
| Duplicate policy | `clean_dataset(df, remove_duplicates)`. Works on a copy and returns `cleaning_actions` | `backend/app/analytics.py` | **Yes** |
| Safe numbers in JSON | `finite_number()` | `backend/app/analytics.py` | **Yes** |
| Week 3 KPIs | `calculate_analytics()` | `backend/app/analytics.py` | **No, not for this file.** See correction 2 |
| Language model | OpenRouter, used **only** to explain results in `generate_insights()` | `backend/app/insights.py` | Not needed today |

**Corrections to the ChatGPT draft:**

1. **The Data Understanding Agent is now in the repository** (it was missing when the draft was checked).
   `POST /agents/data` wraps `profile_dataset()` in the Week 5 envelope (`agent`, `task_id`, `status`,
   `dataset_id`, `filename`, `result`, `warnings`, `questions`). The `docs/` design files are there too. Students
   need their own working version before this class. If they don't have one, start with it.
2. **The existing analytics function cannot analyse today's file.** `calculate_analytics()` only recognises a
   numeric column literally named `revenue` (and `service` for grouping), and it never reads dates. I ran the
   demo CSV through the real code: it returns `total_revenue: None` and `revenue_by_service: []`, because the
   column is called `amount_paid`. **This is the best teaching moment of the class.** It shows why the Analytics
   Agent needs tools that take column names as inputs, instead of a hard-coded column name.
3. **Dates are not parsed anywhere yet.** The profile reports `visit_date` as `object` (text). The new tool must
   parse it explicitly using one agreed format (`YYYY-MM-DD`). The profile cannot tell us whether a dataset
   "contains dates". It can only tell us that a column contains text.
4. **`dataset_version: "raw_v1"` does not exist.** Every upload is stored once under its UUID. Leave this field out,
   or label it as planned.
5. **The draft's sample output contradicts itself.** It says partial months must be qualified, and then returns
   `"warnings": []`. Our file has only 1–4 September and 1–4 October, so a correct response **must** include a
   coverage warning.
6. **Currency was in the rules but not in the contract.** The agent cannot know the file is in naira. The
   request takes a `currency` field supplied by the person asking. If no currency is supplied, the agent adds a
   warning.
7. **Model-based request interpretation does not exist yet.** The only model call in the backend explains
   results. Today we build a **constrained Analytics Agent workflow**: a structured request, validation, then fixed
   tools. That is what we must call it.
8. **Do not call `save_result()`.** It overwrites the `/analyze` result, which the PDF report reads. The new agent
   returns its result and does not save it.
9. **Do not change `calculate_analytics()` or `run_workflow()`.** `/analyze`, the PDF report and the Telegram skill
   all depend on them. All existing tests must still pass.
10. **Empty datasets are already rejected at upload.** `load_dataset()` raises *"The dataset has no data rows"* and
    `/upload` returns 400. That failure case is already covered, so students only need to show it.

---

## 1. Learning outcomes

By the end of class, students can:

1. Explain how the Analytics Agent differs from the Data Understanding Agent.
2. Define a metric, including its denominator, before calculating it.
3. Explain why `calculate_analytics()` returns nothing for `amount_paid`, and why that justifies new tools that
   take column names as inputs.
4. Calculate a count, a total and an average through backend code.
5. Compare totals across categories and across months.
6. Return a structured result with definitions, warnings and an honest status.
7. Verify results against a small dataset checked by hand.

---

## 2. Prepare before class

- [ ] Start the backend (from `backend/README.md`):
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
  ```
- [ ] Open http://127.0.0.1:8041/docs.
- [ ] Run the existing tests so you know they pass **before** anyone changes the code:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai\backend"
  ..\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ```
- [ ] **A reference solution is already in this repo:** `backend/app/analytics_agent.py`, four tools at the end of
  `backend/app/analytics.py`, the route in `main.py`, and 17 agent tests in `backend/tests/test_agents.py`
  (30 tests pass in total). Try `POST /agents/analytics` in `/docs` before class. Students build their own; this
  copy is for you to compare against.
- [ ] The demo file is already saved as `sample_data/clinic_payments_demo.csv` (`clinic_operations.csv` is untouched):
  ```csv
  visit_id,visit_date,service,amount_paid
  V001,2026-09-01,Consultation,5000
  V002,2026-09-02,Refraction,3000
  V003,2026-09-03,Glasses,12000
  V004,2026-09-04,Consultation,5000
  V005,2026-10-01,Consultation,6000
  V006,2026-10-02,Refraction,4000
  V007,2026-10-03,Glasses,18000
  V008,2026-10-04,Consultation,7000
  ```
- [ ] Upload it once in `/docs` and run `POST /analyze` on it. Show the class that `total_revenue` is `null`
  (correction 2).

---

## 3. Timetable

| Time | Activity |
|---|---|
| 8:00–8:10 | Recap: what the profile tells us, and the `total_revenue: null` surprise |
| 8:10–8:25 | Metrics, category comparisons, time comparisons |
| 8:25–8:40 | Inspect the demo dataset and calculate the expected answers by hand |
| 8:40–9:10 | Build the tools and the agent (with the AI coding assistant) |
| 9:10–9:15 | Break |
| 9:15–9:35 | Add the route and demonstrate in `/docs` |
| 9:35–9:50 | Test correct results and failure cases |
| 9:50–10:00 | Review, student demonstration, homework |

---

## 4. Recap (8:00–8:10)

Ask: *"Last week our system learned to inspect a dataset. What can it tell us?"*

Expected answers, using the **real** field names from `profile_dataset()`:
`rows`, `columns`, `column_names`, `data_types`, `missing_values`, `missing_percent`, `duplicate_rows`,
`infinite_values`, `preview`.

Then upload `clinic_payments_demo.csv`, run `POST /agents/data` (the Week 5 agent), and run `POST /analyze`. Point at `"total_revenue": null`. Ask:

> "The file clearly has money in it. Why did our Week 3 code find nothing?"

Answer: `calculate_analytics()` looks for a column named `revenue`. Ours is called `amount_paid`. The code
assumed every dataset uses the same column names. **Today's agent must not make that assumption.**

| Data Understanding (profile) | Analytics Agent |
|---|---|
| What columns are there? | What is the total of `amount_paid`? |
| Which columns have missing values? | Which service has the highest total? |
| What type is `visit_date`? *(`object`, i.e. text)* | How did the total change between months? |
| Are there duplicate rows? | Which rows did this calculation include? |

**Teaching point:** the Analytics Agent reads the profile first to check that the requested calculation is
possible. If it is not, it says so and asks. It does not guess.

---

## 5. Explain the Analytics Agent simply (8:10–8:25)

> "The Data Understanding Agent opens the school register and tells us which columns it has. The Analytics
> Agent uses those columns to answer questions such as how many pupils attended, or which class attended most."

In ZANYRA Mini, the Analytics Agent does three jobs:

1. **Validate** the request: a supported operation, real columns and usable values.
2. **Call** deterministic backend tools (pandas code we wrote and tested).
3. **Return** the numbers with their definitions, warnings and a status.

> "If an AI model writes '₦60,000', that is just text. It is not evidence. The evidence is a calculation that our
> code ran on the stored file."

### A. Metrics

A **metric** is a number that answers a defined question.

| Question | Metric |
|---|---|
| How much payment is recorded? | Sum of `amount_paid` over the included rows |
| How many visit records are included? | Count of the included rows |
| What is the average payment per record? | Total ÷ included record count |

> "Average per visit **record** is not average per **patient**. We have no patient ID, so we cannot
> calculate per patient."

Call the metric **total recorded payments**, not "revenue". It is not an accounting figure.

### B. Category comparisons

Group by `service` (Consultation, Refraction, Glasses) and add up `amount_paid` in each group. The existing
`revenue_by_service` already does this for a column named `revenue`. Today we make the column a parameter.

### C. Time comparisons

Group by the month of `visit_date` and compare the two months.

> "Two months show a change between two periods. They do not show a long-term trend, and they do not explain
> why the change happened."

---

## 6. The demonstration dataset (8:25–8:40)

Agreed definitions for this fictional file (write them on the board):

- Each row is one completed visit record.
- `amount_paid` is a payment recorded for that visit.
- Amounts are in Nigerian naira. **We know this because we defined the file. The column name does not prove
  it.**
- There are no refunds, missing amounts or duplicate rows.
- Months are taken from `visit_date` (format `YYYY-MM-DD`).
- The file covers 1–4 September and 1–4 October only. It is not complete monthly data.

### Calculate the answers by hand first

These are verified against pandas on the real file. They become the tests.

| Metric | Expected |
|---|---|
| Included records | 8 |
| Total recorded payments | ₦60,000 |
| Average payment per record | ₦7,500 |

| Service (highest first) | Total | Records |
|---|---|---|
| Glasses | ₦30,000 | 2 |
| Consultation | ₦23,000 | 4 |
| Refraction | ₦7,000 | 2 |

*(Highest first matches the existing `revenue_by_service` ordering.)*

| Month | Total | Records | Dates covered |
|---|---|---|---|
| 2026-09 | ₦25,000 | 4 | 2026-09-01 to 2026-09-04 |
| 2026-10 | ₦35,000 | 4 | 2026-10-01 to 2026-10-04 |

- Absolute change: 35,000 − 25,000 = **10,000**
- Percentage change: (10,000 ÷ 25,000) × 100 = **40%**

**Correct:** "In the supplied records, October (1–4 Oct) is ₦10,000 higher than September (1–4 Sep), an increase
of 40%."

**Unsupported:** "The marketing campaign caused a 40% increase." The file contains nothing about marketing.

---

## 7. The Analytics Agent contract

This uses the Week 5 envelope from `backend/app/handoff.py` (`agent`, `task_id`, `status`, `dataset_id`,
`filename`, `result`, `warnings`, `questions`) and adds `definitions`. There is no `error` field: a failure
is an HTTP error with a `detail` message, so it can never look like a success (see `docs/agent_handoffs.md`).

### Request: `POST /agents/analytics` *(new route; it does not exist yet)*

```json
{
  "task_id": "analytics_001",
  "dataset_id": "paste-the-UUID-from-POST-/upload",
  "operation": "overview",
  "value_column": "amount_paid",
  "category_column": "service",
  "date_column": "visit_date",
  "time_grain": "month",
  "currency": "NGN",
  "remove_duplicates": null
}
```

| Field | Meaning | Rule |
|---|---|---|
| `task_id` | Links the answer to the request | Short text |
| `dataset_id` | Which upload | UUID, like `AnalyzeRequest`. Resolved with `require_dataset()`. **Never a file path** |
| `operation` | Which calculation | Only `"overview"` today. Anything else is rejected with 422 |
| `value_column` | The numbers to add up | Must exist and be fully numeric |
| `category_column` | Optional grouping | Must exist if given |
| `date_column` | Optional, for months | Must exist and parse as `YYYY-MM-DD` |
| `time_grain` | The period | Only `"month"` today |
| `currency` | Supplied by the person asking | Optional. Never inferred. If missing, the agent adds a warning |
| `remove_duplicates` | Duplicate policy | `null` means "not decided". If duplicates exist, the agent asks for a decision |

### Response (expected for the demo file)

```json
{
  "agent": "analytics_agent",
  "task_id": "analytics_001",
  "status": "completed",
  "dataset_id": "<your real UUID>",
  "filename": "clinic_payments_demo.csv",
  "result": {
    "metrics": {"record_count": 8, "total": 60000.0, "average_per_record": 7500.0},
    "category_totals": [
      {"category": "Glasses", "total": 30000.0, "records": 2},
      {"category": "Consultation", "total": 23000.0, "records": 4},
      {"category": "Refraction", "total": 7000.0, "records": 2}
    ],
    "period_totals": [
      {"period": "2026-09", "total": 25000.0, "records": 4, "first_date": "2026-09-01", "last_date": "2026-09-04"},
      {"period": "2026-10", "total": 35000.0, "records": 4, "first_date": "2026-10-01", "last_date": "2026-10-04"}
    ],
    "period_comparison": {
      "previous_period": "2026-09",
      "current_period": "2026-10",
      "absolute_change": 10000.0,
      "percentage_change": 40.0
    }
  },
  "definitions": {
    "operation": "overview",
    "value_column": "amount_paid",
    "currency": "NGN",
    "category_column": "service",
    "date_column": "visit_date",
    "date_format": "YYYY-MM-DD",
    "time_grain": "month",
    "rows_in_file": 8,
    "rows_included": 8,
    "filters": [],
    "average": "total divided by included records (per record, not per person)",
    "preparation_actions": ["Duplicate rows were retained.", "Missing values were not filled automatically."]
  },
  "warnings": [
    "Period totals cover only the supplied records: 2026-09 from 2026-09-01 to 2026-09-04, 2026-10 from 2026-10-01 to 2026-10-04. They are not complete monthly totals unless the file is known to cover every day.",
    "A change between two periods is not a trend and does not show a cause."
  ],
  "questions": []
}
```

Numbers come out as `60000.0` because the existing `finite_number()` returns floats, as `total_revenue` does
today. `preparation_actions` is the `cleaning_actions` list from `clean_dataset()`.

### Statuses and HTTP codes (keep the backend's existing conventions)

| Situation | Response |
|---|---|
| Everything valid | 200, `status: "completed"` |
| Column missing, non-numeric or missing amounts, unparseable dates, duplicates with no policy | 200, `status: "needs_clarification"`, `questions` explains what to decide, `result: null` |
| Unknown `dataset_id` | 404 *"Dataset not found."* (existing `require_dataset()`) |
| Stored file missing | 404 *"The stored data file is missing."* (same as `/analyze`) |
| Unsupported `operation` or `time_grain` | 422 from Pydantic validation, before any code runs |
| Unexpected crash | 500, logged, like `/analyze` |

Example `needs_clarification` (V002's amount is blank):

```json
{
  "status": "needs_clarification",
  "result": null,
  "questions": ["Rows with no usable value in 'amount_paid' (blank or infinite): 1. Should these rows be excluded, or should the file be corrected first? Unknown amounts are never treated as 0."],
  "warnings": [],
  "definitions": null
}
```

---

## 8. Guided implementation (8:40–9:35)

### Step 1: Read the existing code (5 min)

Open `backend/app/analytics.py` and answer together:

- What does `calculate_analytics()` accept? *(A DataFrame only, with no column names.)*
- Does it group? *(Yes, by `service`, but only for `revenue`, and only the top 10.)*
- How does it handle missing values? *(Means exclude them. `sum(min_count=1)` returns `None` if every value is missing.)*
- Does it read dates? *(No. Its own `assumptions` say so.)*

> "We do not build a second analytics engine somewhere else. We add four small tools to the same file, next to
> the existing ones, and reuse `load_dataset`, `clean_dataset` and `finite_number`."

### Step 2: Four deterministic tools, in `backend/app/analytics.py`

| Tool | Returns |
|---|---|
| `basic_metrics(df, value_column)` | `record_count`, `total`, `average_per_record` |
| `totals_by_category(df, value_column, category_column)` | One total and count per category, highest first |
| `totals_by_month(df, value_column, dates)` | One total, count, first date and last date per month |
| `compare_periods(previous, current)` | `absolute_change`, `percentage_change` (`None` and a warning if previous is 0) |

These are plain pandas functions. They do not use a model and do not read files.

### Step 3: Validation, in a new `backend/app/analytics_agent.py`

In this order, before calculating anything:

1. The dataset exists (`require_dataset()` in the route).
2. Each requested column is in `record["profile"]["column_names"]`, the stored output of the Data Understanding
   step. If one is missing, ask, and list the available columns.
3. `value_column` is fully numeric. Count blanks/NaN, non-numeric text (`"5,000"`) and infinite values
   separately. If any are found, ask.
4. `date_column` (if given) parses with `pd.to_datetime(..., format="%Y-%m-%d", errors="coerce")`. If any value
   fails, ask. **Never guess between 01/02 and 02/01.**
5. Duplicates: if `profile["duplicate_rows"] > 0` and `remove_duplicates` is `null`, ask. Otherwise apply
   `clean_dataset(df, remove_duplicates)` and record its actions.
6. The operation is supported (Pydantic `Literal` handles this).

### Step 4: Coordinate

```text
Receive request (Pydantic validates operation and time_grain)
→ require_dataset(dataset_id) → stored_path() → load_dataset()
→ validate columns, values, dates and duplicates   → needs_clarification? return now
→ basic_metrics → totals_by_category → totals_by_month → compare_periods
→ build definitions and warnings (currency, coverage, two-period caution)
→ return the envelope. Do not save it, and do not touch the uploaded file
```

### Step 5: Be honest about the "agent" part

Today's agent follows a fixed sequence after validation. Call it a **constrained Analytics Agent workflow**.
Translating a natural-language question ("compare payments by service and show the monthly change") into this
request with a model is a **later step**. The rule for that step is already agreed: the model may only propose a
request, and Pydantic and the column checks decide whether it runs. Do not claim that the model selects tools
until we have built and demonstrated it.

---

## 9. Test correct results and failures (9:35–9:50)

Tests go in `backend/tests/test_agents.py`, next to the Week 5 Data Understanding Agent tests. They reuse
`setUp` (temporary storage, no AI keys) and `upload()` from `test_backend.py`. The reference copy already
has every row below.

| Test | Upload | Request change | Expect |
|---|---|---|---|
| Demo fixture | demo CSV | none | All numbers in section 6, 2 warnings |
| No currency | demo CSV | `currency: null` | completed, plus a currency warning |
| Wrong column | demo CSV | `value_column: "revenue"` | needs_clarification, lists the real columns |
| Missing amount | V002 amount blank | none | needs_clarification, "1 row" |
| Text amount | V002 amount `"5,000"` (quoted) | none | needs_clarification, "not numeric" |
| Ambiguous date | V002 date `01/09/2026` | none | needs_clarification |
| Duplicate row | V001 line repeated exactly | `remove_duplicates: null` | needs_clarification |
| Duplicate removed | same | `remove_duplicates: true` | completed, 8 records, action recorded |
| Zero baseline | Sep amounts all `0`, Oct `5000` | none | `percentage_change: null` and a warning |
| One month only | Sep rows only | none | `period_comparison: null` and a warning |
| Unknown dataset | none | random UUID | 404 |
| Unsupported operation | demo CSV | `operation: "forecast"` | 422 |
| Empty file | header row only | upload only | 400 at `/upload` (already true) |
| Source unchanged | demo CSV | after the call | Stored file bytes are identical |
| Old features | none | none | All existing tests still pass |

Run:
```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\backend"
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe tests\smoke_server.py
```

---

## 10. Prompt for the AI coding assistant

```text
We are building ZANYRA Mini (teaching version of ZubeInsight AI) for the
AI Agentic Data Analytics Systems Engineering programme.
Week 6, Saturday: build the Analytics Agent.

Inspect the repository before changing anything, especially:
- backend/app/main.py      (require_dataset, stored_path, /upload, /analyze)
- backend/app/storage.py   (get_dataset; save_result overwrites /analyze results)
- backend/app/analytics.py (load_dataset, profile_dataset, clean_dataset,
                            finite_number, calculate_analytics)
- backend/app/schemas.py   (AnalyzeRequest: dataset_id is a UUID)
- backend/app/handoff.py   (agent_response: the shared Week 5 envelope)
- backend/app/data_agent.py (the Week 5 Data Understanding Agent)
- backend/tests/test_agents.py (Data Agent tests; reuses setUp and upload
                                from test_backend.py)

Note: calculate_analytics() only recognises a column named "revenue" and does
not parse dates. Do NOT change it, run_workflow(), /analyze, reports or the
OpenClaw/Telegram integration. All existing tests must keep passing.

Implement a constrained Analytics Agent workflow:
1. In analytics.py add deterministic tools that take column names as
   parameters: basic_metrics, totals_by_category (highest first),
   totals_by_month (with records, first_date, last_date) and compare_periods
   (percentage_change None when the previous total is 0). Reuse finite_number.
2. In schemas.py add AnalyticsAgentRequest: task_id, dataset_id (UUID),
   operation Literal["overview"], value_column, optional category_column,
   optional date_column, time_grain Literal["month"], optional currency,
   remove_duplicates: bool | None = None.
3. In a new backend/app/analytics_agent.py, validate before calculating:
   requested columns exist in the stored profile's column_names; the value
   column has no blanks, non-numeric text or infinite values; dates parse with
   format "%Y-%m-%d"; duplicates exist and remove_duplicates is None -> ask.
   Any problem returns status "needs_clarification" with clear questions and
   result null. Apply clean_dataset(df, remove_duplicates) and report its
   actions as definitions.preparation_actions.
4. Add POST /agents/analytics in main.py using require_dataset, stored_path
   and load_dataset. Keep the existing 404/422/500 conventions. Do not call
   save_result. Never modify the uploaded file.
5. Return the envelope from handoff.agent_response() with agent
   "analytics_agent", result {metrics, category_totals, period_totals,
   period_comparison}, and add definitions. Failures are HTTP errors,
   not an error field.

Warnings must include: missing currency (never infer it from a column name),
partial-period coverage (the dates each month actually covers), and that a
two-period change is not a trend or a cause.

Fixture clinic_payments_demo.csv must give: 8 records, total 60000, average
7500, Glasses 30000, Consultation 23000, Refraction 7000, 2026-09 25000,
2026-10 35000, change 10000, 40%.

Add tests to backend/tests/test_agents.py for the fixture and for: wrong
column, missing amount, "5,000" text amount, 01/09/2026 date, duplicate with
no policy, duplicate removed, zero baseline, a single month, an unknown
dataset (404), operation "forecast" (422), and the stored file unchanged.

Do not execute model-generated code or SQL. Do not add a model call.
Do not create charts or reports. Describe the result as a constrained
workflow, not as model-selected tool use.

Finish by listing changed files, the exact test output, a sample request
for /docs, and any remaining limitations.
```

**After it finishes:** students check every number against section 6 by hand, and check that it did not edit
`calculate_analytics()`. The AI's code is a draft until the tests pass and the numbers match.

---

## 11. Live demonstration (in `/docs`)

1. Start the backend (section 2) and open http://127.0.0.1:8041/docs.
2. `POST /upload` with `clinic_payments_demo.csv`. Copy the real `dataset_id`.
3. `POST /agents/data` with `{"task_id": "data_001", "dataset_id": "..."}` to show the profile: 8 rows,
   `amount_paid` is `int64`, `visit_date` is `object`, 0 missing, 0 duplicates, and one warning that types are
   inferred.
4. Record the file's fingerprint:
   ```powershell
   Get-FileHash "D:\technologies\class technologies\zubeinsight_ai\backend\storage\uploads\<dataset_id>.csv"
   ```
5. `POST /agents/analytics` with the request in section 7.
6. Compare every number with the board.
7. Change `value_column` to `revenue` and show the `needs_clarification` reply. *"It asks. It does not
   guess."*
8. Run `Get-FileHash` again. The hash must be the same.

---

## 12. Questions to ask during class

| Question | Expected answer |
|---|---|
| Why did `/analyze` give `total_revenue: null`? | It only looks for a column named `revenue` |
| Who calculates the 60,000? | pandas code in `basic_metrics()`, never the model |
| How do we know it is naira? | The person asking told us (`currency`). The file does not say |
| Is 25,000 "September's revenue"? | No. It is recorded payments for 1–4 September in this file |
| Blank amount: use 0? | No. Unknown is not zero. Ask |
| Did October grow because of marketing? | The file cannot say |
| Is this a model choosing tools? | Not yet. It is a constrained workflow |

---

## 13. Homework

1. Add a second operation, `category_only`, that needs no date column. Add a test.
2. Update the Analytics Agent contract in `docs/agent_responsibilities.md` to match what you built, with each tool
   labelled EXISTS (file and function) or PLANNED.
3. Answer in writing: *"If the file had a `payment_status` column with `refunded` rows, what would you need to
   decide before calculating total recorded payments?"* (Link this to the Week 5 demo, where including refunded
   and pending rows changed the top service.)

**Preview of Sunday:** the Visualization Agent turns `category_totals` and `period_totals` into charts. It may only
draw numbers that the Analytics Agent returned.
