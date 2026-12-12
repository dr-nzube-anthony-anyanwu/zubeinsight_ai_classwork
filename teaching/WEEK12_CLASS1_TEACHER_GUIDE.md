# Week 12, Class 1: Autonomous Analytics Workflows

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 12, Class 1 (Saturday). This one session covers all of Week 12 |
| Date | Saturday, 28 November 2026 (confirm the date before class) |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | Teach automation: at a scheduled time, retrieve a dataset (Google Drive), analyse it, generate a report, send a notification |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A schedule that, **without a click**, fetches `clinic_daily_visits.csv` fresh from Google Drive, produces the correct saved analysis and PDF, records the run in the history, and delivers a summary + PDF to the owner's Telegram, with clear handling when any step fails |
| Setup handout | [`WEEK12_SETUP_GUIDE.md`](WEEK12_SETUP_GUIDE.md) (Google Cloud, credentials, migration, scheduler; step by step) |
| Student handout | [`WEEK12_CLASS1_AUTOMATION_TESTING_GUIDE.md`](WEEK12_CLASS1_AUTOMATION_TESTING_GUIDE.md) |
| Not today | Hosting the scheduler on a server (Week 13), Google file pickers, Google Sheets, several Google accounts |

**Main message for the class:**

> "Until now, every analysis started because a person clicked or asked. Tonight the application gets an
> **alarm clock**. The clock only decides **when**; the work is the **same** saved workflow as the website and
> the chat. A reliable assistant must **remember what it already did**, or it does the same work twice or
> forgets a failed task. We first prove the work by hand, **then** let the clock start it."

---

## 0. What our project already has (read this before class)

| Need for tonight | What existed before Week 12 | Reused? |
|---|---|---|
| Analyse a stored dataset, save results | Week 10 `application_memory.run_saved_analysis` | **Yes, unchanged** |
| Make and store a PDF | Week 10 `create_saved_report` (Report Agent, Week 8) | **Yes, unchanged** |
| Send a PDF into Telegram safely | Week 11 `telegram_service.deliver_report` + `telegram_deliveries` (`pending → sending → sent / failed / unknown`) | **Yes, unchanged.** Only `sendMessage` was added next to `sendDocument` |
| Act as a user without a service_role key | Week 11 Telegram link with its own sign-in session (`store_for`) | **Yes.** The automation works for an account **through its Telegram link** |
| Upload checks (5 MB, CSV, 20,000 rows, 60 columns) | `uploads.receive_dataset_file` | **Yes**, through a new twin `receive_dataset_bytes` for files that did not come from a browser |
| A scheduler | none (`backend/telegram_bot.py` is still an empty Week 1 file) | **New**: `backend/app/scheduler.py`, a separate program |
| Google Drive | none | **New**: `backend/app/google_drive.py` + the helper `.\google-drive.ps1` |

**Decisions we made (and why). Discuss these with the class.**

1. **The lesson plan is sound; we adapted it to our code.** It asks us to inspect first, reuse the agents, keep
   one Telegram receiver, use the narrow `drive.file` permission, store UTC instants with a named zone, enforce one
   run per occurrence in the database, and separate *when* from *which rows*. All of that is in. Its example
   names (Supabase, "verified Telegram destination", "existing durable storage") map to Week 10/11 pieces above.
2. **The Telegram link is the automation's key *and* address.** The scheduler has no browser and no password.
   Week 11 already keeps, per linked account, a private sign-in session in `backend/storage/zanyra.db`. The
   scheduler uses that session, so **Row Level Security still applies** and there is **still no service_role
   key**. The destination is the linked account's own private chat, chosen by the server. Nobody can type a chat
   id. Consequence to say aloud: *disconnect Telegram and your schedules stop.*
3. **Two programs, one refresh token: a real bug we prevented.** Supabase refresh tokens work **once**. The
   backend and the scheduler are two programs that may both refresh the same link. Week 11's thread lock only
   protected one program, so we added a **cross-program lock**: the refresh happens inside SQLite's write lock
   (`BEGIN IMMEDIATE`, `telegram_store.locked_link`), and the link is read again inside it.
