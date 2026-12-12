# Testing the daily automation, step by step

**For:** Week 12 students (and the teacher, the night before class).
**You need:** about 45 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`,
an internet connection, Telegram, your dashboard account (**Account A**, already connected to Telegram in
Week 11), a Google account, and the files `sample_data\clinic_daily_visits.csv` and
`sample_data\clinic_daily_visits_updated.csv`.

Last week the bot worked when **you** asked. Tonight you prove the application can do the same work **by itself,
on time**, with **fresh** data, and that it keeps an honest register of everything it did.

---

## The one idea to remember

> **The clock only decides WHEN. The work is the same saved workflow as the website and the chat. A reliable
> assistant remembers what it already did, so it never does the same 9 AM report twice and never forgets a
> failed one.**

---

## Part 0: Set up once

Follow **[`WEEK12_SETUP_GUIDE.md`](WEEK12_SETUP_GUIDE.md)** Parts A to E (packages, Supabase table, Google Cloud,
connect, bootstrap). At the end, this must work:

```powershell
.\google-drive.ps1 check
```

| Expected line | |
|---|---|
| `Downloaded clinic_daily_visits.csv through the Drive API (the file is NOT public).` | ✅ |
| `Rows: 8   Columns: visit_id, visit_date, service, amount_ngn` | ✅ |

---

## Part 1: Start the programs

Open PowerShell windows in the project folder:

| Window | Command | Ready when you see |
|---|---|---|
| 1. Backend | `.\start-backend.ps1` | `Application startup complete.` |
| 2. Dashboard | `.\start-frontend.ps1` | `Local: http://localhost:3041` |
| 3. Gateway (for chatting; optional tonight) | `.\integrations\openclaw\openclaw.ps1 gateway run --port 19789` | its `telegram` lines |

**Do not start the scheduler yet.** We first prove the work by hand.

---

## Part 2: The checklist

1. Open **http://localhost:3041**, sign in as **Account A**, click **Automation**.
2. Under **Is everything ready?**:

   | Line | Expected now |
   |---|---|
   | Telegram connected | ✅ *Reports go to your own chat (@…)* |
   | Google client file on this computer | ✅ |
   | Google Drive connected | ✅ *Connected as y\*\*\*@… with the drive.file permission only* |
   | Dataset file in Google Drive | ✅ clinic_daily_visits.csv + **Open in Drive** |
   | Scheduler (the alarm clock) | ⚠️ *is not running* (correct for now) |
   | Database (Week 12 tables) | ✅ Ready |

3. Click **Open in Drive**. The CSV opens in Google Drive. *This is the document our application collects.*

---

## Part 3: Make the schedule and run it by hand

1. In **Make a schedule** check the boxes (they are pre-filled):

   | Box | Value |
   |---|---|
   | Name | Demo Clinic Daily Analytics |
   | Project | your **Demo Clinic** project |
   | Time of day | 09:00 |
   | Time zone | Africa/Lagos |
   | Which rows to analyse | Full dataset (every row in the file) |
   | Value / Category / Date / Currency | amount_ngn / service / visit_date / NGN |
   | Turn the daily run on now | **unticked** |

2. Click **Save the schedule**. The card says **Paused** and *Next run: none (paused)*.
3. Click **Run now**. Watch: ✅ Fetch from Google Drive → ✅ Analyse → ✅ Make the PDF → ✅ Send to Telegram, then
   **Run now R-xxxxxxxx: ✅ Succeeded**.
4. In **Run history** the new line shows:

   | What | Expected |
   |---|---|
   | Status | ✅ Succeeded |
   | Kind | Run now: 28 Nov 2026, 20:… WAT |
   | Period | Full dataset (every row in the file) · 8 of 8 rows |
   | Numbers | 8 records · total NGN 60,000 · average NGN 7,500 · Glasses NGN 30,000, Consultation NGN 23,000, Refraction NGN 7,000 |
   | Telegram | Sent to Telegram |

5. In **Telegram** you receive **one message**, then **one PDF**:

   | In the message | Expected |
   |---|---|
   | First line | `ZANYRA Mini automation \| Demo Clinic Daily Analytics` |
   | Run | `Run R-… (started with Run now)` (same R- as the history) |
   | Period | `Period: Full dataset (every row in the file) \| Time zone: Africa/Lagos` |
   | Source | `Source: clinic_daily_visits.csv (Google Drive, last changed …)` |
   | Totals | `8 records analysed (8 of 8 rows in the file).` `Total amount_ngn: NGN 60,000.` `Average amount_ngn per record: NGN 7,500.` |
   | By service | `Glasses NGN 30,000 (50.0% of the total); Consultation NGN 23,000 (38.3% of the total); Refraction NGN 7,000 (11.7% of the total).` |
   | By month | `By month (visit_date): 2026-11 NGN 60,000.` and two `Note:` lines saying only one period is present, so nothing is compared |
   | Last line | `Reference: A-…. Saved on the dashboard: http://localhost:3041/analyses/…` then `The PDF report follows.` |
   | PDF caption | `ZANYRA Mini report \| A-… \| clinic_daily_visits.csv` (the same A- reference) |

6. Click **Open analysis**. The same numbers, with a **⏰ Automation** badge. Open **History** and **Reports**:
   the same run and PDF, also marked ⏰ Automation.

---

## Part 4: Prove it reads FRESH data

1. Replace the contents of the **same** Drive file (the last Glasses payment becomes 20,000):

   ```powershell
   .\google-drive.ps1 update --file sample_data\clinic_daily_visits_updated.csv
   ```

   Expected: `Same file id as before: 1…` (the same id that `check` used).
