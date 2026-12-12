# Putting ZANYRA Mini on the internet, step by step

**For:** Week 13 students (and the teacher, the night before class).
**You need:** about 60 minutes, the ZANYRA Mini project at `D:\technologies\class technologies\zubeinsight_ai`
working on your laptop (Weeks 9–10), a GitHub account, your Supabase project from Week 10, a phone, and
`sample_data\clinic_daily_visits.csv`.

Until tonight ZANYRA Mini lived at `localhost`: only your laptop could open it. Tonight you give it a real
`https://` address that works on any phone, anywhere.

---

## The one idea to remember

> **Same code, different configuration.** Addresses and keys live in **environment variables**, never in the
> code. **Secrets never go to GitHub.** On the internet we switch on **production settings**, because strangers
> can reach us now.

| Part | Where it runs | Address (yours will differ) |
|---|---|---|
| Dashboard (Next.js) | **Vercel** | `https://zanyra-mini.vercel.app` |
| Backend / API (FastAPI) | **Render** | `https://zanyra-mini-api.onrender.com` |
| Database, sign-in, files | **Supabase** (since Week 10) | `https://<ref>.supabase.co` |
| Telegram robot + scheduler | **your laptop** (still) | — |

Write your three addresses here as you get them:

```
GitHub repository : https://github.com/________________________
Render backend    : https://________________________.onrender.com
Vercel dashboard  : https://________________________.vercel.app
```

---

## Part 1: Put the code on GitHub, without secrets

Render and Vercel copy your code **from GitHub**. Anything in GitHub is readable by the world if the repository
is public, so first prove the secrets stay home.

1. Open PowerShell in the project folder:

   ```powershell
   cd "D:\technologies\class technologies\zubeinsight_ai"
   git init
   git add -A
   git status --short
   ```

2. Read the list. It must **not** contain any of these:
   `backend/.env`, `frontend/.env.local`, `backend/.secrets/`, `client_secret_….json`, `backend/storage/`,
   `node_modules/`, `.venv/`. Only `backend/.env.example` and `frontend/.env.example` may mention `.env`.
   Check it in one line:

   ```powershell
   git check-ignore -v backend\.env frontend\.env.local
   ```

   ✅ Both lines are printed (they are ignored). If one is **not** printed, stop and ask the teacher.

   > If git says *"detected dubious ownership"* (the SSD is exFAT), run the `git config --global --add
   > safe.directory …` line it prints, then try again.

3. Make an **empty** repository on GitHub (no README, no .gitignore), then:

   ```powershell
   git commit -m "ZANYRA Mini: Week 13"
   git branch -M master
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin master
   ```

4. Open your repository in the browser. ✅ You see `backend`, `frontend`, `render.yaml`. ❌ You do **not** see
   any `.env` file (only `.env.example`).

---

## Part 2: The backend on Render

1. Go to https://render.com and sign in **with GitHub**.
2. **New → Blueprint** → connect your repository. Render reads `render.yaml` and shows one service,
   **zanyra-mini-api** (Free, Frankfurt).
3. It asks for the values marked *sync: false*. Type:

   | Key | Value |
   |---|---|
   | `FRONTEND_ORIGIN` | `http://localhost:3041` for now (you change it in Part 4) |
   | `SUPABASE_URL` | the same as in `backend\.env` |
   | `SUPABASE_PUBLISHABLE_KEY` | the same as in `backend\.env` (`sb_publishable_…`) |
   | `OPENROUTER_API_KEY` | your key, or leave empty (the app then writes a local summary) |
   | `OPENROUTER_MODEL` | the same as in `backend\.env`, or empty |

   ⚠️ Never paste the Supabase **secret** key (`sb_secret_…` / `service_role`). The backend does not need it.
4. **Apply**. Open the service → **Logs**. Wait (3–6 minutes) for:

   ```
   Application startup complete.
   ```

5. Copy the address at the top (`https://….onrender.com`) and open `https://….onrender.com/health`.
   ✅ `{"status":"ok","application":"ZANYRA Mini"}`
6. Open `https://….onrender.com/history`.
   ✅ `{"detail":"This route is switched off on this server. Sign in to the dashboard instead."}`
   That is a **production setting** (`OPEN_DEMO_ROUTES=false`): routes without a sign-in are closed on the
   internet.

---

## Part 3: The dashboard on Vercel

1. Go to https://vercel.com and sign in **with GitHub**.
2. **Add New… → Project** → **Import** your repository.
3. **Root Directory → Edit → `frontend`**. Vercel now shows *Framework: Next.js*.
4. **Environment Variables**, add three (all public, the browser sees them):

   | Name | Value |
   |---|---|
   | `NEXT_PUBLIC_API_BASE_URL` | your Render address, e.g. `https://zanyra-mini-api.onrender.com` (no slash at the end) |
   | `NEXT_PUBLIC_SUPABASE_URL` | the same as in `frontend\.env.local` |
   | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | the same as in `frontend\.env.local` |

