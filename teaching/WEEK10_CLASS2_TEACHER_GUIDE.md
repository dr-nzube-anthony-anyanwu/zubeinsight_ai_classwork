# Week 10, Class 2: Database + Application Memory (Supabase)

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 10, Class 2 (Sunday). This one session covers all of Week 10 |
| Date | Sunday, 15 November 2026 |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | Supabase database, authentication and file storage: users, projects, analyses, reports, analysis history, report storage, user management |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A signed-in dashboard where a user creates a project, uploads a dataset, runs an analysis that is **saved**, saves a report whose PDF is **stored privately**, signs out, comes back (even after a backend restart) and reopens both, while a second account cannot see or touch any of it |
| Not today | Telegram (Week 11), scheduled workflows, deployment (Week 13), organisations and admin roles, vector search or "AI memory" |

**Main message for the class:**

> "Last week the dashboard forgot everything when you refreshed. Tonight ZANYRA Mini gets a permanent record
> book. **Supabase Auth answers 'Who are you?'. Our tables answer 'Which work is yours?'. Row Level Security
> makes the database itself refuse everything else.** Hiding a button is not protection."

---

## 0. What our project already has (read this before class)

| Need for tonight | What existed before Week 10 | Reused? |
|---|---|---|
| Upload, profile, file checks | `POST /upload` (local SQLite + `backend/storage/uploads`) | **Yes.** The checks moved into `app/uploads.py` so the old route and the new signed-in route apply the **same** rules |
| Analytics, Visualization, Insight, Report Agents | `analytics_agent.py`, `visualization_agent.py`, `insight_agent.py`, `report_agent.py` | **Yes, unchanged.** Week 10 only wraps them with saved records |
| A dataset registry | SQLite `datasets` table (`backend/storage/zanyra.db`), no owner | Kept for the Weeks 6–9 routes and the Week 11 Telegram robot. Signed-in work uses a new **Supabase** `datasets` table with an owner chain |
| User accounts | None | **New:** Supabase Auth |
| Saved results | None: the dashboard said "Results stay only while this tab is open" | **New:** Supabase `analyses` table |
| Report history | "Reports made in this session" (lost on refresh) | **New:** Supabase `reports` table + PDF in a private bucket |
| Frontend | Week 9 Next.js dashboard | **Extended**, not replaced: sign-in, Projects, History, saved analysis page |

**Decisions we made (and why). Discuss these with the class.**

1. **Supabase does three jobs:** Auth (identity), PostgreSQL (records and relationships), Storage (the files).
   We did not build a password table. Supabase stores the password hash; our `profiles` table only holds a
   display name.
2. **The backend acts AS the signed-in user.** Every call to Supabase carries the project's **publishable key**
   (public, identifies the project) **plus the user's access token**. So Row Level Security applies to every
   query, upload and download the backend makes. **The project contains no secret / `service_role` key at all**,
   so nothing can bypass RLS. The backend *also* checks ownership itself before each step (two locks, not one).
   Trade-off to discuss: because the publishable key is public, a signed-in user could call Supabase's API
   directly. RLS limits that to **their own rows**, and column grants stop them changing owners or moving
   records between projects.
3. **New routes live under `/app/...`** and all need a token. The Weeks 6–9 routes (`/upload`, `/agents/...`,
   `/history`) are untouched for the Swagger guides and next week's Telegram robot. All 96 earlier backend tests
   still pass.
4. **We added a `datasets` table.** The curriculum names four entities (users, projects, analyses, reports), but
   "saved with dataset id X" is useless if X cannot be resolved later. Each dataset row keeps the filename, size,
   a **SHA-256 fingerprint**, the private storage path and the upload profile. The profile's 5-row preview is
   **not** stored: tables describe the data, they do not hold it.
5. **The backend runs the agents and saves the results.** The browser sends only the chosen settings and a
   `request_id`. It never sends results to be saved, so nobody can save numbers the agents did not produce.
