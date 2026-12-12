# ZANYRA Mini (ZubeInsight AI)

A small data-analytics teaching project: a FastAPI backend that profiles CSV/Excel
files, runs five agents (Data Understanding, Analytics, Visualization, Insight,
Report), draws charts and writes PDF reports; a Next.js dashboard (Week 9) to do
all of that in the browser; **user accounts, projects, saved analyses and stored
reports in Supabase (Week 10)**; and **a Telegram Analytics Assistant (Week 11)**:
send a file and a question to the bot, get a summary and the PDF, and see the same
saved work on the dashboard; and **autonomous analytics (Week 12)**: every morning at
09:00 (Lagos time) a scheduler fetches a CSV from Google Drive, analyses it, makes the
PDF and sends it to your Telegram, with a run history on the dashboard; and **on the
internet (Week 13)**: the dashboard on Vercel and the API on Render, both using the same
Supabase (the Telegram robot and the scheduler still run on the laptop).

## Where it lives

| What | Where |
|---|---|
| Project folder | `D:\technologies\class technologies\zubeinsight_ai` (external Transcend SSD, drive **D:**) |
| Python environment | `.venv\` inside the project folder (Python 3.11) |
| Dashboard packages | `frontend\node_modules\` (Node.js 24; created by `npm install`) |
| Uploaded files, database, charts, PDFs (Weeks 6–9 routes, and a working copy) | `backend\storage\` |
| Accounts, projects, saved analyses and reports; their files (Week 10) | Your **Supabase** project (online). Schema: `supabase\migrations\` |
| OpenClaw robot program files and download cache (about 800 MB) | `D:\zanyra-mini\openclaw\` on the SSD (`runtime`, `cache`); see the note below |
| OpenClaw robot settings, sessions and bot token (small) | `C:\Users\User\AppData\Local\zanyra-mini\openclaw\state\` (must stay on C:) |
| Week 11 Telegram plugin (source) | `integrations\openclaw\plugins\zanyra-telegram\` |
| Telegram links and their sign-in sessions (private, Week 11) | `backend\storage\zanyra.db` (tables `telegram_links`, `telegram_link_codes`) |
| Bridge secret shared by the plugin and the backend | `C:\Users\User\AppData\Local\zanyra-mini\openclaw\state\zanyra-bridge-secret.txt` |
| Google sign-in files (private, Week 12) | `backend\.secrets\` (`google-oauth-client.json`, `google-token.json`, `google-connection.json`; ignored by Git) |
| Schedules and run history (Week 12) | Supabase tables `automation_schedules`, `automation_runs` |
| The classroom CSV for Week 12 | Google Drive folder **ZANYRA Mini Teaching** (made by `.\google-drive.ps1 bootstrap`) |

> **Moved 14 Nov 2026.** The project used to run from a USB flash drive at
> `D:\zubeinsight_ai`. It now runs from the external SSD. The `.venv` was rebuilt
> at the new location (the old one had the flash-drive path baked into it), the
> OpenClaw config was repointed to the new `skills` folder, and every guide in
> `teaching\`, `backend\README.md` and `integrations\openclaw\` now uses the new path.

**The path has spaces in it, so always wrap it in double quotes** in PowerShell:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
```

Without the quotes you get `A positional parameter cannot be found that accepts argument 'technologies\zubeinsight_ai'`.

> **OpenClaw and the SSD (5 Dec 2026).** The C: drive is full, so OpenClaw's big
> folders live on the SSD in `D:\zanyra-mini\openclaw\` (`runtime`, `cache`).
> `C:\Users\User\AppData\Local\zanyra-mini\openclaw\runtime` and `...\cache` are
> **junctions** (shortcuts) that point there, so every script works unchanged.
> The small `state` folder (settings, sessions, bot token) **cannot** move to the SSD:
> the SSD is formatted exFAT, and OpenClaw refuses to start with its state there
> (`file identity changed or could not be verified`). Without the SSD plugged in,
> the gateway cannot start. Never clear `state\tmp` with `robocopy /MIR`: it holds
> links into `runtime`, and robocopy follows them and deletes the program.

Keep the SSD plugged in while you use the project, and stop the backend and the
robot (**Ctrl + C**) before unplugging it.

---

## Quick start (every day)

1. Plug in the SSD and check it shows up as **D:** in File Explorer.
2. Open PowerShell (or **Terminal → New Terminal** in VS Code) and run:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-backend.ps1
   ```

   Wait for `Application startup complete.` and **leave this window open**.
   (The long form, if you prefer it, is
   `.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload`.)
