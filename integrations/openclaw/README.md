# ZANYRA Mini: isolated OpenClaw teaching stage

**Students: start with [STUDENT_GUIDE.md](STUDENT_GUIDE.md).** It walks you through the
whole setup on your own computer, from installing Node.js to chatting with your bot.
**Teacher: see [TEACHER_GUIDE.md](TEACHER_GUIDE.md)** for finishing this machine and preparing the student copy.

The FastAPI backend currently provides upload, analysis, history and PDF APIs on
port 8041. Installing OpenClaw does not by itself connect those APIs to Telegram:
Week 11's `plugins/zanyra-telegram` plugin does that (Lesson 4 below).
`backend/telegram_bot.py` stays empty on purpose: OpenClaw is the only program
that receives the bot's messages.

## Where files live

This folder holds only the scripts, guides and the pinned `lock/` files.
Everything OpenClaw reads and writes lives on the computer's local disk under
`%LOCALAPPDATA%\zanyra-mini\openclaw`: runtime (the npm installation), state
(configuration, credentials and sessions), workspace (agent files), home, cache
and tmp. Two problems forced this on an exFAT USB drive: unpacking OpenClaw's
tens of thousands of files took hours, and OpenClaw's file locks fail there with
"Windows error 87" (`file lock timeout` when saving credentials).
It uses the zanyra-mini profile and port 19789. It does not install a Windows
service or alter the global OpenClaw command, PATH or persistent environment.
This is configuration isolation, not a security sandbox.

On another machine, install a compatible Node.js and run install.ps1 once; it
takes minutes and reuses the pinned package-lock. State is per computer and is
created fresh by initialize.ps1. A `state.old-usb` folder here is a leftover
backup from before the move and can be deleted.

If the project folder moves (it moved from a USB flash drive at `D:\zubeinsight_ai`
to the external SSD at `D:\technologies\class technologies\zubeinsight_ai` on
14 Nov 2026), run `initialize.ps1` once from the new location. It updates the
project skills folder in the existing local config and changes nothing else.

## Lesson 1: install this copy

From the project root in PowerShell:

```powershell
.\integrations\openclaw\install.ps1
.\integrations\openclaw\openclaw.ps1 --version
```

The installer defaults to version 2026.10.4. To select another release, pass
-Version to install.ps1. A working copy of the requested version is reused.
Only run one installer and wait until it prints "Installation verified" (or
"already installed"). A file lock prevents overlapping runs of this script.
Do not run raw npm install commands against the runtime folder.

Repairs install into a fresh runtime-staging folder on the local disk, reuse
package-lock.json when its pinned version matches, and prefer cached downloads.
Startup is checked before replacing the runtime. The prior runtime is retained in
runtime-backup; state, tokens and workspace are preserved. Installation progress
is printed. Old runtime and runtime-staging folders in this project folder are no
longer used and can be deleted (slowly) once the new install is verified.
Always use the project wrapper for subsequent commands.

## Lesson 2: configure only this instance

```powershell
.\integrations\openclaw\initialize.ps1
.\integrations\openclaw\openclaw.ps1 configure
```

Use this project's AI credentials. Do not import another project's configuration
or credentials. Keep gateway port 19789 and the workspace shown above. Skip
service/daemon installation. Check for an available port before starting; if
19789 is occupied, choose a different range in both config and the wrapper.

## Lesson 3: Telegram

The dedicated bot created for this project is @zubeinsight_bot. Enter its
BotFather token at the masked local prompt:

```powershell
.\integrations\openclaw\configure-telegram.ps1
```

This verifies the bot username through Telegram before saving the token under
this computer's local state folder (`%LOCALAPPDATA%\zanyra-mini\openclaw\state`). It enables DM pairing and disables groups.
The token is stored as a local plaintext file, so keep this computer's user account private.
This step can run while the OpenClaw package is still downloading; do not start
a second installation. The bot can reply only after installation, model setup,
gateway startup and pairing are complete.
Do not reuse the other technology's bot token: two pollers cannot independently
consume the same bot's messages. Use DM pairing and leave groups disabled during
this teaching stage. Do not paste tokens into chat or commit them to source control.

Start this gateway in the foreground:

```powershell
.\integrations\openclaw\openclaw.ps1 gateway run --port 19789
```

Keep that terminal open. Send a direct message to the new bot, then inspect and
approve your pairing request from another terminal using the same wrapper:

```powershell
.\integrations\openclaw\openclaw.ps1 pairing list telegram
.\integrations\openclaw\openclaw.ps1 pairing approve telegram YOUR_PAIRING_CODE
```

Ctrl+C stops this foreground gateway. Do not use the global gateway stop/restart
commands. Once basic chat works, Lesson 4 adds a narrowly scoped integration
with the existing backend's upload/analyze/report flow.

## Lesson 4 (Week 11): the Telegram Analytics Assistant

Once per computer, after Lessons 1–3 (and after the Week 11 Supabase migration):

```powershell
.\integrations\openclaw\install-week11-plugin.ps1           # add -DryRun to only check
.\integrations\openclaw\openclaw.ps1 plugins inspect zanyra-telegram --runtime
```

The script:

- creates `%LOCALAPPDATA%\zanyra-mini\openclaw\state\zanyra-bridge-secret.txt` (a random
  secret the plugin sends to the backend; the backend reads the same file);
- backs up `openclaw.json` to `openclaw.json.before-week11`;
- with OpenClaw's own `config patch`: adds `plugins/zanyra-telegram` to
  `plugins.load.paths`, enables it (`plugins.entries.zanyra-telegram`), and sets
  `session.dmScope` to `per-channel-peer` so every Telegram sender has a separate AI
  conversation (the default shares one session between all private chats).

A running gateway hot-reloads it (`Plugin replacement applied: zanyra-telegram` in the
log). Run the script again after moving the project folder.

What the plugin adds (source: `plugins/zanyra-telegram/bridge.js`, tests:
`node --test plugins/zanyra-telegram/test/bridge.test.mjs`):

| Piece | Purpose |
|---|---|
| Tools `zanyra_whoami`, `zanyra_use_project`, `zanyra_save_dataset`, `zanyra_analyse`, `zanyra_analysis_status`, `zanyra_send_report`, `zanyra_disconnect` | Each is one call to the backend's `/telegram/...` routes. The sender comes from OpenClaw's trusted `requesterSenderId`; no tool has a user, chat or path parameter. Only offered in Telegram turns |
| Hook `before_dispatch` | Handles `link ZM-XXXX-XXXX` (from the dashboard's Telegram page) before the AI sees it |
| Hook `message_received` | Remembers each sender's own attachments; logs chat lines for the dashboard (linked senders only, never link codes) |
| Hook `message_sent` | Logs the bot's replies for the dashboard |

The skill `skills/zubeinsight-analytics/SKILL.md` now tells the agent to use these tools.
The older `scripts/zubeinsight.py` (Weeks 4–8, no accounts) is kept for those lessons.
Classroom guides: `teaching/WEEK11_CLASS1_TEACHER_GUIDE.md` and
`teaching/WEEK11_CLASS1_TELEGRAM_TESTING_GUIDE.md`.

To undo: copy `openclaw.json.before-week11` back over `openclaw.json` (gateway stopped).

References:
- https://docs.openclaw.ai/gateway/multiple-gateways
- https://docs.openclaw.ai/install
- https://docs.openclaw.ai/channels/telegram
