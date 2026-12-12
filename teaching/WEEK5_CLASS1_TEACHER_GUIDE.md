# Week 5, Class 1: Designing Agent Responsibilities

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 5, Class 1 |
| Date | Saturday, 31 October 2026 (confirm) |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | Multi-Agent Architecture: Designing Agent Responsibilities |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | Three design documents in `docs/` covering the Supervisor and seven specialist agents |

**Main message for the class:**

> "Before we build our AI team, we must decide who does each job, what it needs, and what it must return.
> We already have the workers. They are Python functions. Today we turn them into a team on paper."

---

## 0. What our project already has (read this before class)

ZANYRA Mini already does most of what the eight agents will do, but as **one fixed pipeline of Python
functions**, not as coordinated agents. This is the most useful fact for today's class: we are not designing
from nothing. We are **redrawing an existing system as a team**.

| Future agent | What does that job today | File |
|---|---|---|
| Supervisor | `run_workflow()` runs every step in a fixed order. The OpenClaw skill picks one of `run`, `history`, `analyze`, `report`, `health` | `backend/app/workflow.py`, `integrations/openclaw/skills/zubeinsight-analytics/SKILL.md` |
| Data Agent | `load_dataset()` and `profile_dataset()` | `backend/app/analytics.py` |
| Cleaning Agent | `clean_dataset(df, remove_duplicates)` | `backend/app/analytics.py` |
| Analytics Agent | `calculate_analytics()` | `backend/app/analytics.py` |
| Visualization Agent | `create_chart()`, which draws only the "Revenue by service" bar chart | `backend/app/analytics.py` |
| Insight Agent | `generate_insights()`, in `local`, `ai` (OpenRouter) or `fallback` mode | `backend/app/insights.py` |
| Report Agent | `build_report()`, served by `GET /reports/{dataset_id}` as a PDF | `backend/app/reports.py` |
| Delivery Agent | The OpenClaw skill sends the reply, chart and PDF to Telegram using `MEDIA:` lines | `integrations/openclaw/skills/zubeinsight-analytics/` |

**Corrections to the original ChatGPT draft:**

1. **The profiler is not a separate file.** It is the function `profile_dataset()` inside `backend/app/analytics.py`.
   There is no `profile.py` or `profiler.py`.
2. **Telegram is already connected to the backend**, through the `zubeinsight-analytics` OpenClaw skill.
   It calls a helper script, `zubeinsight.py`, which calls the FastAPI endpoints. Test it live before class
   (step 2 below) so that you only tell students what you have actually seen working.
3. **"Monthly revenue" cannot be calculated today.** `calculate_analytics()` needs a numeric column named
   `revenue` (and `service` for the chart). It does not read dates ("dates are not automatically parsed") and
   adds up revenue whatever the payment status. In this guide, monthly revenue is a **planned** tool, and we use
   that gap on purpose to teach failure and clarification.
4. **Datasets have no version labels yet.** Each upload gets a UUID `dataset_id` and is stored once.
   The cleaned data exists only in memory during `/analyze` and is never saved as a new file. So `raw_v1` and
   `cleaned_v1` are **proposed** ideas.
5. **`sample_data/clinic_operations.csv` is empty (0 bytes).** Use the demo CSV in section 2 instead.
6. **Use the real profile field names.** They are `rows`, `columns`, `column_names`, `data_types`,
   `missing_values`, `missing_percent`, `duplicate_rows`, `infinite_values` and `preview`. The draft used
   made-up names such as `row_count` and `exact_duplicate_rows`. Use the real ones so that students can check
   them in `/docs`.

---

## 1. Learning outcomes

By the end of class, students can:

1. Explain what a multi-agent architecture is.
2. Describe the Supervisor's job as coordinator.
3. Name each specialist's single responsibility **and point to the existing function that does it today**.
4. Write an agent contract: inputs, tools, outputs, success, failure and boundaries.
5. Explain how agents pass references and structured results, not whole files.
6. Design what happens when information is missing or a tool fails.
7. Explain the difference between a fixed pipeline (what we have) and a coordinated agent team (what we are designing).