4. **Google: one connection, one owner, `drive.file` only.** A Desktop-app OAuth client and a browser sign-in,
   run **only** by `.\google-drive.ps1 connect --account <email>`. The owner is that ZANYRA Mini account (found
   through its Telegram link, so no password is typed). Other accounts on the same computer get
   *"belongs to a different account"*. The scheduler **never opens a browser**: a revoked or expired permission
   becomes the clear state *"reconnect required"*, shown on the dashboard and in the run history.
5. **The app uploads the CSV itself (bootstrap).** With `drive.file`, a file you dragged into Drive is invisible
   to the app, and pasting a file id does not grant access. `bootstrap` creates the folder *ZANYRA Mini Teaching*,
   uploads the fixture **as text/csv** (not converted to a Sheet), and records both ids in
   `backend/.secrets/google-connection.json`. Run again → reuses; deleted file → **refuses** and explains
   `--recreate` (no silent duplicates). `update` replaces the contents **keeping the same file id**. A schedule
   always uses the recorded id, **never a file found by name**.
6. **Week 12 reads CSV only.** Google Sheets/Docs are refused with a clear sentence (they need Drive's *export*
   instead of *download*). Size is checked from Drive's metadata **and** while downloading (5 MB). The MD5 from
   Drive is compared with the bytes received. Every cell is read **as text**: the file is data, never instructions.
7. **The scheduler is a separate program, and the database is the source of truth.** `.\start-scheduler.ps1`
   checks every 30 seconds. It is never started inside FastAPI (`--reload` and several workers would each start
   a clock) nor in the browser. Stop it, start it tomorrow: it continues from the saved `next_run_at`.
8. **One run per occurrence, enforced by Postgres.** `automation_runs` has `unique (schedule_id, scheduled_for)`.
   Two schedulers that wake at the same second both try to insert; the database accepts one. The clock is moved
   with a compare-and-set (`next_run_at = the old value`). Then a run is **claimed** in one conditional update
   (same status, same `attempts`, expired lease): of two claims, exactly one gets the row.
9. **What our real-PostgREST test caught.** The first version claimed with `or=(status.eq.queued,…)`.
   The mocked tests passed. The local **PostgREST** check (`supabase/tests/run-local-rest-check.ps1`) failed:
   PostgREST re-applies an `or=` filter to the **returned** row. The row was claimed but the API returned
   nothing, so the run would have been stuck. Fixed with plain filters. Use this in class: *a mock agrees with
   what you believe; a real server tells you the truth.*
10. **Leases, attempts and Ctrl+C.** A claim lasts 10 minutes and is renewed at every step. A crashed run is
    taken over after its lease expires and **continues from the last saved step**. Ids are derived from the run
    id (`stable_id`), so a rerun finds the earlier dataset/analysis/report instead of making new ones. After 3
    unfinished attempts the run is marked failed. Ctrl+C once hands the run back as `queued`. A run is stopped
    after 20 minutes.
11. **Missed-run policy (teaching version).** The latest missed occurrence still runs if it is **≤ 60 minutes
    late**. Older ones are recorded as **skipped** (at most 7 rows). No backlog of old reports is ever sent.
12. **When ≠ which rows.** Execution time is `local_time` + `time_zone` (default `09:00 Africa/Lagos`), stored as
    a UTC `next_run_at`. The reporting period is separate: **Full dataset**, **Previous local day**, or **One
    chosen day** (added so the class can demonstrate filtering on the 21 Nov fixture). Periods are
    start-inclusive, end-exclusive, and **frozen on the run row**, so a retry days later analyses the same day.
    Date-only cells = that local day; timestamps without an offset = Lagos wall-clock; with `Z`/`+01:00` =
    converted. Unreadable dates are counted, never guessed.
13. **No rows is not zero revenue.** An empty period is status **no_data**, with the message *"No matching records
    were found for the selected reporting period"* and the sentence that this does not prove nothing happened.
    No analysis and no PDF are made.
14. **What is saved.** The rows actually analysed are saved as a normal dataset (`source = automation`; for a day
    period the file is named e.g. `clinic_daily_visits_2026-11-21.csv`). The run row also records the Drive file's
    name, modified time, MD5, SHA-256, size, and row counts: an identifiable input snapshot.