6. **Four analysis statuses: `running`, `completed`, `needs_clarification`, `failed`.** The lesson plan lists
   three. We added `needs_clarification` because our Analytics Agent sometimes *asks* (e.g. "remove the duplicate
   rows?") instead of calculating. Calling that "completed" would be untrue, and calling it "failed" would be too.
7. **"Completed" means saved.** The database itself refuses `completed` without `result_json`, and `ready`
   without a stored file (CHECK constraints). If the agents finish but saving fails, the API answers
   **502 "The analysis ran, but its results could not be saved… NOT stored as completed"**.
8. **Charts are stored as PNG only.** Each interactive HTML chart is about **5 MB** (it contains the whole Plotly
   library); three per run would be ~15 MB of uploads. The PNG and the exact values drawn (`chart_data`) are
   saved, and each saved chart carries a note saying so.
9. **Double clicks do not duplicate work.** Each click makes a new `request_id`; the database has
   `unique (project_id, request_id)`. The same request twice returns the **first** record (`"reused": true`).
   Clicking Run again is a new request, so a deliberate rerun **is** a new history entry.
10. **Interrupted runs are reported, not hidden.** A run still `running` (or a report still `generating`) after
    **10 minutes** is marked `failed` with "Interrupted: this run did not finish…" the next time anyone opens it.
11. **Every stored file lives under its owner's folder:** `<user-id>/<project-id>/…`. Storage policies check
    that folder name against the token. The path *organises*; the policy *protects*.
12. **Links are made fresh, never stored.** The `reports` table stores the bucket and the object path. A
    download asks the backend, which checks ownership and returns a **60-second** signed link. Chart images get
    1-hour links each time the page loads.
13. **Times are stored in UTC and shown in WAT** (`Africa/Lagos`), e.g. "15 Nov 2026, 20:15 WAT".
14. **Signing out clears the screen.** The workspace is keyed by the user id, so switching accounts throws away
    everything the previous user had open.
15. **E-mail confirmation is shown honestly.** If Supabase requires confirmation, "Create account" ends with
    "Check your e-mail… You are **not signed in yet**", never a fake signed-in state.
16. **Database changes are a migration file**, `supabase/migrations/20261115120000_week10_application_memory.sql`.
    It is safe to run twice. Before class it was tested on a local PostgreSQL in Docker: **21 access checks** and
    **19 REST-query checks** passed (section 15).

---

## 1. Learning outcomes

By the end of class, students can:

1. Explain persistent application memory.
2. Distinguish a database record from a stored file.
3. Explain tables, rows, primary keys and foreign keys.
4. Design relationships between users, projects, analyses and reports.
5. Use Supabase Auth for user accounts.
6. Save analytical results without recalculating them in the frontend.
7. Retrieve previous analyses through the dashboard.
8. Store reports privately and provide authorised downloads.
9. Prevent one user from accessing another user's work.
10. Demonstrate that saved work survives a browser refresh and a backend restart.

---

## 2. Prepare before class

### A. One-time Supabase setup (about 15 minutes)

1. **Apply the migration.** Supabase dashboard → your project → **SQL Editor** → **New query**. Open
   `supabase\migrations\20261115120000_week10_application_memory.sql` in VS Code, copy all of it, paste, click
   **Run**. Expect "Success. No rows returned". Then check **Table Editor**: `profiles`, `projects`, `datasets`,
   `analyses`, `reports` (each marked RLS enabled), and **Storage**: buckets `datasets` and `artifacts`, both
   **Private**.
2. **Copy two public values.** **Project Settings → API Keys**: the **Publishable key** (`sb_publishable_…`).
   **Project Settings → Data API** (or the **Connect** button): the **Project URL** (`https://<ref>.supabase.co`).
   Do **not** copy a secret key or the legacy `service_role` key. This project never uses them.
3. **Fill them in twice**, then restart anything that is running:
   ```text
   backend\.env            SUPABASE_URL=https://<ref>.supabase.co
                           SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   frontend\.env.local     NEXT_PUBLIC_SUPABASE_URL=https://<ref>.supabase.co
                           NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   ```
4. **Allow the dashboard's address.** **Authentication → URL Configuration**: Site URL
   `http://localhost:3041`, and add `http://localhost:3041/**` to Redirect URLs (the confirmation e-mail returns
   there).
5. **Create the two classroom accounts** without waiting for e-mails: **Authentication → Users → Add user →
   Create new user**, tick **Auto Confirm User**. For example `teacher.a@example.com` and
   `student.b@example.com`, each with a password you will remember. (Supabase's built-in mailer sends only a
   few e-mails per hour, so a whole class signing up at once will hit "Too many attempts". Students should use
   their **own** Supabase project, or you create their accounts here.)

### B. Before every class

- [ ] Terminal 1: `cd "D:\technologies\class technologies\zubeinsight_ai"` then `.\start-backend.ps1`
- [ ] Terminal 2: same folder, `.\start-frontend.ps1`. Open **http://localhost:3041** (localhost, not
      127.0.0.1). You land on **Sign in**.
- [ ] Terminal 3, the live check (it creates a real project for Account A, which you can show later):
  ```powershell
  cd "D:\technologies\class technologies\zubeinsight_ai"
  .\.venv\Scripts\python.exe backend\tests\supabase_live_check.py
  ```
  It asks for both accounts' e-mail and password and must end with **ALL 22 LIVE CHECKS PASSED**.