---

## 2. Prepare before class

- [ ] Start the backend (from `backend/README.md`):
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
  ```
- [ ] Open http://127.0.0.1:8041/docs and keep it on screen.
- [ ] Start your OpenClaw robot (as in `integrations/openclaw/TEACHER_GUIDE.md`) and send it the demo CSV below on
      Telegram. Confirm you get a summary, a chart and a PDF back. **If this works, it is your opening demo.
      If it does not, teach from `/docs` instead and say so honestly.**
- [ ] Save this fictional demo file as `sample_data/week5_clinic_demo.csv` (leave the empty
      `clinic_operations.csv` alone):

  ```csv
  visit_id,visit_date,service,revenue,payment_status,patient_age
  V001,2026-08-03,Eye examination,15000,paid,34
  V002,2026-08-05,Spectacles,45000,paid,52
  V003,2026-08-11,Contact lenses,30000,pending,27
  V004,2026-08-19,Eye examination,15000,paid,61
  V005,2026-09-02,Spectacles,,paid,45
  V006,2026-09-02,Spectacles,,paid,45
  V007,2026-09-14,Eye examination,15000,paid,19
  V008,2026-09-21,Glaucoma test,20000,paid,70
  V009,2026-09-28,Contact lenses,30000,paid,
  V010,2026-09-30,Spectacles,52000,refunded,38
  ```
  It is designed to produce talking points: two missing revenue values; V005 and V006, which look like the same
  visit but differ in `visit_id`, so the profiler reports `duplicate_rows: 0` (ask the class whether they are
  really duplicates); `pending` and `refunded`
  rows that today's revenue total still counts, a date column the backend ignores, and `patient_age`, which is
  numeric but is not money.
- [ ] Have a whiteboard or diagram screen ready.
- [ ] Students without a working Telegram robot can still do everything today. This is a design class.

---

## 3. Timetable

| Time | Activity | Outcome |
|---|---|---|
| 8:00–8:10 | Recap and live demo | See the working pipeline end to end |
| 8:10–8:25 | What is a multi-agent system? | Specialised roles; pipeline vs. team |
| 8:25–8:50 | The eight agents, mapped to our code | Clear responsibilities |
| 8:50–9:05 | Agent contracts and handoffs | Inputs, outputs and statuses |
| 9:05–9:10 | Break | |
| 9:10–9:30 | Walk through two requests (one works, one fails honestly) | Coordination, dependencies, failure |
| 9:30–9:50 | Guided practical: write the three docs | Architecture documents |
| 9:50–10:00 | Review and assignment | Check understanding |

---

## 4. Recap and demo (8:00–8:10)

Ask:
- What does `POST /upload` return? *(A `dataset_id` and a profile.)*
- What does `POST /analyze` do? *(It runs `run_workflow()`: profile, clean, analyse, chart, explain.)*
- What does OpenClaw add? *(A Telegram conversation with an AI model that can call our backend through the skill.)*

**Demo:** send `week5_clinic_demo.csv` to the robot on Telegram. Then open `backend/app/workflow.py` and show
the class the `steps` list.

Say:
> "Look at `run_workflow`. It always profiles, cleans, analyses, charts and explains, every time, in the same
> order, whatever you asked for. That is a **pipeline**. Today we design a **team**: a coordinator that decides
> which workers a request actually needs."

Ask each student which parts they have **verified** on their own machine (backend, `/docs`, robot, Telegram
analysis). Do not assume.

---

## 5. What is a multi-agent system? (8:10–8:25)

**Eye clinic analogy:** the receptionist registers the patient, the optometrist examines, the dispensing team
fits spectacles, and accounts takes payment. Each one has one job and passes information on.

**Applied to ZANYRA Mini:** one role inspects data, one prepares it, one calculates, one draws, one explains, one
writes the report, one delivers, and a Supervisor coordinates them.

A **multi-agent architecture** is a design in which several agent roles cooperate on a larger task.

Key distinctions (write these on the board):
- **Roles can share one model.** Our OpenClaw robot uses one model (DeepSeek). The Insight step uses OpenRouter, or
  no model at all in `local` mode.
- **An agent's tools can be ordinary Python functions.** `profile_dataset()` is a tool, not an agent.
- **Some steps must stay deterministic code.** We never want an AI model to "estimate" a revenue total.
  `calculate_analytics()` computes it exactly.
- **Eight prompts with eight names do not make a team.** The engineering work is the contracts, the tools, and
  checking that results pass correctly from one role to the next.

---

## 6. The eight agents, mapped to our code (8:25–8:50)

| Agent | Responsibility | Exists today as | Output today | Boundary |
|---|---|---|---|---|
| **Supervisor** | Understand the request, choose steps, coordinate, check completion | `run_workflow()` (fixed order) and the skill's command choice | `workflow_steps` list | Never invents a specialist's result |
| **Data Agent** (also called the Data Understanding Agent) | Inspect structure and quality | `load_dataset()`, `profile_dataset()` | `profile` dict | Never changes the data |
| **Cleaning Agent** | Apply agreed preparation rules | `clean_dataset()` | cleaned DataFrame and `cleaning_actions` | Never guesses ambiguous values |
| **Analytics Agent** | Calculate approved metrics | `calculate_analytics()` | `analytics` dict, including `assumptions` | Never invents business definitions |
| **Visualization Agent** | Turn results into charts | `create_chart()` (revenue by service only) | `chart_png_base64` or `None` | Never shows values the analysis did not produce |
| **Insight Agent** | Explain verified findings in plain language | `generate_insights()` | `insights` with `mode` and `text` | Never claims a cause from an association |
| **Report Agent** | Assemble findings, chart, methods and limitations | `build_report()` | PDF bytes | Never adds new findings |
| **Delivery Agent** | Send approved outputs to the right destination | OpenClaw skill and `MEDIA:` lines | Telegram message with attachments | Never picks its own recipients |

### Examples for each, using our real code

**Supervisor.** Compare two requests:
- *"What have I analysed?"* The skill runs `history` only. One step. **This is already routing.**
- *"Analyse this file."* The skill runs `run`, which uploads, analyses and saves the report. `/analyze` then runs
  all five pipeline steps.

The Supervisor's seven questions: What is being asked? Is the dataset available? Which operations? Which depend on
earlier results? Is clarification needed? Did each step succeed? What can we honestly return?

**Rule: use only the agents the task needs.** Our fixed pipeline is a fine starting point. Flexible routing
comes later, once it can be done reliably.

**Data Agent.** Show `profile_dataset()` output in `/docs`. Then show the diabetes file already in
`backend/storage/uploads/` (`Pregnancies, Glucose, ... Insulin, BMI, Age, Outcome`) and ask:
> "Many `Insulin` and `SkinThickness` values are `0`. Is that a real zero?"

Answer: almost certainly they are **missing values recorded as zero**. Numbers do not explain themselves. A
numeric column is not automatically revenue, and a `0` is not automatically zero. `Outcome` is numeric too, but it
is a yes/no label.

**Cleaning Agent.** Read out the rules `clean_dataset()` already follows:
- whitespace-only cells become missing
- infinite numbers become missing
- duplicate rows are removed **only if** `remove_duplicates=true`
- *"Missing values were not filled automatically."*

Ask: *"V005 has no revenue. Should we put 0?"*
Answer: no. An unknown payment and a confirmed zero payment mean different things. Our code already refuses to
fill it. **Students should notice that this boundary is already in the code.**

**Analytics Agent.** Today's real definition, which is also printed in `assumptions`:
> Revenue = the sum of the numeric `revenue` column across all retained rows, **regardless of status**.

Ask: *"Should V003 (pending) and V010 (refunded) count as revenue?"* That is a business decision the Analytics
Agent must not make by itself. Show the effect on the demo file (checked against the real code): today's
`total_revenue` is **222,000**, but paid rows add up to only **140,000**. Spectacles comes first with 97,000,
and 52,000 of that is the refunded V010. Counting only paid rows, Spectacles (45,000) is level with Eye
examination (45,000). A definition can change the "top service". A better future definition could be: *"Sum `revenue` where `payment_status` =
`paid`, grouped by month of `visit_date`."* **No tool for that exists yet.**

**Visualization Agent.** Today it draws one chart: a horizontal bar chart of revenue by service, which suits
comparing categories. A line chart (time series) and a histogram (distribution, such as `patient_age`) are
**planned**. If there is no `service` and `revenue` data, `create_chart()` returns `None` and the workflow says
so. That is an honest failure, not a blank chart.

**Insight Agent.** Show the three modes in `insights.py`: `ai`, `local`, `fallback`. It may say:
> "Spectacles produced the most recorded revenue in this file."

It must not say *"because our new frames are popular"* without evidence. The skill already instructs the robot to
say that "results describe the data and do not prove causes."

**Report Agent.** `build_report()` only reads the saved `result`. It cannot run without an analysis
(`/reports/{id}` returns 400 *"Analyse this dataset before downloading a report"*). That is a dependency rule
enforced in code.

**Delivery Agent.** The skill attaches `MEDIA:<report_path>` and `MEDIA:<chart_path>` lines. Delivering is not
the same as being read: a sent Telegram message does not prove that anyone read it.

---

## 7. Agent contracts and handoffs (8:50–9:05)

> "An agent contract is the agreement about what an agent receives, what it may do, and what it must return."

| Field | Question |
|---|---|
| Name | Which agent? |
| Responsibility | What job does it own? |
| Inputs | What must it receive? |
| Tools | Which **implemented** operations may it call? |
| Outputs | What must it return? |
| Success criteria | How do we know it worked? |
| Failure behaviour | What happens when it cannot finish? |
| Boundaries | What must it never do? |

**Proposed request** (field names are our class design, not an OpenClaw requirement):
```json
{
  "agent": "data_agent",
  "task_id": "task_001",
  "operation": "inspect_dataset",
  "input": {
    "dataset_id": "3f2b9c1e-7a4d-4e8a-9b1c-2d5e6f7a8b9c",
    "dataset_version": "raw_v1"
  },
  "expected_output": "dataset_profile"
}
```

**Proposed result**, using the real field names from `profile_dataset()` (values from the demo CSV):
```json
{
  "agent": "data_agent",
  "task_id": "task_001",
  "status": "completed",
  "dataset_id": "3f2b9c1e-7a4d-4e8a-9b1c-2d5e6f7a8b9c",
  "dataset_version": "raw_v1",
  "result": {
    "rows": 10,
    "columns": 6,
    "missing_values": { "revenue": 2, "patient_age": 1 },
    "duplicate_rows": 0
  },
  "warnings": [
    "2 rows have no revenue; a cleaning decision is needed.",
    "payment_status includes 'pending' and 'refunded'; revenue definition must be agreed."
  ],
  "error": null
}
```
*(The UUID is made up. `duplicate_rows` is 0 because V005 and V006 have different `visit_id` values. Point this out.)*

Why each field matters: `task_id` links answer to request; `dataset_id` names the data (**our backend already
uses this**); `dataset_version` names the exact copy (**planned**); `status` separates success from failure;
`result` holds the output; `warnings` carries issues forward; `error` explains a failure.

### Three handoff rules

**Rule A: pass references, not files.** We already do this. The skill passes a `dataset_id`, and the backend
fetches the file itself (`require_dataset()` → `stored_path()`). No agent needs the whole CSV pasted into its prompt.

**Rule B: never overwrite the source.** We already partly do this. `clean_dataset()` works on `df.copy()` and the
uploaded file is never changed. **Gap:** the cleaned copy is not saved, so a later agent cannot point to it.
Proposed: `raw_v1` → `cleaned_v1` plus a change log (today's `cleaning_actions`).

**Rule C: a failure must never look like success.**

| Status | Meaning | Where our code already behaves like this |
|---|---|---|
| `completed` | It worked | HTTP 200 responses |
| `needs_clarification` | A decision or a missing detail is needed | **Nothing yet.** This is new in the design |
| `failed` | It could not finish | HTTP 400/404/413/500, the skill's `"ok": false`, `create_chart()` returning `None`, Insight `fallback` mode |

---

## 8. Walk through two requests (9:10–9:30)

### Request 1: works today
> "Analyse this clinic file, show revenue by service, and send me a report."

1. **Supervisor:** a file is attached, so it needs upload → profile → clean → analyse → chart → explain → report → deliver.
2. **Data Agent:** `rows: 10`, `columns: 6`, 2 missing revenue values, 1 missing age.
3. **Supervisor:** duplicates? The user did not ask, so `remove_duplicates=false`.
4. **Cleaning Agent:** returns `cleaning_actions` (duplicates kept, missing values not filled).
5. **Analytics Agent:** `total_revenue` and `revenue_by_service`, **plus the assumption that pending and refunded
   rows are included**.
6. **Visualization Agent:** bar chart from `revenue_by_service`.
7. **Insight Agent:** explains the results, mentioning the missing values and the status assumption.
8. **Report Agent:** PDF.
9. **Delivery Agent:** Telegram reply with the chart and the PDF.

### Request 2: must fail honestly
> "Show me **monthly paid** revenue as a line chart."

1. **Supervisor:** needs a monthly time series, filtered to `paid`.
2. **Data Agent:** a `visit_date` column exists, but its `data_types` shows `object` (text, not a date).
3. **Supervisor checks tools:** there is no monthly revenue tool, no status filter, and no line chart. All are **planned**.
4. **Correct outcome:** `status: "failed"` or `"needs_clarification"`, for example:
   > "I can show revenue by service. Monthly revenue and filtering by payment status are not available yet."
5. **Wrong outcome:** the AI writes its own monthly figures from the preview rows. **This is the hallucination our
   design must prevent.**

### The intended design
```mermaid
flowchart TD
    S[Supervisor: interpret request] --> D[Data Agent: inspect]
    D --> Q{Clarification or<br/>missing tool?}
    Q -- Yes --> U[Ask user / report limitation and stop]
    Q -- No --> C[Cleaning Agent: if needed and agreed]
    C --> A[Analytics Agent: calculate]
    A --> V[Visualization Agent]
    A --> I[Insight Agent]
    V --> R[Report Agent]
    I --> R
    R --> L[Delivery Agent]
