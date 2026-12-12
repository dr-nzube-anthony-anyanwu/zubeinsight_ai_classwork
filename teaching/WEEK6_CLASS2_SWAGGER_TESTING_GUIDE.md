# Testing the Visualization Agent in Swagger UI, step by step

**For:** Week 6, Class 2 students (and the teacher, the night before class).
**You need:** about 30 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`, and a web browser.

Swagger UI is the page at `/docs`. It lets you send requests to our backend by clicking buttons, with no
code. Follow every step in order. Don't skip Part 1: the charts need a `dataset_id`, and only an upload
gives you one.

---

## The one rule that causes most errors

> **Each chart type takes only its own fields.**

| Chart | Fields you send | Fields you must **not** send |
|---|---|---|
| `bar` | `category_column` | `date_column`, `bin_edges` |
| `line` | `date_column` (and `time_grain`) | `category_column`, `bin_edges` |
| `histogram` | `bin_edges` (optional) | `category_column`, `date_column` |

When you click **Try it out**, Swagger fills the box with **every field the endpoint can take**, all set to
`"string"` or `0`. No chart accepts all of them together, so if you press **Execute** without changing
anything, you get this:

```json
"msg": "Value error, date_column does not apply to a bar chart. Delete the \"date_column\" line from the request."
```

**That's the agent protecting you, not a crash.** A bar chart has no use for a date column. If the agent
quietly ignored it, you might believe the chart used it. So it refuses and tells you which line to delete.

**The easy fix:** don't type the request yourself. Use the **Examples** dropdown (Part 3, step 4).
It has correct requests ready.

---

## Part 0: Start the backend

1. Open **PowerShell** (press the Windows key, type `PowerShell`, press Enter).
2. Copy these two lines, paste them in, and press Enter:
   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8041 --reload
   ```
3. Wait until you see `Application startup complete.`
4. **Leave this window open.** If you close it, the backend stops. You stop it later with **Ctrl+C**.

> If you see `[Errno 10048] ... only one usage of each socket address`, a backend is already running.
> That's fine: skip to Part 1. If you need to stop the old one, see Troubleshooting at the end.

---

## Part 1: Open Swagger and upload the demo file

1. In your browser, go to **http://127.0.0.1:8041/docs**.
   *If the page was already open, press **F5** to refresh it, so you get the newest version.*