- [ ] Prepare a **second browser profile or a private window** for Account B.
- [ ] Work through `teaching/WEEK10_CLASS2_APP_MEMORY_TESTING_GUIDE.md` once (about 30 minutes) and share it.
- [ ] **Backup plan without internet:** Supabase is online, so sign-in, saving and downloads need internet.
      Show the local proofs instead (section 15: the Docker access check and the unit tests), and the
      migration file.

---

## 3. Timetable

| Time | Min | Activity | Mode |
|---|---|---|---|
| 8:00–8:10 | 10 | Recap; "what happens when we close the browser?"; application memory | Discussion |
| 8:10–8:30 | 20 | Database vocabulary; our five tables and their relationships | Teach (board) |
| 8:30–8:45 | 15 | User accounts and ownership; authentication vs authorisation; RLS | Teach + SQL Editor |
| 8:45–9:10 | 25 | Save a project; save an analysis (the backend wraps the agents) | Live code walk + demo |
| 9:10–9:15 | 5 | Break | |
| 9:15–9:35 | 20 | Report storage, signed links, history pages | Live code walk + demo |
| 9:35–9:50 | 15 | Demonstrations A (persistence) and B (separation) | Demo |
| 9:50–10:00 | 10 | Review questions and homework | Exit questions |

This is a guided instructor build: the code is already in the repository. Walk through each file at the moment
it matters, run it, then show the evidence (a row in Table Editor, a file in Storage, a refused request).
**Do not cut Demonstration B.** An empty list on screen is not proof; a refused direct request is.

---

## 4. Opening: application memory (8:00–8:10)

Ask: *"Last week we built a dashboard that can display our analysis. What happens when we close the browser,
restart the backend, or come back tomorrow?"* (Week 9 answer: the dataset reloads, but the results and the
report list are gone.)

Say: *"A useful application must remember work after the session ends. Tonight we give ZANYRA Mini a permanent
record book."*

| School | ZANYRA Mini |
|---|---|
| A student with an identity | A **user** (Supabase Auth) |
| The student's exercise book for one subject | A **project** |
| One completed exercise | An **analysis** |
| The marked script showing the findings | A **report** |
| The register: which book belongs to which student | The **database** (who owns what) |
| The cupboard holding the actual books | **Storage** (datasets, chart images, PDFs) |

| Where something is kept | Example | Survives? |
|---|---|---|
| React state | the selected file, "loading…" | Until the tab closes |
| Backend memory (a Python dict) | none in our app | Lost when the backend restarts |
| Browser storage | Supabase keeps the sign-in session here | This browser only; not the shared record |
| **Database + file storage** | an analysis row and its PDF | **Yes**, for the owner, on any computer |

Ask: *"If the dashboard remembers a report title but the PDF has disappeared, have we saved the report?"*
Expected: *"No. We need the record AND a retrievable file."* (Our `ready` status requires both.)

Tonight, "memory" means saved application data, not chat memory or model training.

---

## 5. Database vocabulary (8:10–8:20)

| Term | Simple explanation | ZANYRA Mini example |
|---|---|---|
| Table | A collection of similar records | `projects` |
| Row | One record | One project |
| Column | One property | `name` |
| Primary key | A unique id for a row | `projects.id` (a UUID) |
| Foreign key | A reference to a related row | `analyses.project_id` → `projects.id` |
| Constraint | A rule the database enforces | `status in ('running', 'completed', …)` |
| Query | A request to read or change data | "my analyses, newest first" |
| Migration | A version-controlled database change | `supabase/migrations/2026…_week10_application_memory.sql` |

*"Two projects may both be called 'Clinic Analysis'. Their ids are still different. We connect analyses to the
project's id, not its name."*

**Important:** a foreign key proves the related row **exists**. It does **not** prove you may use it. That is
RLS's job (section 7).

---

## 6. Our data model (8:20–8:30)

```text
 auth.users  (Supabase Auth: e-mail, password hash. Not our table.)
   │ 1                          │ 1
   │ 1                          │ many
 profiles                     projects ─ owner_id
 (display_name)                 │ 1
                      ┌─────────┴───────────┐
                      │ many                │ many
                   datasets ───1────many─ analyses ─ status, request_config,
                   (file in bucket          │ 1        result_json, insight_json
                    "datasets")             │ many
                                         reports ─ status, storage_path
                                         (PDF in bucket "artifacts")
```