2. **Run now** again.

   | Metric | Expected now |
   |---|---|
   | Records | 8 |
   | Total | **NGN 65,000** |
   | Average | **NGN 8,125** |
   | Glasses | **NGN 35,000** |
   | Consultation / Refraction | NGN 23,000 / NGN 7,000 (unchanged) |

   If it still says 60,000, the app used an old copy. That would be a bug: tell your teacher.
3. Put the original back:

   ```powershell
   .\google-drive.ps1 update --file sample_data\clinic_daily_visits.csv
   ```

---

## Part 5: Let the clock start it (no clicking!)

1. Open a **new** PowerShell window (window 4):

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\start-scheduler.ps1
   ```

   Expected: `ZANYRA Mini scheduler started … Checking every 30 seconds.` and
   `Working for 1 account(s) linked to Telegram on this computer.`
2. Refresh the Automation page: **Scheduler** is now ✅ *Last checked … seconds ago*.
3. **Change settings** → click **In 4 minutes (for testing)** → **Save changes**.
4. Click **Turn the daily run on**. Expected: **On: runs every day**, *Next run: Sat 28 Nov 2026, HH:MM (Africa/Lagos)*.
5. **Wait. Do not click Run now.** Within 30 seconds after that minute:
   - window 4 prints `Due: 'Demo Clinic Daily Analytics' (…)` and `Run R-…: succeeded (delivery: sent)`;
   - the history shows a new line **Scheduled: Sat 28 Nov 2026, HH:MM (Africa/Lagos)**;
   - Telegram receives a message that says `(planned for Sat 28 Nov 2026, HH:MM (Africa/Lagos))` + the PDF;
   - *Next run* moved to **tomorrow** at the same time.
6. Set the real time: **Change settings** → `09:00` → **Save changes**. Next run: **Sun 29 Nov 2026, 09:00 (Africa/Lagos)**.

**Checkpoint:** the scheduled run started without a click. ⏰✅

---

## Part 6: WHEN to run vs WHICH rows

The classroom file's 8 records are all dated **21 November 2026**.

1. **Change settings** → *Which rows to analyse* = **One chosen day** → day **21/11/2026** → **Save changes** →
   **Run now**.
   Expected: Succeeded, *Chosen day: Sat 21 Nov 2026 · 8 of 8 rows*, total NGN 60,000.
   The dataset saved for it is called `clinic_daily_visits_2026-11-21.csv`.
2. Change the day to **22/11/2026** → **Run now**.
   Expected: **📭 No data for this period**, *0 of 8 rows*, and in Telegram:
   *"No matching records were found for the selected reporting period."* **No PDF**, and no new analysis.
   The message does **not** say "NGN 0". Missing records are not the same as zero revenue.
3. Change it to **Previous local calendar day** → **Run now**. Run today (28 Nov), it analyses **27 Nov, 00:00 to
   28 Nov, 00:00 Lagos time** → also **No data** with this file. That is correct; a real clinic file would have
   yesterday's rows.
4. Set it back to **Full dataset** → **Save changes**.

---

## Part 7: Failures (each must be clear and honest)

| # | Do this | Expected |
|---|---|---|
| 1 | Click **Pause**. Wait past the next planned minute (set one 4 minutes ahead first) | No new line in the history. *Next run: none (paused)* |
| 2 | In window 4 press **Ctrl + C**, then start `.\start-scheduler.ps1` again | The schedule and its next run are still there (the database remembers) |
| 3 | Start a **second** scheduler in window 5 and schedule a run 4 minutes ahead | **One** new scheduled run, **one** message. Close window 5 afterwards |
| 4 | Upload a bad file: make `bad.csv` with only `a,b` and `1,2`, then `.\google-drive.ps1 update --file bad.csv` → **Run now** | ❌ Failed at *retrieve*: *has no column amount_ngn, service, visit_date. Its columns are: a, b.* Telegram gets a *FAILED* notice. Restore the fixture afterwards |
| 5 | In Telegram, **block** the bot → **Run now** | ✅ Succeeded (the report is saved), **Telegram: Not sent** with the reason |
| 6 | Unblock the bot (open it, press **Start**) → click **Retry sending** on that run | **Sent to Telegram**. The history still has **one** analysis for that run, and the summary is not sent twice |
| 7 | Sign in as **Account B** → Automation | B sees **no** schedules and no runs of A, and cannot use A's Google connection (*not connected for your account*) |
| 8 | Close the scheduler, set a run 2 minutes ahead, wait **more than 60 minutes**, start the scheduler | The missed run appears as **⏭️ Skipped (missed)**; nothing is sent late |
| 9 | (After 7 days, or after removing access at https://myaccount.google.com/permissions) **Run now** | ❌ Failed: *Google refused to renew the permission … Run: .\google-drive.ps1 connect …*. The checklist shows ⚠️ |

---

## Part 8: Show your evidence

Hand in screenshots (hide e-mails, tokens and file ids) of:

1. `.\google-drive.ps1 check` with 8 rows.
2. The Automation page with six ✅.
3. A **Run now** line with NGN 60,000 and the Telegram message + PDF.
4. The **NGN 65,000** run after `update`.
5. A **Scheduled:** line that you did not click, and window 4's `Due:` line.
6. One failure from Part 7, and how it was recovered.

**Remember:** a friendly message is not proof. The run history, the saved analysis with the ⏰ badge, and the PDF
with the matching reference are.
