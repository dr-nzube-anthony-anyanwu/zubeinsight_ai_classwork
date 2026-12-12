# ZANYRA Mini: Agent Architecture

Status as of **Week 8, Class 2**. Written in Week 5, Class 1; updated as agents are built.

## Purpose

ZANYRA Mini (the teaching version of ZubeInsight AI) turns an uploaded CSV or Excel file into checked
numbers, a chart, a plain-language explanation and a PDF report. We are redrawing that system as a team
of agents, one role at a time.

## The eight roles

| Agent | Responsibility | Status | Where |
|---|---|---|---|
| Supervisor | Understand the request, choose steps, check completion | PLANNED. Today `run_workflow()` runs a fixed pipeline | `backend/app/workflow.py` |
| Data Understanding Agent | Describe structure and quality | **BUILT (Week 5)**: `POST /agents/data` | `backend/app/data_agent.py` |
| Cleaning Agent | Apply an agreed preparation policy | Function only: `clean_dataset()` | `backend/app/analytics.py` |
| Analytics Agent | Calculate agreed metrics | **BUILT (Week 6)**: `POST /agents/analytics`, a constrained workflow | `backend/app/analytics_agent.py` |
| Visualization Agent | Turn results into charts | **BUILT (Week 6)**: `POST /agents/visualization` (bar, line, histogram; HTML + PNG). `create_chart()` still serves `/analyze` | `backend/app/visualization_agent.py`, `backend/app/charts.py` |
| Insight Agent | Explain verified results | **BUILT (Week 7)**: `POST /agents/insight`. Code writes facts, the model rewrites them as cited JSON, code checks every number. `generate_insights()` still serves `/analyze` | `backend/app/insight_agent.py`, `backend/app/llm.py` |
| Report Agent | Assemble the PDF | **BUILT (Week 8)**: `POST /agents/report` + `GET /agents/report/{report_id}/pdf`. Calls the Analytics and Visualization Agents, reuses the Insight Agent's fact writer; the model writes the narrative, code checks it. `build_report()` still serves `GET /reports/{dataset_id}` | `backend/app/report_agent.py`, `backend/app/report_pdf.py` |
| Delivery Agent | Send outputs to Telegram | OpenClaw skill (`MEDIA:` lines) | `integrations/openclaw/skills/zubeinsight-analytics/` |

## Current status

- The main path is still **a fixed pipeline**: `POST /analyze` → `run_workflow()` → profile, clean, analyse,
  chart, explain. The PDF report and the Telegram skill depend on it, and it has not changed.
- Five agents now have their own endpoints and return the shared envelope (see `agent_handoffs.md`).
- The Visualization Agent is the first agent that **calls another agent**: it runs the Analytics Agent
  in-process and only draws the numbers that come back. The Insight Agent does the same, then explains them.
- The Report Agent is the first **orchestrator**: it calls the Analytics Agent, reuses the Insight Agent's fact
  writer, asks the Visualization Agent for PNG charts, has the model write the narrative, checks it, and packages
  everything into one PDF. It calculates nothing itself.
- The Insight Agent is the first agent that **uses a model inside an agent**: the model writes the wording, and
  code checks it against numbered facts before anyone sees it.
- **No model chooses tools yet.** The Analytics Agent validates a structured request and then runs fixed
  tools. The backend's model calls only write words: `generate_insights()` (free text, for `/analyze`), the
  Insight Agent and the Report Agent (both checked JSON).

## Target design

```mermaid
flowchart TD
    S[Supervisor: interpret request] --> D[Data Understanding Agent: inspect]
    D --> Q{Clarification or<br/>missing tool?}
    Q -- Yes --> U[Ask the user / report the limitation and stop]
    Q -- No --> C[Cleaning Agent: only the agreed policy]
    C --> A[Analytics Agent: calculate]
    A --> V[Visualization Agent]
    A --> I[Insight Agent]
    V --> R[Report Agent]
    I --> R
    R --> L[Delivery Agent]
```

This diagram is the target, not what is built. Today the Data Understanding, Analytics and Visualization
Agents are called directly. The built handoffs are Visualization → Analytics, Insight → Analytics, and
Report → Analytics + Visualization (+ the Insight Agent's fact writer). The Report Agent runs one fixed
sequence; a Supervisor that chooses agents is still PLANNED.