15. **Statuses tell the truth.** Run: `queued → running → succeeded | no_data | failed`, plus `skipped`.
    Delivery is separate: `pending → sending → sent | failed | uncertain`. *Succeeded* means the report is saved,
    not that Telegram delivered it. Failure notices are sent too (*"FAILED at the 'retrieve' step: …"*).
16. **Delivery retries never rerun agents.** Summary text and PDF are two parts with their own status. Transient
    errors are retried 3 times. **Retry sending** sends only what failed and reuses the saved report. **Uncertain**
    (network dropped after sending) is never retried automatically; the owner checks Telegram and may choose
    **Send again**. Say clearly: *the database stops duplicate jobs; nothing can guarantee exactly-once delivery
    of an external message across every crash.*
17. **Run now ≠ the daily run.** A manual run has no `scheduled_for`, so it never uses up 9 AM. It carries a
    `request_key` made per click (`unique (schedule_id, request_key)`), so a double click is one run. The
    **backend** does it immediately (FastAPI background task) with the same claim rule, so Run now works even
    when the scheduler is not running.
18. **Local limitation.** While it runs on a laptop, the laptop must be on, awake and online at 9:00. Moving the
    scheduler to a server is Week 13.

---

## 1. Learning outcomes

By 10 PM every student can:

1. Explain the difference between **execution time** and **reporting period**, and why both are stored.
2. Trace one run: scheduler → Drive → check → Analytics Agent → Report Agent → Supabase → Telegram, naming the file
   that does each step.
3. Explain why the database (not Python) prevents a second run for the same occurrence, and what a claim/lease is.
4. Prove that the app reads **fresh** data (update the same Drive file → new totals).
5. Demonstrate the failure cases: paused, missed, bad file, empty period, Telegram failure + retry, second account.

---

## 2. Prepare before class

### A. One-time setup (about 45 minutes, follow [`WEEK12_SETUP_GUIDE.md`](WEEK12_SETUP_GUIDE.md))

1. `pip install -r backend\requirements.txt` (Google libraries + `tzdata`).
2. Apply `supabase/migrations/20261128120000_week12_autonomous_analytics.sql` in the Supabase SQL Editor.
3. Google Cloud: project, Drive API, Branding (External), **your Gmail as test user**, `drive.file` scope,
   **Desktop app** client → `backend\.secrets\google-oauth-client.json`.
4. `.\google-drive.ps1 connect --account <teacher e-mail>` → `bootstrap` → `check` (8 rows).
5. Account A has Telegram linked (Week 11). For the access test, Account B too.

### B. Before every class

- Four windows: backend, dashboard, (gateway, for chat), **scheduler** (`.\start-scheduler.ps1`).
- Dashboard → **Automation**: six ✅.
- Google permission younger than 7 days? `.\google-drive.ps1 status` → *Live check: Google accepted…*.
  If not, reconnect **before** class.
- Restore the fixture: `.\google-drive.ps1 update --file sample_data\clinic_daily_visits.csv`.
- Do the testing guide's Parts 3–5 once yourself.

---

## 3. Timetable

| Time (WAT) | Teach and demonstrate |
|---|---|
| 8:00–8:10 | Opening: the assistant-with-a-note analogy; show the CSV in Drive |
| 8:10–8:25 | The parts table; the Google permission (`drive.file`, test users, the 7-day rule) |
| 8:25–8:45 | Guided: connect + bootstrap + check (live, from the setup guide) |
| 8:45–9:05 | Guided: make the schedule; **Run now**; compare with the expected table; Telegram |
| 9:05–9:10 | Break |
| 9:10–9:25 | Fresh data (update helper) and the clock (schedule 4 minutes ahead, wait) |
| 9:25–9:45 | Reliability: when vs which rows; no_data; failures and retries; two schedulers (testing guide Part 7) |
| 9:45–10:00 | Review questions, assignment, evidence |

**Pacing:** if Google Cloud setup eats the time, demonstrate from the teacher's machine and set the student setup
as homework with the setup guide.

