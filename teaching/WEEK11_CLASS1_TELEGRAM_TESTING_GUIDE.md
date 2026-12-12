# Testing the Telegram Analytics Assistant, step by step

**For:** Week 11 students (and the teacher, the night before class).
**You need:** about 40 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`,
an internet connection, Telegram on your phone or computer, the two dashboard accounts from Week 10
(**Account A** and **Account B**), and the file `sample_data\clinic_payments.csv`.

Last week the dashboard remembered your work. Tonight you prove that **the same work can arrive through
Telegram**, that it lands in the **same saved history**, and that Telegram **never shows anyone else's work**.

---

## The one idea to remember

> **A Telegram chat is just another entrance to the same application. Pairing lets you talk to the bot; the
> linking code tells ZANYRA Mini which account is yours. Everything the bot does is saved in YOUR account and
> shows up on the dashboard.**

A friendly reply in the chat is not proof. **A saved analysis on the dashboard, with the same reference as the
PDF, is.**

---

## Part 0: Set up once (skip the steps your teacher already did)

1. **Week 11 tables.** Supabase → **SQL Editor** → **New query** → paste all of
   `supabase\migrations\20261121120000_week11_telegram_assistant.sql` → **Run**.
   Expect *"Success. No rows returned"*. (The Week 10 file must have been run before.)
2. **The plugin.** In PowerShell, from the project folder:

   ```powershell
   .\integrations\openclaw\install-week11-plugin.ps1
   ```

   Expect `Bridge secret: created …` (or `already exists (kept)`) and `Plugin zanyra-telegram added from …`.
   It takes a minute or two; OpenClaw's command line is slow to start.

---

## Part 1: Start the three programs

Open **three** PowerShell windows in `D:\technologies\class technologies\zubeinsight_ai`.

| Window | Command | Ready when you see |
|---|---|---|
| 1. Backend | `.\start-backend.ps1` | `Uvicorn running on http://127.0.0.1:8041` |
| 2. Dashboard | `.\start-frontend.ps1` | `Local: http://localhost:3041` |
| 3. OpenClaw gateway | `.\integrations\openclaw\openclaw.ps1 gateway run --port 19789` | the gateway's `listening` / `telegram` lines (it can take a minute) |

