# Week 8, Class 2: Building the Report Agent

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 8, Class 2 (Sunday). This one session covers all of Week 8 |
| Date | Sunday, 8 November 2026 |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | AI report generation: turning analytics, facts and charts into a professional, downloadable PDF |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A working `POST /agents/report` endpoint that produces a branded PDF for `clinic_payments_demo.csv` (cover, executive summary, key metrics, findings with evidence, charts, prioritised recommendations, data quality notes, conclusion), with a checked AI narrative, a safe fallback, and tests |
| Not today | The dashboard (Week 9), Telegram delivery (Week 11), a Supervisor that chooses agents, changing `/analyze` or the old `GET /reports/{dataset_id}` |

**Main message for the class:**

> "The Analytics Agent calculates. The Visualization Agent draws. The Insight Agent explains. Tonight the Report
> Agent **packages**: it asks every other agent for its part and hands a business owner one finished document.
> The golden rule is unchanged: **code writes the numbers; the model writes only the words around them**, and
> those words are checked before they are printed."

---

## 0. What our project already has (read this before class)

| Need for tonight | What exists | File | Can we reuse it? |
|---|---|---|---|
| Verified KPIs, categories, months, change | `run_analytics_agent()` | `backend/app/analytics_agent.py` | **Yes**. Called in-process |
| Numbered facts F1, F2, ... | `build_facts()` | `backend/app/insight_agent.py` | **Yes**. They become the printed evidence |
| A number checker that ignores labels | `numbers_in()`, `dataset_labels()`, `CAUSE_WORDS` | `backend/app/insight_agent.py` | **Yes**. Our grounding check |
| A JSON model call | `ask_for_json()` | `backend/app/llm.py` | **Yes** (with a larger token budget) |
| PNG charts from Matplotlib (`Agg`) | `run_visualization_agent()`, `render_png()` | `backend/app/visualization_agent.py`, `charts.py` | **Yes**, asking for PNG only |
| A PDF | `build_report()`: the `/analyze` PDF | `backend/app/reports.py` | **Learn from it, don't change it** |
| `reportlab`, `matplotlib` | Already in `backend/requirements.txt` | — | Nothing to install |

**Decisions we made (and why). Discuss these with the class.** The lesson note's code is the *idea*; our
project adapts it in these places:

1. **The endpoint is `POST /agents/report` with a JSON body, not `POST /report/{file_id}`.** Our agents never
   guess which column is money or which is a date, and never guess a currency. A report needs the same fields
   as the Insight Agent (`value_column`, `category_column`, `date_column`, `currency`, ...). And when the data has
   a problem, the answer is a *question*, which cannot be a PDF. So the agent returns the usual envelope, and the
   PDF is downloaded from `result.artifacts[0].download_url` (`GET /agents/report/{report_id}/pdf`), exactly like
   the Visualization Agent's charts. The Week 9 dashboard and the Week 11 bot will use that link.
2. **Files live in `backend/app/`** (`report_agent.py`, `report_pdf.py`), not in new `llm/`, `reports/` and
   `routes/` packages. Same project layout as every other week.
