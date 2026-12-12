# Testing the ZANYRA Mini Dashboard, step by step

**For:** Week 9, Class 2 students (and the teacher, the night before class).
**You need:** about 25 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`,
Node.js 24, a web browser (Edge or Chrome), and an internet connection for the AI parts only.

Tonight you stop sending requests by hand in Swagger. The dashboard sends them for you, and your job is to prove
that what you see on the screen really came from the backend.

---

## The one idea to remember

> **The screen shows the backend's numbers. It never invents or recalculates them.**

₦60,000 on a card must be the same number as `"total": 60000.0` in the backend's answer. You will check that
yourself in Part 3.

---

## Part 0: Start the two programs

You need **two** PowerShell windows, and both stay open the whole time.

**Window 1: the backend (the kitchen)**

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\start-backend.ps1
```

Wait for `Application startup complete.`

> `Port 8041 is already in use` means a backend is already running. That's fine: use it.

**Window 2: the dashboard (the dining room)**

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\frontend"
npm run dev
```

Wait for `✓ Ready`. (First time on a new computer? Run `npm install` once before `npm run dev`. It takes a few
minutes.)

Now open **http://localhost:3041** in your browser. The first page takes up to 30 seconds to appear the first
time. That's Next.js preparing the page, not an error.

> ⚠️ Type **localhost**, not 127.0.0.1. The backend only talks to `http://localhost:3041`. On the other
> address the page never finishes loading. You will try it in Part 7.

---

## Part 1: The empty state

1. Click **Dashboard** in the top bar.

**Expect:** *"Upload a dataset to begin."* There are no numbers and no zeros, because there is nothing to show yet.

2. Click **Reports**. **Expect** the same message.

---

## Part 2: Upload a dataset

1. Click **Upload**.
2. Click **Upload** without choosing a file. **Expect:** ❌ *"Choose a file first."*
3. Click **Choose File** and pick `D:\technologies\class technologies\zubeinsight_ai\sample_data\clinic_payments_demo.csv`.

**Expect:** *"Selected: clinic_payments_demo.csv (300 B). Not uploaded yet."* Choosing a file is not uploading it.

4. Click **Upload**.

**Expect** a green box:

- ✅ *Uploaded clinic_payments_demo.csv*
- *The backend saved it as dataset `f69e9f2d-...`* (your code will be different)
- *8 rows and 4 columns: visit_id, visit_date, service, amount_paid*
- *Duplicate rows: 0. Empty cells: none.*

On the right, the file now appears under **Or open an earlier upload**.

---

## Part 3: Run the analysis and check the numbers

1. Click **Continue to the dashboard →**. Look at the address bar: it ends with `?dataset=` and your code. The
   box at the top says **Current dataset: clinic_payments_demo.csv**.
2. Press **F12** to open the developer tools, then click the **Network** tab. Keep it open.
3. Fill in **Analysis settings**:

   | Field | Choose |
   |---|---|
   | Amount column | `amount_paid (numbers)` |
   | Currency | type `NGN` |
   | Category column | `service` |
   | Date column | `visit_date` |

4. Click **Run analysis**. The button says *"Running analysis…"* for a moment.

**Expect four cards:**

| Card | Value |
|---|---|
| Included records | **8** |
| Total amount_paid | **₦60,000** |
| Average per record | **₦7,500** |
| Change 2026-09 → 2026-10 | **+₦10,000** (+40%) |

5. **Prove it came from the backend.** In the Network tab, click the row named **analytics**:
   - **Payload:** `dataset_id` is the same code as in Part 2.
   - **Response:** find `"total": 60000.0` and `"record_count": 8`.

   The card shows the same number, only formatted with ₦ and a comma.

---

## Part 4: The charts

Scroll down to **Charts**. There are three, each with a picture and a table:

| Chart | Expect in its table |
|---|---|
| Total amount_paid by service | Glasses ₦30,000 · Consultation ₦23,000 · Refraction ₦7,000 |
| Total amount_paid by month | 2026-09 ₦25,000 · 2026-10 ₦35,000 |
| Distribution of amount_paid | four ranges; the footnote says *8 records* |

1. Under the first chart, click **Open PNG**. A new tab opens with the address `http://127.0.0.1:8041/charts/.../png`.
   The picture comes from the **backend**.
2. Read the grey **Notes from the backend** box: *"Period totals cover only the supplied records…"*. Our file has
   only 4 days of each month, so these are not full monthly totals.