---

## 4. The parts of the assistant (8:10–8:25)

| Part | In ZANYRA Mini | File |
|---|---|---|
| Instructions | Saved schedule | `automation_schedules` (migration), `backend/app/automation_routes.py` |
| Alarm clock | Scheduler program | `backend/app/scheduler.py`, `start-scheduler.ps1` |
| Clock rules | Next occurrence, missed runs, periods | `backend/app/automation_time.py` |
| Permission | Google OAuth (Desktop app, `drive.file`) | `backend/app/google_drive.py` |
| Cabinet | Google Drive folder *ZANYRA Mini Teaching* | `google_drive_cli.py`, `google-drive.ps1` |
| The worker | One run, step by step | `backend/app/automation_worker.py` |
| Analyst / report writer | Existing agents | `application_memory.py` (unchanged) |
| Messenger | Existing Telegram path | `telegram_service.deliver_report`, `telegram_api.send_message` |
| Register | Run history | `automation_runs`, the **Automation** page |

---

## 5. Guided build: the workflow (8:45–9:05)

Open `automation_worker.execute` on the projector and read it top to bottom with the class:

```
claim (one database step)  →  retrieve (Drive → check → period rows → dataset)
   →  analyse (run_saved_analysis)  →  report (create_saved_report)
   →  notify (summary text + deliver_report)  →  finish (succeeded)
each step: save its result on the run row, renew the lease, then continue
```

Three questions to ask aloud:

- After *retrieve*: *"Do we have fresh bytes from Drive, or an old local copy?"* → `source.modified_time`, `sha256`.
- After *analyse*: *"Did the agent calculate, or did the message invent?"* → the numbers in the message are read
  from the **saved** analysis (`telegram_service.summary_text`).
- After *notify*: *"If Telegram fails now, what is lost?"* → nothing; the report is saved, only delivery is `failed`.

---

## 6. The clock (9:10–9:25)

```
schedule: 09:00 Africa/Lagos  →  next_run_at = 2026-11-29T08:00:00Z (UTC)
scheduler every 30 s:  due?  → insert run (unique occurrence) → move clock to tomorrow (compare-and-set)
                        → claim → execute
```

Demonstrate: set the time 4 minutes ahead (button **In 4 minutes**), turn on, **wait without clicking**. While
waiting, open `automation_time.plan_due` and read its docstring example (the laptop slept two days).

---

## 7. API routes (signed in, `Authorization: Bearer <token>`)

| Route | Purpose |
|---|---|
| `GET /app/automation/status` | Telegram link, Google client/connection/file, scheduler heartbeat, database |
| `GET /app/automation/schedules` | Your schedules (with `next_run_local`) |
| `POST /app/automation/schedules` | Create (`project_id`, time, zone, period, columns, `enabled`). Owner from the token, Drive file from the computer's connection |
| `POST /app/automation/schedules/{id}` | Change settings (recomputes the next run if on) |
| `POST /app/automation/schedules/{id}/enabled` | Pause / resume (`{"enabled": false}`) |
| `POST /app/automation/schedules/{id}/delete` | Delete schedule and its run history (analyses and reports stay) |
| `POST /app/automation/schedules/{id}/run` | Run now (`{"request_key": "<uuid>"}`) → 202 |
| `GET /app/automation/runs?schedule_id=` / `GET /app/automation/runs/{id}` | History / one run (polled for progress) |
| `POST /app/automation/runs/{id}/deliver` | Retry sending (`{"send_again": true}` for an *uncertain* one) |

Everything uses POST/GET only, so the Week 9 CORS rule (`GET, POST`) did not change. No route returns a token.

---

## 8. Tests and verification

**Run by the developer (28 Nov 2026):**