3. Open a **second** PowerShell window for the dashboard and run:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-frontend.ps1
   ```

   Wait for `✓ Ready` and **leave this window open too**. (The first time on a new
   computer it runs `npm install` first, which takes a few minutes. The long form is
   `cd frontend` then `npm run dev`.)
4. Open these in your browser:
   - **http://localhost:3041** → the dashboard: Sign in → Projects → Upload →
     Dashboard → History → Reports. Use **localhost**, not 127.0.0.1 (the backend
     only accepts `http://localhost:3041`). The first page takes up to 30 seconds to
     compile; after that it is quick. Signing in needs internet (Supabase).
   - http://127.0.0.1:8041/health → should show `{"status":"ok","application":"ZANYRA Mini"}`.
   - http://127.0.0.1:8041/docs → the interactive API (Swagger UI) for trying everything out.
5. **For Telegram (Week 11)**, open a **third** window for the robot and leave it open:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-gateway.ps1
   ```

   It takes **3–5 minutes** to start on this laptop. Wait for
   `[telegram] [default] starting provider (@zubeinsight_bot)` before messaging the bot.
   Run **only one** gateway: the script refuses to start a second one, and
   `.\start-gateway.ps1 -Restart` replaces a stuck one. The dashboard's **Telegram**
   page shows whether it is up.
6. **For the daily automation (Week 12)**, open a **fourth** window for the scheduler
   (the alarm clock) and leave it open:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-scheduler.ps1
   ```

   Scheduled runs only happen while this window is open **and the computer is awake**
   (set Windows sleep to *Never* while plugged in on days you rely on it). The
   dashboard's **Automation** page shows whether it is running. **Run now** works
   without it.
7. To stop: press **Ctrl + C** in each window.

> If Windows says *"running scripts is disabled on this system"*, run this once and try again:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

---

## Test it out

### 1. Automatic tests (about 1 minute, no internet needed)

In a **new** PowerShell window (the backend does not need to be running):

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\backend"
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe tests\smoke_server.py
```

- The first command runs every unit test (uploads, cleaning, charts, reports,
  storage, the five agents with a fake AI, and the Week 10 saved-work rules with
  a stand-in for Supabase and two users, the Week 11 Telegram assistant with a
  fake Telegram, and the Week 12 automation with a fake Google Drive). It must end
  with **`OK`** (170 tests, about 6 minutes).
- The second starts a real server on a spare port with temporary storage, runs
  the upload → analyse → chart → insight → PDF flow, restarts it to check that data
  persists, and stops it. It must finish without an error.

Both use temporary storage and never touch your real data or AI credits.

Dashboard checks (in `frontend\`; no servers needed):

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\frontend"
npm test              # 18 unit tests: formatting, WAT times, safe links, errors, upload checks, Telegram and Automation page helpers
npm run typecheck     # TypeScript, must print no errors
npm run build         # production build, must list /login, /projects, /history, /analyses/[analysisId], /telegram, /automation ...
```

Week 11 Telegram plugin checks (no gateway needed):

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
node --test integrations\openclaw\plugins\zanyra-telegram\test\bridge.test.mjs   # 9 tests
```

Database checks, Weeks 10–12 (Docker Desktop running; no Supabase account needed):

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\supabase\tests\run-local-rls-check.ps1    # all migrations twice + Week 10 and Week 12 access rules on a real PostgreSQL
.\supabase\tests\run-local-rest-check.ps1   # every backend query through a real PostgREST (incl. the Week 12 claims)
```

