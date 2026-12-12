# Build Your Own Telegram AI Robot with OpenClaw

### A step-by-step guide you can follow on your own computer

This guide helps you build **the same thing your teacher built**: your own
Telegram bot that talks using an AI brain, run by OpenClaw on your own computer.

Go slowly. Do **one step**, check the **✅ You should see** part, and only then
move to the next step. If what you see is different, stop and look at the
**Troubleshooting** section, or ask your teacher.

---

## What are we building? (the story version)

Imagine you're building a **robot helper that lives inside Telegram**.

- **OpenClaw** is the robot's **body**. It's a program that runs on your computer.
- **The AI model** (for example Claude) is the robot's **brain**. It does the thinking.
  To use the brain you need a secret password called an **API key**.
- **Telegram** is the robot's **phone**. People talk to the robot by sending it messages.
  You'll make **your own bot**, which needs a secret password called a **bot token**.
- **The gateway** is the robot being **switched ON**. While it's running, the
  robot listens and answers. When you stop it, the robot goes to sleep.
- **Pairing** is a **secret handshake**. Strangers can't use your robot. Only
  people you approve (you!) can talk to it.

### Your robot vs. your teacher's robot

You'll build the **same kind** of robot, but with **your own** pieces:

| | Teacher | You |
|---|---|---|
| Telegram bot | the teacher's bot (`@zubeinsight_bot`) | **your own new bot** (you'll make it in Step 7) |
| Bot token | the teacher's (secret!) | **your own** |
| AI API key | the teacher's (secret!) | **your own** (or one your teacher gives you privately) |
| OpenClaw version | 2026.10.4 | 2026.10.4 (exactly the same) |
| Computer | the teacher's | **yours** |

> 🚫 Never use someone else's bot token. Two robots can't share one Telegram phone.
> If they try, they'll steal each other's messages.

---

## The golden rules (read these first!)

1. **Always use the project's helper script** `.\integrations\openclaw\openclaw.ps1 ...`.
   Don't type just `openclaw ...` on its own.
2. **Never run `npm install` yourself** inside the `integrations\openclaw` folder.
   The install script does it the safe way.
3. **Never paste secret keys or tokens** into chats, emails, screenshots, or code
   files. Only type them into the hidden prompts this guide shows you.