| Suite | Command | Result |
|---|---|---|
| Backend, all weeks | `cd backend; ..\.venv\Scripts\python.exe -m unittest discover -s tests` | **170 tests OK** (144 earlier + 26 Week 12) |
| Database rules on real PostgreSQL (Docker) | `.\supabase\tests\run-local-rls-check.ps1` | migration applied **twice**; all Week 10 checks + **16 Week 12 checks** passed |
| Backend queries on real PostgREST (Docker) | `.\supabase\tests\run-local-rest-check.ps1` | all passed, incl. claim, stale-lease takeover, compare-and-set, unique occurrence, B refused |
| Dashboard | `cd frontend; npm run typecheck; npm test; npm run build` | clean; **18 tests OK** (12 + 6); build OK with `/automation` |
| Wrappers | `.\start-scheduler.ps1 -Once`, `.\google-drive.ps1 status/bootstrap/connect` (empty test storage) | start, print the right "do this first" messages |

`backend/tests/test_automation.py` uses the Week 10/11 in-memory Supabase (same ownership rules + the two new
tables and their unique rules), fake Drive download, fake `sendMessage`/`sendDocument`, and the **real** agents on
`clinic_daily_visits.csv`. It covers: the fixture totals and PDF via Run now; fresh contents (65,000 / 8,125 /
35,000); a manual run not consuming 9 AM and a double click = one run; two schedulers → one occurrence, one claim;
a full scheduler tick; paused; missed-run policy; Lagos/UTC boundaries; chosen day vs empty day (no_data, no
"NGN 0"); frozen periods; stale claim takeover without redoing steps; give-up after 3 attempts; Ctrl+C hand-back;
missing columns and Google Sheets refused; **real** Google credential code needing reconnect and never opening a
browser; report kept when Telegram fails and retry without new analysis/report/summary; uncertain not resent
without consent; transient retries; Account B refused everywhere; validation; status without tokens; a Web client
file refused; one refresh when two callers need one; bootstrap reuse/no silent duplicate.

**Mocked results are not live results.** **Not run by the developer** (needs your Google account, Supabase
project and Telegram): the real Google sign-in, bootstrap/check against Drive, the Week 12 SQL on the live
Supabase project, a real Run now, a real scheduled run, and the message + PDF arriving in Telegram. Those are the
testing guide's Parts 1–7.

---

## 9. Prompt for the AI coding assistant

