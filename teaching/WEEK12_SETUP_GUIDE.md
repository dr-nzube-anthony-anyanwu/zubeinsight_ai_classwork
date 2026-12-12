# Week 12 setup guide: Google Drive + the daily scheduler

**For:** anyone setting up Week 12 on their own computer (teacher or student).
**Time:** about 45 minutes the first time.
**Project folder:** `D:\technologies\class technologies\zubeinsight_ai`

Go slowly. Do **one step at a time**, and check the **"You should see"** line before moving on. If what you
see is different, stop and look at **Part J: When something goes wrong** at the end.

---

## What we are building (the picture)

Every morning at **9:00 (Lagos time)**, ZANYRA Mini will do this **by itself**:

```
⏰ Scheduler (the alarm clock)
      │  "It is 9:00. Time to work."
      ▼
📁 Google Drive  ──►  fetch the newest copy of clinic_daily_visits.csv
      ▼
📊 Analytics Agent  ──►  totals, averages, totals by service
      ▼
📑 Report Agent  ──►  the PDF report
      ▼
💾 Supabase  ──►  saved in History and Reports (with an ⏰ Automation badge)
      ▼
📨 Telegram  ──►  a summary message + the PDF arrive in YOUR chat
```

Think of it like hiring an assistant and giving them a note:
*"Every morning at 9, get the clinic spreadsheet from the cabinet, work out the figures, write a report, and send
it to me."*

| Part of the note | In ZANYRA Mini | Where it lives |
|---|---|---|
| The instructions | The **schedule** | Supabase table `automation_schedules` |
| The alarm clock | The **scheduler** program | `.\start-scheduler.ps1` (a window you leave open) |
| Permission to open the cabinet | Your **Google sign-in** | `backend\.secrets\google-token.json` (private) |
| The cabinet | **Google Drive** | the folder *ZANYRA Mini Teaching* |
| The analyst and report writer | The **agents** (same as Weeks 6–8) | `backend\app\...` |
| The messenger | **Telegram** (same as Week 11) | your connected Telegram chat |
| The register of what happened | The **run history** | Supabase table `automation_runs` |

---

## Before you start: tick every box

- [ ] **Week 10 works:** you can sign in to the dashboard at http://localhost:3041.
- [ ] **Week 11 works:** on the dashboard **Telegram** page you see *"Telegram is connected"*.
      **Week 12 needs this.** The automation sends its report to that chat, *and* works for your account through
      that connection. No Telegram link = no automation.
- [ ] You have a **Google account** (a normal Gmail address is fine) and its password.
- [ ] You know the **e-mail you sign in to ZANYRA Mini with** (it can be different from the Gmail address).
- [ ] Your computer is connected to the internet.

---

## Part A: Install the new Python packages (2 minutes)

1. Open **PowerShell** (Start menu → type `PowerShell` → press Enter), or in VS Code: **Terminal → New Terminal**.
2. Go to the project folder. Type this **exactly**, including the double quotes, then press **Enter**:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   ```

3. Install the packages (one line, then **Enter**):

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   ```

   **You should see** lines ending with `Successfully installed google-api-python-client-…` (or
   `Requirement already satisfied` if they were already there). It can take a few minutes.

> **What did that install?** Google's official Python libraries for signing in (`google-auth-oauthlib`) and
> for talking to Drive (`google-api-python-client`), plus `tzdata`, the list of world time zones, so Windows
> knows exactly what "Africa/Lagos" means.

---

## Part B: Add the Week 12 tables to Supabase (3 minutes)

1. Open https://supabase.com/dashboard and sign in. Click **your ZANYRA Mini project**.
2. In the left menu click **SQL Editor** (the icon looks like `>_`).
3. Click **New query** (top left, or the **+** button).
4. In VS Code, open the file
   `supabase\migrations\20261128120000_week12_autonomous_analytics.sql`.
   Press **Ctrl + A** (select everything), then **Ctrl + C** (copy).
5. Click inside the big empty box in Supabase and press **Ctrl + V** (paste).
6. Click the green **Run** button (or press **Ctrl + Enter**).

   **You should see** *"Success. No rows returned"*.

> The Week 10 and Week 11 files must have been run before (they were, in earlier classes). This file is safe to
> run again: if you are not sure whether you ran it, just run it again.

---

## Part C: Tell Google about our app (20 minutes, once)