| Table | Key columns | Rules worth pointing at |
|---|---|---|
| `profiles` | `id` = the Auth user id, `display_name` | Created automatically by a trigger at sign-up. No password column |
| `projects` | `id`, `owner_id`, `name`, `description`, `created_at`, `updated_at` | Name 1–100 characters. `updated_at` moves when the project changes **or gets a new analysis** |
| `datasets` | `id`, `project_id`, `filename`, `size_bytes`, `sha256`, `storage_path`, `profile` | `storage_path` is unique. `unique (id, project_id)` so analyses can point at both |
| `analyses` | `id`, `project_id`, `dataset_id`, `request_id`, `status`, `request_config`, `result_json`, `insight_json`, `error_message`, `created_at`, `completed_at` | `foreign key (dataset_id, project_id)`: the dataset must be in the **same** project. `unique (project_id, request_id)`. `completed` needs `result_json`. `failed` needs `error_message` |
| `reports` | `id`, `analysis_id`, `request_id`, `status`, `title`, `storage_bucket`, `storage_path`, `filename`, `size_bytes`, `options`, `error_message` | `ready` needs `storage_path` and `filename`. `unique (analysis_id, request_id)` |

`result_json` holds the agents' structured output: metrics, grouped totals, **definitions** (what was counted,
currency, rows included), **warnings**, `chart_data` and each chart file's storage path. **Never** raw data rows
and **never** file bytes. Open one in Table Editor and show it.

We allow **several reports per analysis** (e.g. one with AI wording, one without); each is its own row.

---

## 7. Ownership and Row Level Security (8:30–8:45)

| Question | Name | Who answers in our app |
|---|---|---|
| Who is making this request? | **Authentication** | Supabase Auth checks the token (`supabase_api.verify_token`) |
| May this person use **this** record? | **Authorisation** | Our backend checks, **and** RLS in the database |

Ownership follows the chain: **report → analysis → project → owner.** Show one policy in the SQL Editor:

```sql
create policy "analyses: read in own projects" on public.analyses
    for select to authenticated
    using (exists (
        select 1 from public.projects p
        where p.id = analyses.project_id
          and p.owner_id = (select auth.uid())
    ));
```

*"`auth.uid()` is the user id inside the verified token. The browser cannot choose it."*

| Resource | Rule (policy) |
|---|---|
| Profile | Your own row only |
| Project | `owner_id = auth.uid()`; a new project must name you as owner |
| Dataset, analysis | Only inside your projects |
| Report | Only for analyses inside your projects |
| Stored file | Only under the folder named after your user id (`storage.objects` policies) |
| Signed-out visitor | Nothing (all privileges revoked from `anon`) |

**Protecting changes, not just reads:** users may update only listed columns (`grant update (name,
description) on projects`). Nobody can `update projects set owner_id = …` or move an analysis to another
project: the database answers *permission denied*.

**Keys:**

| Key | Where | Can bypass RLS? |
|---|---|---|
| Publishable `sb_publishable_…` | Browser and backend | **No.** Useless without a user's token |
| Secret `sb_secret_…` / legacy `service_role` | **Nowhere in this project** | Yes, which is why we do not use it |

Ask: *"If a user knows another person's report id, should they be able to download it?"*
Expected: *"No. Knowing an id does not grant permission."* (We prove it in Demonstration B.)

---

## 8. Guided build: user accounts (8:45–8:55)

| File | What it does |
|---|---|
| `frontend/src/lib/supabase.ts` | Creates the browser's Supabase client from the two `NEXT_PUBLIC_SUPABASE_…` values; `getAccessToken()` |
| `frontend/src/lib/auth.tsx` | `AuthProvider`: sign up (with `display_name`), sign in, sign out, listens for session changes, turns Supabase error codes into plain sentences |
| `frontend/src/components/LoginView.tsx` | `/login`: **Sign in** / **Create account**, the "check your e-mail" state |
| `frontend/src/components/RequireSignIn.tsx` | Shows a page only when signed in (for a clear screen, **not** for security) |
| `frontend/src/components/AppShell.tsx` | Keys the workspace by user id (sign-out clears the screen) |
| `frontend/src/lib/api.ts` | Adds `Authorization: Bearer <token>` to every backend request |
| `backend/app/memory_routes.py` → `current_store` | Reads the header, asks Supabase who it is, then acts as that user |
| `backend/app/supabase_api.py` | `verify_token` (`GET /auth/v1/user`) and `UserDatabase` (REST, storage, signed links) |

Demo: sign in as Account A. Point at **Signed in as** in the header. Open **F12 → Network**, click **Projects**,
open the `projects` request → **Headers** → `Authorization: Bearer eyJ…`. *"This token is the only thing that
says who we are. The backend checks it with Supabase on every request."*