Week 10 **live** check against your real Supabase project (backend running, two
confirmed test accounts; it creates a real project in Account A):

```powershell
.\.venv\Scripts\python.exe backend\tests\supabase_live_check.py   # must end: ALL 22 LIVE CHECKS PASSED
```

### 2. Try the dashboard (about 15 minutes)

Needs the Supabase setup from *First-time setup*. With both windows from *Quick
start* running, open **http://localhost:3041**:

1. **Sign in** (Account A). Open **Projects**, create `Fictional Clinic Payments`.
2. Open the project and **upload** `sample_data\clinic_payments_demo.csv`, then
   **Continue to the dashboard →**.
3. Choose Amount `amount_paid`, Currency `NGN`, Category `service`, Date
   `visit_date`, then **Run analysis**. The page moves to `/analyses/<id>`, the saved
   analysis: **8 · ₦60,000 · ₦7,500 · +₦10,000 (+40%)** and three charts (bar
   Glasses ₦30,000 / Consultation ₦23,000 / Refraction ₦7,000; months ₦25,000 /
   ₦35,000; distribution).
4. **Generate report (code wording only)** → *"Your report is ready and saved."* →
   **Download PDF**.
5. Prove the memory: refresh; restart the backend; sign out and in again; open
   **History** → **Open analysis**. Everything is still there, without re-running.
6. Prove the privacy: in a private window, sign in as Account B. No projects, and
   Account A's `/analyses/<id>` address says *"This analysis does not exist in your
   account."*

The full click-by-click version is
[teaching/WEEK10_CLASS2_APP_MEMORY_TESTING_GUIDE.md](teaching/WEEK10_CLASS2_APP_MEMORY_TESTING_GUIDE.md)
(the Week 9 version, without accounts, is
[teaching/WEEK9_CLASS2_DASHBOARD_TESTING_GUIDE.md](teaching/WEEK9_CLASS2_DASHBOARD_TESTING_GUIDE.md)).

### 3. Try the API by hand in Swagger (about 5 minutes)

With the backend running, open http://127.0.0.1:8041/docs and:

1. **Upload a file:** `POST /upload` → **Try it out** → **Choose File** →
   `D:\technologies\class technologies\zubeinsight_ai\sample_data\clinic_payments_demo.csv`
   → **Execute**. Copy the `dataset_id` from the response.
2. **Get the numbers:** `POST /agents/analytics` → **Try it out** → paste:

   ```json
   {"task_id": "analytics_001", "dataset_id": "PASTE-YOUR-DATASET-ID",
    "operation": "overview", "value_column": "amount_paid",
    "category_column": "service", "date_column": "visit_date",
    "time_grain": "month", "currency": "NGN", "remove_duplicates": null}
   ```

   Expect 8 records, total 60000, average 7500, 2026-09 = 25000, 2026-10 = 35000 (+40%).
3. **Draw a chart:** `POST /agents/visualization` → **Try it out** → pick a bar chart
   from the **Examples** dropdown, paste your `dataset_id`, **Execute**. Open the
   returned `download_url` after `http://127.0.0.1:8041`, e.g.
   `http://127.0.0.1:8041/charts/<chart_id>/png`. Expect Glasses 30000,
   Consultation 23000, Refraction 7000.
4. **Make a PDF report:** `POST /agents/report` → **Try it out** → in **Examples**
   choose the *no AI* option, paste your `dataset_id`, **Execute**, then open
   `http://127.0.0.1:8041` + the returned `download_url` to see the PDF.
5. **See your history:** `GET /history` → **Try it out** → **Execute**.

The AI-written versions (`"use_ai": true`) need internet and the OpenRouter key in
`backend\.env`; without them the app falls back to code-written text, which is expected.
Step-by-step student versions of these checks are in `teaching\WEEK6_CLASS2_…`,
`WEEK7_CLASS2_…` and `WEEK8_CLASS2_SWAGGER_TESTING_GUIDE.md`. More request examples
and expected results are in [backend/README.md](backend/README.md).

### 4. Telegram Analytics Assistant (Week 11, about 15 minutes)