Students who build it themselves can paste this (the lesson plan's prompt, adapted to our repository):

> You are in my ZANYRA Mini repository (Week 12: Autonomous Analytics Workflows). At a scheduled time, retrieve a
> CSV from Google Drive, analyse it, generate the PDF report and notify me on Telegram. First read README.md,
> `backend/app/application_memory.py`, `telegram_service.py`, `telegram_store.py`, `supabase_api.py` and the
> migrations; reuse `run_saved_analysis`, `create_saved_report` and `deliver_report`; do not add a service_role
> key; act as the owner through the Week 11 Telegram link session; do not start a second Telegram receiver.
> Google: Desktop-app OAuth, scope `drive.file` only, browser sign-in only in a `connect` helper, never in the
> scheduler; a `bootstrap` helper that uploads the fixture through the app and records its id (idempotent, no
> silent duplicates); an `update` helper that keeps the file id; CSV only. Schedules and runs in Supabase with RLS,
> a database-enforced unique (schedule_id, scheduled_for) and (schedule_id, request_key), atomic claims with a lease,
> resumable steps with ids derived from the run id, a 60-minute missed-run rule, a separate scheduler process,
> UTC instants with a named IANA zone (Africa/Lagos), and the reporting period separate from the run time and
> frozen on the run. Track delivery separately (pending/sending/sent/failed/uncertain); retry delivery without
> rerunning agents; never resend an uncertain message automatically. Test with
> `sample_data/clinic_daily_visits.csv` (8 / 60,000 / 7,500 / 23,000 / 7,000 / 30,000) and mocks for Google and
> Telegram; also run the database checks against real PostgreSQL/PostgREST. Separate mocked results from live checks.

**Teacher review before accepting generated code:** is the clock outside FastAPI? Is "one run per occurrence" a
database rule? Does a retry reuse the saved report? Does any route or log contain a token? Is there a real test for
every success claim?

---

## 10. Live demonstration script

1. Drive: show *ZANYRA Mini Teaching / clinic_daily_visits.csv*. *"This is the document our application collects."*
2. Automation page: six ✅; the schedule card. *"These are the instructions we saved."*
3. **Run now** → steps tick → *"We check the assistant can do the work."*
4. Compare: 8 records, NGN 60,000, NGN 7,500, Consultation 23,000, Refraction 7,000, Glasses 30,000 (50.0%).
   Open the PDF and the analysis (⏰ Automation badge in History and Reports).
5. Telegram: summary + PDF. *"The assistant has returned the result."*
6. `.\google-drive.ps1 update --file sample_data\clinic_daily_visits_updated.csv` → **Run now** → NGN 65,000.
   *"It reads the latest information."* Then restore the fixture.
7. **In 4 minutes** → turn on → wait. *"Now the clock starts the work."*
8. Run history. *"This register tells us what happened and what needs attention."*
9. Close the scheduler window. *"The assistant works on our laptop. Hosting it continuously is Week 13."*

---

## 11. Common problems

| Symptom | Inspect first |
|---|---|
| Scheduler ⚠️ on the page | Is window 4 open? Errors in it? |
| Scheduled time passed, nothing happened | Schedule **On**? Scheduler running at that minute? Laptop asleep → see *Skipped (missed)* |
| `reconnect required` / 7 days | `.\google-drive.ps1 connect --account …` |
| `access_denied` in the browser | The Gmail is not a test user (Google Auth platform → Audience) |
| `does not exist, or this app may not open it` | File uploaded by hand / deleted → `bootstrap` |
| no_data on the fixture | Period is *Previous day*; the fixture is dated 21 Nov → use Full dataset or the chosen day |
| Report saved but *Not sent* | Bot blocked / Start not pressed → fix → **Retry sending** |
| `Skipping account …` in the scheduler | The Telegram link session ended → reconnect Telegram |
| `the database is missing a migration` | Apply the Week 12 SQL |

---

## 12. Review questions (answer in the class chat)

1. Why is the scheduler a separate program? *FastAPI can run several copies of itself; each would start a clock.
   The database decides what is due.*
2. What stops two schedulers from making two 9 AM reports? *The unique (schedule_id, scheduled_for) rule and the
   one-step claim.*
3. Why does a manual run not use up the 9 AM run? *It has no planned occurrence; it has its own request key.*
4. What is the difference between "start at 9 AM" and "analyse yesterday"? *Execution time vs reporting period.*
5. Why is `no_data` not "₦0 revenue"? *Missing records are not proof of zero activity.*
6. Why does the app upload the CSV itself? *`drive.file` only sees files the app created or the user opened with it.*
7. If Telegram fails after the PDF was made, what happens on retry? *Only the delivery is retried; no new analysis.*
8. Why is *uncertain* never resent automatically? *It may have arrived; resending could duplicate it.*

**Closing statement:** *"The Week 12 implementation is complete when the scheduled workflow retrieves fresh Google
Drive data, produces the correct report, saves its history and delivers the result through Telegram, with clear
handling when any step fails."*

---

## 13. Assignment and marking

**Week 12 practical:** submit your commit/PR, the migration, a placeholder-only `.env.example`, and a short screen
recording: the CSV in Drive; Run now with the expected numbers; the update → 65,000; a scheduled run starting
without a click; the run history; one failure (bad file, paused schedule, or Telegram blocked + retry). Hide
e-mails, tokens and file ids.

| Assessment area | Marks |
|---|---|
| Google Drive connection, bootstrap and fresh retrieval | 20 |
| Schedule model, time zone and reporting period | 20 |
| Scheduler correctness (one run per occurrence, missed runs, restart) | 20 |
| Reuse of agents/report and Telegram delivery states | 20 |
| Failure handling, tests and documentation | 20 |
| **Total** | **100** |

**Completion gate:** not ready if a token is exposed, a run is reported as succeeded without a saved report, or the
same occurrence can produce two reports.

---

## 14. Bridge to Week 13

Tonight the alarm clock lives on our laptop: close the lid and 9 AM is missed. Week 13 moves the backend (and the
scheduler) to **Render**, the dashboard to **Vercel**, keeps **Supabase**, and turns local files into
**environment variables and secrets**, including a production design for the Google authorisation that does not
depend on a 7-day Testing token.