Google will only let a program open your Drive if the program is **registered**. We register a small app called
**ZANYRA Mini Classroom**. Do this in a web browser.

### C1. Make a Google Cloud project

1. Open https://console.cloud.google.com/ and sign in with **your Google account**.
   If Google asks you to accept the Terms of Service, tick the box and click **Agree and continue**.
2. At the very top, next to the words *Google Cloud*, click the **project picker** (it may say
   *"Select a project"*).
3. In the window that opens, click **New project** (top right).
4. **Project name:** type `ZANYRA Mini Teaching`. Leave *Location* as it is.
5. Click **Create**. Wait about 30 seconds until a bell notification says it was created.
6. Click the **project picker** again and choose **ZANYRA Mini Teaching**.

   **You should see** `ZANYRA Mini Teaching` written at the top of the page. ✅ Always check this before the
   next steps, so you change the right project.

### C2. Turn on the Google Drive API

1. Open this address:
   https://console.cloud.google.com/flows/enableapi?apiid=drive.googleapis.com
2. Check the project name at the top says **ZANYRA Mini Teaching**.
3. Click **Next**, then **Enable** (the button words can differ slightly; click the one that enables it).

   **You should see** *Google Drive API* with the word **Enabled** or a **Manage** button.

> Another way: **☰ Menu → APIs & Services → Library** → search `Google Drive API` → click it → **Enable**.

### C3. Describe the app (the "Branding")

1. Open **☰ Menu → Google Auth platform → Branding**.
   (☰ is the three-line button at the top left.)
2. If you see *"Google Auth platform not configured yet"*, click **Get started**.
3. **App Information:**
   - **App name:** `ZANYRA Mini Classroom`
   - **User support email:** choose your own Gmail address from the list.
   - Click **Next**.
4. **Audience:** choose **External**. Click **Next**.
   *(Choose "Internal" only if your school has its own Google Workspace and every user is inside it.)*
5. **Contact Information:** type your e-mail address. Click **Next**.
6. **Finish:** tick **I agree to the Google API Services: User Data Policy**. Click **Continue**, then **Create**.

### C4. Add yourself as a test user

Our app is in **Testing** mode. In Testing mode, **only people on the test-user list can sign in**.

1. Open **☰ Menu → Google Auth platform → Audience**.
2. Check that **Publishing status** says **Testing**. Leave it like that. Do **not** click *Publish app*.
3. Under **Test users**, click **+ Add users**.
4. Type the **Gmail address you will sign in to Google with** in Part D. Press **Enter**, then **Save**.

   **You should see** your address in the *Test users* list.

### C5. Ask for the smallest permission: `drive.file`

1. Open **☰ Menu → Google Auth platform → Data Access**.
2. Click **Add or remove scopes**.
3. In the filter box type `drive.file`. Tick the line whose scope ends with **`/auth/drive.file`**
   (its description is like *"See, edit, create, and delete only the specific Google Drive files you use with this app"*).
4. If you cannot find it, scroll to **Manually add scopes**, paste this, and click **Add to table**:

   ```text
   https://www.googleapis.com/auth/drive.file
   ```

5. Click **Update**, then **Save** at the bottom of the page.

> **Why only `drive.file`?** It lets ZANYRA Mini see **only the files it created itself**, never your
> photos, school work, or anything else in your Drive. That is also why, in Part E, **the app uploads the
> teaching CSV itself** instead of you dragging a file into Drive. A file you upload by hand is invisible to it.
> We never ask for full Drive access "to make it easier".

### C6. Make the "Desktop app" key and download it

1. Open **☰ Menu → Google Auth platform → Clients**.
2. Click **+ Create client**.
3. **Application type:** choose **Desktop app**. ⚠️ Not *Web application*.
4. **Name:** `ZANYRA Mini Desktop`. Leave any optional box (such as *"AI-powered agent"*) unticked.
5. Click **Create**.
6. A window appears with **Download JSON**. Click it. (If the window has closed: in the **Clients** list,
   click the **download ⬇ icon** at the end of the *ZANYRA Mini Desktop* line.)

   **You should see** a file in your **Downloads** folder with a long name such as
   `client_secret_123456789-abc…apps.googleusercontent.com.json`.

> **Keep this file private.** Do not e-mail it, do not paste its contents into Claude Code, ChatGPT or a
> group chat, and never put it in Git. It says "this is the ZANYRA Mini Classroom app".