Needs the Week 11 setup (*Supabase* step 5 and *Telegram assistant* below) and all
three windows from *Quick start*.

1. Dashboard → **Telegram**: the checklist must show five ✅ (backend, gateway, bot,
   bridge secret, database). Each ⚠️ says what to run.
2. Under **Connect your Telegram account**, type your password → **Make a linking
   code** → send the shown `link ZM-XXXX-XXXX` message to the bot in a private chat
   (first time: approve the pairing, see the OpenClaw guide). Both the chat and the
   page confirm the connection.
3. In Telegram: `create project Demo Clinic`, send `sample_data\clinic_payments.csv`
   **as a file**, then *"Show total payments, average payment and payments by
   service."* Expect **8 records, NGN 60,000 total, NGN 7,500 average, Glasses
   NGN 30,000 (50.0%), Consultation NGN 23,000, Refraction NGN 7,000**, the line *"No
   date column was used…"* and a reference `A-xxxxxxxx`.
4. *"Send me the PDF report."* → the PDF arrives with the same reference in its caption.
5. Dashboard → **History**: the same analysis with a **✈️ Telegram** badge; **Reports**
   has the PDF; **Telegram** shows the activity list.

Full click-by-click version, including the failure and two-account tests:
[teaching/WEEK11_CLASS1_TELEGRAM_TESTING_GUIDE.md](teaching/WEEK11_CLASS1_TELEGRAM_TESTING_GUIDE.md).
Always use the `.\integrations\openclaw\openclaw.ps1` wrapper, never plain
`openclaw`. OpenClaw details: [integrations/openclaw/README.md](integrations/openclaw/README.md).

### 5. Daily automation (Week 12, about 20 minutes)

Needs the Week 12 setup ([teaching/WEEK12_SETUP_GUIDE.md](teaching/WEEK12_SETUP_GUIDE.md):
Google Cloud, `connect`, `bootstrap`), Telegram linked (section 4), and the backend +
dashboard windows.

1. `.\google-drive.ps1 check` → `Rows: 8   Columns: visit_id, visit_date, service, amount_ngn`.
2. Dashboard → **Automation**: ✅ for Telegram, Google client file, Google Drive,
   dataset file and database (the scheduler line is ⚠️ until you start it).
3. **Save the schedule** (pre-filled for the classroom file, paused) → **Run now**.
   Expect **Succeeded**, **8 records · NGN 60,000 · NGN 7,500 · Glasses NGN 30,000,
   Consultation NGN 23,000, Refraction NGN 7,000**, and in Telegram a summary
   message followed by the PDF. History and Reports show it with an **⏰ Automation** badge.
4. Fresh data: `.\google-drive.ps1 update --file sample_data\clinic_daily_visits_updated.csv`
   → **Run now** → **NGN 65,000 · NGN 8,125 · Glasses NGN 35,000**. Restore with
   `--file sample_data\clinic_daily_visits.csv`.
5. The clock: start `.\start-scheduler.ps1`, **Change settings** → **In 4 minutes
   (for testing)** → save → **Turn the daily run on** → wait without clicking. A
   **Scheduled** run appears and Telegram receives it. Then set the time back to 09:00.

Full click-by-click version, with *when vs which rows*, no-data and failure tests:
[teaching/WEEK12_CLASS1_AUTOMATION_TESTING_GUIDE.md](teaching/WEEK12_CLASS1_AUTOMATION_TESTING_GUIDE.md).

### 6. On the internet (Week 13, about 60 minutes the first time)

| Part | Host | Set up from |
|---|---|---|
| Dashboard | **Vercel** (Root Directory `frontend`) | `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` |
| API | **Render** (Blueprint, reads [render.yaml](render.yaml)) | `FRONTEND_ORIGIN`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, optional `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` |
| Data and sign-in | **Supabase** | Authentication → URL Configuration: Site URL + Redirect URL = the Vercel address |

Order: GitHub (no secrets!) → Render → Vercel → put the Vercel address in Render's
`FRONTEND_ORIGIN` → Supabase URLs. Then check everything at once:

```powershell
.\check-deployment.ps1 -Backend https://<your-api>.onrender.com -Frontend https://<your-app>.vercel.app
```

Expect five **PASS** lines, then sign in on a phone. Production settings worth knowing:
the free Render backend **sleeps** after ~15 quiet minutes (the first click then takes up
to a minute); its disk is **wiped** on restart (everything that matters is in Supabase);
and `OPEN_DEMO_ROUTES=false` switches off the Weeks 6–9 routes that need no sign-in
(they answer 404 there; on the laptop they still work in Swagger). Telegram and the
scheduler stay on the laptop this week.

After a change: `git status --short` (no `.env` files!), `git add -A`, `git commit -m "…"`,
`git push`. Render and Vercel redeploy by themselves.

Click-by-click: [teaching/WEEK13_CLASS1_DEPLOYMENT_TESTING_GUIDE.md](teaching/WEEK13_CLASS1_DEPLOYMENT_TESTING_GUIDE.md).

---

## First-time setup (only if `.venv` is missing or broken)

A Python virtual environment remembers the folder it was created in, so **it must
be rebuilt whenever the project folder moves** (this is what broke after the move
from the flash drive). With Python 3.11 installed:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
Remove-Item -Recurse -Force .venv          # only if an old one exists
py -3.11 -m venv .venv                     # or: python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Settings (OpenRouter AI key and model, allowed frontend origin) live in
`backend\.env`. Copy `backend\.env.example` to `backend\.env` if it is missing. Never
share or commit `.env`.

The dashboard needs Node.js 24 and its packages. `.\start-frontend.ps1` installs them
automatically the first time; to do it by hand: `cd frontend` then `npm install`.
Its settings are in `frontend\.env.local` (copy `frontend\.env.example` if it is
missing): the backend address `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8041` and
the two public Supabase values below. Never put a secret key or token in a
`NEXT_PUBLIC_` variable: those are visible to anyone using the page.

### Supabase (Week 10, once per Supabase project)

1. Supabase dashboard → **SQL Editor** → New query → paste all of
   `supabase\migrations\20261115120000_week10_application_memory.sql` → **Run**
   (safe to run again). It creates the tables, the Row Level Security rules and
   two **private** buckets, `datasets` and `artifacts`.
2. Copy the **Project URL** (Project Settings → Data API) and the **Publishable
   key** `sb_publishable_…` (Project Settings → API Keys) into:
   - `backend\.env`: `SUPABASE_URL=` and `SUPABASE_PUBLISHABLE_KEY=`
   - `frontend\.env.local`: `NEXT_PUBLIC_SUPABASE_URL=` and
     `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=`

   This project never uses the secret / `service_role` key. Do not add it anywhere.
3. Authentication → URL Configuration: Site URL `http://localhost:3041`, Redirect
   URL `http://localhost:3041/**`.
4. Authentication → Users → **Add user**, tick **Auto Confirm User**, for each test
   account (the built-in mailer allows only a few sign-up e-mails per hour).
5. **Week 11:** SQL Editor → New query → paste all of
   `supabase\migrations\20261121120000_week11_telegram_assistant.sql` → **Run**
   (after the Week 10 file; safe to run again). It adds a `source` column (web /
   Telegram) and the `telegram_events` and `telegram_deliveries` tables.
6. **Week 12:** the same way, run
   `supabase\migrations\20261128120000_week12_autonomous_analytics.sql` (after the
   Week 11 file; safe to run again). It adds `automation` as a source and the
   `automation_schedules` and `automation_runs` tables.
7. Restart the backend and the dashboard.

### Telegram assistant (Week 11, once per computer)