Show the honest states: a wrong password gives "The e-mail or password is not correct."; creating an account
with confirmation switched on gives "Check your e-mail… You are not signed in yet."

---

## 9. Guided build: saving a project (8:55–9:00)

1. **Projects** → name `Fictional Clinic Payments`, description `Exploring payments in the classroom dataset.` →
   **Create project**.
2. The browser sends `POST /app/projects` with `{"name", "description"}` only: **no owner**.
3. `MemoryStore.create_project` inserts `owner_id` = the **verified** user id.
4. The success box shows the saved project id. **Refresh (F5)**: the project is still in **Your projects**,
   because the list is read back from the database.
5. Show the row in **Table Editor → projects**.

*"Failure to avoid: pushing the project into a JavaScript array and calling that 'saved'."* Our API even refuses
an `owner_id` field: `extra="forbid"` returns 422.

---

## 10. Guided build: saving an analysis (9:00–9:10)

Open the project → upload `sample_data\clinic_payments_demo.csv` → **Continue to the dashboard →** → choose
`amount_paid`, `service`, `visit_date`, `NGN` → **Run analysis**. The page moves to `/analyses/<id>`.

What happened (`application_memory.run_saved_analysis`):

| Step | Code | Saved state |
|---|---|---|
| 1. Authenticate | `current_store` | — |
| 2. Ownership: project **and** dataset yours, dataset in that project | `require_project`, `get_dataset` | — |
| 3. Same `request_id` already saved? Return it | `find_analysis` | (no duplicate) |
| 4. Create the record **before** any work | `create_analysis` | `running` |
| 5. Run the **existing** Analytics Agent | `run_analytics_agent` | — |
| 6. Draw each chart; store each PNG privately | `draw_and_store_charts` | files in `artifacts` |
| 7. Save the results; only then mark completed | `update_analysis(..., only_if_status="running")` | `completed` (or `needs_clarification`) |
| 8. Read the saved record back and return it | `analysis_detail` | — |

If step 5 fails: `failed` + "The Analytics Agent failed…". If step 7 fails: the chart files are removed, the
record is marked `failed`, and the API says **502 … NOT stored as completed**. *"History should tell the truth
about both successful and failed work."*

Uploads use the same pattern (`save_uploaded_dataset`): file into the private `datasets` bucket first, then
the record. If the record cannot be saved, the stored file is removed again.

---

## 11. Guided build: history and reopening (9:15–9:20)

- **History** (`/history`): Project · Dataset · Started (WAT) · Status · Reports · **Open analysis**.
- **`/analyses/<id>`** is a stable address. It calls `GET /app/analyses/{id}`, which **reads** the saved record
  and never calls an agent. The page says so: "Opened from saved results. No agent was run to show this page."
  A unit test proves it: it makes every agent raise an error, then opens a saved analysis successfully.
- **Run a new analysis of this dataset →** goes back to the Dashboard. That is a **new** run with a new id.

Activity: *"Close the tab. Open http://localhost:3041/history. Find the earlier run and reopen it."*

---

## 12. Guided build: report storage (9:20–9:35)

On the saved analysis page → **Generate report (code wording only)** (or AI wording, 10–20 s).

`create_saved_report`:

1. Check the analysis is yours and `completed`.
2. Create a `reports` row: `generating`.
3. Run the **existing** Report Agent with the analysis's saved settings.
4. Upload the PDF to the private bucket at
   `<user-id>/<project-id>/<analysis-id>/reports/<report-id>.pdf`.
5. Save the bucket, path, filename, size and wording mode; **only then** `ready`.

Downloading later (**Reports** page or the analysis page → **Download PDF**):

1. The browser asks `GET /app/reports/{id}/download-link`.
2. The backend loads the report as the user (RLS) → 404 if it is not theirs.
3. It asks Supabase for a **60-second** signed link and returns it. The browser opens it; the PDF downloads.

*"We save the stable object path. We never save the signed link: it expires in a minute. The next download simply
asks for a new one."* Show the file in **Storage → artifacts**: the folder name is Account A's user id.

---

## 13. Partial failures and duplicates (what our code actually does)

