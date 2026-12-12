# Teacher Guide: Finishing Your OpenClaw Setup and Teaching It

This guide is for **you, the teacher**, on **your own computer**. It covers:

1. **Part A:** finishing your own robot, step by step, while your student watches
2. **Part B:** preparing a clean copy of the project for your student
3. **Part C:** how your setup differs from hers, so you can explain it as you go

Your student follows her own guide: [STUDENT_GUIDE.md](STUDENT_GUIDE.md).

---

## How your computer is set up

| Thing | Where it lives on your computer |
|---|---|
| Project (scripts, backend, frontend) | `D:\technologies\class technologies\zubeinsight_ai` (external Transcend SSD, exFAT) |
| Settings, bot token, robot's memory | `C:\Users\User\AppData\Local\zanyra-mini\openclaw\state` and `workspace` (internal C: drive) |
| OpenClaw program files (v2026.10.4) | `C:\Users\User\AppData\Local\zanyra-mini\openclaw` (internal C: drive) |
| Node.js | v24.18.0 (installed on the computer) |
| Your Telegram bot | `@zubeinsight_bot` |
| This robot's port | **19789** |
| Your *other* OpenClaw (global install, v2026.7.1-2) | runs separately on port **18789**. **Leave it alone.** |

**Keep the external SSD plugged in** whenever you use this robot. The helper scripts live on D:.
Stop the robot (**Ctrl + C**) before unplugging.

> 📦 **Moved 14 Nov 2026:** the project used to live on a USB flash drive at
> `D:\zubeinsight_ai`. It now lives on the external SSD at
> `D:\technologies\class technologies\zubeinsight_ai`. The `.venv` was rebuilt there,
> and the robot's config (`skills.load.extraDirs`) was repointed to the new `skills`
> folder. If you ever move the project again, run
> `.\integrations\openclaw\initialize.ps1` from the new location: it repoints that
> setting for you and keeps everything else.
>
> The path now contains spaces, so always put it in quotes: `cd "D:\technologies\class technologies\zubeinsight_ai"`.

> 💡 Why are settings on C: and not on D:? OpenClaw's file locks don't work on
> exFAT drives (the old USB stick, and the new external SSD is exFAT too). Saving the
> OpenRouter key failed with `file lock timeout` ("Windows error 87"). On C: the same
> lock works instantly.

### Golden rules

1. Always use `.\integrations\openclaw\openclaw.ps1 ...`, never plain `openclaw ...`.
   Plain `openclaw` talks to your **other** OpenClaw.
2. Never run `npm install` by hand in `integrations\openclaw`. Use `install.ps1`.
3. Never paste tokens or API keys into chats, emails, screenshots or code. Be careful
   when sharing your screen with the student: the token prompts are hidden for this reason.
4. Never stop or restart the global gateway on 18789.

---

## Part A: Finish your own robot

### Where you are now

*Last checked: **24 October 2026**, against this computer's actual files (not just this table).*

| Step | What | Status |
|---|---|---|
| A1 | Install OpenClaw | ✅ Done (installed in 6 min 44 s on the SSD). Wrapper reports `OpenClaw 2026.10.4 (383c124)`, Node v24.18.0 |
| A2 | Create the project settings | ✅ Done. Config exists on port 19789, loopback only, with its own gateway password |
| A3 | Give the robot a brain (AI model + API key) | ✅ Done. OpenRouter key saved, model `openrouter/deepseek/deepseek-v4-flash`, test reply passed (18 Oct 2026) |
| A4 | Give the robot its Telegram phone (bot token) | ✅ Done 24 Oct 2026. @zubeinsight_bot saved; DMs need pairing, groups disabled |
| A5 | Switch the robot ON | ✅ Done 24 Oct 2026. Gateway ran on port 19789 |
| A6 | Say hi on Telegram and get a pairing code | ✅ Done 24 Oct 2026 |
| A7 | Approve yourself | ✅ Done 24 Oct 2026 |
| A8 | Chat with the robot | ✅ Done 24 Oct 2026. "ZubeInsight AI" replied (first reply took about 4 min) |

🎉 **Part A is complete.** Your robot works on Telegram.

### ▶ Continue from here

