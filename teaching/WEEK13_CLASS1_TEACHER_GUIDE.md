# Week 13, Class 1: Deploying ZubeInsight AI

| Item | Details |
|---|---|
| Academy | ZubeVision Tech Academy |
| Programme | AI Agentic Data Analytics Systems Engineering |
| Class | Week 13, Class 1 (Saturday). This one session covers all of Week 13 |
| Date | Saturday (confirm the date before class) |
| Time | 8:00–10:00 PM WAT (2 hours) |
| Topic | Move ZANYRA Mini from the laptop to the internet: dashboard on **Vercel**, backend on **Render**, database on **Supabase** |
| Teaching project | ZANYRA Mini, the teaching version of ZubeInsight AI |
| Class deliverable | A live `https://…vercel.app` dashboard where a student signs in **on their phone**, makes a project, uploads a CSV and opens the report, served by a live `https://…onrender.com` API, with **no secret in GitHub** and `.\check-deployment.ps1` showing only PASS |
| Student handout | [`WEEK13_CLASS1_DEPLOYMENT_TESTING_GUIDE.md`](WEEK13_CLASS1_DEPLOYMENT_TESTING_GUIDE.md) |
| Not today | Telegram robot and scheduler on a server (they stay on the laptop, see §0), custom domains, paid plans, Docker |

**Main message for the class:**

> "Code is the same on the laptop and on the internet. What changes is **configuration**: addresses, keys and
> switches. We keep configuration **out of the code** in environment variables, we keep **secrets out of
> GitHub**, and we turn on **production settings** that a laptop never needed, because now strangers can reach us."

---

## 0. What our project already has, and what we decided

| Need for tonight | Where it is | Status |
|---|---|---|
| Settings read from the environment, not the code | `backend/app/config.py` (pydantic-settings: `.env` on the laptop, real environment variables on Render) and `frontend/.env.local` / Vercel variables | **Since Week 6/9.** Nothing to rewrite |
| One file that knows the backend address | `frontend/src/lib/api.ts` reads `NEXT_PUBLIC_API_BASE_URL` | **Since Week 9** ("change one line", as promised) |
| Data that must survive | Supabase (Week 10): projects, datasets, analyses, reports in tables + private buckets, protected by Row Level Security | **Already in the cloud** |
| Render's recipe | `render.yaml` (Blueprint) | **New** |
| Several allowed dashboard addresses (Vercel **and** localhost) | `FRONTEND_ORIGIN` accepts a comma-separated list (`config.py`, `main.py`) | **New** |
| Switch off the routes without a sign-in on the internet | `OPEN_DEMO_ROUTES` (`config.py`, `main.py`); `render.yaml` sets it to `false` | **New** |
| Secrets never reach GitHub | `.gitignore` (Week 13 block) | **Extended** |
| A friendly message when the free server is asleep | `unreachableMessage` in `frontend/src/lib/format.ts` | **New** |
| Prove the live wiring | `.\check-deployment.ps1` (read-only PASS/FAIL list) | **New** |

**Decisions we made (and why). Discuss these with the class.**

1. **The Telegram robot (OpenClaw) and the scheduler stay on the laptop this week.** Week 12 said the scheduler
   would move too. We changed that, honestly, for two reasons the class should hear:
   - A program that runs **all the time** (the scheduler) is a *background worker*. Render does not offer those
     on the free plan (about $7/month). A free web service sleeps after ~15 quiet minutes, so it cannot be an
     alarm clock.
   - The Telegram links (`telegram_links`, `telegram_link_codes`) live in the **local SQLite file**
     `backend/storage/zanyra.db`. Render's free disk is **wiped** on every restart, redeploy and wake-up. A link
     made on Render would vanish. *Lesson: anything that must survive belongs in the database, not on the
     server's disk.* Moving those two tables into Supabase is the next step.

   So on the live site the **Telegram** and **Automation** pages show "not running". That is correct: those
   parts live on the laptop, where `start-backend.ps1`, `start-gateway.ps1` and `start-scheduler.ps1` still work
   exactly as in Weeks 11–12.
2. **The Weeks 6–9 routes are switched off on the internet.** `/upload`, `/analyze`, `/agents/…`, `/history`,
   `/charts/…`, `/datasets/…`, `/reports/…` need **no sign-in**, and `/analyze` + the Insight Agent spend **our
   OpenRouter credit**. On a laptop that is handy for Swagger; on the internet any stranger could use it. With
   `OPEN_DEMO_ROUTES=false` they answer **404**. The dashboard only uses the signed-in `/app/…` routes, so it is
   not affected. `/health` stays open for Render.
3. **The backend never holds the Supabase secret key.** Since Week 10 it uses the *publishable* key plus each
   user's own token, so Row Level Security always applies. Production does not change that.
4. **Free plans only.** Render Free (Frankfurt, closest to Lagos), Vercel Hobby, Supabase Free. The price: a
   sleeping backend (first click ~1 minute) and a wiped disk.