```
Point out that charting and explaining **both depend only on the analytics results**, so they could run in
parallel. Today's `run_workflow()` runs them one after the other. **This diagram is the target design, not
proof that it has been built.**

---

## 9. Guided practical: write the three docs (9:30–9:50)

Students create a new `docs/` folder at the project root (`D:\technologies\class technologies\zubeinsight_ai\docs\`):

| File | Contents |
|---|---|
| `docs/agent_architecture.md` | Purpose, the eight roles, the diagram, and **current status: a fixed pipeline in `workflow.py`** |
| `docs/agent_responsibilities.md` | One contract per agent (template below) |
| `docs/agent_handoffs.md` | Shared fields, the three statuses, Rules A–C, and failure examples |

**Template, one per agent:**
```markdown
## <Agent name>

### Responsibility
### Required inputs
### Allowed tools
(Label each one: EXISTS — `file.py: function()` or PLANNED)
### Expected outputs
### Success criteria
### Failure behaviour
### Boundaries
```

**Fill in the Data Agent together:**
```markdown
## Data Agent (Data Understanding Agent)

### Responsibility
Inspect a dataset and describe its structure and quality signals.

### Required inputs
- dataset_id (UUID from POST /upload)
- dataset_version (PLANNED — today only the raw upload exists)

### Allowed tools
- EXISTS — backend/app/analytics.py: load_dataset(), profile_dataset()
- EXISTS — backend/app/storage.py: get_dataset() (via GET /datasets/{dataset_id})