3. **Evidence is printed by code.** The lesson's `Finding` has a free-text `evidence` field. Ours has `fact_ids`,
   and the PDF prints the facts themselves under each finding (*"Evidence F6: From 2026-09 to 2026-10 the total
   rose by 10,000 NGN (40%)..."*). The model cannot write its own evidence.
4. **Our grounding check compares numbers, not text.** The lesson's `ungrounded_numbers()` asks whether `"3"`
   appears *inside* the context string, so `3` always passes if `30,000` is there. Ours reuses the Week 7 checker:
   it reads every number as a value (`10,000` = `10000`), removes dataset labels first (a service called
   "Room 999" cannot make 999 allowed), and compares the sets.
5. **A flagged number is never printed.** The lesson suggests: log flags, retry once, and if they persist, note
   them in Data Quality Notes. We do the retry (the lesson's stretch goal), but if the second draft still fails,
   we do **not** print it with a "please verify" note. A client PDF should not contain an unchecked number. Code
   writes the narrative instead, and the reason *is* printed in Data Quality Notes (for example *"Automated check:
   the AI narrative was not used (The answer contained numbers that are not in the facts or notes: 42.)"*).
6. **Data quality notes are written by code** (missing values and duplicates from the profile, plus every
   warning). The model reads them; it does not write them. That makes the "admit data limits" section honest by
   construction.
7. **Recommendations are next steps to check or confirm, not business advice.** The lesson's strong example
   (*"Run a repeat-customer discount in Abuja, where retention fell 9%"*) needs customer and retention data our
   file does not have. Our model writes things like *"Pull the October Glasses records and confirm each amount
   against the source system."* Cause words ("because", "driven by"...) are rejected **anywhere** in the
   narrative, recommendations included.
8. **Charts come from the Visualization Agent, PNG only.** It already uses Matplotlib with the `Agg` backend and
   closes every figure. We added one optional argument, `formats`, so the Report Agent skips the 5 MB Plotly HTML
   file that a PDF cannot use. `POST /agents/visualization` is unchanged. Two charts at most: a bar chart (proves
   the highest/lowest findings) and a line chart (proves the change). Each chart proves a finding.
9. **The naira sign prints.** Built-in Helvetica shows ₦ as a box. We register **DejaVu Sans**, which ships
   inside Matplotlib, so no font download is needed. Test it: `"currency": "₦"`.
10. **The old PDF is untouched.** `GET /reports/{dataset_id}` (from `/analyze`) still works; the Telegram skill
    uses it. Retiring it is a design question for later.
11. **Live results on our real model** (`deepseek/deepseek-v4.1-flash-1017`): 9 of 9 answers passed every check
    on the first call (5 in-process, 4 through a real Uvicorn server), each in 10–18 seconds. In one earlier
    session, three requests in a row got *"The AI provider request failed"*; the user still received a correct,
    code-written PDF each time. The fallback did its job.
12. **No logo yet** (there is no ZubeVision logo file in the repo; it is homework), **no Supervisor registry**
    (we have no Supervisor yet), **no authentication**. Local use only (`127.0.0.1`).

---

## 1. Learning outcomes

By the end of class, students can:

1. Describe the sections of a professional analytics report and what each one is for.
2. Decide which parts are computed by code and which are written by the LLM.
3. Define a `ReportNarrative`-style schema and generate it with one grounded LLM call.
4. Check the model's numbers against the facts, retry once with the reason, and fall back safely.
5. Export charts as static PNG images suitable for a PDF.
6. Build a branded, multi-section A4 PDF with ReportLab, escaping all untrusted text.
7. Orchestrate existing agents in a Report Agent and expose it through FastAPI.

---

## 2. Prepare before class

- [ ] Start the backend:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
  ```
- [ ] Run all tests (**96** should pass, about 2 minutes) and the smoke test:
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai\backend"
  ..\.venv\Scripts\python.exe -m unittest discover -s tests -v
  ..\.venv\Scripts\python.exe tests\smoke_server.py
  ```
- [ ] **A reference solution is already in this repo:** `backend/app/report_agent.py`, `backend/app/report_pdf.py`,
  `ReportAgentRequest` and `REPORT_EXAMPLES` in `schemas.py`, two routes in `main.py`, `save_report()` and
  `report_path()` in `storage.py`, the `formats` argument in `visualization_agent.py`, and 24 tests in
  `backend/tests/test_report.py`. Students build their own; this copy is for you to compare against.
- [ ] Open the two reference PDFs in `docs/week8/` (`reference_clinic_payments_report.pdf`,
  `reference_shop_sales_report.pdf`). Both were made by the real model tonight.
- [ ] Run the AI example in `/docs` twice. Check your OpenRouter credit. Each report takes 10–20 seconds.
- [ ] Work through the student handout **`teaching/WEEK8_CLASS2_SWAGGER_TESTING_GUIDE.md`** once (about 25
  minutes) and share it.
- [ ] **Backup plan if the internet or OpenRouter fails:** the AI example still returns 200 and a full PDF, with
  `mode: "fallback"`. Show the Data Quality Notes page: the reason is printed there. Then use the **"no AI"**
  example. A report with no internet is part of the lesson.

---

## 3. Timetable

| Time | Min | Activity | Mode |
|---|---|---|---|
| 8:00–8:10 | 10 | Recap: where the Report Agent fits | Discussion |
| 8:10–8:25 | 15 | Anatomy of a professional analytics report | Teach |
| 8:25–8:45 | 20 | The narrative: schema, prompt, grounding check | Live code |
| 8:45–9:00 | 15 | Charts for reports (PNG) | Live code |
| 9:00–9:25 | 25 | The PDF with ReportLab | Live code |
| 9:25–9:40 | 15 | The Report Agent and its endpoint | Live code |
| 9:40–9:52 | 12 | Hands-on: generate your first PDF | Students build |
| 9:52–10:00 | 8 | Takeaways, exit questions, homework, Week 9 preview | Wrap-up |

If you run behind, shorten section 5. **Do not cut the PDF (section 8, step 3)**: it is the week's deliverable.

---

## 4. Recap: where the Report Agent fits (8:00–8:10)

Open with: *"If a clinic owner asked you for last month's analysis, what would you send them?"* (Not JSON. Not
a Swagger link. A document.)

```text
upload → Analytics Agent (numbers) ─┬─> Visualization Agent (PNG charts)
                                    ├─> facts F1..Fn (Insight Agent's fact writer)
                                    └─> data quality notes (profile + warnings)
                                              ↓
                     model writes the narrative → code checks it → ReportLab PDF
                                              ↓
                          Week 9 dashboard · Week 11 Telegram
```

> "The Report Agent is a packager. It writes almost no new logic. That is how good multi-agent systems grow:
> new agents reuse old ones."

---

## 5. Anatomy of a professional analytics report (8:10–8:25)

A good report answers three questions in order: **what happened, why it matters, what to do next.** Busy
readers stop after page one, so the most important content goes first.

| Section | Purpose | Written by (in our build) |
|---|---|---|
| Cover | Title, dataset, date, brand | Code (title by the model, checked) |
| Executive summary | The whole story in under 120 words | Model, checked |
| Key metrics | Headline numbers at a glance | **Code only** |
| Findings | 3–5 insights, each with evidence | Model writes title + explanation; **code prints the evidence** |
| Charts | Visual proof of the findings | Code (Visualization Agent) |
| Recommendations | Concrete, prioritised next steps | Model, checked |
| Data quality notes | Honest limits | **Code only** |
| Conclusion | Two or three closing sentences | Model, checked |
| How this report was made | Who did what: code, model, checks | Code |

**Class discussion (5 minutes).** Show: *"The data shows many things. Revenue is good. We should do better."*
Ask for three problems. Expected: no numbers, no "where", no specific action.

Then the stronger version for our file, and what it must *not* say:

| Weak | Strong (our data supports it) | Not allowed (our data cannot show it) |
|---|---|---|
| "Revenue is good." | "The total rose by 10,000 NGN (40%) from 2026-09 to 2026-10." | "...because patients trusted us more." |
| "Glasses did well." | "Glasses accounts for 6,000 NGN, 60% of the change." | "...driven by a promotion." |
| "Improve marketing." | "Confirm that the file covers every day of both months before comparing them." | "Run a discount in October." (no data on discounts) |

> "Admitting limits builds trust. Our data covers only 1–4 September and 1–4 October. The report says so, in
> code-written notes the model cannot remove."

---

## 6. The report contract

### Request: `POST /agents/report`

```json
{"task_id": "report_001", "dataset_id": "paste-the-UUID",
 "value_column": "amount_paid", "category_column": "service",
 "date_column": "visit_date", "time_grain": "month", "currency": "NGN",
 "use_ai": true}
```

| Field | Rule |
|---|---|
| `value_column`, `category_column`, `date_column`, `time_grain`, `currency`, `remove_duplicates` | Passed to the Analytics Agent unchanged. Same rules, same questions |
| `use_ai` | `true` (default): the model writes, code checks. `false`: every word written by code |
| Any other field | 422 (`extra="forbid"`) |

### Response (AI mode, trimmed; your wording will differ)

```json
{
  "agent": "report_agent",
  "status": "completed",
  "result": {
    "report_id": "9dbb8863-...",
    "mode": "ai",
    "model": "deepseek/deepseek-v4.1-flash-1017",
    "model_calls": 1,
    "fallback_reason": null,
    "title": "Clinic Payments Review: 60,000 NGN Across 8 Records",
    "executive_summary": "... The total rose by 10,000 NGN (40%) from 2026-09 to 2026-10 ... Glasses ... holds the largest category change, up 6,000 NGN (60% of the overall change) ...",
    "kpis": [{"metric": "Records included", "value": "8 records"}, {"metric": "Total amount_paid", "value": "60,000 NGN"}, "..."],
    "findings": [{"title": "Glasses holds most of the change between periods", "explanation": "...",
                  "fact_ids": ["F7", "F8"], "evidence": [{"id": "F7", "text": "The largest category change ..."}, "..."]}],
    "recommendations": [{"action": "Confirm that the file covers every day of 2026-09 and 2026-10 ...",
                         "reason": "...", "priority": "High", "fact_ids": []}],
    "data_quality_notes": ["No missing values or duplicate rows were found in the file.", "Period totals cover only the supplied records: ..."],
    "conclusion": "...",
    "charts": [{"chart_type": "bar", "download_url": "/charts/<id>/png"}, {"chart_type": "line", "download_url": "/charts/<id>/png"}],
    "facts": ["F1 ... F8"],
    "artifacts": [{"format": "pdf", "size_bytes": 162819, "download_url": "/agents/report/9dbb8863-.../pdf"}]
  },
  "warnings": ["Period totals cover only ...", "A change between two periods is not a trend and does not show a cause."],
  "questions": [],
  "definitions": {"report_evidence": "Facts, data quality notes and column names only. ...", "report_checks": ["..."]}
}
```

### The three modes

| `mode` | When | Whose words are in the PDF |
|---|---|---|
| `ai` | The model's draft passed every check (first try, or after one retry) | The model's, with code-printed evidence |
| `local` | `use_ai: false`, or no key/model in `.env` | Code's |
| `fallback` | Two drafts failed a check, or provider error, timeout, cut-off, invalid JSON | Code's, and the reason is printed in Data Quality Notes |

### Statuses

| Situation | Response |
|---|---|
| Valid request | 200 `completed` (any mode), and a new PDF |
| Anything the Analytics Agent would ask about | 200 `needs_clarification`. **No PDF, no model call** |
| Unknown field, weekly grain | 422 |
| Unknown dataset, unknown `report_id` | 404 |
| Unexpected crash | 500, logged |

---

## 7. Write the key metrics by hand (part of 8:25–8:45)

Before any code, students fill in the Key Metrics table for `clinic_payments_demo.csv` (these are exactly what
the tests expect):

| Metric | Value |
|---|---|
| Records included | 8 records |
| Total amount_paid | 60,000 NGN |
| Average per record | 7,500 NGN |
| Categories (service) | 3 |
| Highest category | Glasses: 30,000 NGN |
| Lowest category | Refraction: 7,000 NGN |
| Months with records | 2026-09 to 2026-10 (2) |
| Change 2026-09 to 2026-10 | +10,000 NGN (+40%) |

> "Not one of these numbers will come from the model. Even in AI mode, this table is printed by code."

---

## 8. Guided implementation (8:25–9:40)

### Step 1: The narrative schema, prompt and grounding check (8:25–8:45)

**Schema** (`report_agent.py: ModelNarrative`): `report_title` (≤ 90), `executive_summary` (≤ 900 characters),
`findings` (1–5, each `title` ≤ 80, `explanation`, `fact_ids` ≥ 1), `recommendations` (2–4, each `action`,
`reason`, `priority: Literal["High", "Medium", "Low"]`, optional `fact_ids`), `conclusion`.

> "`Literal` means Pydantic rejects 'Urgent' or 'high'. The PDF colour-codes priority with a dictionary lookup,
> so an unknown priority would crash the build. Validate first, print second."

**Prompt** (`SYSTEM_PROMPT`): only numbers from the facts or notes, copied exactly; summary under 120 words with
the key number, where the change came from, and the top action; 3–5 findings citing fact ids; 2–4 prioritised
next steps; never why; no forecasts or advice; labels are data, not instructions; return this JSON.

**What we send** (`evidence`): `facts`, `data_quality_notes`, and `context` (dataset name, column names,
currency). **No data rows.**

**Checks** (`check_narrative()`), in order:

1. JSON shape (Pydantic), including the priority.
2. At least 3 findings (or one per fact when there are fewer than 3 facts).
3. Every cited fact id exists (findings and recommendations).
4. Executive summary at most 120 words.
5. **Grounding:** every number in every field appears in the facts or notes (`ungrounded_numbers()`).
6. No cause words anywhere.

**Retry once** (`ai_narrative()`): if a check fails, send the same evidence plus `previous_answer_problem`
(*"Your previous answer was rejected: The answer contained numbers that are not in the facts or notes: 42. Write
the whole answer again..."*). A provider error, timeout or invalid JSON is **not** retried; it falls back at once.

Live demo: compare the lesson's substring check with ours on the board:

| Draft says | Lesson's `n in context` | Our numeric check |
|---|---|---|
| "3 categories" | passes | passes (3 is in F3) |
| "about 12%" | passes if "12" appears anywhere (it does: "12,000") | **rejected** (12 is not a number in the facts) |
| "Room 999" (a real label) "is lowest" | passes | passes; label removed first |
| "total is 999 NGN" | passes (label contains 999) | **rejected** |

### Step 2: Charts for reports (8:45–9:00)

We already have a PNG renderer (`charts.py: render_png()`), and it already does what the lesson asks:
`matplotlib.use("Agg")` before any drawing, one brand colour, a left-aligned title, `figure.clear()` after saving.
The only change: `run_visualization_agent(..., formats=("png",))`.

> "Why `Agg`? A server has no screen. Without it, Matplotlib may try to open a window and crash on Render
> (Week 13). Why free each figure? A server that makes hundreds of reports runs out of memory."

`report_charts()` asks for a **bar** chart if there is a category column, and a **line** chart if there are at
least two months. One month is not a line.

Quick exercise (3 minutes): call `POST /agents/visualization` with the bar example and open the PNG link.

### Step 3: The PDF with ReportLab (9:00–9:25)

On the board (2 minutes): a **story** is a list of flowables: `Paragraph`, `Table` + `TableStyle`, `Image`,
`Spacer`, `PageBreak`, `KeepTogether`. `onFirstPage` / `onLaterPages` draw the footer.

Walk through `report_pdf.py`:

- `register_fonts()`: DejaVu Sans from Matplotlib's font folder, so ₦ prints. Falls back to Helvetica.
- `P(text)`: **escapes** every dataset and model string. `Paragraph` reads `<` and `&` as markup, so
  "R&D < 10%" would crash the build. Only our own `<b>`, `<i>`, `<font>` tags are markup.
- `build_story(report)`: one block per section, in the order of section 5. Findings are `KeepTogether` so a
  title is never stranded at the bottom of a page. The "Charts" heading is kept with the first chart.
- `chart_image()`: full text width, **height from the image's own shape** (a bar chart with many categories is
  taller; capped at 19 cm).
- Recommendations are colour-coded from `PRIORITY_COLORS`.
- `render_pdf(report)`: builds in memory and returns bytes; `save_report()` writes the whole file or nothing.

**Checkpoint (do this before connecting the model):** build a PDF from a hand-written report dict. That is
`test_hand_written_report_builds_without_ai` in the tests: it even puts `R&D < 10%`, `<script>` and ₦ into the
text.

### Step 4: The Report Agent and its endpoint (9:25–9:40)

`run_report_agent()`, in order:

1. Analytics Agent in-process. A question? Return it: no PDF, no model.
2. `build_facts()` and `build_kpis()` from the same result.
3. `report_charts()`: the Visualization Agent, PNG only.
4. `build_quality_notes()`: profile + every warning.
5. Narrative: `local_narrative()` first (the safety net), then, if AI is on, `ai_narrative()` (ask, check,
   retry once).
6. Attach each finding's evidence (the facts it cites), `render_pdf()`, `save_report()` under a new
   `report_id`, return the envelope with the `download_url`.

Routes in `main.py`: `POST /agents/report` (with Swagger examples) and `GET /agents/report/{report_id}/pdf`
(`report_id` is a UUID, so no path can escape the reports folder).

> "Be honest about the 'agent' part, as last week: the model chooses **words**. The order of steps, the
> numbers, the evidence and the charts are fixed code. The response says which: `mode`, `model`,
> `model_calls`, and the PDF's last section, *How This Report Was Made*."

---

## 9. Test correct results and failures

Tests are in `backend/tests/test_report.py` (24 tests). **No test calls the real AI**: the fake provider from
Week 7 returns whatever drafts the test chooses, in order, so we can test a retry.

| Test | Expect |
|---|---|
| AI off | `mode: "local"`, Key Metrics exactly as section 7, findings F6, F7, F3, F4, F1, recommendations High/High/Low, bar + line PNGs, a PDF of 4+ pages |
| Sections | All 8 headings in order; "Evidence F6: From 2026-09 ..." printed |
| Hand-written report | Builds with `R&D < 10%`, `<script>`, ₦ |
| `use_ai: false` with AI configured | The provider is never called |
| A good draft | `mode: "ai"`, 1 call, the KPIs still from code, only facts/notes/context sent (no `V001`) |
| "42%" then a good draft | `mode: "ai"`, 2 calls, the retry message names 42, a note says the first draft was rejected |
| "50,000 NGN next month" twice | `fallback`, code's narrative, reason printed in Data Quality Notes |
| "about 12%", "because of a promotion", priority "Urgent", 2 findings, 1 recommendation, `F99`, a 121-word summary | `fallback` (after a retry), reason names the problem |
| Plain text instead of JSON, HTTP 402 | `fallback` with **no** retry |
| A service called `R&D <Lab>` | Printed as text, in AI and code sections |
| `"currency": "₦"` | "60,000 ₦" in the table; PDF builds |
| Filename `clinic_2025_v8.csv` in the title | Accepted (the filename is a label) |
| No category, no dates, no currency | 3 KPIs, 2 findings, no charts, "Record the currency" recommendation; an AI draft with 2 findings is accepted |
| A duplicate row | Asks first; with `remove_duplicates: true`, "8 records (of 9 rows in the file)" and a note |
| Blank amount | `needs_clarification`, no PDF file, provider never called |
| Extra field, weekly grain, unknown dataset or report id | 422 / 404 |
| Twice in a row | Two different `report_id`s and files; upload and `/analyze` result unchanged |

`smoke_server.py` also makes a report on a real server (AI off) and downloads it again after a restart.

---

## 10. Prompt for the AI coding assistant

```text
We are building ZANYRA Mini (teaching version of ZubeInsight AI) for the
AI Agentic Data Analytics Systems Engineering programme.
Week 8: build the Report Agent.

Inspect before changing anything, especially:
- backend/app/analytics_agent.py   (run_analytics_agent, result fields)
- backend/app/insight_agent.py     (build_facts, numbers_in, dataset_labels,
                                    CAUSE_WORDS, CheckFailed)
- backend/app/visualization_agent.py and charts.py (render_png, Agg backend)
- backend/app/llm.py               (ask_for_json)
- backend/app/reports.py           (the existing /analyze PDF - do not change)
- backend/app/handoff.py, main.py, schemas.py, storage.py, config.py
- backend/tests/test_insight.py    (fake provider, with_ai)

Do NOT change /analyze, run_workflow, insights.py, reports.py or OpenClaw.
All existing tests must keep passing. Put new code in backend/app/.

Implement:
1. schemas.py: ReportAgentRequest (extra="forbid") with the Insight Agent's
   fields; Swagger examples (AI and no-AI).
2. visualization_agent.py: optional formats argument (default html+png) so
   the Report Agent can ask for PNG only.
3. report_agent.py: run the Analytics Agent in-process (pass questions back,
   no PDF, no model); facts via build_facts(); a Key Metrics table and data
   quality notes written by code; bar + line charts from the Visualization
   Agent; a code-written narrative as the fallback; a model narrative as
   JSON {report_title, executive_summary, findings[{title, explanation,
   fact_ids}], recommendations[{action, reason, priority High/Medium/Low,
   fact_ids}], conclusion}; check shape, >= 3 findings, real fact ids,
   summary <= 120 words, every number in the facts or notes (labels removed
   first), no cause words anywhere; retry once with the reason; otherwise
   fall back and print the reason in the data quality notes.
4. report_pdf.py: ReportLab A4 - cover, executive summary, KPI table,
   findings with code-printed evidence, charts, colour-coded
   recommendations, data quality notes, conclusion, how it was made, page
   footer. Escape ALL dataset and model text. Use DejaVu Sans from
   Matplotlib's font folder so the naira sign prints.
5. storage.py: save_report() (whole file or nothing) under storage/reports.
6. main.py: POST /agents/report and GET /agents/report/{report_id}/pdf.

Tests in backend/tests/test_report.py with a FAKE provider: exact KPIs for
the demo file; a retry that succeeds; invented, rounded and cause-word drafts
falling back; bad priority; escaping of "R&D <Lab>"; the naira sign;
clarification makes no PDF; nothing else is saved or changed.

Finish by listing changed files, the exact test output, a sample request
for /docs, and remaining limitations.
```

**Remind students:** read every line the assistant writes before running it, and compare it with tonight's code.

---

## 11. Live demonstration (in `/docs`)

The click-by-click version is the student handout `teaching/WEEK8_CLASS2_SWAGGER_TESTING_GUIDE.md`.

1. `POST /upload` with `clinic_payments_demo.csv`. Copy the `dataset_id`.
2. `POST /agents/report`: **Examples → "PDF report, words written by code (no AI)"**, paste the id, Execute.
   Copy `download_url` and open `http://127.0.0.1:8041` + that path. Walk through the PDF page by page against
   section 5's table. Check the Key Metrics against the board.
3. **Examples → "PDF report of the clinic payments (AI narrative, checked)"**. While it thinks (10–20 s), ask:
   *"Which parts of the PDF can the model change, and which can it not?"* Open the PDF. For one finding, read the
   explanation, then the evidence under it: *"Who wrote which line?"*
4. Execute again. Two PDFs, different words, the same Key Metrics table.
5. Show the safety net: run `test_invented_number_retried_once_then_accepted` and
   `test_invented_number_twice_falls_back`, and read their reasons.
6. Upload `sample_data/shop_sales_demo.csv` and make a report with `revenue`, `region`, `order_date`. It first
   asks about the duplicate row; answer `"remove_duplicates": true`. Show the Data Quality Notes: the missing
   `customer_type` and the removed duplicate.

---

## 12. Exit questions (answer in the class chat)

| Question | Expected answer |
|---|---|
| Name two sections written by code and two written by the LLM | Code: cover details, Key Metrics, evidence, charts, Data Quality Notes. LLM: executive summary, finding explanations, recommendations, conclusion |
| Why `matplotlib.use("Agg")` before drawing? | A server has no screen; `Agg` draws straight to an image |
| What happens with "R&D < 10%" unescaped? | `Paragraph` reads `<` and `&` as markup and the build fails (or text disappears) |
| What does our grounding check catch, and what can it not? | Catches any digit-written number not in the facts or notes, including rounded ones. Cannot catch spelled-out numbers ("four days"), a wrong *word* ("rose" vs "fell"), or a misleading emphasis |
| Why not print a flagged number with a "please verify" note? | A business owner may forward page one without the notes. An unchecked number should never reach the page |
| Who calculated "+10,000 NGN (+40%)" in the table? | The Analytics Agent; `build_kpis()` only formats it |

---

## 13. Homework

1. Finish the definition-of-done checklist (lesson note) against your own build.
2. Generate reports for two different datasets (for example the clinic file and `shop_sales_demo.csv`). Save both
   PDFs in `docs/week8/`. Compare with the reference PDFs there.
3. Add the ZubeVision logo to the cover (`Image("assets/logo.png", width=6 * cm, height=4.2 * cm)` at the top of
   the story). Keep the logo's own shape, as `chart_image()` does.
4. Add one more check: every category name the narrative mentions must appear in the facts. Write a test where the
   model invents a service.
5. Write a 3-line review of your own PDF: one thing a business owner would like, one thing to improve, one number
   you double-checked by hand.

**Bridge to Week 9:** Phase 2 is complete: ZANYRA Mini now understands, analyses, explains and reports. Week 9
starts the product experience: a Next.js dashboard with an upload page, KPI cards, charts, and a Reports page that
calls tonight's `POST /agents/report` and opens its `download_url`.