> The **Download interactive chart (HTML, 4.6 MB)** link downloads a file you can open from your Downloads
> folder. The dashboard never puts that HTML inside its own page.

---

## Part 5: Insights (optional, needs internet for AI)

1. Scroll to **Insights** and click **Explain these results** (leave **Use AI wording** ticked). Wait 10–20 seconds.

**Expect:** a headline like *"From 2026-09 to 2026-10 the total rose by 10,000 NGN (40%)…"*, a list of insights
with fact ids such as `[F1]`, and at the bottom how it was written (*"Written by the AI model and checked by code"*).

No internet? Untick **Use AI wording** and try again: *"Written by code from the checked facts."*

---

## Part 6: Make and download a report

1. Click **Make a PDF report of this analysis →**. You are now on **Reports**, with the same dataset.

**Expect:** *"No report yet. Generate a report for this analysis."*

2. Click **Generate report (code wording only)**. Wait 2–5 seconds.

**Expect:** ✅ *"Your report is ready."* and a card with the title, dataset, columns, *"Written by code (AI not
used)"*, a report id, and **Download PDF (157 KB)**.

3. Click **Download PDF** and open the file. Its **Key Metrics** table must say 8 records, 60,000 NGN and
   7,500 NGN, the same as your cards.
4. (Internet) Click **Generate report (AI wording, checked)**. It takes 10–20 seconds. A second card appears. Its
   wording is different, but the Key Metrics are the same.

---

## Part 7: Try to break it (this is the important part)

**A. Refresh.** On the Dashboard, press **F5**.
**Expect:** the dataset comes back (it is saved on the backend), but the cards are gone, with the message *"After a
refresh, run the analysis again."* The results were never saved. The dashboard tells you so instead of pretending.

**B. Switch datasets.** Go to **Upload** and upload `sample_data\shop_sales_demo.csv`, then **Continue to the
dashboard**.
**Expect:** the banner says **shop_sales_demo.csv**, and none of the clinic numbers are left on screen.

**C. A question instead of numbers.** Choose `revenue`, `region`, `order_date`, type `NGN`, and leave the yellow
duplicates box on **Not decided yet**. Click **Run analysis**.
**Expect:** ⚠️ *"The backend needs a decision… Fully identical duplicate rows found: 1."* No cards appear,
because the backend refuses to guess. Choose **Remove them** and run again. The first card says *"16 of 17 rows in
the file"*.

**D. Wrong file type.** On Upload, choose any `.txt` or `.docx` file and click Upload.
**Expect:** ❌ *"Only .csv and .xlsx files are supported."*

**E. Backend switched off.** In window 1 press **Ctrl + C**. On the Dashboard click **Run analysis**.
**Expect:** ❌ *"Cannot reach the backend at http://127.0.0.1:8041. Start it with .\start-backend.ps1…"*
Start the backend again (`.\start-backend.ps1`), and Run works again.

**F. The wrong address.** Open **http://127.0.0.1:3041/upload**.
**Expect:** the page stays on *"Loading earlier uploads…"*, and the buttons do nothing. F12 → **Console** shows red
errors. It's the same computer, but a different **origin**, and two things only accept `localhost`: the Next.js
development server, and the backend's CORS setting (`FRONTEND_ORIGIN=http://localhost:3041`). Go back to
**localhost**.

**G. Phone size.** Press F12, then the phone/tablet icon (Ctrl+Shift+M), and pick a phone. The dashboard stacks into
one column, with no sideways scrolling.

---

## Part 8: The automatic checks (optional)

In a third window:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\frontend"
npm test
npm run typecheck
```

**Expect:** `pass 6`, `fail 0`, and no type errors.

---

## Checklist: tick every box

- [ ] Empty state shown before any upload
- [ ] "Not uploaded yet" before clicking Upload; a dataset id after
- [ ] Cards: 8 · ₦60,000 · ₦7,500 · +₦10,000 (+40%)
- [ ] The Network → Response shows the same numbers
- [ ] Three charts load, and the tables match Part 4
- [ ] A PDF downloads, opens, and matches the cards
- [ ] Refresh keeps the dataset but asks you to re-run
- [ ] Switching datasets clears the old numbers
- [ ] The duplicate question appears, and then results after you answer it
- [ ] Each failure (wrong file, backend off, wrong address) gives a message that tells you what to do

**Stop everything:** press Ctrl + C in both windows.
