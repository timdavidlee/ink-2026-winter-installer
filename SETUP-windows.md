# Set up your laptop: Windows (WSL 2)

Do this **before the workshop**. The first install downloads several hundred MB, and the room's Wi-Fi cannot carry that for everyone at once. No class time goes to setup.

When you finish, your laptop has a Linux shell (Ubuntu, through WSL 2) with `git`, `uv`, and Claude Code, VS Code connected to it, and this repository inside it. After that, every lab command is the same on every laptop.

On macOS or Linux, use [SETUP-macos-linux.md](SETUP-macos-linux.md) instead.

**Every part has a number, such as 2.2, and its steps are numbered 1, 2, 3.** Do them in order. If a step fails, tell the instructor the part and the step ("stuck on 2.2, step 2") and copy the last lines of the error. "Common problems", at the end, has the usual fixes.

**Why WSL:** WSL gives Windows a Linux shell, so the lab commands (`cat`, `curl`) work as written. Windows without WSL (PowerShell or Command Prompt) is not supported. Some labs may run, but the lab steps are written for a Unix shell. If your company blocks WSL, tell the instructor before the day.

**Two terminals.** Windows has two, and they look alike. Check which one you are in before you type a command:

| Terminal | Its prompt looks like | Use it for |
|---|---|---|
| **PowerShell** | `PS C:\Users\you>` | Only part 1.1 (`wsl --install`). Nothing else |
| **Ubuntu** | `you@LAPTOP:~$` | Every other step. Open **Ubuntu** from the Start menu, or VS Code's terminal once VS Code's bottom-left corner says **WSL: Ubuntu** |

Every command box below is for the Ubuntu terminal, except the one in part 1.1. If a command fails with `is not recognized as the name of a cmdlet`, you are in PowerShell: open Ubuntu and type it again.

**One more rule:**

- Keep this repository in the Linux home folder (`~/`), never under `/mnt/c/`. Files on the Windows drive are slow from WSL

## 1. Tools

You do not install Python yourself: `uv sync` in part 2.2 downloads Python 3.13 or newer if your laptop has none.

### 1.1 WSL and Ubuntu

1. Open **PowerShell** as administrator (the only step that uses PowerShell) and run:

   ```powershell
   wsl --install -d Ubuntu
   ```

2. Restart Windows.
3. Open **Ubuntu** from the Start menu, and create the Ubuntu user that it asks for.

### 1.2 VS Code