| Situation | Behaviour | Proved by |
|---|---|---|
| Analysis runs but saving fails | 502 "…NOT stored as completed"; chart files removed; record `failed` | `test_results_that_cannot_be_saved_are_not_called_completed` |
| PDF made but upload fails | Report `failed`: "The PDF was generated but could not be stored…"; download refused (409) | `test_report_upload_failure_is_shown_as_failed` |
| PDF stored but the record cannot be saved | File removed; report `failed`: "…so the file was removed" (if removal fails, the backend log prints `ORPHANED FILES` with exact paths) | `test_report_record_failure_removes_the_orphan_file` |
| Dataset stored but its record fails | Stored file and local copy removed; 502 | `test_dataset_record_failure_removes_the_stored_file` |
| User clicks twice | Button disabled while working; the same `request_id` returns the first record | `test_a_double_click_does_not_create_a_duplicate` |
| User reruns on purpose | New `request_id` → new analysis record | `test_saved_work_survives_a_restart_and_a_lost_local_copy` |
| Backend stopped mid-run | After 10 min: `failed`, "Interrupted: …" | `test_interrupted_runs_are_shown_as_failed` |
| Download link expired | Click again: a new link is made after a new ownership check | design (links are never stored) |
| The stored PDF was deleted | 410 "The stored PDF is missing. Generate the report again." | `test_missing_stored_pdf_is_reported` |
| Local dataset copy gone (another computer) | Downloaded again from storage and checked against its SHA-256 | `test_saved_work_survives_a_restart_and_a_lost_local_copy` |

*"A green message must match what the user thinks is finished. 'Your report is ready and saved' appears only for
status `ready`."*

---

## 14. API routes and request contracts (all need `Authorization: Bearer <token>`)

| Route | Body | Returns |
|---|---|---|
| `GET /app/me` | — | `id`, `email`, `display_name` |
| `GET /app/projects` | — | your projects, last updated first |
| `POST /app/projects` | `{"name", "description"}` (unknown fields → 422) | the saved project (201) |
| `GET /app/projects/{id}` | — | project + `datasets` + `analyses` |
| `POST /app/projects/{id}/datasets` | multipart field `file` (.csv/.xlsx, ≤ 5 MB) | saved dataset: `id`, `filename`, `size_bytes`, `sha256`, `profile` (201) |
| `GET /app/datasets/{id}` | — | the saved dataset |
| `POST /app/analyses` | `project_id`, `dataset_id`, `request_id` (UUID), `value_column`, `category_column`, `date_column`, `currency`, `remove_duplicates` | the **saved** analysis: `status`, `request_config`, `result {analytics, charts}`, `reports`, `reused` |
| `GET /app/analyses?project_id=` | — | history rows (`ready_reports` count) |
| `GET /app/analyses/{id}` | — | the saved analysis, fresh chart links, its reports. **No agent runs** |
| `POST /app/analyses/{id}/insight` | `{"use_ai": true}` | Insight envelope (also saved in `insight_json`) |
| `POST /app/analyses/{id}/reports` | `{"request_id", "use_ai"}` | the saved report: `ready` or `failed` + `error_message` |
| `GET /app/reports` | — | all your reports with project and dataset names |
| `GET /app/reports/{id}/download-link` | — | `{"url", "expires_in": 60, "filename"}` |

Errors: 401 not signed in / expired · 404 not found **or not yours** (the same answer, so ids of other users'
work are never confirmed) · 409 not ready / wrong state · 410 stored file missing · 422 invalid body · 502
Supabase failed · 503 Supabase not configured.

---

## 15. Tests and verification

