# Agent Handoffs

How agents pass work to each other. Status as of Week 8, Class 2.

## The shared envelope

Every agent endpoint returns this shape (`backend/app/handoff.py: agent_response()`):

| Field | Meaning | Status |
|---|---|---|
| `agent` | Which agent answered (`data_agent`, `analytics_agent`, `visualization_agent`, `insight_agent`, `report_agent`) | EXISTS |
| `task_id` | Links the answer to the request | EXISTS |
| `status` | `completed` or `needs_clarification` | EXISTS |
| `dataset_id` | The upload's UUID | EXISTS |
| `filename` | The uploaded file's name | EXISTS |
| `result` | The output, or `null` when clarification is needed | EXISTS |
| `warnings` | Issues the next agent and the user must know about | EXISTS |
| `questions` | What must be decided before the agent can continue | EXISTS |
| `definitions` | How the numbers were produced (Analytics, Visualization, Insight and Report Agents) | EXISTS |
| `dataset_version` | Which copy of the data (`raw_v1`, `cleaned_v1`) | PLANNED |

## The three statuses

| Status | Meaning | How it appears |
|---|---|---|
| `completed` | It worked | HTTP 200, `status: "completed"` |
| `needs_clarification` | A decision or a correction is needed | HTTP 200, `status: "needs_clarification"`, `result: null`, `questions` filled in |
| `failed` | It could not run | An HTTP error with a `detail` message: 404 (unknown dataset or missing file), 422 (invalid or unsupported request), 500 (unexpected error, logged) |

We do not add an `error` field to the envelope. A failure never returns 200, so it can never be mistaken for
a success.

## Rules

**Rule A: pass references, not files.** Requests carry a `dataset_id`. The backend finds the file itself
(`require_dataset()` → `stored_path()`). An agent never receives a file path or the whole CSV.

**Rule B: never overwrite the source.** Agents work on a copy (`clean_dataset()` uses `df.copy()`). The
agent endpoints do not call `save_result()`, so they never replace the `/analyze` result that the PDF uses.
Gap: the cleaned copy is not saved yet (`cleaned_v1` is PLANNED).

**Rule C: a failure must never look like a success.** If the data cannot support the request, the agent
asks (`needs_clarification`) or the request fails with an HTTP error. It never returns a guessed number.

**Rule D: hand over files as links, not paths.** The Visualization Agent returns `download_url` values such as
`/charts/{chart_id}/png`; the Report Agent returns `/agents/report/{report_id}/pdf`. The backend finds the file
from the server-made id. A client never sends, and never receives, a filesystem path. (Inside the backend, the
Report Agent reads the chart PNGs from the chart folder by `chart_id`.)

## The first real handoff: Visualization → Analytics

```text
POST /agents/visualization
→ build an AnalyticsAgentRequest from the chart request
→ run_analytics_agent()                      (same checks, same numbers)
→ needs_clarification? pass its questions back and draw nothing
→ category_totals  → bar chart
→ period_totals    → line chart
→ the validated individual values (prepare_data) → histogram
→ one chart_data object → Plotly HTML + Matplotlib PNG → save both, or neither
```

The client cannot send chart values. A histogram uses the individual payments, never the service totals.

## The second handoff: Insight → Analytics → model → checks

```text
POST /agents/insight
→ build an AnalyticsAgentRequest from the insight request
→ run_analytics_agent()                      (same checks, same numbers)
→ needs_clarification? pass its questions back; the model is never called
→ build_facts()           code writes F1, F2, ... from the verified numbers
→ use_ai and AI configured?
     no  → mode "local": the facts are the explanation
     yes → ask_for_json(): send facts + warnings + column names (no rows)
           → check_explanation(): JSON shape, real fact ids,
             every number in the facts, no cause words
           → all pass  → mode "ai"
           → any fails → mode "fallback": the facts, plus fallback_reason
```

**Rule E: the model writes words, code owns the numbers.** The model may only rephrase numbered facts and must
cite them. A number the facts do not contain is never shown.

## The third handoff: Report → Analytics, Visualization, model, checks → PDF

```text
POST /agents/report
→ run_analytics_agent()                      (same checks, same numbers)
→ needs_clarification? pass its questions back; no PDF, the model is never called
→ build_facts()           the Insight Agent's fact writer: F1, F2, ...
→ build_kpis()            the Key Metrics table, from the same numbers
→ run_visualization_agent(formats=("png",))  bar (categories), line (2+ months)
→ build_quality_notes()   profile (missing values, duplicates) + all warnings
→ use_ai and AI configured?
     no  → mode "local": code writes title, summary, findings, recommendations
     yes → ask_for_json(): facts + data notes + column names (no rows)
           → check_narrative(): JSON shape (priority High/Medium/Low), 3+ findings,
             real fact ids, summary <= 120 words, every number in the facts or notes,
             no cause words anywhere
           → a check fails? ask once more, with the reason
           → passes  → mode "ai"
           → fails twice, or provider error → mode "fallback": the code-written
             narrative, and the reason printed in Data Quality Notes
→ render_pdf()  cover, executive summary, key metrics, findings + evidence, charts,
                recommendations, data quality notes, conclusion, how it was made
→ save_report() under a new report_id → download_url
```

**Rule F: evidence is printed by code.** A finding names fact ids; the PDF prints the facts themselves under it.
The model cannot write its own evidence.

## Examples (from `sample_data/clinic_payments_demo.csv`)

**completed**: the hand-checked overview (8 records, 60,000 total, 40% change), with warnings that the
months cover only 1–4 September and 1–4 October.

**needs_clarification**: V002 has a blank `amount_paid`:
```json
{
  "agent": "analytics_agent",
  "status": "needs_clarification",
  "result": null,
  "questions": ["Rows with no usable value in 'amount_paid' (blank or infinite): 1. Should these rows be excluded, or should the file be corrected first? Unknown amounts are never treated as 0."]
}
```

**failed**: `"operation": "forecast"` returns HTTP 422 before any code runs, because only `overview` is
supported.

## Open design questions

- Should pending and refunded rows count towards payments? (They need a `payment_status` filter: PLANNED.)
- Where should `cleaned_v1` live: a new file, or a new table in `zanyra.db`?
- Should the OpenClaw robot be the Supervisor, or should the backend have its own?
- Should `GET /reports/{dataset_id}` (the `/analyze` PDF) be retired in favour of the Report Agent's PDF?
- Should reports be listed in `zanyra.db` (a reports table) so the Week 9 dashboard can show past reports?
- When a model turns a question into an analytics request, how do we show the user what it proposed before
  it runs?