1. Install [VS Code](https://code.visualstudio.com/) on Windows.
2. In VS Code, install the **WSL** extension (`ms-vscode-remote.remote-wsl`).

### 1.3 git and curl

1. In the Ubuntu terminal, install them:

   ```bash
   sudo apt update && sudo apt install -y git curl unzip
   ```

2. Check it: `git --version` prints a version number.

### 1.4 uv

uv installs Python and the lab's packages.

1. Run:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Open a new Ubuntu terminal.
3. Check it: `uv --version` prints a version number.

### 1.5 Claude Code: the `claude` command

Claude Code has two parts: the command-line program (this part) and the VS Code extension (part 1.6). It needs Ubuntu 20.04 or newer (WSL's Ubuntu counts) and VS Code 1.94 or newer. It does not need Node.js. Do both parts **inside WSL**: the terminal is Ubuntu, and VS Code's bottom-left corner says **WSL: Ubuntu**.

1. Run:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

2. Open a new Ubuntu terminal.
3. Check it: `claude --version` prints a version number, such as `2.1.211 (Claude Code)`. If it says `claude: command not found`, open a new Ubuntu terminal and try again.

### 1.6 Claude Code: the VS Code extension

1. In VS Code, open the Extensions view: Ctrl+Shift+X.
2. Search for **Claude Code**. The one to install is by Anthropic, and its ID is `anthropic.claude-code`. Click **Install**. If VS Code offers **Install in WSL: Ubuntu**, choose that.
3. Open the panel: click **Claude Code** in the status bar at the bottom right, or the spark icon at the top right of an open file. Or open the Command Palette (Ctrl+Shift+P) and type "Claude Code".
4. **Don't log in yet.** The panel may show a sign-in screen. Close it for now: part 4.2 connects Claude Code to your OpenRouter key, and you need no Claude account for the workshop.

You can use Claude Code in two places, and the labs work in both: the panel, or `claude` typed in VS Code's terminal (Terminal, then New Terminal). With **WSL: Ubuntu** in VS Code's corner, that terminal is an Ubuntu terminal.

## 2. The repository

The labs are in a public GitHub repository: https://github.com/timdavidlee/ink-2026-winter-installer. You need no GitHub account to download it.

### 2.1 Download the labs with git

1. Clone it in your Linux home folder (`~`), not under `/mnt/c/`: the labs must be on the Linux side. In the Ubuntu terminal:

   ```bash
   cd ~
   git clone https://github.com/timdavidlee/ink-2026-winter-installer.git ink-2026-winter-ai-course
   ```

You now have one folder: `ink-2026-winter-ai-course`. This folder is "the repository" in every step below.

**If `git clone` fails** (GitHub is blocked on your network), ask the instructor for the ZIP file, named like `ink-2026-winter-ai-course-v251.zip`. Then copy the ZIP from Windows into `~` (`cp /mnt/c/Users/<you>/Downloads/ink-2026-winter-ai-course-*.zip ~`, with your Windows user name in place of `<you>`), and run `cd ~ && unzip ink-2026-winter-ai-course-*.zip`. Its folder has the version in its name, `ink-2026-winter-ai-course-v251`: use that name in place of `ink-2026-winter-ai-course` below.

### 2.2 Install the lab's packages

1. Go into the folder:

   ```bash
   cd ink-2026-winter-ai-course
   ```

2. Install the packages:

   ```bash
   uv sync
   ```

### 2.3 Open it in VS Code

1. In the same Ubuntu terminal, run `code .`
2. The bottom-left corner of VS Code must say **WSL: Ubuntu**.

### 2.4 Get the latest lessons

The instructor fixes and adds lesson content during the course. The top of `README.md`, under the title, says which version you have, such as **Version v258**. To get the latest:

1. In the Ubuntu terminal, in the repository's folder:

   ```bash
   git pull
   uv sync
   ```

2. You should see a list of changed files, or `Already up to date.` Your own work stays: `git pull` never overwrites a file you changed.
3. Open the lesson page again in the browser (or press F5) to see the new content.

**If `git pull` says** `Your local changes to the following files would be overwritten by merge` and `Aborting`: nothing changed. The new version changes a file that you edited too. Get the new version into a second folder beside the old one instead:

```bash
cd ~
git clone https://github.com/timdavidlee/ink-2026-winter-installer.git ink-2026-winter-ai-course-2
```

Then copy your `.env` file into the new folder, and any `starter.py` you want to keep. In the new folder, run `uv sync`, then `code .` to open it. For the next version, use `-3`, and so on.

If you used the ZIP (part 2.1), there is no `git pull`: ask the instructor for the newer ZIP and unzip it beside the old folder.

## 3. Check it

These two checks need no API key and no Wi-Fi. Once Claude Code works (part 4), `/check-setup` in Claude Code runs them for you, with the key checks too.

### 3.1 Run the first lab offline

1. In the Ubuntu terminal, in the repository's folder, run the first lab's starter. It prints a recorded run:

   ```bash
   uv run lab agent_anatomy_101 starter.py --offline
   ```

2. `uv run lab <lab> <script>` works from any folder inside the repository: it goes to the lab's folder for you. `uv run lab` lists the labs

### 3.2 Open the lesson site

1. In the Ubuntu terminal, in the repository's folder, start the site:

   ```bash
   uv run lab-site
   ```

2. Open http://127.0.0.1:8602/ in a browser on Windows. You should see the lesson pages.
3. Stop the site with Ctrl+C.

## 4. Your key

**The instructor emails you one OpenRouter API key before the workshop.** It starts with `sk-or-`. You do not need an OpenRouter account, and you do not need to pay. If no email has arrived the day before, check your spam folder, then write to the instructor.

The key pays for two things:

| What | Where the key goes | Part |
|---|---|---|
| **The lab's own model calls**: any lab command you run without `--offline` | `.env` in the repository's root folder | 4.1 |
| **Claude Code**, which you work with in every lab | Your shell profile | 4.2 |

The key is yours alone. Never commit it, never paste it into a chat or a screenshot, and do not forward the email.

### 4.1 The lab's own model calls

1. In the Ubuntu terminal, in the repository's root folder, copy `.env.example` to `.env`:

   ```bash
   cp .env.example .env
   ```

2. Open `.env` in VS Code and put the key after `OPENROUTER_API_KEY=`. Save the file. Git ignores `.env`.

### 4.2 Claude Code through OpenRouter

1. Open your shell profile in VS Code: `code ~/.bashrc` in the Ubuntu terminal.
2. Add these lines at the end, in this order, with your key in the first line. Then save the file.

   ```bash
   export OPENROUTER_API_KEY="<your key>"
   export ANTHROPIC_BASE_URL="https://openrouter.ai/api"
   export ANTHROPIC_AUTH_TOKEN="$OPENROUTER_API_KEY"
   export ANTHROPIC_API_KEY=""
   export ANTHROPIC_DEFAULT_SONNET_MODEL="anthropic/claude-sonnet-5.5"
   export ANTHROPIC_DEFAULT_OPUS_MODEL="anthropic/claude-sonnet-5.5"
   export ANTHROPIC_DEFAULT_HAIKU_MODEL="anthropic/claude-haiku-5.5"
   export CLAUDE_CODE_MAX_OUTPUT_TOKENS=16000
   ```

   - The key line must come first: the third line copies the key from it
   - The base URL is `https://openrouter.ai/api`, with no `/v1` at the end
   - `ANTHROPIC_API_KEY` must be an empty string. If the line is missing, Claude Code may ask you to log in to Anthropic
   - The three model lines set the model: Claude Code runs on Sonnet 5.5. The cost that each `LAB.md` gives for Claude Code was measured with these settings
   - The last line limits one Claude Code reply to 16,000 tokens. Without it, Claude Code asks for up to 128,000, and OpenRouter checks that your key could pay for that much (about $1.28) before every reply. With a daily limit on your key, Claude Code would stop with error 402 long before the money is spent. Lab replies are much shorter, so the limit changes nothing else
   - After any change to these lines, later too: quit VS Code fully, open a new Ubuntu terminal, and start Claude Code again. Claude Code reads them only when it starts. You don't need to restart the computer

3. Quit VS Code fully, open a new Ubuntu terminal, go to the repository, and open it again with `code .`, so that VS Code reads the new profile.
4. Check it: run `claude` in VS Code's terminal, then type `/status`. You should see these two lines:

   ```text
   Auth token: ANTHROPIC_AUTH_TOKEN
   Anthropic base URL: https://openrouter.ai/api
   ```

5. Only if you logged in to Claude Code with a Claude account before: type `/logout`, close `claude`, and start it again.

### 4.3 Only if the Claude Code panel still asks you to log in

1. Open VS Code's Settings (Ctrl+,), search for "Claude Code login", and tick **Disable Login Prompt**.
2. Give Claude Code the same values in its own settings file, `~/.claude/settings.json` in Ubuntu, which the panel and the `claude` command share. Open it with `code ~/.claude/settings.json` and write this, with your key in place of `<your key>`. This file does not read `$OPENROUTER_API_KEY`, so the key itself goes here:

   ```json
   {
     "env": {
       "ANTHROPIC_BASE_URL": "https://openrouter.ai/api",
       "ANTHROPIC_AUTH_TOKEN": "<your key>",
       "ANTHROPIC_API_KEY": "",
       "ANTHROPIC_DEFAULT_SONNET_MODEL": "anthropic/claude-sonnet-5.5",
       "ANTHROPIC_DEFAULT_OPUS_MODEL": "anthropic/claude-sonnet-5.5",
       "ANTHROPIC_DEFAULT_HAIKU_MODEL": "anthropic/claude-haiku-5.5",
       "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "16000"
     }
   }
   ```

   This file is in your home folder, not in the repository, so git never sees it.

3. Close the panel and open it again.

Claude Code in VS Code's terminal (`claude`) works the same as the panel for every lab step.

### 4.4 Check the key: hello, agent world

1. With the key in `.env`, run this in the Ubuntu terminal, from the repository's root folder:

   ```bash
   uv run python hello_agent_world.py
   ```

2. Check the output. It asks a small LangChain agent one question. The agent calls two tools on your laptop and answers:

   ```text
   You are talking to Claude Haiku 5.5 (anthropic/claude-haiku-5.5) through OpenRouter.
   You:   What time is it here, in which timezone, and what system am I running on?
   Tool:  get_local_timezone()
   Tool:  get_system_info()
   Agent: I'm Claude Haiku 5.5, running through OpenRouter. It's 4:43 PM in PST (UTC-8), and the
          machine runs Linux on an x86_64 processor with Python 3.14. Like a good espresso, your
          laptop is ready to brew.
   ```

   If you see the two `Tool:` lines and an answer, your key, the network, and the packages all work.

   - **The first line names the model.** Each run picks one of four small models at random: Claude Haiku 5.5, GPT-6 Luna, GLM 5.3 Flash, or DeepSeek V4.1 Flash. One OpenRouter key reaches all four
   - The words of the answer change from run to run, and so does the joke
   - One run costs well under one cent

3. Optional: in Claude Code, type `/check-setup`. It runs the checks from parts 3 and 4 and gives the fix for anything that fails.

### At home, after the workshop

- Every lab still runs with `--offline` and no key
- Claude Code needs a model. Use your own OpenRouter key with the lines in part 4.2, or remove those lines from your shell profile and log in to Claude Code with your own Claude account

## Common problems

| What you see | Part | Cause | Fix |
|---|---|---|---|
| Claude Code stops with error 402: "You requested up to 128000 tokens, but can only afford ..." | 4.2 | The `CLAUDE_CODE_MAX_OUTPUT_TOKENS=16000` line is missing, so Claude Code asks your key to cover a very long reply | Add the line to `~/.bashrc` (part 4.2), quit VS Code fully, and open it again from a new Ubuntu terminal. If it still says "can only afford" a small number, your key's limit for today is spent: it starts again at midnight UTC |
| `uv: command not found` in VS Code, but `uv` works in a terminal | 1.4 | VS Code was open before you installed uv | Quit VS Code fully, then run `code .` again from the Ubuntu terminal |
| `claude: command not found` | 1.5 | The terminal was open before you installed Claude Code | Open a new terminal, and check that it is the Ubuntu terminal |
| Everything is slow; `uv sync` takes minutes | 2.2 | The repository is under `/mnt/c/` | Download it again in `~/` (part 2.1) |
| Files in `.venv` are locked, at random | 2.2 | The repository is in a OneDrive folder | Move it out of the synced folder, into `~/` |
| `uv sync` or a live run times out on a work laptop | 2.2, 4.4 | A company proxy | Set the proxy up before the day. It cannot be fixed in the room |
| The VS Code corner does not say **WSL: Ubuntu** | 2.3 | The folder was opened from Windows Explorer | Close it, and open it with `code .` from the Ubuntu terminal |
| `UnicodeDecodeError` when a lab reads a data file | 3.1 | Windows Python outside WSL | Run the lab inside Ubuntu |
| `... is not recognized as the name of a cmdlet` | any | The command was typed in PowerShell | Open **Ubuntu** from the Start menu and type it there |
| Claude Code asks you to log in | 4.2 | The `ANTHROPIC_` lines are missing, or VS Code was open before you added them | Check the lines in `~/.bashrc` (4.2, step 2), then quit VS Code fully and open it again (step 3). If only the panel asks: part 4.3 |
| `/status` shows no OpenRouter base URL | 4.2 | An earlier Claude login is still in use | Type `/logout`, close `claude`, and start it again (4.2, step 5) |
| Claude Code says "model not found" | 4.2 | One of the three model lines is missing | Add all three model lines |
| `hello_agent_world.py` says "OpenRouter API key not found" | 4.4 | No `.env` in the repository's root folder, or no key in it | Do part 4.1 |