### C7. Put the file in the right place, with the right name

The file must be at exactly:

```text
D:\technologies\class technologies\zubeinsight_ai\backend\.secrets\google-oauth-client.json
```

1. Make the private folder. In PowerShell (still in the project folder):

   ```powershell
   New-Item -ItemType Directory -Force "backend\.secrets"
   ```

2. Move and rename the downloaded file in one command. Type `Move-Item "$env:USERPROFILE\Downloads\client_secret_`
   and press **Tab** so PowerShell completes the long name, then finish the line like this:

   ```powershell
   Move-Item "$env:USERPROFILE\Downloads\client_secret_PRESS-TAB-HERE.json" "backend\.secrets\google-oauth-client.json"
   ```

   *(Or use File Explorer: drag the file into `backend\.secrets`, then right-click → Rename →
   `google-oauth-client.json`. If you cannot see `.json` at the end of names, click **View → Show → File name
   extensions** first, so you do not end up with `google-oauth-client.json.json`.)*

3. Check it:

   ```powershell
   .\google-drive.ps1 status
   ```

   **You should see** `Client file:      OK (D:\...\backend\.secrets\google-oauth-client.json)`.

> **Is it safe from Git?** Yes: `.gitignore` contains `backend/.secrets/`. Check with
> `git status`: nothing inside `.secrets` should ever be listed.

---

## Part D: Connect ZANYRA Mini to your Google Drive (3 minutes)

1. In PowerShell, in the project folder, type (use **your ZANYRA Mini sign-in e-mail**):

   ```powershell
   .\google-drive.ps1 connect --account "you@example.com"
   ```

   If it says *"No ZANYRA Mini account with the e-mail … has connected Telegram on this computer"*, go to the
   dashboard **Telegram** page and connect Telegram first, then try again.
2. A browser tab opens with a Google sign-in. Choose the **Gmail address you added as a test user** in C4.
3. You will see a scary-looking page: **"Google hasn't verified this app"**. This is normal for an app in
   Testing mode that **you** made. Click **Continue**.
   *(If you only see "Back to safety": click **Advanced** first, then **Go to ZANYRA Mini Classroom (unsafe)**.)*
4. The next page asks to allow ZANYRA Mini Classroom to *"See, edit, create, and delete only the specific Google
   Drive files you use with this app"*. Tick the box if there is one, then click **Continue**.
5. The tab says **"ZANYRA Mini is connected to Google Drive. You can close this tab."** Close it.

   **You should see** in PowerShell:

   ```text
   Connected. The permission was saved in backend\.secrets\google-token.json (private).
   Owner: y***@example.com
   Next: .\google-drive.ps1 bootstrap
   ```

> **Two private files now exist:** `google-oauth-client.json` says *which app*, `google-token.json` says *what
> you allowed*. The connection belongs to **one** ZANYRA Mini account (yours). Other accounts on the same
> computer cannot use it.