1. **Finish the robot's introduction.** On its first chat the robot asked
   *"what would you like to call me?"* This is OpenClaw's one-time first-run setup
   (it follows `BOOTSTRAP.md` in the workspace and saves the answers to `IDENTITY.md`
   and `USER.md`). Answer its questions on Telegram, e.g. call it **ZubeInsight AI**.
   This makes a good live demo for the student: the robot is "getting to know you".
2. **Each teaching session:** start the robot (see [Everyday use](#everyday-use)) and stop
   it with **Ctrl + C** before unplugging the external SSD.
3. **If replies are slow** (the first one took about 4 minutes): check the robot's window
   for errors and run `.\integrations\openclaw\openclaw.ps1 status` in a second terminal.

**Still to do:**

- **Next lesson:** connect the bot to the backend's upload/analyze/report features.
  `backend\telegram_bot.py` is still empty (0 bytes).
- **Part B:** prepare the student's clean copy.
- **Cleanup:** delete the old leftover folders listed in [Optional cleanup](#optional-cleanup-old-leftover-folders),
  especially `state.old-usb` (it contains your old gateway password).

### A0: Open PowerShell in the project

In VS Code: **Terminal → New Terminal**. Then:

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
```

✅ The prompt ends with `PS D:\technologies\class technologies\zubeinsight_ai>` (`(.venv)` in front is fine).

### A1: Install OpenClaw ✅ (already done; check only)

```powershell
.\integrations\openclaw\openclaw.ps1 --version
```

✅ `OpenClaw 2026.10.4 (383c124)`

If anything ever breaks, run `.\integrations\openclaw\install.ps1`. It's safe to re-run:
it reuses what works and repairs what doesn't.

### A2: Project settings ✅ (already done; check only)

```powershell
.\integrations\openclaw\initialize.ps1
```

✅ `Existing project configuration preserved.`

### A3: Give the robot a brain ✅ (done 18 Oct 2026; for reference only)

1. Get an API key from your AI provider. You're using **OpenRouter**: go to
   <https://openrouter.ai/keys> → **Create Key**, named e.g. `zanyra-mini-openclaw`. Copy it.
   Use a **separate key** from the one in `backend\.env`, so you can revoke one without
   breaking the other.
2. Run:

   ```powershell
   .\integrations\openclaw\openclaw.ps1 configure --section model
   ```

3. In the menu (arrows to move, Space to tick, Enter to confirm):
   - choose the provider **OpenRouter**, then auth method **OpenRouter API key**,
   - paste the API key (**Ctrl + V** in VS Code's terminal; it shows as ▪▪▪▪),
   - accept the default model and finish. (When you typed "deepseek" here, it **wasn't
     saved**: the config ended up with `openrouter/auto`. So set the model with step 4.)
4. Set the model to DeepSeek V4 Flash (✅ done on 18 Oct 2026):

   ```powershell
   .\integrations\openclaw\openclaw.ps1 models set openrouter/deepseek/deepseek-v4-flash
   ```

5. Test it (✅ passed: OpenRouter answered in about 5 s):

   ```powershell
   .\integrations\openclaw\openclaw.ps1 infer model run --local --prompt "Say: my robot brain works"
   ```

   You should see `model: deepseek/deepseek-v4-flash` followed by the reply.

> ⚠️ If any menu offers to install a **service/daemon**, choose **No / Skip**.

**Your student uses the same model.** Her guide (Steps 8c–8d) already tells her to set
`openrouter/deepseek/deepseek-v4-flash`. If you ever change models, update her guide too.

Other DeepSeek models on OpenRouter you could switch to with `models set`:
`openrouter/deepseek/deepseek-v4-pro` (smarter, a bit more expensive) or
`openrouter/deepseek/deepseek-v3.2`.

> ⚠️ The main agent also has an allowed-models list
> (`agents.entries.main.modelPolicy.allow`). It currently allows
> `openrouter/deepseek/deepseek-v4-flash` and `openrouter/auto`. If you switch to another
> model and the robot refuses it, that list needs the new model added.

### A4: Give the robot its Telegram phone

Your bot `@zubeinsight_bot` already exists. Get its token:

1. In Telegram, open **@BotFather** (blue tick).
2. Send `/mybots` → tap **@zubeinsight_bot** → **API Token**. Copy the token.
3. Run (no extra options needed, because the script expects `zubeinsight_bot` by default):

   ```powershell
   .\integrations\openclaw\configure-telegram.ps1
   ```

4. Paste the token **once** by **right-clicking** in the terminal (or **Ctrl + Shift + V**).
   Plain Ctrl + V pasted only 1 character on your first try. You'll see one `*` per
   character, and a full token is about **46 stars**. Press **Enter**.
   - `Telegram rejected this token (401...)` means the token is wrong, incomplete or
     revoked. Copy the **current** one from BotFather → `/mybots` → @zubeinsight_bot →
     **API Token** and try again.

✅ You should see:

```
Verified and configured @zubeinsight_bot for this project. Direct messages require pairing; groups are disabled.
```

> 🚫 Don't use the token of the bot your **other** OpenClaw uses. Two robots polling one bot
> steal each other's messages.

### A5: Switch the robot ON

Check port 19789 is free:

```powershell
Get-NetTCPConnection -LocalPort 19789 -State Listen -ErrorAction SilentlyContinue
```

✅ Nothing printed means the port is free. (Port 18789 being busy is normal: that's your other OpenClaw.)

Start the gateway:

```powershell
.\integrations\openclaw\openclaw.ps1 gateway run --port 19789
```

Leave this terminal open. It's now the robot's window.

### A6: Say hi on Telegram

Open **@zubeinsight_bot** in Telegram, tap **Start** or send `hi`. The bot replies
with a **pairing code** (e.g. `ABCD1234`).

### A7: Approve yourself

Open a **second** terminal (the **+** in VS Code's terminal panel):

```powershell
cd "D:\technologies\class technologies\zubeinsight_ai"
.\integrations\openclaw\openclaw.ps1 pairing list telegram
.\integrations\openclaw\openclaw.ps1 pairing approve telegram YOUR_PAIRING_CODE
```

### A8: Chat

Send the bot `Hello! What can you do?`. It replies. 🎉

### Everyday use

- **ON:** `cd "D:\technologies\class technologies\zubeinsight_ai"` then `.\integrations\openclaw\openclaw.ps1 gateway run --port 19789`
- **OFF:** **Ctrl + C** in the robot's window
- **Health:** `.\integrations\openclaw\openclaw.ps1 status` or `... doctor` (in a second terminal)

---

## Part B: Prepare the student's copy

Give her a **clean** copy: code and scripts only, with no secrets, data or installed files.

1. Plug in an empty USB stick (or choose any empty folder). Below, `E:\student_pack`
   is the destination. Change it to yours.
2. Run:

   ```powershell
   robocopy "D:\technologies\class technologies\zubeinsight_ai" E:\student_pack\zubeinsight_ai /E /XD .venv node_modules __pycache__ .next state state.old-usb home workspace cache tmp runtime "runtime-staging-*" "runtime-backup-*" storage /XF .env .env.local install.lock "*.log"
   ```

   | Left out | Why |
   |---|---|
   | `state`, `state.old-usb`, `home`, `workspace` | your gateway password, Telegram token, sessions |
   | `backend\.env`, `frontend\.env.local` | your backend secrets |
   | `backend\storage` | your database and uploaded files |
   | `.venv`, `node_modules`, `runtime`, `cache`, `tmp` | installed files (she installs her own) |

   It **keeps** `integrations\openclaw\lock\`, which pins OpenClaw 2026.10.4 and every
   dependency version, so her install matches yours exactly.

3. **Safety check:** open `E:\student_pack\zubeinsight_ai\integrations\openclaw` and make sure
   there is **no `state` folder** and no `telegram-token.txt` anywhere.
4. Give her the folder and tell her to copy it to `C:\zubeinsight_ai` (Step 3 of her guide).

> ⚠️ Known gap: the frontend files and `sample_data\clinic_operations.csv` are currently
> **empty (0 bytes)** in your project, so her copy will have empty files too. That
> doesn't affect the OpenClaw lessons.

---

## Part C: Teaching notes (your setup vs. hers)

### Step mapping

| You (this guide) | Student ([STUDENT_GUIDE.md](STUDENT_GUIDE.md)) | Difference to explain |
|---|---|---|
| (already had Node.js) | Step 1–2: check PC, install Node.js 24 | She needs Node **v24.16 or newer** (you have v24.18.0) |
| (project already on D:) | Step 3: copy project to `C:\zubeinsight_ai` | She uses **C:**, not a USB stick (see "Why not USB" below) |
| A0 | Step 4: open PowerShell, allow scripts, unblock files | New computer, so scripts may be blocked at first |
| A1 | Step 5: `install.ps1` | Same command; hers downloads fresh (5–10 min) |
| A2 | Step 6: `initialize.ps1` | Same |
| A4 (existing bot) | Step 7: `/newbot` in BotFather | She makes **her own** bot |
| A3 | Step 8: model + API key | She must pick **the same provider and model** as you |
| A4 | Step 9: `configure-telegram.ps1 -ExpectedUsername her_bot` | She **must** add `-ExpectedUsername` |
| A5–A8 | Steps 10–13 | Same, with her bot's name |

### Why not USB (a good story to tell her)

The first install ran onto your USB stick (exFAT) and took **over 3 hours**, then failed
with `ENOTEMPTY`. OpenClaw is 412 packages and tens of thousands of small files, and USB
sticks are very slow at writing many small files, especially with antivirus scanning
each one. Moving the program files to the SSD made it take **6 min 44 s**. Lesson:
*where* you install matters as much as *what* you install.

### Why her robot won't interfere with yours

- She has her **own bot and token**, so no message stealing.
- Her robot runs on **her computer**. Port 19789 on her machine doesn't touch yours.
- Her settings live in her own `state` folder on her computer
  (`C:\Users\<her name>\AppData\Local\zanyra-mini\openclaw\state`), created fresh by
  `initialize.ps1`, with her own gateway password.

### Things that make results identical

- Same OpenClaw version (pinned by `lock\`) ✔ automatic
- Same Node.js major version (24) ✔ guide tells her
- Same AI provider + model ✔ **you must tell her** (from A3)

### Things that will (correctly) be different

- Bot name and username
- Tokens, API key, gateway password
- Her Windows username in the paths (`C:\Users\<her name>\AppData\Local\zanyra-mini\...`)

---

## Optional cleanup (old leftover folders)

These old folders on D: are no longer used. Together they take about **6 GB**
(measured 24 Oct 2026: `runtime` 5.0 GB, `runtime-staging-5b0a70c9dc18` 1.1 GB). Delete them whenever you like.
They were copied over from the old USB stick along with the project. Deleting them can take a while (many small files).

- `D:\technologies\class technologies\zubeinsight_ai\integrations\openclaw\runtime`
- `D:\technologies\class technologies\zubeinsight_ai\integrations\openclaw\runtime-staging-5b0a70c9dc18`
- `D:\technologies\class technologies\zubeinsight_ai\integrations\openclaw\cache`
- `D:\technologies\class technologies\zubeinsight_ai\integrations\openclaw\tmp`

- `D:\technologies\class technologies\zubeinsight_ai\integrations\openclaw\state.old-usb` (old copy of your settings from
  before they moved to the SSD; it contains your gateway password, so delete it once
  the robot works)

Don't delete `lock`.

---

## Troubleshooting (your machine)

| What you see | What to do |
|---|---|
| `Local OpenClaw is not installed on this computer...` | Run `.\integrations\openclaw\install.ps1` |
| Errors mentioning `D:\...` not found | Plug in the external SSD (it must show up as **D:**) |
| Errors mentioning `D:\zubeinsight_ai` (the old flash-drive path) | Run `.\integrations\openclaw\initialize.ps1` once from the new project folder; it repoints the robot's skills folder |
| `Telegram is already configured for this project.` | A4 is already done, so go to A5 |
| Port 19789 busy | The robot is probably already running in another terminal |
| Bot doesn't reply | Is the robot window open (A5)? Did A3 finish? Did you approve the code (A7)? |
| `npm error` / `ENOTEMPTY` | Don't fix it by hand. Run `.\integrations\openclaw\install.ps1` |
| Token leaked (e.g. visible during screen sharing) | BotFather → `/mybots` → @zubeinsight_bot → API Token → **Revoke**, then update the saved token |