2. Find the green **POST** row named **`/upload`**. Click it to open it.
3. Click **Try it out** (on the right).
4. Next to `file`, click **Choose File**. Go to `D:\technologies\class technologies\zubeinsight_ai\sample_data\` and pick
   **`clinic_payments_demo.csv`**.
5. Click the big blue **Execute** button.
6. Scroll down to **Server response**. You should see **Code 200** and a body that starts like this:
   ```json
   {
     "dataset_id": "049f195d-c54d-4a3b-92ef-1ee52972f931",
     "filename": "clinic_payments_demo.csv",
     ...
   ```
7. **Copy your `dataset_id`**: the long code between the quotes, *without* the quotes. Paste it into
   Notepad so you don't lose it. Yours will be different from the one above. Every upload gets a new one.

✅ **Check:** the `profile` says `"rows": 8`.

---

## Part 2 (optional warm-up): see the numbers the charts will draw

The Visualization Agent asks the Analytics Agent for its numbers. Seeing those numbers first makes the charts
easy to check.

1. Open **POST `/agents/analytics`** → **Try it out**.
2. Above the request box, find the **Examples** dropdown and choose **"Overview of clinic_payments_demo.csv"**.
3. In the box, replace `paste-the-dataset_id-from-POST-/upload-here` with **your** `dataset_id`.
   Keep the quotes.
4. Click **Execute**. Look in `result`:
   - `category_totals`: Glasses **30000**, Consultation **23000**, Refraction **7000**
   - `period_totals`: 2026-09 **25000**, 2026-10 **35000**

Remember these. The charts must show exactly these numbers.

---

## Part 3: Make a bar chart

1. Find **POST `/agents/visualization`** and click it.
2. Click **Try it out**.
3. You'll see the box full of `"string"` values (like in the screenshot). **Don't use that.**
4. Just above the box, click the **Examples** dropdown and choose **"Bar chart: total by service"**.
   The box changes to:
   ```json
   {
     "task_id": "chart_bar_001",
     "dataset_id": "paste-the-dataset_id-from-POST-/upload-here",
     "chart_type": "bar",
     "value_column": "amount_paid",
     "category_column": "service",
     "currency": "NGN"
   }
   ```
5. Click inside the box. Replace **only** `paste-the-dataset_id-from-POST-/upload-here` with your
   `dataset_id`. Keep the quotes around it.
6. Click **Execute**.
7. Scroll to **Server response**. Check:
   - **Code 200**
   - `"status": "completed"`
   - `"selection_mode": "explicit"`. The request named the chart; no AI chose it.
   - In `chart_data`: `"labels": ["Glasses", "Consultation", "Refraction"]` and
     `"values": [30000.0, 23000.0, 7000.0]`. (The `.0` just means "a number". 30000.0 is 30,000.)
8. Find `artifacts` near the bottom of `result`. There are two, each with a `download_url`:
   ```json
   "download_url": "/charts/472de69f-2938-430c-baf2-5c8c398fa22b/html"
   "download_url": "/charts/472de69f-2938-430c-baf2-5c8c398fa22b/png"
   ```
   The long code in the middle is the **`chart_id`**. Copy it into Notepad.

### Look at the chart

9. **PNG (a picture):** open a **new browser tab** and type `http://127.0.0.1:8041` followed by the PNG
   `download_url`, for example:
   `http://127.0.0.1:8041/charts/472de69f-2938-430c-baf2-5c8c398fa22b/png`
   The bar chart appears in the browser.
10. **HTML (interactive):** do the same with the `.../html` URL. This time the browser **downloads a file**.
    It does not open it, on purpose. Open your **Downloads** folder and double-click the
    `zanyra-chart-....html` file. Move your mouse over the bars to see the values.
    *Tip: turn off Wi-Fi and open it again. It still works, because the chart's code is inside the file.*

✅ **Check both files:**
- [ ] Three bars: Glasses (longest), Consultation, Refraction (shortest)
- [ ] The bottom axis starts at **0** and has commas (`5,000`, `10,000`)
- [ ] The axis title says **Total amount_paid (NGN)**
- [ ] Both files show the **same** values
- [ ] The small grey text at the bottom names the file and says **8 records**

---

## Part 4: Make a line chart

1. Still in **POST `/agents/visualization`**, open the **Examples** dropdown again and choose
   **"Line chart: total by month"**.
2. Paste your `dataset_id` again, because choosing an example resets the box.
3. **Execute.**
4. Check: Code **200**, `"labels": ["2026-09", "2026-10"]`, `"values": [25000.0, 35000.0]`.
5. Read `warnings`. There are two, and they are correct:
   - The months only cover **1–4 September** and **1–4 October**, so these are not full-month totals.
   - A change between two periods is **not a trend** and does not show a cause.
6. Open the PNG and HTML exactly as in Part 3, steps 9–10.

✅ **Check:** September is on the **left**, October on the **right**. Both points have a dot and a number
label (25,000 and 35,000). The value axis starts at **0**.

---

## Part 5: Make a histogram

1. Choose **"Histogram: spread of individual payments"** from **Examples**. Paste your `dataset_id`.
   **Execute.**
2. Check: Code **200**, and in `chart_data`:
   - `"bin_edges": [0, 5000, 10000, 15000, 20000]`
   - `"values": [2, 4, 1, 1]`. These are **counts of visits**, not amounts. They add up to **8**.
   - `"labels"`: `"0 to under 5,000"`, `"5,000 to under 10,000"`, `"10,000 to under 15,000"`,
     `"15,000 to 20,000 (inclusive)"`
3. Open the PNG and HTML.

✅ **Check:**
- [ ] Four touching bars with heights **2, 4, 1, 1**
- [ ] The bottom axis is **amount_paid (NGN)** and the side axis is **Number of records**
- [ ] The grey note explains that each interval includes its lower edge, and the last one includes both

> **Why 4 in the second bar?** The payments 5000, 5000, 6000 and 7000 are all "5,000 to under 10,000".
> A payment of exactly 5,000 goes in the **second** bar, because each bar includes its lower edge.

> **Warning sign:** if you ever see a histogram with **three** bars of 1, it was wrongly drawn from the three
> service totals instead of the eight payments. Ours never does that.

### Let the agent choose the bins

4. Choose **"Histogram: let the agent choose the bins"** (it has no `bin_edges` line). Paste your `dataset_id`.
   **Execute.**
5. Check: `"bin_edges"` now runs from **3000** to **18000**. `definitions.bin_source` says
   **"automatic (Sturges rule)"**, and the counts still add up to **8**.

---

## Part 6: Download a chart from inside Swagger (another way)

1. Open the blue **GET `/charts/{chart_id}/{file_format}`** row → **Try it out**.
2. Paste a `chart_id` (just the long code, no slashes).
3. Choose `png` in `file_format` → **Execute**. Swagger shows the picture in the response.
4. Choose `html` → **Execute**. Swagger gives a **Download file** link.

---

## Part 7: Test that mistakes are handled properly

A good agent must also say "no" clearly. For each test: start from the **Bar chart** example (or the one
named), paste your `dataset_id`, make the **one change** shown, then **Execute**.

> Two kinds of "no":
> - **422**: the *request* is wrong (bad field, typo, rule broken). Nothing ran.
> - **200 with `"status": "needs_clarification"`**: the request was fine, but the *data* can't support
>   it. The agent asks a question in `questions`, `result` is `null`, and **no chart files are saved**.

| # | Start from | Change this | Expect |
|---|---|---|---|
| 1 | Bar | Press **Execute** on Swagger's own `"string"` box (no example) | **422** · `date_column does not apply to a bar chart. Delete the "date_column" line...` |
| 2 | Bar | `"value_column": "revenue"` | **200**, `needs_clarification` · `Column 'revenue' is not in this dataset. Available columns: visit_id, visit_date, service, amount_paid.` |
| 3 | Bar | change the **last character** of your `dataset_id` to a different digit (0–9) | **404** · `Dataset not found.` (a real-looking ID that was never uploaded) |
| 4 | Bar | `"dataset_id": "hello"` | **422** · `Input should be a valid UUID` |
| 5 | Histogram | `"value_column": "service"` | **200**, `needs_clarification` · `Values in 'service' that are not plain numbers: 8, for example 'Consultation'...` |
| 6 | Histogram | `"bin_edges": [0, 5000, 15000]` | **200**, `needs_clarification` · `Values outside the bin edges 0 to 15,000: 1. Widen the edges; a histogram never drops values silently.` (the 18,000 payment doesn't fit) |
| 7 | Histogram | `"bin_edges": [0, 0]` | **422** · `bin_edges must be strictly increasing.` |
| 8 | Bar | `"chart_type": "pie"` | **422** · `Input should be 'bar', 'line' or 'histogram'` |
| 9 | Bar | delete the `"category_column"` line | **422** · `A bar chart needs category_column. Add a "category_column" line...` |
| 10 | Line | add `"category_column": "service",` | **422** · `category_column does not apply to a line chart...` |
| 11 | Bar | add `"aggregation": "mean",` | **422** · `Extra inputs are not permitted`. The agent can only add up (sum). It refuses instead of pretending to average |
| 12 | Line | `"time_grain": "week"` | **422** · only `month` exists today |
| 13 | Bar | delete the `"currency"` line | **200**, completed · axis says `Total amount_paid` with **no** `(NGN)`, plus a warning `No currency was supplied...`. The agent never guesses the currency |
| 14 | Bar | nothing: just **Execute twice** | Both **200** with **different** `chart_id`s. The first chart's link still works, so nothing was overwritten |
| 15 | GET `/charts/...` | `chart_id`: `abc` | **422** · it must be a real ID |
| 16 | GET `/charts/...` | a real-looking but made-up ID, such as `00000000-0000-4000-8000-000000000000` | **404** · `Chart not found.` |

### Bonus: a file with a problem in it

1. In File Explorer, copy `clinic_payments_demo.csv` and rename the copy `clinic_blank_amount.csv`.
2. Right-click it → **Open with** → **Notepad**. On the `V002` line, delete `3000` so the line ends in a comma:
   `V002,2026-09-02,Refraction,`. Save.
3. Upload it in **POST `/upload`** (Part 1) and copy the **new** `dataset_id`.
4. Make a histogram with it. **Expect:** `needs_clarification` with
   `Rows with no usable value in 'amount_paid' (blank or infinite): 1. ... Unknown amounts are never treated as 0.`

---

## Part 8: Prove the uploaded file was not changed

1. In a **second** PowerShell window (leave the backend running in the first), run this, with your `dataset_id`
   in place of the placeholder:
   ```powershell
   Get-FileHash "D:\technologies\class technologies\zubeinsight_ai\backend\storage\uploads\<dataset_id>.csv"
   ```
2. Make another chart in Swagger.
3. Run the same command again. The `Hash` must be **exactly the same**. The agent reads the file but never
   writes to it.

---

## Part 9: Run the automatic tests

These check everything above, and more, in about 30 seconds. In the second PowerShell window:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai\backend"
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
..\.venv\Scripts\python.exe tests\smoke_server.py
```

- First command: ends with **`Ran 49 tests`** and **`OK`**. The Visualization Agent's 19 tests are in
  `backend/tests/test_visualization.py`.
- Second command: five lines starting with **`PASS:`**. It starts its own server, makes a chart, restarts the
  server, and checks that the chart still downloads.

Passing tests prove the **numbers** are right. Only your eyes can prove a chart **looks** right, so still do
the ✅ checks in Parts 3–5.

---

## Troubleshooting

| You see | What it means | Fix |
|---|---|---|
| `... does not apply to a bar chart. Delete the "..." line` | You sent a field that belongs to another chart type | Delete that line, or use the **Examples** dropdown |
| `A bar chart needs category_column` | A required field is missing | Add it (bar → `category_column`, line → `date_column`) |
| `Input should be a valid UUID` | The `dataset_id` is still the placeholder, or was pasted wrongly | Paste the exact code from `/upload`, inside quotes |
| `Dataset not found.` (404) | That ID was never uploaded to **this** backend | Upload again (Part 1) and use the new ID |
| `JSON decode error` (422) | The box isn't valid JSON. Usually a **comma** problem | Every line except the **last** one ends with a comma. After deleting the last line, remove the comma on the line that is now last |
| `Extra inputs are not permitted` | A field the agent doesn't know (a typo such as `categroy_column`, or `aggregation`) | Fix the spelling, or delete the line |
| `needs_clarification` | Not an error: the data can't support the request | Read `questions`. They say what to fix |
| `Chart not found.` | Wrong `chart_id`, or the chart was made by a different backend | Copy the `download_url` again from the response |
| The HTML downloads instead of opening | That's on purpose | Open it from your Downloads folder |
| No **Examples** dropdown | Your Swagger page is old | Press **F5** on `/docs` |
| The page won't load at all | The backend isn't running | Do Part 0 again and keep the window open |
| `[Errno 10048]` when starting | A backend is already running on port 8041 | Use it, or stop it: `Get-NetTCPConnection -LocalPort 8041 -State Listen \| Select-Object OwningProcess`, then `Stop-Process -Id <number> -Force` |

Where the charts are saved on the computer: `D:\technologies\class technologies\zubeinsight_ai\backend\storage\charts\`. That's for your
information only. Always open charts through their `download_url`.