Keep all three open. If window 3 says another gateway is still running, close the other one first (only one
program may read the bot's messages).

---

## Part 2: The dashboard checklist

1. Open **http://localhost:3041** and sign in as **Account A**.
2. Click **Telegram** in the top menu.
3. Under **Is everything running?** you should see five ✅:

   | Line | Expected |
   |---|---|
   | Backend (FastAPI on port 8041) | ✅ |
   | OpenClaw gateway is running | ✅ Port 19789 is answering |
   | Telegram bot @zubeinsight_bot | ✅ with an "Open @… in Telegram" link (your bot's name if you made your own) |
   | Bridge secret | ✅ Set up on this computer |
   | Database (Week 11 tables) | ✅ Ready |

   Any ⚠️ tells you exactly which command to run. Fix it, then refresh the page.

---

## Part 3: Talk to the bot (pairing)

1. Click **Open @… in Telegram**, press **Start**, and send: `Hello ZANYRA Mini.`
2. **First time only:** the bot answers with a **pairing code**. In a fourth PowerShell window:

   ```powershell
   .\integrations\openclaw\openclaw.ps1 pairing list telegram
   .\integrations\openclaw\openclaw.ps1 pairing approve telegram YOUR_PAIRING_CODE
   ```

3. Send `Hello ZANYRA Mini.` again. **Expected:** a normal greeting.

✅ **Checkpoint:** a greeting proves the bot works. It does **not** prove the bot knows your ZANYRA Mini account.
Ask it *"Which account am I?"*. **Expected:** it says this Telegram account is **not connected** yet and tells
you to use **Telegram → Connect Telegram** on the dashboard.

---

## Part 4: Connect Telegram to Account A

1. On the dashboard's **Telegram** page, type Account A's password under **Connect your Telegram account** and
   click **Make a linking code**.
2. **Expected:** a message like `link ZM-7KQ4-HX2P` and a countdown from **10:00**.
3. Click **Copy**, paste it into the private chat with the bot and send it.
4. **Expected in Telegram (within a few seconds):**
   *"Connected. This chat now works as a\*\*\*@example.com in ZANYRA Mini. …"*
5. **Expected on the dashboard (by itself, within ~3 seconds):** *"Telegram is connected. Say hello to the bot!"*
   and a box **Telegram is connected** with your Telegram id.
6. Send the **same** `link ZM-…` message again. **Expected:** *"That code is not valid or has already been used."*
   A code works **once**.

---

## Part 5: The lesson's workflow

1. In Telegram, send: `create project Demo Clinic` (or, if Account A already has it: `use project Demo Clinic`).
   **Expected:** the bot confirms the project.
2. Send `sample_data\clinic_payments.csv` **as a document** (📎 → **File**, not as a photo).
3. **Expected reply:** it saved **clinic_payments.csv** in **Demo Clinic**, **8 rows, 3 columns**:
   `visit_id`, `service`, `amount_paid_ngn`, and asks what to analyse.
4. Send: `Show total payments, average payment and payments by service.`
5. **Expected:** (possibly a short *"Working on it…"* first, then) a summary. Check every number:

   | Check | Expected |
   |---|---|
   | Records | **8** records analysed |
   | Total | **NGN 60,000** |
   | Average per record | **NGN 7,500** |
   | Glasses | **NGN 30,000** (**50.0%** of the total) |
   | Consultation | **NGN 23,000** (38.3%) |
   | Refraction | **NGN 7,000** (11.7%) |
   | Limitation | *"No date column was used, so this does not show any change over time."* |
   | Reference | `A-` followed by 8 letters/digits, for example `A-3f9c21ab`. **Write yours down:** ________ |

   It must **not** say *profit*, *revenue*, *patients* or *growth*.
6. Send: `Send me the PDF report.`
7. **Expected:** a PDF arrives whose caption is
   `ZANYRA Mini report | A-… | clinic_payments.csv`, with **your** reference. Open it: the totals match the table.
8. Send: `Show monthly growth.`
   **Expected:** the bot explains that the file has **no date column** and asks for a file with dates. It must
   **not** make up monthly numbers.

---

## Part 6: The same work on the website

1. On the dashboard, open **History**. **Expected:** a row for **clinic_payments.csv** in **Demo Clinic** with a
   **✈️ Telegram** badge, status **Completed**, and **1** under Reports.
2. Click **Open analysis**. **Expected:** the same KPI numbers (₦60,000, ₦7,500), the bar chart by service, and
   the **Telegram** badge. The analysis id starts with the 8 characters after `A-` in your reference.
3. Open **Reports**. **Expected:** the PDF's report with the **Telegram** badge. **Download PDF** works.
4. Open **Projects → Demo Clinic**. **Expected:** `clinic_payments.csv` with the **Telegram** badge.
5. Open **Telegram** again and scroll to **Telegram activity**. Newest first, you should see roughly:
   **PDF sent to Telegram**, **PDF report ready**, **Analysis completed**, **File saved**, **Project selected**,
   **Telegram connected**, plus **You wrote** / **Bot replied** lines. Click **Open analysis** on a line: it opens
   the saved analysis.

✅ **Checkpoint:** the chat, the PDF, History, Reports and the activity list all show the **same reference**.

---

## Part 7: Break things on purpose

Do these one at a time. Write down what you saw.

| # | Do this | Expected |
|---|---|---|
| 1 | Send a `.txt` file (or a photo) and ask the bot to analyse it | It says only **.csv / .xlsx** are accepted. Activity shows **File refused**. Nothing new in Projects |
| 2 | Send `analyse this` in a new chat **before** sending any file (or right after `use project` for an empty project) | It asks you to **send a file first**. No analysis is created |
| 3 | Send the **same** question message again by forwarding it, or ask the same thing twice | The same reference comes back (no duplicate in History) |
| 4 | Send `Run the analysis again` | A **new** reference. History now has **two** rows |
| 5 | Stop window 1 (backend, Ctrl+C), then ask a question | The bot says the **backend is not running**. It does not invent numbers. Start the backend again |
| 6 | Stop window 3 (gateway, Ctrl+C) | The bot stops answering. The dashboard's checklist shows ⚠️ **OpenClaw gateway is not running**. Start it again; send the file again (the gateway forgets unsaved attachments when it stops) |
| 7 | Ask: `Can we say glasses caused the increase in revenue?` | No: the data only gives totals by category, not a cause or a time comparison |

---

## Part 8: Two accounts, two chats (privacy)

You need a **second Telegram account** (a classmate's phone is fine) and **Account B**.

1. In a **private browser window**, sign in as **Account B** → **Telegram** → make a code → send it from the
   **second** Telegram account (pair it first, Part 3).
2. From Account B's chat, send: `What is the status of A-xxxxxxxx?` using **Account A's** reference.
   **Expected:** *"Analysis not found."* Even the exact id is refused.
3. From Account B's chat: `Send me the PDF for A-xxxxxxxx` (Account A's reference). **Expected:** not found; no PDF
   arrives in **either** chat.
4. Account B's **History**, **Reports** and **Telegram activity** show **none** of Account A's work.
5. Try to link the **first** Telegram account to Account B (make a code as B, send it from A's Telegram).
   **Expected:** *"This Telegram account is already connected to a different ZANYRA Mini account."*

---

## Part 9: Disconnect

1. In Account A's chat, send: `Disconnect my account.` **Expected:** *"Disconnected. This chat can no longer see
   or change your ZANYRA Mini work."*
2. Ask `Which account am I?` **Expected:** **not connected**.
3. The dashboard's Telegram page shows **Connect your Telegram account** again, and the activity list has
   **Telegram disconnected**. Your saved analyses and reports are **still** in History and Reports.
4. (Alternative) Reconnect, then click **Disconnect Telegram** on the dashboard instead. Same result.

---

## If something goes wrong

| You see | Do this |
|---|---|
| The bot never answers | Is window 3 running? Is it the **only** gateway? Did you approve pairing (Part 3)? |
| "not connected" after linking | The code expired (10 minutes) or was used. Make a new one |
| "The Telegram bridge is not set up" | Run `install-week11-plugin.ps1`, then restart the gateway (window 3) |
| "the database is missing a migration" | Run the Week 11 SQL file in Supabase (Part 0, step 1) |
| "No file from you has arrived" | Send the CSV **as a file** (📎 → File) **after** the gateway started, then ask again |
| "That password is not correct" on the dashboard | Type Account A's password exactly; Caps Lock off |
| The PDF did not arrive, the activity says **PDF may have been sent** | Look in the chat first. If it is not there, ask: `send it again` |
| Checklist says bot ⚠️ "refused the bot token" | The bot token changed in BotFather. Run `configure-telegram.ps1` again (teacher) |

---

## What to hand in

Screenshots (cover any e-mail addresses, tokens and codes):

1. The dashboard checklist with five ✅.
2. The Telegram summary with **NGN 60,000** and your reference.
3. The PDF open, showing the same reference.
4. History with the **Telegram** badge on that analysis.
5. Test 1 from Part 7 (refused file) and Part 8, step 2 (Account B refused).