4. **Only run one installer at a time**, and let it finish.
5. **Copy commands exactly**, including the dot and backslash at the start: `.\`

---

## Your progress checklist

Tick each box as you finish it.

- [ ] **Step 1:** Check your computer is ready
- [ ] **Step 2:** Install Node.js
- [ ] **Step 3:** Put the project folder on your computer
- [ ] **Step 4:** Open PowerShell in the project folder
- [ ] **Step 5:** Install OpenClaw (the robot's body)
- [ ] **Step 6:** Create the project settings
- [ ] **Step 7:** Make your own Telegram bot
- [ ] **Step 8:** Give the robot its brain (AI model + API key)
- [ ] **Step 9:** Give the robot its Telegram phone (bot token)
- [ ] **Step 10:** Switch the robot ON
- [ ] **Step 11:** Say hi and get a pairing code
- [ ] **Step 12:** Approve yourself (the secret handshake)
- [ ] **Step 13:** Chat with your robot! 🎉

---

## Step 1: Check your computer is ready

You need:

- A computer with **Windows 10 or Windows 11**
- **Internet** (the install downloads about 300 MB)
- At least **2 GB of free space** on your C: drive
- **Telegram** on your phone or computer, with an account
- An **AI API key**, or permission to create one (Step 8 explains this)
- About **1 hour** for the first setup

> 💡 Install everything on your computer's normal **C: drive**, **not** on a USB stick.
> Your teacher found out the hard way: installing onto a USB stick took **more
> than 3 hours**. On the C: drive it takes about **5–10 minutes**.

---

## Step 2: Install Node.js

OpenClaw is built with a tool called **Node.js**, so you need it first. It's like
installing the engine before you can drive the car.

1. Open your web browser and go to: **<https://nodejs.org/en/download>**
2. Choose **version 24** (it says **v24.x.x**, "LTS").
   Your teacher uses **v24.18.0**. Any v24 that is **v24.16.0 or newer** works.
3. Download the **Windows Installer (.msi)** for **x64**.
4. Open the downloaded file and click **Next → Next → Next → Install**.
   Leave all the settings as they are. If Windows asks "Do you want to allow this
   app to make changes?", click **Yes**.
5. When it finishes, click **Finish**.
6. **Restart your computer.** (This makes sure Windows can find Node.js.)

### Check it worked

Open PowerShell (press the **Windows key**, type `PowerShell`, press **Enter**) and type:

```powershell
node --version
```

✅ **You should see:** `v24.` followed by numbers, for example `v24.18.0`.

Then type:

```powershell
npm --version
```

✅ **You should see:** a number like `11.5.2` (any number is fine).

❌ If it says `node is not recognized...`, restart the computer and try again.
If it still fails, reinstall Node.js.

---

## Step 3: Put the project folder on your computer

Your teacher will give you a folder called **`zubeinsight_ai`**, on a USB stick
or as a `.zip` file.

1. Copy the `zubeinsight_ai` folder to the **root of your C: drive**, so the
   folder is exactly at:

   ```
   C:\zubeinsight_ai
   ```

   - If you got a **.zip**: right-click it → **Extract All...** → extract to `C:\`.
     Make sure you end up with `C:\zubeinsight_ai`, **not**
     `C:\zubeinsight_ai\zubeinsight_ai`.
2. Open the folder and check these files exist:

   ```
   C:\zubeinsight_ai\integrations\openclaw\install.ps1
   C:\zubeinsight_ai\integrations\openclaw\openclaw.ps1
   C:\zubeinsight_ai\integrations\openclaw\initialize.ps1
   C:\zubeinsight_ai\integrations\openclaw\configure-telegram.ps1
   C:\zubeinsight_ai\integrations\openclaw\lock\package-lock.json
   ```

> 💡 The `lock\package-lock.json` file is a shopping list that makes sure you
> download **exactly the same** pieces your teacher has. Don't delete it.

---

## Step 4: Open PowerShell in the project folder

You'll type commands into a window called **PowerShell**.

1. Press the **Windows key**, type `PowerShell`, and press **Enter**.
   *(Or, if you use VS Code: **File → Open Folder** → choose `C:\zubeinsight_ai`,
   then **Terminal → New Terminal**.)*
2. Type this and press **Enter**:

   ```powershell
   cd C:\zubeinsight_ai
   ```

3. Allow this project's scripts to run (you only do this **once** per computer):

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

   If it asks a question, type `Y` and press **Enter**.

4. Unlock the project files (needed if they came from a zip, email or download;
   harmless otherwise):

   ```powershell
   Get-ChildItem -Recurse .\integrations\openclaw | Unblock-File
   ```

✅ **You should see:** the line before your cursor ends with

```
PS C:\zubeinsight_ai>
```

> 💡 **How to type a command:** type it (or copy it from this guide), then press
> **Enter**. Wait until you see `PS C:\zubeinsight_ai>` again before typing the next
> one. That means the computer has finished.
>
> 💡 **Every time** you open a new PowerShell window for this project, first type
> `cd C:\zubeinsight_ai`.

---

## Step 5: Install OpenClaw (the robot's body)

Type:

```powershell
.\integrations\openclaw\install.ps1
```

Now **wait**. You'll see many lines starting with `npm http ...`. That's normal: it's
downloading the robot's parts. It usually takes **5–10 minutes** (longer on slow
internet). **Don't close the window** and don't start another installer.

> 💡 If you see yellow `npm warn deprecated ...` lines, ignore them. They're harmless.

✅ **You should see** (near the end):

```
added 412 packages in ...
OpenClaw 2026.10.4 (383c124)
OpenClaw 2026.10.4 (383c124)
Installation verified at C:\Users\<your name>\AppData\Local\zanyra-mini\openclaw\runtime. Project credentials were not changed.
```

### Double-check

```powershell
.\integrations\openclaw\openclaw.ps1 --version
```

✅ **You should see:** `OpenClaw 2026.10.4 (383c124)`. Exactly the same as your teacher.

> 💡 Running `install.ps1` again later is safe. If everything is fine it just says
> `This version is already installed and starts successfully. No download needed.`

---

## Step 6: Create the project settings

This creates the robot's settings file. It picks door (port) number **19789**
and makes a secret password for the gateway.

```powershell
.\integrations\openclaw\initialize.ps1
```

✅ **You should see:**

```
Created isolated project configuration on port 19789. No Telegram account or model credentials were imported.
```

(If you run it again it says `Existing project configuration preserved.` That's fine too.)

---

## Step 7: Make your own Telegram bot

Now you'll create your robot's phone number, using Telegram's official bot-maker,
**BotFather**.

1. Open **Telegram**.
2. In the search bar, type **`@BotFather`**. Pick the one with the **blue tick ✔️**.
3. Tap **Start** (or send `/start`).
4. Send: **`/newbot`**
5. BotFather asks for a **name**. This is the friendly name people see.
   Example: `Ada Insight Robot`
6. BotFather asks for a **username**. This must:
   - be unique (nobody else can have it),
   - end with **`bot`**,
   - use only letters, numbers and underscores `_`.

   Example: `ada_insight_bot`. If it says the name is taken, try another one.
7. BotFather says **"Done! Congratulations..."** and shows a **token** that looks like:

   ```
   1234567890:ABCdefGhIJKlmNoPQRsTUVwxyZ
   ```

8. **Write down your bot's username** (for example `ada_insight_bot`). You'll need it in Step 9.
9. Keep the BotFather chat open. You'll copy the token in Step 9.

> 🔒 The token is the **key to your bot**. Anyone who has it can control your bot.
> Don't screenshot it, don't send it to anyone, don't paste it into chats.

---

## Step 8: Give the robot its brain (AI model + API key)

The robot needs an AI model to think. For that you need an **API key**. It works
like a library card that proves you're allowed to use the brain.
**Using an API key can cost money**, so ask your teacher which provider and key to use.

### 8a. Get your API key

*(If your teacher gives you a key privately, skip to 8b.)*

1. Go to the AI provider's website and log in. Your teacher uses **OpenRouter**:
   <https://openrouter.ai/keys>
2. Open the **API Keys** page and click **Create Key**.
3. Name it something like `my-openclaw-robot`.
4. **Copy the key.** Keep it secret, like a password.

### 8b. Tell the robot about the brain

Type:

```powershell
.\integrations\openclaw\openclaw.ps1 configure --section model
```

A little menu appears. How to use it:

- **Arrow keys ↑ ↓** move between choices
- **Space** ticks a box (if there are boxes)
- **Enter** chooses or confirms

Then:

1. Choose the AI provider your teacher uses: **OpenRouter**. Then choose the auth
   method **OpenRouter API key**.
2. When it asks for the **API key**, paste it:
   - in VS Code's terminal: **Ctrl + V**
   - in a normal PowerShell window: **right-click** with the mouse
3. If it asks for a model, just accept the default and finish the wizard.
   (Typing a model name in this menu doesn't always get saved. We set the model
   properly in 8c instead.)

> ⚠️ We use `--section model` so the wizard **only** asks about the brain. If you
> ever see a question about installing a **service** or **daemon**, choose
> **No / Skip**. In this project we switch the robot on by hand.

✅ **Done when:** the wizard finishes without a red error message.

### 8c. Choose the same brain as your teacher (DeepSeek)

Your teacher's robot uses the model **DeepSeek V4 Flash** through OpenRouter. Set
yours to the exact same one:

```powershell
.\integrations\openclaw\openclaw.ps1 models set openrouter/deepseek/deepseek-v4-flash
```

> 💡 If you see a yellow or red line saying `slow SQLite transaction`, ignore it.
> It's only a warning.

### 8d. Test the brain

```powershell
.\integrations\openclaw\openclaw.ps1 infer model run --local --prompt "Say: my robot brain works"
```

Wait (the first time can take a minute or two).

✅ **You should see** something like:

```
provider: openrouter
model: deepseek/deepseek-v4-flash
outputs: 1
my robot brain works
```

❌ If you see `ConnectTimeoutError` or `fetch failed`, your internet hiccupped.
Just run the test again.
❌ If you see `401` or `unauthorized`, the API key is wrong. Redo Step 8b with the
correct key.

---

## Step 9: Give the robot its Telegram phone (bot token)

Type this, but **replace `YOUR_BOT_USERNAME`** with your bot's username from
Step 7 (without the `@`):

```powershell
.\integrations\openclaw\configure-telegram.ps1 -ExpectedUsername YOUR_BOT_USERNAME
```

Example: `.\integrations\openclaw\configure-telegram.ps1 -ExpectedUsername ada_insight_bot`

> ⚠️ Don't forget the `-ExpectedUsername ...` part! Without it, the script expects
> the **teacher's** bot and will refuse your token.

It says:

```
Paste the BotFather token for @ada_insight_bot (hidden):
```

1. Go to BotFather in Telegram and copy your token.
2. Paste it by **right-clicking** inside the terminal (works in VS Code and in
   PowerShell). In VS Code, **Ctrl + Shift + V** also works. Plain **Ctrl + V** may
   paste nothing in this hidden prompt.
3. **You will see NOTHING appear on the screen.** That's normal! It's hidden on
   purpose, like a password. **Paste it only once.**
4. Press **Enter**.

The script asks Telegram to confirm the token really belongs to your bot.

✅ **You should see:**

```
Verified and configured @ada_insight_bot for this project. Direct messages require pairing; groups are disabled.
The gateway has not been started. Model configuration and a running gateway are required before the bot can reply.
```

(With **your** bot's name instead of `ada_insight_bot`.)

❌ If it says `That does not look like a BotFather token` or
`The token does not belong to @...`, you either copied the wrong thing, pasted it
twice, or typed the username wrong. Run the command again carefully.

---

## Step 10: Switch the robot ON (start the gateway)

### 10a. Check the robot's door is free

```powershell
Get-NetTCPConnection -LocalPort 19789 -State Listen -ErrorAction SilentlyContinue
```

✅ **If nothing is printed**, the door is free. Carry on!
❌ If something **is** printed, something is already using door 19789. Maybe the
robot is already running in another window. Close that window, or ask your teacher.

### 10b. Start the robot

```powershell
.\integrations\openclaw\openclaw.ps1 gateway run --port 19789
```

Lots of text appears. When it stops scrolling and just waits, **the robot is ON
and listening.** 🎉

> ⚠️ **Leave this window open!** Closing it puts the robot to sleep.
> This is now "the robot's window". Don't type anything else in it.
>
> If Windows asks whether to allow **Node.js** through the **firewall**, you can
> click **Cancel**. The robot only needs your own computer and the internet.

---

## Step 11: Say hi and get a pairing code

1. Open **Telegram**.
2. Search for **your** bot's username (for example `@ada_insight_bot`) and open it.
3. Tap **Start**, or send `hi`.
4. Because you're not approved yet, the bot replies with a **pairing code**, a
   short code like `ABCD1234`. That's the secret handshake request. Copy it or
   write it down.

---

## Step 12: Approve yourself (the secret handshake)

You need a **second PowerShell window**, because the first one is busy being the robot.

1. Open a new PowerShell window (or click **+** in VS Code's terminal panel).
2. Go to the project:

   ```powershell
   cd C:\zubeinsight_ai
   ```

3. See who is asking to pair:

   ```powershell
   .\integrations\openclaw\openclaw.ps1 pairing list telegram
   ```

   ✅ **You should see** your request, with the code from Step 11.

4. Approve it. Replace `YOUR_PAIRING_CODE` with your real code:

   ```powershell
   .\integrations\openclaw\openclaw.ps1 pairing approve telegram YOUR_PAIRING_CODE
   ```

   Example: `.\integrations\openclaw\openclaw.ps1 pairing approve telegram ABCD1234`

> 🔒 Only approve codes **you** asked for. If you see a request you don't recognize,
> **don't** approve it. That would let a stranger use your robot and your API key.

---

## Step 13: Chat with your robot! 🎉

Go back to Telegram and send your bot a message:

```
Hello! What can you do?
```

It replies. **You built your own AI Telegram robot!** 🤖🎉

Show your teacher. Your result should match theirs: the same OpenClaw version
(2026.10.4), the same kind of replies (if you picked the same AI model), and
only approved people can chat with it.

---

## Everyday use (after the setup is finished)

You only do Steps 1–9, 11 and 12 **once**. After that, whenever you want your robot:

**Switch it ON:**

```powershell
cd C:\zubeinsight_ai
.\integrations\openclaw\openclaw.ps1 gateway run --port 19789
```

Leave the window open.

**Switch it OFF:** click inside the robot's window and press **Ctrl + C**. Wait
until `PS C:\zubeinsight_ai>` appears again.

**Handy checks** (in a second window, while the robot is ON):

```powershell
.\integrations\openclaw\openclaw.ps1 status     # is the robot healthy?
.\integrations\openclaw\openclaw.ps1 doctor     # look for problems and suggest fixes
```

> 💡 The robot only answers while your computer is on and the robot window is open.
> If you shut down the computer, switch the robot on again next time.

---

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| `node is not recognized...` | Node.js isn't installed, or Windows can't find it yet | Restart the computer. Still broken? Redo Step 2. |
| `...cannot be loaded because running scripts is disabled on this system` | Windows is blocking scripts | Do Step 4, parts 3 and 4, again |
| `...is not digitally signed...` | The files are still marked as downloaded | Run `Get-ChildItem -Recurse .\integrations\openclaw \| Unblock-File` |
| `The term '.\integrations\openclaw\install.ps1' is not recognized` | You're in the wrong folder | Type `cd C:\zubeinsight_ai` first |
| `Local OpenClaw is not installed on this computer. Run install.ps1 in this folder first.` | The robot's body is missing | Do Step 5 |
| `Installation failed...` or `npm error ...` during Step 5 | Usually internet trouble | Check your internet and run `.\integrations\openclaw\install.ps1` again. **Don't** run npm by hand. |
| `Another project installer is running.` | An installer is already working | Wait for it to finish. Don't start another one. |
| `The token does not belong to @zubeinsight_bot` | You forgot `-ExpectedUsername` | Redo Step 9 with `-ExpectedUsername YOUR_BOT_USERNAME` |
| `Telegram is already configured for this project.` | Step 9 is already done | Nothing to fix. Go to Step 10. |
| `Could not verify the token with Telegram.` | No internet, or a wrong token | Check the internet, copy the token again, retry Step 9 |
| The port check in Step 10a prints something | Door 19789 is already in use | Look for an open robot window and close it, then try again |
| The bot doesn't reply at all | The robot is OFF, or there's no brain | Is the robot window open (Step 10)? Did Step 8 finish without errors? |
| The bot only ever sends a pairing code | You aren't approved yet | Do Step 12 |
| You accidentally shared your bot token | Someone else could control your bot | In BotFather: `/mybots` → your bot → **API Token** → **Revoke current token**. Then ask your teacher to help you save the new one. |
| You accidentally shared your API key | Someone could spend money with it | Delete the key on the provider's website, create a new one, redo Step 8 |

---

## Little dictionary

| Word | Simple meaning |
|---|---|
| **PowerShell / terminal** | The window where you type commands to the computer |
| **Command** | An instruction you type, then press Enter |
| **Node.js** | The engine that OpenClaw needs in order to run |
| **npm** | Node's delivery service. It downloads the robot's parts. |
| **OpenClaw** | The robot program |
| **AI model** | The robot's brain (e.g. Claude) |
| **API key** | Secret library card for using the brain |
| **BotFather** | Telegram's official bot for making and managing bots |
| **Bot token** | Secret password for controlling your Telegram bot |
| **Gateway** | The robot being switched ON and listening |
| **Port (19789)** | A numbered door on your computer the robot uses |
| **Pairing** | The secret handshake that lets only approved people talk to the robot |
| **Ctrl + C** | In the robot's window: "stop now, please" |

---

## Where your robot's files live (for the curious)

| What | Where |
|---|---|
| Project scripts | `C:\zubeinsight_ai\integrations\openclaw\` |
| Settings, bot token, robot's memory | `C:\Users\<your name>\AppData\Local\zanyra-mini\openclaw\state\` and `workspace\` |
| OpenClaw program files | `C:\Users\<your name>\AppData\Local\zanyra-mini\openclaw\` |

The `state` folder holds your **secrets**. Never share it, zip it up, or send it to anyone.
