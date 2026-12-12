# Testing ZANYRA Mini's memory, step by step

**For:** Week 10, Class 2 students (and the teacher, the night before class).
**You need:** about 30 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`,
an internet connection (Supabase is online), a web browser (Edge or Chrome) that can open a **private window**,
and **two** accounts in your Supabase project (your teacher gives you these, or see Part 0).

Last week the dashboard forgot your results when you refreshed. Tonight you prove that it now **remembers**, and
that it remembers them **only for you**.

---

## The one idea to remember

> **Saved means: it comes back from the database after a refresh, a restart and a new sign-in, and nobody else
> can get it, even by asking directly.**

An empty list on someone else's screen is not proof. A **refused** request is.

---

## Part 0: Set up once (skip if your teacher did it)

1. In Supabase: **SQL Editor** → **New query** → paste all of
   `supabase\migrations\20261115120000_week10_application_memory.sql` → **Run**. Expect *"Success. No rows
   returned"*.
2. **Project Settings → API Keys**: copy the **Publishable key** (`sb_publishable_…`). **Project Settings → Data
   API**: copy the **Project URL**. ⚠️ Never copy a *secret* key or the *service_role* key.
3. Put them in `backend\.env` as `SUPABASE_URL=` and `SUPABASE_PUBLISHABLE_KEY=`, and in `frontend\.env.local`
   as `NEXT_PUBLIC_SUPABASE_URL=` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=`.
4. **Authentication → URL Configuration**: Site URL `http://localhost:3041`; add `http://localhost:3041/**` to
   Redirect URLs.
5. **Authentication → Users → Add user → Create new user**, tick **Auto Confirm User**. Make **Account A** and
   **Account B** (fictional e-mails are fine, e.g. `a.yourname@example.com`). Write down both passwords.

---

## Part 1: Start the two programs

**Window 1: the backend**

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\start-backend.ps1
```

Wait for `Application startup complete.`

**Window 2: the dashboard**

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\start-frontend.ps1
```

Wait for `✓ Ready`, then open **http://localhost:3041** (localhost, not 127.0.0.1).

**Expect:** you are sent to **Sign in**. The top bar shows only **Sign in**: no Projects, no History.

> *"Supabase is not set up for this dashboard yet."* means `frontend\.env.local` is missing a value. Fix it,
> then stop (**Ctrl + C**) and restart window 2.

---

## Part 2: Signed out means locked out

1. In the address bar, type **http://localhost:3041/history** and press Enter.

**Expect:** *"Sign in to see your projects."* with a **Sign in** button.

2. Open **http://127.0.0.1:8041/app/projects** in a new tab (that is the backend directly, with no sign-in).

**Expect:** `{"detail":"Sign in first. This route needs an 'Authorization: Bearer <token>' header."}`. The
backend refuses, not just the screen.

---

## Part 3: Sign in

1. Back on the dashboard, click **Sign in**. Type Account A's e-mail and a **wrong** password → **Sign in**.

**Expect:** ❌ *"Could not sign in. The e-mail or password is not correct."*

2. Type the right password → **Sign in**.

**Expect:** you land on **Projects**. Top right: **Signed in as** and your name (or e-mail), and a **Sign out**
button.

> *(Optional)* On the **Create account** tab, sign up with a real e-mail you can open. If your project asks for
> e-mail confirmation, you see *"Check your e-mail to finish creating the account."* and *"You are **not signed
> in yet**."* The app does not pretend.

---

## Part 4: Save a project

1. On **Projects**, click **Create project** with an empty name. **Expect:** ❌ *"Give the project a name."*
2. Name: `Fictional Clinic Payments`. Description: `Exploring payments in the classroom dataset.` →
   **Create project**.

**Expect:** ✅ *Saved "Fictional Clinic Payments"* with a long **project id**, and the project in **Your projects**.

3. Press **F5** (refresh).

**Expect:** the project is still listed. It was read back from the database, not remembered by the page.

---

## Part 5: Upload into the project