5. **Deploy** (2–4 minutes). Copy the address it shows: the short one, `https://<project>.vercel.app`.

> `NEXT_PUBLIC_…` values are copied into the dashboard **when it is built**. If you change one later, go to
> **Deployments → ⋯ → Redeploy**, or nothing changes.

---

## Part 4: Let the dashboard call the backend (CORS)

Browsers only let a website call an API if the API lists that website. Right now Render only lists localhost.

1. Render → your service → **Environment** → `FRONTEND_ORIGIN` → **Edit**:

   ```
   https://<project>.vercel.app,http://localhost:3041
   ```

   Exactly as the browser shows it: `https://`, **no slash at the end**, comma between addresses. The first one
   is the main one.
2. **Save, rebuild and deploy**. Wait for `Application startup complete.` in **Logs**.

---

## Part 5: Tell Supabase about the new address

New accounts get a confirmation e-mail. Its link must open your **Vercel** site, not localhost.

1. Supabase → **Authentication → URL Configuration**.
2. **Site URL**: `https://<project>.vercel.app`
3. **Redirect URLs → Add URL**: `https://<project>.vercel.app/**` and (keep the laptop working)
   `http://localhost:3041/**`. **Save**.

---

## Part 6: Check the wiring automatically

On your laptop:

```powershell
.\check-deployment.ps1 -Backend https://<your-api>.onrender.com -Frontend https://<project>.vercel.app
```

| Line | Meaning |
|---|---|
| `PASS  Backend answers /health with status ok` | Render runs the API |
| `PASS  Signed-in pages refuse visitors who are not signed in (401)` | Supabase settings are on Render |
| `PASS  Routes without a sign-in are switched off (404)` | Production setting is on |
| `PASS  Backend lets the dashboard at … call it (CORS)` | Part 4 is right |
| `PASS  Dashboard login page opens` | Vercel built the dashboard |

✅ `All checks passed.` Every **FAIL** prints a *Fix:* line. Fix the first one, run again.

(The script only reads. It never signs in or changes anything.)

---

## Part 7: The real test, on your phone

Use **mobile data**, not the classroom Wi-Fi, so you know it is really on the internet.

| Step | Do | Expected |
|---|---|---|
| 1 | Open `https://<project>.vercel.app` | The login page. If the first action says *"…waking up now: wait one minute"*, wait and try again (free backend was asleep) |
| 2 | Sign in with your Week 10 account | Projects page |
| 3 | Make a project *Week 13 live test* | It appears in the list |
| 4 | Upload `clinic_daily_visits.csv` | Saved, with its row count |
| 5 | Run the analysis, open the dashboard | The same KPI numbers as on your laptop |
| 6 | Make and open the report PDF | The PDF downloads and opens |
| 7 | On the laptop, open `http://localhost:3041` (same account) | The **same** project is there: one Supabase, two dashboards |
| 8 | Open the **Telegram** and **Automation** pages on the live site | They say not running / not connected. **Correct**: those parts stay on the laptop this week |

---

## Part 8: Break it on purpose (and recover)

| # | Break | Expected | Recover |
|---|---|---|---|
| 1 | Render → `FRONTEND_ORIGIN` = `https://wrong.vercel.app`, redeploy, use the dashboard | *"Cannot reach the backend…"*; `check-deployment.ps1` fails on CORS | Put the right address back |
| 2 | Add a slash at the end of the Vercel address in `FRONTEND_ORIGIN` | Still works (the app removes it). Ask: why did we build that? | — |
| 3 | Leave the live site alone for 20 minutes, then click | The first click is slow or says *waking up* | Wait one minute |
| 4 | Render → **Manual Deploy → Restart** | Your projects and reports are still there | Nothing to do: they live in Supabase, not on Render's disk |

---

## Part 9: Changing the app later

Edit on the laptop, test locally, then:

```powershell
git status --short        # still no .env files!
git add -A
git commit -m "Describe the change"
git push
```

Render and Vercel see the push and redeploy **by themselves** (2–6 minutes).

---

## Part 10: Show your evidence

Hand in (hide e-mails and keys):

1. Your GitHub link, and a screenshot showing **no** `.env` file in it.
2. A screenshot of `.\check-deployment.ps1` with only **PASS** lines.
3. Your Vercel link.
4. A short phone recording of Part 7, steps 1–6.
5. Two sentences: which value is a **secret**, which is **public by design**, and where each one lives.

**Remember:** "it works on my laptop" is not deployment. It is deployed when **someone else's phone** can use it,
and no secret is in GitHub.