The bot itself was set up in Week 4 (`integrations\openclaw\install.ps1`,
`initialize.ps1`, `configure-telegram.ps1`). Then, once:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\integrations\openclaw\install-week11-plugin.ps1
```

It creates the bridge secret, backs up the OpenClaw config (`openclaw.json.before-week11`),
adds the `zanyra-telegram` plugin and gives every Telegram sender their own
conversation. A running gateway picks it up by itself; otherwise start it as in
*Quick start*. The backend finds the bot token and the bridge secret in OpenClaw's
folder by itself: nothing to copy into `backend\.env`.

If you move the project again, also run `.\integrations\openclaw\initialize.ps1`
and `.\integrations\openclaw\install-week11-plugin.ps1` once from the new location so
the Telegram robot finds its skills and plugin folders.

### Google Drive and the scheduler (Week 12, once per computer)

Follow **[teaching/WEEK12_SETUP_GUIDE.md](teaching/WEEK12_SETUP_GUIDE.md)**, step by
step. In short:

1. `.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt` (Google
   libraries + `tzdata`).
2. Run the Week 12 SQL file (*Supabase* step 6).
3. Google Cloud: a project, the **Google Drive API**, Google Auth platform →
   Branding (External), your Gmail as a **test user**, the scope `drive.file` only,
   and a **Desktop app** client. Save its JSON as
   `backend\.secrets\google-oauth-client.json` (private, ignored by Git).
4. `.\google-drive.ps1 connect --account "your ZANYRA Mini e-mail"` (Telegram must
   be linked first), then `.\google-drive.ps1 bootstrap` and `.\google-drive.ps1 check`.

Because the Google app is in **Testing** mode, Google ends the permission after
**7 days**; the Automation page then says so. Run `connect` again.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `Cannot find path 'D:\...'` | Is the SSD plugged in, and is it **D:**? If Windows gave it another letter, use that letter instead of `D:` in the commands. |
| `A positional parameter cannot be found...` after `cd` | Put the path in double quotes. |
| `No Python environment at ...` / `Fatal error in launcher` / anything mentioning `D:\zubeinsight_ai` | The `.venv` is stale. Rebuild it (see *First-time setup*). |
| `Port 8041 is already in use` or `[Errno 10048]` | A backend is already running in another window. Use it, or stop it: `Get-NetTCPConnection -LocalPort 8041 -State Listen` then `Stop-Process -Id <OwningProcess> -Force`. |
| `http://127.0.0.1:8041/` shows `Not Found` | Normal: there is no home page. Use `/docs` or `/health`. |
| Insight/report `mode` is `fallback` or `local` | AI is off, the key in `backend\.env` is missing, or there is no internet. The numbers are still correct. |
| Dashboard says "Cannot reach the backend at http://127.0.0.1:8041" | Start the backend (`.\start-backend.ps1`), and open the dashboard at **http://localhost:3041** |
| Dashboard stuck on "Loading…", buttons do nothing | You opened `127.0.0.1:3041`. Use `localhost:3041` |
| Red "hydrated but some attributes … didn't match" error about `<body>` | Caused by a browser extension (e.g. Grammarly) editing the page. Harmless, and already suppressed in `frontend\src\app\layout.tsx` |
| `Port 3041 is already in use` | The dashboard is already running in another window |
| "Supabase is not set up for this dashboard yet." | Fill both `NEXT_PUBLIC_SUPABASE_…` values in `frontend\.env.local`, then restart the dashboard |
| 503 "Supabase is not configured…" | Fill `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `backend\.env`, then restart the backend |
| "Your sign-in has expired or is not valid" on every page | The backend and the dashboard point at different Supabase projects, or a URL typo. Sign out and in again |
| "…not allowed for this account" / "…not found" on every save | The migration has not been run in this Supabase project (see *Supabase* above) |
| "This e-mail address is not confirmed yet." / "Too many attempts" | Confirm or create the user in Supabase → Authentication → Users (**Auto Confirm User**) |
| A saved run stays "Running" | After 10 minutes it is shown as Failed, "Interrupted…". Check the backend window for errors |
| Telegram bot doesn't reply | Is the backend window open? Is the robot window open (only one)? See the OpenClaw teacher guide's troubleshooting table. |
| Telegram bot replies after minutes, or not at all, and the gateway log says `worker task timed out` / `408` | Run `.\integrations\openclaw\tune-performance.ps1` once, then restart the gateway (Telegram over IPv4, thinking "low", no background AI jobs, unused plugins off). Also free space on C: and close heavy programs (Docker Desktop, Zoom) while teaching. If it is still slow, the model (OpenRouter) is too slow: pick a faster one with `openclaw.ps1 configure` |
| Bot says "not connected" | Link it: dashboard → **Telegram** → make a code → send `link ZM-…` to the bot |
| "The Telegram bridge is not set up" | Run `.\integrations\openclaw\install-week11-plugin.ps1` |
| "the database is missing a migration" | Run the Week 11 SQL file (see *Supabase* step 5) |
| "No file from you has arrived" in Telegram | Send the CSV as a **file** (📎 → File) after the gateway started, then ask again |
| Automation: the scheduled time passed and nothing ran | Is the schedule **On**? Was `.\start-scheduler.ps1` running and the computer awake? A run more than 60 minutes late is recorded as *Skipped (missed)* |
| Automation: "Google refused to renew the permission" / "reconnect" | The 7-day Testing rule: `.\google-drive.ps1 connect --account "…"` |
| Automation: "does not exist, or this app may not open it" | The app can only see files it uploaded. Run `.\google-drive.ps1 bootstrap` (never upload the CSV by hand) |
| Automation: "No data for this period" | No rows are dated in that period. The classroom file is all on 21 Nov 2026: use **Full dataset** |
| Live site: first click fails, the second works | The free Render backend was asleep. Wait one minute |
| Live site: "Cannot reach the backend at https://…" every time | Render → Environment → `FRONTEND_ORIGIN` must be exactly the Vercel address (https, no slash at the end). Run `.\check-deployment.ps1` |
| Live site still calls `127.0.0.1:8041`, or "Supabase is not set up" | Set the `NEXT_PUBLIC_…` values on Vercel, then **Redeploy** (they are copied in at build time) |
| Live backend: `/analyze` or `/history` answers 404 | Intended: `OPEN_DEMO_ROUTES=false` on the internet. Use the dashboard, or the laptop backend for Swagger |
| `git` says "detected dubious ownership" | The SSD is exFAT. Run the `git config --global --add safe.directory …` line it prints |
| More Week 12 problems | See *Part J* of [teaching/WEEK12_SETUP_GUIDE.md](teaching/WEEK12_SETUP_GUIDE.md) |

---

## Project map

| Folder | What's inside |
|---|---|
| `backend\` | FastAPI app (`app\`), tests (`tests\`), settings (`.env`), data (`storage\`). See [backend/README.md](backend/README.md). |
| `sample_data\` | Demo CSV files used in the lessons. |
| `docs\` | Agent architecture notes and reference PDF reports. |
| `teaching\` | Week-by-week teacher guides and student testing guides (Weeks 5–13), and the Week 12 setup guide. |
| `integrations\openclaw\` | Telegram robot (OpenClaw) scripts, guides, the `zubeinsight-analytics` skill and (Week 11) the `plugins\zanyra-telegram` plugin. |
| `frontend\` | Next.js 16 dashboard (Weeks 9–10): `src\app\` pages (login, projects, upload, dashboard, analyses, history, reports), `src\components\`, `src\lib\api.ts` (the only file that calls the backend), `src\lib\auth.tsx` (sign-in), the `telegram` page (Week 11), the `automation` page (Week 12), `tests\`. Runs on port 3041. |
| `supabase\` | Weeks 10–12: `migrations\` (tables, Row Level Security, private buckets, Telegram activity and deliveries, automation schedules and runs) and `tests\` (Docker checks of the SQL and the REST queries). |
| `start-scheduler.ps1`, `google-drive.ps1` | Week 12: the scheduler (alarm clock) and the Google Drive helper (`connect`, `status`, `bootstrap`, `check`, `update`, `disconnect`). Code: `backend\app\scheduler.py`, `automation_worker.py`, `automation_time.py`, `google_drive.py`. |
| `render.yaml`, `check-deployment.ps1` | Week 13: Render's recipe for the backend (production start command, health check, which settings are secrets) and a read-only PASS/FAIL check of the live site. |