### Expected outputs
rows, columns, column_names, data_types, missing_values,
missing_percent, duplicate_rows, infinite_values, preview, warnings

### Success criteria
Every value comes from a successful profile_dataset() call
on the identified dataset.

### Failure behaviour
Unknown id → failed ("Dataset not found", HTTP 404).
Unreadable file → failed (HTTP 400 message from /upload).
Never invent a profile.

### Boundaries
- Never modify the stored upload.
- Never calculate business KPIs (that is the Analytics Agent's job).
- Never call a numeric column "revenue" or a 0 "zero" without evidence.
- Never claim a tool exists unless it is implemented.
```
Students complete the other seven agents in pairs, using the table in section 6.

### AI-assistant prompt (students paste this in)
```text
We are building ZANYRA Mini (teaching version of ZubeInsight AI) for the
AI Agentic Data Analytics Systems Engineering programme. Week 5, Class 1:
designing agent responsibilities and handoffs.

Inspect the repository first, especially:
- backend/app/workflow.py   (run_workflow: the current fixed pipeline)
- backend/app/analytics.py  (load_dataset, profile_dataset, clean_dataset,
                             calculate_analytics, create_chart)
- backend/app/insights.py   (generate_insights: local / ai / fallback)
- backend/app/reports.py    (build_report)
- backend/app/main.py       (/upload, /analyze, /history, /datasets/{id},
                             /reports/{id})
- integrations/openclaw/skills/zubeinsight-analytics/  (Telegram bridge)

Create a new docs/ folder at the project root with:
- docs/agent_architecture.md
- docs/agent_responsibilities.md
- docs/agent_handoffs.md

Document these 8 roles: Supervisor, Data (Data Understanding), Cleaning,
Analytics, Visualization, Insight, Report, Delivery. For each give:
responsibility, required inputs, allowed tools, expected outputs, success
criteria, failure behaviour, boundaries.

For every tool, label it EXISTS (with file and function name) or PLANNED.
Map each role to the existing function that does that job today.
Use the real profile field names returned by profile_dataset().

Define proposed handoff fields: task_id, dataset_id, dataset_version,
agent, status (completed / needs_clarification / failed), result,
warnings, error. Note which already exist (dataset_id) and which are new.

Show two workflows:
1. "Analyse this file and send a report" (works today).
2. "Monthly paid revenue as a line chart" (must report that the tools are
   missing; must not invent figures).

Keep original uploads unchanged in the design; propose dataset versions.

Do NOT modify any application code today. Only create the docs/ files.
Finish with a list of unresolved design questions.
```
**After it finishes:** students must check every function name and field against the real files. The AI's
output is a draft. Wrong function names are the most common mistake.

---

## 10. Questions to ask during class

| Question | Expected answer |
|---|---|
| Does every agent need its own model? | No. Roles can share one model, and some use none. |
| Which function reports missing values? | `profile_dataset()`, the Data Agent's tool |
| Which function decides about duplicates? | `clean_dataset()`, but only as the user chose (`remove_duplicates`) |
| Who calculates revenue? | The Analytics Agent, through `calculate_analytics()`, never the AI model |
| Who explains the result? | The Insight Agent (`generate_insights()`) |
| Does every request need all eight? | No. "What have I analysed?" needs only `history`. |
| Can we do monthly revenue today? | No. Dates are not parsed and there is no monthly tool. We report that limitation. |
| Is our system multi-agent already? | Not yet. It is a fixed pipeline of functions with one AI front end. Today we designed the team. |
| Are we coding agents today? | No. Today is contracts and architecture only. |

---

## 11. Assignment (9:50–10:00)

1. Finish all eight contracts in `docs/agent_responsibilities.md`, labelling each tool EXISTS or PLANNED.
2. In `docs/agent_handoffs.md`, write one `failed` and one `needs_clarification` example using the demo CSV.
3. Write down 3 open design questions. Suggestions:
   - Should pending and refunded rows count as revenue?
   - Where should `cleaned_v1` be stored: a new file, or a new table in `zanyra.db`?
   - Should the OpenClaw robot be the Supervisor, or should the backend have its own Supervisor?

**Preview of the next class:** we turn one contract into code by wrapping the Data Agent's response in the
`status` / `result` / `warnings` envelope.