5. **The GitHub repository is public.** Good for teaching, so `.gitignore` and a check *before* every push matter.

---

## 1. Learning outcomes

By the end of the class each student can:

1. Explain **environment variables** and why the same code runs on a laptop and on a server.
2. Sort a value into **public setting**, **public-by-design key** or **secret**, and say where each one lives.
3. Push a project to GitHub **without** secrets, and prove it (`git status`, `git check-ignore`).
4. Deploy a FastAPI backend to Render from a Blueprint and read its logs.
5. Deploy a Next.js dashboard to Vercel from a sub-folder (`frontend`).
6. Connect the three services: CORS (`FRONTEND_ORIGIN`), API address (`NEXT_PUBLIC_API_BASE_URL`), and Supabase
   Auth URLs.
7. Name four **production settings** and why each exists.

---

## 2. Prepare before class

### A. Once (about 40 minutes, the night before)

1. Accounts (sign in **with GitHub** to Render and Vercel; it saves time): GitHub, Render (https://render.com),
   Vercel (https://vercel.com). Supabase already exists from Week 10.
2. Do the whole student guide yourself, **Parts 1–6**, so your own live site exists. Keep its two addresses.
3. Wake the backend 5 minutes before class (open `https://…onrender.com/health`).
4. Have your Supabase values ready (Supabase → Project Settings → API Keys): **Project URL** and **Publishable
   key**. Never show the **secret** key on the projector.

### B. Before every class

- The laptop backend and dashboard running (`.\start-backend.ps1`, `.\start-frontend.ps1`), to compare.
- A phone on mobile data (not the classroom Wi-Fi) for the "it really is on the internet" moment.

---

## 3. Timetable

| Time | Part |
|---|---|
| 8:00–8:10 | Why deploy? Laptop vs internet. Draw the map (§4) |
| 8:10–8:30 | Environment variables and secrets (§5), then GitHub without secrets (§6) |
| 8:30–8:50 | Backend on Render (student guide Part 2) |
| 8:50–9:10 | Dashboard on Vercel (Part 3), then connect: CORS and Supabase URLs (Parts 4–5) |
| 9:10–9:25 | Production settings (§7) and `.\check-deployment.ps1` (Part 6) |
| 9:25–9:40 | Live test on a phone (Part 7). Break something on purpose (Part 8) |
| 9:40–10:00 | Review questions, assignment, bridge |

---

## 4. The map (8:00–8:10)

Draw this on the board:

```
 Phone / browser
      │  https://zanyra-mini.vercel.app        (Vercel: the dashboard, Next.js)
      │        │ NEXT_PUBLIC_API_BASE_URL
      │        ▼
      │  https://zanyra-mini-api.onrender.com   (Render: the API, FastAPI + agents)
      │        │ SUPABASE_URL + publishable key + the user's token
      ▼        ▼
  Supabase (Auth, tables, private buckets: the memory that survives)

 Still on the laptop: OpenClaw (Telegram robot) + scheduler + a local backend
```

*"Three companies, three addresses. Each part only knows the others through **settings**."*

---

## 5. Environment variables and secrets (8:10–8:20)

An **environment variable** is a named value the operating system hands to a program when it starts. The code
says "give me `SUPABASE_URL`", never the URL itself. Laptop: `backend\.env` and `frontend\.env.local`. Render and
Vercel: an **Environment** page in their websites.

Fill this table with the class:

| Value | Kind | Lives in |
|---|---|---|
| `FRONTEND_ORIGIN`, `NEXT_PUBLIC_API_BASE_URL`, `AUTOMATION_TIMEZONE`, `OPEN_DEMO_ROUTES` | Public setting | `render.yaml` / Render, Vercel, `.env` |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (`sb_publishable_…`) | **Public by design**: anyone can read it in the browser; RLS protects the data | Render, Vercel (`NEXT_PUBLIC_…`), `.env` |
| `OPENROUTER_API_KEY` | **Secret**: costs money | Render only (and laptop `.env`) |
| Telegram bot token, bridge secret, Google client file and token | **Secret** | Laptop only (OpenClaw state folder, `backend\.secrets\`) |
| Supabase **secret** / `service_role` key | **Secret, bypasses RLS** | **Nowhere** in this project |

Three rules:

1. **`NEXT_PUBLIC_` means "copied into every visitor's browser".** Never put a secret behind it. And because
   Next.js copies it **when it builds**, changing it on Vercel needs a **Redeploy**.
2. **A secret that reached GitHub is a dead secret.** Deleting the file is not enough (history keeps it): make a
   new key and delete the old one at the provider.
3. **The `.example` files are the menu, not the meal**: names and placeholders, never real values.

---

## 6. GitHub without secrets (8:20–8:30)

Show `.gitignore` (the Week 13 block). Then prove it, live:

```powershell
git status --short                       # .env files must NOT appear
git check-ignore -v backend\.env frontend\.env.local
git ls-files | Select-String "\.env"     # only the two .env.example files
```

Point out the `client_secret_….json` in the project folder: it is ignored, so it never leaves the laptop.

---

## 7. Production settings (9:10–9:25)

| Setting | Laptop | Internet | Why |
|---|---|---|---|
| Listen address | `127.0.0.1` (only this computer) | `0.0.0.0` | The server must accept visitors from outside |
| Port | 8041 | `$PORT` (Render chooses) | The host decides; we read it |
| `--reload` | On | **Off** | Reload watches files: slow, and nobody edits code on the server |
| Health check | (none) | `/health` | Render only sends visitors to a live copy |
| CORS (`FRONTEND_ORIGIN`) | `http://localhost:3041` | The exact Vercel address (https, no end slash) | Browsers only let **listed** sites call our API |
| `OPEN_DEMO_ROUTES` | `true` | `false` | No sign-in = anyone could spend our AI credit |
| HTTPS | http | https (automatic) | Passwords and tokens travel encrypted |
| Secrets | `.env` file | The host's Environment page | Never in Git |

All of them are in `render.yaml`. Read it with the class: it is short and commented.

---

## 8. Common problems

| Symptom | Inspect first |
|---|---|
| Render build fails | Logs → is *Root Directory* `backend`? `pip install` error lines |
| Render "Deploy failed", health check timed out | Logs must say `Application startup complete`; start command uses `$PORT` |
| First click on the live site fails, the second works | The free backend was asleep. Normal. Wait one minute |
| "Cannot reach the backend at https://…" every time | `FRONTEND_ORIGIN` on Render ≠ the Vercel address (https, no end slash) → fix, wait for redeploy |
| Vercel "No Next.js version detected" | *Root Directory* must be `frontend` |
| Dashboard still calls `127.0.0.1:8041` | `NEXT_PUBLIC_API_BASE_URL` missing on Vercel, or set **after** the build → **Redeploy** |
| "Supabase is not set up for this dashboard yet." | The two `NEXT_PUBLIC_SUPABASE_…` values on Vercel → Redeploy |
| Confirmation e-mail opens `localhost` | Supabase → Authentication → URL Configuration (student guide Part 5) |
| 503 "Supabase is not configured…" | `SUPABASE_URL` / `SUPABASE_PUBLISHABLE_KEY` on Render |
| Telegram / Automation pages say not running | Correct this week: they run on the laptop (§0) |
| A file in `backend/storage` disappeared on Render | Free disk is wiped on restart. Supabase data is safe |

---

## 9. Review questions (answer in the class chat)

1. Why do we not write the Supabase URL in the code? *The same code must run against any project/host; settings
   live in the environment.*
2. Is `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` a secret? *No: it is in every browser. RLS and the user's token
   protect the data.*
3. You changed `NEXT_PUBLIC_API_BASE_URL` on Vercel and nothing changed. Why? *It is baked in at build time:
   redeploy.*
4. Why does Render need `0.0.0.0` and `$PORT`? *Visitors come from outside; the host chooses the port.*
5. Why switch off `/analyze` on the internet? *No sign-in + our paid AI key = anyone can spend our money.*
6. Why did the scheduler not move to Render? *Always-on workers are paid; free services sleep. And Telegram links
   live on a disk Render wipes.*
7. A token was pushed to the public repo and deleted 5 minutes later. Is it safe? *No: history and bots already
   have it. Revoke and replace it.*

**Closing statement:** *"Week 13 is complete when anyone with the link can sign in on their phone and get a
correct report from our live dashboard and API, while every secret stays out of GitHub."*

---

## 10. Assignment and marking

**Week 13 practical:** submit your **GitHub link**, your **Vercel link**, a screenshot of
`.\check-deployment.ps1` with only PASS lines, and a short screen recording on a **phone**: sign in → project →
upload `sample_data\clinic_daily_visits.csv` → analysis → report PDF. Hide e-mails and keys.

| Assessment area | Marks |
|---|---|
| Repository has no secrets; `.env.example` files only placeholders | 20 |
| Backend live on Render (health, logs, production start command) | 20 |
| Dashboard live on Vercel with the right public variables | 20 |
| Wiring: CORS, Supabase Auth URLs, sign-in + upload + report on a phone | 25 |
| Explanation of the production settings and the laptop-only parts | 15 |
| **Total** | **100** |

**Completion gate:** not ready if any secret (OpenRouter key, Telegram token, Google file, Supabase secret key)
is in the repository or its history, or if `/analyze` answers on the live backend.

---

## 11. Bridge to the next step

The live site is the analyst's office; the laptop still holds the **robot** and the **alarm clock**. To move them:
store Telegram links in Supabase instead of SQLite, and run the scheduler where something is always awake (a paid
Render worker, or a free outside timer that calls a protected "tick" route). Same code, new configuration.