> **The 7-day rule.** Because our Google app is in **Testing** mode, Google makes the permission expire after
> **7 days**. When that happens, the dashboard's Automation page shows ⚠️ *"Google needs you to sign in again"*,
> and the run history says the same. Just run the `connect` command from step 1 again. (A real product would
> go through Google's app verification instead; that is not part of this course.)

---

## Part E: Put the teaching CSV in Drive (2 minutes)

1. Let the app create its folder and upload the classroom file:

   ```powershell
   .\google-drive.ps1 bootstrap
   ```

   **You should see:**

   ```text
   Created the folder 'ZANYRA Mini Teaching'.
   Uploaded clinic_daily_visits.csv as a CSV file (not converted to a Google Sheet).

   Folder id:  1AbC…
   File id:    1XyZ…   <- saved in backend\.secrets\google-connection.json
   Open it:    https://drive.google.com/file/d/1XyZ…/view
   ```

   Running it **again** is safe. It says *"already exists (reused, NOT uploaded again)"* and makes no copy.
2. Open https://drive.google.com. You should see the folder **ZANYRA Mini Teaching** with
   **clinic_daily_visits.csv** inside. ✅
3. Prove the app can download it **through the API** (the file is **not** public):

   ```powershell
   .\google-drive.ps1 check
   ```

   **You should see** `Rows: 8   Columns: visit_id, visit_date, service, amount_ngn`.

**Checkpoint:** ZANYRA Mini can read the CSV from Drive without making it public. 🎉

---

## Part F: Make the schedule and try it by hand first (5 minutes)

We **first prove the work itself**, and only then let the clock start it.

1. Make sure the **backend** (`.\start-backend.ps1`) and **dashboard** (`.\start-frontend.ps1`) windows are
   running (see Part H).
2. Open http://localhost:3041 and sign in. Click **Automation** in the top menu.
3. Under **Is everything ready?** you should see ✅ for Telegram, Google client file, Google Drive connected,
   Dataset file and Database. The **Scheduler** line is ⚠️ for now. That is fine.
4. In **Make a schedule** the boxes are already filled in for the classroom file:

   | Box | Value |
   |---|---|
   | Name | `Demo Clinic Daily Analytics` |
   | Project | your Demo Clinic project (make one on **Projects** if you have none) |
   | Time of day | `09:00` |
   | Time zone | `Africa/Lagos` |
   | Which rows to analyse | **Full dataset (every row in the file)** |
   | Columns | value `amount_ngn`, category `service`, date `visit_date`, currency `NGN` |
   | Turn the daily run on now | **leave it unticked** (paused while we test) |

5. Click **Save the schedule**, then **Run now**.
6. Watch the steps tick: Fetch from Google Drive → Analyse → Make the PDF → Send to Telegram.

   **You should see** *Succeeded* and in Telegram a message with **NGN 60,000** total, **NGN 7,500**
   average, **Consultation NGN 23,000, Refraction NGN 7,000, Glasses NGN 30,000**, then the PDF.

**Do not turn on the daily run until this works.**

---

## Part G: Start the alarm clock and test it (10 minutes)

1. Open a **new** PowerShell window, go to the project folder, and start the scheduler:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-scheduler.ps1
   ```

   **You should see:**

   ```text
   ZANYRA Mini scheduler started (scheduler@YOUR-PC:1234). Checking every 30 seconds.
   Working for 1 account(s) linked to Telegram on this computer.
   ```

   **Leave this window open.** On the Automation page the **Scheduler** line turns ✅.
2. On the Automation page click **Change settings**, then **In 4 minutes (for testing)** next to the time.
   The time changes to about 4 minutes from now. Click **Save changes**.
3. Click **Turn the daily run on**. The card says *"On: runs every day"* and **Next run** shows today at that time.
4. **Do not click Run now.** Wait. At that minute (up to 30 seconds later) the scheduler window prints
   `Due: 'Demo Clinic Daily Analytics' …` and then `Run R-…: succeeded (delivery: sent)`.
5. Check: a new **Scheduled** line in the run history, a new message + PDF in Telegram.

**Checkpoint:** the run started without anyone clicking. ⏰✅

6. Finally set the real time: **Change settings** → time `09:00` → **Save changes**. Next run: tomorrow 09:00.

---

## Part H: Every day: which windows must stay open

| Window | Command | Needed for |
|---|---|---|
| 1. Backend | `.\start-backend.ps1` | the dashboard, **Run now**, and Telegram |
| 2. Dashboard | `.\start-frontend.ps1` | seeing and changing schedules |
| 3. OpenClaw gateway | `.\integrations\openclaw\openclaw.ps1 gateway run --port 19789` | chatting with the bot (Week 11). The scheduled report itself does not need it |
| 4. **Scheduler** | `.\start-scheduler.ps1` | **the 9 AM run.** No scheduler = no automatic run |

⚠️ **Your computer must be switched on, awake, online, and running window 4 at 9:00.**
In Windows **Settings → System → Power & battery → Screen and sleep**, set *"When plugged in, put my device to
sleep after"* to **Never** on the days you rely on it. Keep the SSD plugged in.

**If the computer was asleep at 9:00:** when the scheduler starts again, a run that is **at most 60 minutes
late** still happens once. Older missed runs are written in the history as **Skipped (missed)** and are not
sent late. The app never sends a pile of old reports.

To stop the scheduler: press **Ctrl + C** once (it finishes the current step and stops). Pressing it twice stops
at once; the half-done run is continued by the next start after about 10 minutes.

---

## Part I: Other things you may need later

**Change the data, keeping the same Drive file** (the schedule keeps working because the file id stays the same):

```powershell
.\google-drive.ps1 update --file sample_data\clinic_daily_visits_updated.csv
```

The updated classroom file changes the last Glasses payment from 15000 to 20000. Next run: total **NGN 65,000**,
average **NGN 8,125**, Glasses **NGN 35,000**. To go back:
`.\google-drive.ps1 update --file sample_data\clinic_daily_visits.csv`.

**Disconnect Google** (revokes the permission at Google and deletes the token file):

```powershell
.\google-drive.ps1 disconnect
```

The recorded folder and file ids are kept, so `connect` and then `bootstrap` find the same file again.

**Optional settings** (only if you want different values), in `backend\.env`:

```dotenv
GOOGLE_OAUTH_CLIENT_FILE=.secrets/google-oauth-client.json
GOOGLE_OAUTH_TOKEN_FILE=.secrets/google-token.json
GOOGLE_CONNECTION_FILE=.secrets/google-connection.json
AUTOMATION_TIMEZONE=Africa/Lagos
SCHEDULER_POLL_SECONDS=30
```

These are the defaults, so you normally add nothing. Relative paths are read from the `backend` folder, whatever
folder your terminal is in.

---

## Part J: When something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| `Client file: MISSING - No Google client file at …` | The JSON is not in `backend\.secrets` with the exact name | Redo C7. Check for `.json.json` |
| `… is a 'web' client. Create a client of type 'Desktop app'` | You chose *Web application* in C6 | Make a new client of type **Desktop app**, download it, redo C7 |
| Browser says **Error 403: access_denied** | Your Gmail is not a test user | Do C4 with the exact address you sign in with |
| Browser says **Error 400: redirect_uri_mismatch** | The client is not a Desktop app | Same as the *web client* line |
| `The Google sign-in did not finish …` | The tab was closed, Cancel clicked, or 5 minutes passed | Run `connect` again and finish within 5 minutes |
| `No ZANYRA Mini account with the e-mail …` | Telegram is not linked for that account, or a typo in the e-mail | Dashboard → Telegram → Connect, then `connect` again |
| `Google refused to renew the permission … every 7 days` | The 7-day Testing rule, or you removed access in your Google account | Run `connect` again |
| `… does not exist, or this app may not open it` | The file was deleted, or it is a file the app did not create | Run `bootstrap`. Do not upload by hand: `drive.file` cannot see it |
| `The folder or CSV recorded earlier was deleted` | You deleted it in Drive | Restore it from the Drive **Bin**, or `bootstrap --recreate` and make a new schedule |
| `'…' is a Google Spreadsheet document, not a CSV file` | Someone opened the CSV and saved it as a Google Sheet | Put a real CSV back with `update --file …` |
| Run **failed** at *retrieve*: `has no column amount_ngn` | The file's columns changed | Fix the file, or the column names in **Change settings** |
| Run says **No data for this period** | No rows have a date in that period. The classroom file is all on 21 Nov 2026 | Use **Full dataset**, or **One chosen day** = 21 Nov 2026 |
| Scheduler line ⚠️ although the window is open | It stopped, or it cannot write its heartbeat file | Look at window 4 for an error; restart `.\start-scheduler.ps1` |
| Scheduler prints `Skipping account …: The connection … has ended` | The Telegram link's sign-in ended | Dashboard → Telegram → connect again |
| Telegram: **Not sent** in the history | Telegram refused (e.g. the bot was blocked) | Fix it (unblock / press Start in the bot), then **Retry sending**. The analysis is not redone |
| Telegram: **May have arrived** | The network dropped after sending | Look in Telegram first. Only if it is not there, click **Send again** |
| `the database is missing a migration` | Part B was not done | Do Part B |

### What is private, and where it lives

| File | Private? | In Git? |
|---|---|---|
| `backend\.secrets\google-oauth-client.json` | **Yes** | Never (ignored) |
| `backend\.secrets\google-token.json` | **Yes**: it is your Google permission | Never (ignored) |
| `backend\.secrets\google-connection.json` | No (owner id, folder/file ids) | Never (ignored, to keep it simple) |
| `backend\storage\zanyra.db` (Telegram link sessions) | **Yes** | Never (ignored) |
| `backend\storage\scheduler-heartbeat.json` | No (the scheduler's "I am alive" note) | Never (ignored) |

No token ever appears on the dashboard, in an API answer, in the PDF, or in the Telegram message.