| Check | Command | Kind | Result before class |
|---|---|---|---|
| Backend unit tests | `..\.venv\Scripts\python.exe -m unittest discover -s tests` (in `backend\`) | Mocked Supabase, **real agents** | **121 passed** (96 earlier + 25 new) |
| Weeks 6–9 server smoke test | `..\.venv\Scripts\python.exe tests\smoke_server.py` | Real server | all PASS |
| Migration + RLS on real PostgreSQL | `.\supabase\tests\run-local-rls-check.ps1` | Real SQL, Docker, two users | **21 checks passed**, migration applied twice |
| Backend queries on real PostgREST | `.\supabase\tests\run-local-rest-check.ps1` | Real REST server (as in Supabase), Docker | **19 checks passed** |
| Frontend unit tests | `npm test` (in `frontend\`) | — | **9 passed** |
| Type check / build | `npm run typecheck`, `npm run build` | — | no errors; 11 routes |
| **Live Supabase** | `.\.venv\Scripts\python.exe backend\tests\supabase_live_check.py` | **Real Supabase + running backend, two accounts** | must print **ALL 22 LIVE CHECKS PASSED** |

Be clear with students about what each one proves:

- The **unit tests** use an in-memory stand-in for Supabase with the same ownership rules. They prove the
  backend's logic (statuses, clean-up, duplicates, interruptions) with the real agents and the real CSV.
- The **Docker checks** prove the SQL itself: the policies, grants and constraints on a real PostgreSQL, and every
  query the backend sends through a real PostgREST. They use small stand-ins for Supabase's `auth` and
  `storage` schemas (`supabase/tests/local_supabase_stub.sql`).
- Only the **live check** proves Supabase Auth, Storage and signed links in your real project. Run it before
  class.

---

## 16. Prompt for the AI coding assistant

Give students this version. It is the lesson's prompt adapted to what our repository actually has:

```text
We are building ZANYRA Mini for ZubeVision Tech Academy.
Week 10: Database + Application Memory with Supabase (users, projects,
analyses, reports, analysis history, report storage, user management).

Inspect the repository before changing anything:
- frontend/ (Week 9 Next.js 16 dashboard: src/lib/api.ts is the only
  file that calls the backend; src/lib/workspace.tsx holds tab state)
- backend/app/main.py, uploads, schemas.py, the four agents,
  storage.py (local SQLite used by the Weeks 6-9 routes)
- backend/.env.example and frontend/.env.example
Do not change the agents. Keep the existing routes working.

Supabase design:
- Auth for identity; a profiles table (display_name) created by a
  trigger on auth.users. No password table.
- Tables: projects(owner_id), datasets(project_id, filename, size,
  sha256, storage_path, profile without raw rows), analyses(project_id,
  dataset_id, request_id, status running|completed|needs_clarification|
  failed, request_config, result_json, insight_json, error_message,
  created_at, completed_at), reports(analysis_id, request_id, status
  generating|ready|failed, storage_bucket, storage_path, filename, ...).
- Foreign keys, (dataset_id, project_id) must match, unique
  (project_id, request_id), CHECK: completed needs result_json, ready
  needs storage_path.
- RLS on every table: ownership through project -> owner_id =
  auth.uid(). Column-level update grants so owners/projects cannot be
  changed. Nothing for anon.
- Private buckets "datasets" and "artifacts"; paths start with the
  user id; storage.objects policies check that folder.
- One migration file in supabase/migrations, safe to run twice.

Backend (FastAPI):
- New routes under /app/..., each needing Authorization: Bearer <token>.
  Verify the token with Supabase (GET /auth/v1/user). Call Supabase with
  the PUBLISHABLE key plus the user's token, so RLS always applies. No
  secret or service_role key anywhere. Still check ownership in code.
- Owner always from the verified token; reject unknown body fields.
- Run the existing agents server-side; create a running record first,
  save results, then mark completed. Failed and interrupted (>10 min)
  runs are saved honestly. Same request_id returns the first record.
- Store chart PNGs and report PDFs privately; mark a report ready only
  after the upload AND the record update succeed; remove orphan files.
- Downloads: check ownership, return a fresh short-lived signed URL.
  Never store signed URLs.

Frontend:
- /login (sign in, create account, "check your e-mail" state),
  /projects, /projects/[id], /upload (choose a project), /dashboard
  (run = saved analysis), /analyses/[id] (reads the SAVED record, never
  reruns), /history, /reports. Sign out clears user state.
- Only NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  in the browser. Times shown in Africa/Lagos.

Verify with sample_data/clinic_payments_demo.csv (amount_paid, service,
visit_date, NGN): 8 records, total 60000, average 7500, services 23000 /
7000 / 30000. Use two accounts: B must not list, open, attach to or
download A's work, also when calling Supabase directly.
Run tests, type check and build; separate mocked from real Supabase
tests; report what you could not verify.
```

**Remind students:** read every line the assistant writes, especially SQL policies. One wrong `using (true)` makes
every user's data public.

---

## 17. Live demonstrations (9:35–9:50)

The click-by-click version is the student handout `teaching/WEEK10_CLASS2_APP_MEMORY_TESTING_GUIDE.md`.

**Demonstration A: persistent work**

1. Sign in as **Account A**. Create the project, upload the clinic CSV, run the analysis (`amount_paid`,
   `service`, `visit_date`, `NGN`). Read the cards: **8 · ₦60,000 · ₦7,500 · +₦10,000 (+40%)**; categories
   Glasses ₦30,000, Consultation ₦23,000, Refraction ₦7,000.
2. **Generate report (code wording only)** → "Your report is ready and saved." Note the analysis id (in the
   address) and the report id.
3. Press **F5**. Everything is still there.
4. Stop the backend (**Ctrl + C** in terminal 1), start it again (`.\start-backend.ps1`).
5. **Sign out**, sign in again, open **History** → **Open analysis**. Same numbers, same charts, same report.
6. **Download PDF**. Open it.

Success: the saved results and report come back **without** rerunning the agents (the page says so).

**Demonstration B: user separation**

1. In a **private window**, sign in as **Account B**. **Projects**: "No projects yet."
2. Paste Account A's analysis address (`http://localhost:3041/analyses/<A's id>`): "Could not open this
   analysis. This analysis does not exist in your account."
3. Show that this is enforced below the screen. In terminal 3 the live check already tried, as B: opening the
   analysis, asking for the report link, attaching a new analysis to A's project (all **404**), reading A's
   analysis **directly from Supabase** (empty list), inserting into A's project directly (**refused**), and
   downloading A's PDF straight from storage (**refused**). Read those lines aloud.

Success: the application **refuses** the operations. An empty list alone is not enough evidence.

Optional (teacher, needs 10+ minutes): start **Generate report (AI wording)**, stop the backend at once, restart
it, and reopen the analysis after 10 minutes: the report shows **Failed** with "Interrupted: …".

---

## 18. Common problems

| Problem | What to inspect |
|---|---|
| "Supabase is not set up for this dashboard yet." | `frontend\.env.local` has both `NEXT_PUBLIC_SUPABASE_…` values; restart `npm run dev` |
| 503 "Supabase is not configured…" | `backend\.env` has `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`; restart the backend |
| Signed in, but every page says "Your sign-in has expired…" | The backend and frontend point at **different** Supabase projects, or the URL has a typo |
| "This e-mail address is not confirmed yet." | Open the confirmation e-mail, or confirm the user in **Authentication → Users** |
| "Too many attempts" when creating accounts | Supabase's built-in mailer limit. Create users in the dashboard with **Auto Confirm User** |
| Confirmation link opens the wrong address | **Authentication → URL Configuration**: Site URL `http://localhost:3041`, Redirect URLs `http://localhost:3041/**` |
| "Not allowed for this account" on every save | The migration was not applied, or was edited. Run it again (it is safe to re-run) |
| Projects list fails with "not found" | The tables do not exist in this project. Apply the migration |
| History empty after a restart | Were the runs really saved? Check **Table Editor → analyses** |
| Chart image says "The stored chart image is missing" | The file was deleted from **Storage → artifacts**. The numbers are still saved |
| Download says "The stored PDF is missing" | The PDF was deleted from storage. Generate the report again |
| A run stays "Running" | Wait: after 10 minutes it is marked "Interrupted". Check the backend terminal for errors |
| Account B sees Account A's data | Stop the class. Check that RLS is **enabled** on every table and the policies match the migration; never "fix" it by making a bucket public |
| Opening history reruns the analysis | The page must call `GET /app/analyses/{id}` only (F12 → Network: no `POST`) |

Never solve a permission problem by making a bucket public, switching RLS off, or putting a secret key in the
frontend.

---

## 19. Review questions (answer in the class chat)

| Question | Expected answer |
|---|---|
| What is the difference between a database record and a stored file? | The record describes it (owner, name, path, status); storage holds the bytes |
| What does a foreign key prove, and what does it not? | That the related row exists; not that you may use it |
| Why does the backend ignore an `owner_id` sent by the browser? | Anyone can edit a request. The owner comes from the verified token |
| Why is the publishable key safe in the browser, but a secret key is not? | The publishable key is limited by RLS and a user's token; a secret key bypasses RLS |
| Why do we save the storage path and not the signed link? | Signed links expire; the path is stable. We make a fresh link per download |
| When may a report be called "ready"? | Only after the PDF is stored **and** its record is saved |
| What happens if you click "Run analysis" twice quickly? | One request is sent (button disabled), and a repeated `request_id` returns the first record |
| How does the app know a run was interrupted? | It is still "running" after 10 minutes, so it is marked failed with "Interrupted" |
| Why is "Account B sees an empty list" not enough proof? | The list may just be hidden; we must show that direct requests for A's records are refused |
| Does opening a saved analysis run the agents? | No. It reads the saved record |

---

## 20. Homework

1. Complete every step of the testing handout with your own two accounts, and screenshot Demonstration B.
2. Run the live check (`backend\tests\supabase_live_check.py`) against **your** Supabase project; paste its last
   line.
3. In Supabase **Table Editor**, open your analysis's `result_json`. Find `definitions.currency`,
   `definitions.rows_included` and one chart's `storage_path`. Write one sentence about each.
4. Add a **Rename project** form to the project page. Use `PATCH`-style `update(name)` through a new backend
   route that checks ownership. Prove that renaming works and that changing `owner_id` is refused.
5. Write three lines: which failure (not saved, not stored, interrupted, duplicate) surprised you, and why the app
   must tell the truth about it.

**Bridge to Week 11:** ZANYRA Mini now remembers who did what. Next week the Telegram robot joins in: a file sent
on Telegram goes through the same agents. Deciding how Telegram users map to accounts and projects is the
first design question of Week 11.