1. Click the project. **Expect:** its page with *"No datasets in this project yet."* and *"No analyses yet."*
2. Under **Upload a dataset to this project**, choose
   `D:\technologies\class technologies\zubeinsight_ai\sample_data\clinic_payments_demo.csv` → **Upload**.

**Expect:** ✅ *"Uploaded clinic_payments_demo.csv"*, *"Saved in project **Fictional Clinic Payments** as dataset
…. The file is stored privately in your account."*, then *"It found 8 rows and 4 columns: visit_id, visit_date,
service, amount_paid."*

---

## Part 6: Run a saved analysis

1. Click **Continue to the dashboard →**.

**Expect:** the banner *"Current dataset: clinic_payments_demo.csv in project Fictional Clinic Payments"* and
the info box *"The run is **saved** in project…"*.

2. Choose Amount **amount_paid**, Category **service**, Date **visit_date**, Currency **NGN**, Duplicates
   **Keep them**. Open **F12 → Network**, then click **Run analysis**.

**Expect:** *"Running the agents and saving the results…"*, then the address changes to
`http://localhost:3041/analyses/<a long id>`. Copy that address into your notes: it is **Analysis A**.

3. Check the page:

| What | Expected |
|---|---|
| Status badge | **Completed** |
| Small print | *"Opened from saved results. No agent was run to show this page."* |
| Included records | **8** |
| Total amount_paid | **₦60,000** |
| Average per record | **₦7,500** |
| Change 2026-09 → 2026-10 | **+₦10,000** (+40%) |
| Bar chart table | Glasses **₦30,000**, Consultation **₦23,000**, Refraction **₦7,000** |
| Line chart table | 2026-09 **₦25,000**, 2026-10 **₦35,000** |
| Under each chart | *"Notes from the backend"*: *"Saved as a PNG image with its exact values…"* |

4. In **Network**, click the `analyses` request → **Headers**. **Expect:** `Authorization: Bearer eyJ…`. That
   token is how the backend knows it is you.

---

## Part 7: Save a report

1. On the same page, scroll to **Reports for this analysis** → **Generate report (code wording only)**.

**Expect:** *"Preparing and storing your report…"*, then ✅ *"Your report is ready and saved."* and a report card
with the badge **Ready**.

2. Click **Download PDF (…)**. **Expect:** a PDF downloads; open it. Its Key Metrics say 8 records and 60,000.
3. *(Optional, needs internet credit)* **Insights → Explain these results** with AI ticked. **Expect:** the
   explanation and *"Saved with this analysis"*.

---

## Part 8: Refresh, restart, sign out: it comes back

1. Press **F5**. **Expect:** the same numbers, charts and report. Nothing asks you to run again.
2. In **window 1**, press **Ctrl + C**. Then start it again: `.\start-backend.ps1`.
3. Click **Sign out**. **Expect:** you are on **Sign in**, the top bar shows only **Sign in**, and no project
   names are visible anywhere.
4. Sign in as Account A again → **History**.

**Expect:** a table with **Project** *Fictional Clinic Payments*, **Dataset** *clinic_payments_demo.csv*,
**Started** in WAT (e.g. *15 Nov 2026, 20:15 WAT*), **Status** *Completed*, **Reports** *1*.

5. Click **Open analysis**. **Expect:** Analysis A, unchanged.
6. Click **Reports** in the top bar → **Download PDF**. **Expect:** the PDF downloads again. (Each click gets a
   brand-new one-minute link, so an old link never has to work.)

---

## Part 9: Account B cannot get Account A's work

1. Open a **private window** (Edge: Ctrl + Shift + N). Go to **http://localhost:3041** and sign in as **Account
   B**.

**Expect:** **Projects** says *"No projects yet."*, and **History** says *"No saved analyses yet."*

2. Paste **Analysis A**'s address (from Part 6) into the private window.

**Expect:** ❌ *"Could not open this analysis. This analysis does not exist in your account."*

3. Ask your teacher to show the live check's lines for Account B (or run it yourself in Part 11). They prove the
   refusals happen in the backend **and** in Supabase itself, not only on the screen.

---

## Part 10: Duplicates and failures

1. **Double click:** as Account A, open the dataset on the Dashboard and double-click **Run analysis** quickly.
   **Expect:** the button is disabled after the first click, and **History** gains exactly **one** new row.
2. **A deliberate rerun is new work:** run the same settings again on purpose. **Expect:** a second row in
   History with a different id. (Rerunning is a new exercise in the exercise book.)
3. **A question is not a result:** upload `sample_data\shop_sales_demo.csv` into the project. Choose `revenue`,
   `region`, `order_date`, `NGN`, leave Duplicates **Not decided yet**, Run.
   **Expect:** status **Needs a decision** and the backend's question about the duplicate row. History shows it as
   *Needs a decision*, not *Completed*.
4. **Backend down:** stop window 1 and click **Run analysis**. **Expect:** ❌ *"The analysis was not saved"* with
   *"Cannot reach the backend at http://127.0.0.1:8041…"*. Start it again.

---

## Part 11: The live check (teacher, or students with their own project)

With the backend running, in a third window:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\.venv\Scripts\python.exe backend\tests\supabase_live_check.py
```

Type Account A's and Account B's e-mail and password when asked (the password is hidden).

**Expect** 22 lines starting with `ok`, including:

```text
ok  signed-out request to the backend is refused (401)
ok  saved results: 8 records, NGN 60,000 total, NGN 7,500 average
ok  the same request_id twice gives ONE saved analysis
ok  A downloads the stored PDF through a fresh link
ok  B opening A's analysis URL is refused (404)
ok  B attaching an analysis to A's project is refused (404)
ok  B asking Supabase directly for A's analysis gets nothing (RLS)
ok  B inserting into A's project directly in Supabase is refused (403)
ok  B downloading A's PDF straight from storage is refused (400)
```

and finally **ALL 22 LIVE CHECKS PASSED**. (The status numbers in brackets can differ slightly; what matters is
that they are refusals, not 200.)

---

## Part 12: Look inside Supabase

1. **Table Editor → analyses**: find your row. Open `result_json` and find `"total": 60000`. Open
   `request_config` and find `"currency": "NGN"`.
2. **Table Editor → reports**: `status` **ready**, and `storage_path` starting with a long id. That id is
   **your user id** (compare with **Authentication → Users**).
3. **Storage → artifacts**: open that folder. The PDF and the chart PNGs are there. The bucket says **Private**.

---

## Checklist

- [ ] Signed out, the pages and the backend both refuse (Part 2)
- [ ] Wrong password gives a clear message; right password signs in (Part 3)
- [ ] The project survives a refresh (Part 4)
- [ ] The analysis shows 8 · ₦60,000 · ₦7,500 · +₦10,000 and three charts (Part 6)
- [ ] The report is **Ready** and the PDF opens (Part 7)
- [ ] Everything comes back after F5, a backend restart and a new sign-in (Part 8)
- [ ] Account B sees nothing and cannot open Analysis A (Part 9)
- [ ] A double click makes one row; a deliberate rerun makes a new one (Part 10)
- [ ] The live check ends with **ALL 22 LIVE CHECKS PASSED** (Part 11)

---

## If something goes wrong

| What you see | What to do |
|---|---|
| "Supabase is not set up for this dashboard yet." | Fill both `NEXT_PUBLIC_SUPABASE_…` values in `frontend\.env.local`, restart window 2 |
| "Supabase is not configured…" (503) | Fill `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `backend\.env`, restart window 1 |
| "This e-mail address is not confirmed yet." | Confirm the user: Supabase → Authentication → Users |
| "Too many attempts…" | Supabase's e-mail limit. Create the account in the Supabase dashboard with **Auto Confirm User** |
| Every page says "Your sign-in has expired or is not valid…" | `backend\.env` and `frontend\.env.local` point at different Supabase projects; sign out and in again |
| "…not allowed for this account" or "…not found" on every save | The migration was not run in this Supabase project. Run Part 0, step 1 (it is safe to run again) |
| "Cannot reach the backend…" | Start window 1; open the dashboard at **localhost**:3041 |
| A run stays "Running" | Wait. After 10 minutes it is shown as **Failed** with "Interrupted…"; check window 1 for errors |
