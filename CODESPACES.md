# Work in GitHub Codespaces instead of your laptop

A **codespace** is a Linux computer in the cloud that GitHub runs for you. You open it in a browser, or in VS Code on your laptop. It has the same tools that the laptop setup pages ([macOS and Linux](SETUP-macos-linux.md), [Windows](SETUP-windows.md)) install (`git`, `uv`, Python, Claude Code) and this repository, already set up. So you need no WSL, no installs on your laptop, and no `uv sync` on the room's Wi-Fi.

Use this page **instead of** a laptop setup page: it replaces the installs, the repository, and the key setup there. It is a choice: a laptop set up with its setup page works the same way in every lab.

## Before you start

| You need | Why |
|---|---|
| A GitHub account (free) | The codespace belongs to your account. Make one at `https://github.com/signup` **before the workshop** |
| Your OpenRouter key | The instructor emails it to you. It starts with `sk-or-` |
| A browser (Chrome, Edge, Firefox, Safari), or VS Code | Where you work |
| Internet that works during the workshop | The codespace runs in the cloud. If the Wi-Fi stops, you cannot work in it |

### What it costs: nothing, if you stay inside your free hours

A free GitHub account gets **120 core-hours** of codespaces every month. "Core-hours" means hours × the number of processor cores. The workshop codespace has **2 cores**, so you get **60 hours a month**.

| Use | Hours |
|---|---|
| A 3-day workshop, 8 hours a day | about 24 |
| Left for practice at home, that month | about 36 |

- **Choose the 2-core machine.** A 4-core machine uses your hours twice as fast, and the labs do not need it
- **Hours count only while the codespace runs.** Stop it at lunch and at the end of each day (step 5)
- **Open the same codespace each day.** Do not make a new one every morning
- **When your free hours run out, the codespace stops.** GitHub does not charge you unless you add a payment card. The hours start again at the beginning of the next month
- See how many hours you used: GitHub, then **Settings**, then **Billing and licensing**

## 1. Save your key as a Codespaces secret

A **Codespaces secret** is a value that GitHub keeps for you and gives to your codespace as an environment variable. Your key goes here, not into a file, so it is never in the repository.

1. On GitHub, open **Settings**, then **Codespaces** (in the left menu, under "Code, planning, and automation")
2. Under **Secrets**, click **New secret**
3. **Name:** `OPENROUTER_API_KEY`. **Value:** your key, starting with `sk-or-`
4. **Repository access:** choose the workshop repository, `timdavidlee/ink-2026-winter-installer`. If it is not in the list, skip this step: GitHub asks for the key when you create the codespace in step 2, and saves it for you
5. Click **Add secret**

If you skip this step, GitHub asks for the key when you create the codespace in step 2. Saving it here is better: you type it once, and every codespace you make later gets it.

## 2. Create your codespace (once)

1. Sign in to GitHub, then open the workshop repository: [https://github.com/timdavidlee/ink-2026-winter-installer](https://github.com/timdavidlee/ink-2026-winter-installer). It is public: you need no invite
2. Click the green **Code** button, then the **Codespaces** tab
3. Click the **…** menu, then **New with options…**
   - **Machine type:** **2-core**
   - Leave the other choices as they are
4. Click **Create codespace**

A browser tab opens with VS Code inside it. The first start takes **about 5 minutes**: the terminal at the bottom shows `Installing uv`, then `Installing the lab's packages (uv sync)`, then `Installing Claude Code`. Wait for `== Done`.

After the first start, the codespace keeps your files and your installs. Starting it again takes about 30 seconds.

**Your edits stay in your codespace.** You cannot push to the workshop repository, and you do not need to. If you want your work on GitHub, `git push` offers to make a copy of the repository under your own account (a **fork**), and pushes there.

## 3. Browser or VS Code on your laptop

The codespace is the same in both. Pick one:

| How | You need | The lesson site |
|---|---|---|
| **The browser** (opens from step 2) | Nothing more | Open it from the **Ports** tab (step 4) |
| **VS Code on your laptop** | VS Code, and its **GitHub Codespaces** extension (`github.codespaces`) | `http://127.0.0.1:8602/` works as written in the labs |

To move to VS Code on your laptop: in the browser codespace, click the menu at the top left (three lines), then **Open in VS Code Desktop**.

## 4. Check it

Open a terminal in the codespace: **Terminal**, then **New Terminal**. Every command in the labs goes here, the same as on a laptop.

**The lab runs offline.** No key needed:

```bash
uv run lab agent_anatomy_101 starter.py --offline
```

The first lab's starter prints a recorded run.

**The lesson site opens.** From the repository's root folder:

```bash
cd /workspaces/ink-2026-winter-installer
uv run lab-site
```

- **In the browser:** a message appears at the bottom right, "Your application running on port 8602 is available". Click **Open in Browser**. Or open the **Ports** tab (next to Terminal), find **Lesson site**, and click the globe icon. The address looks like `https://<your-codespace>-8602.app.github.dev/`. Only you can open it: GitHub asks you to sign in
- **In VS Code on your laptop:** open `http://127.0.0.1:8602/`

Stop the site with Ctrl+C.

**Your key works.** From the repository's root folder:

```bash
uv run python hello_agent_world.py
```

You should see two `Tool:` lines and an answer, as in [the setup page, "Check the key"](SETUP-macos-linux.md#44-check-the-key-hello-agent-world). The lab code finds your key in the secret from step 1, so you do not need a `.env` file.

**Claude Code works through OpenRouter.** Type `claude` in the terminal, then `/status`. You should see:

```text
Auth token: ANTHROPIC_AUTH_TOKEN
Anthropic base URL: https://openrouter.ai/api
```

The codespace already sets these values. You do **not** edit `~/.bashrc` as in the laptop setup pages. Use `claude` in the terminal for the labs. The Claude Code panel is installed too, but if it asks you to log in, close it and use the terminal.

Once Claude Code works, `/check-setup` in Claude Code runs all these checks for you.

## 5. Every day of the workshop

| When | Do this |
|---|---|
| **Start of the day** | Open `https://github.com/codespaces` and click **your** codespace. Do not create a new one |
| **Lunch, and the end of the day** | Stop it: on `https://github.com/codespaces`, click the **…** next to your codespace, then **Stop codespace**. Or inside the codespace, open the Command Palette (Cmd+Shift+P or Ctrl+Shift+P) and type **Codespaces: Stop Current Codespace** |
| **If you forget** | It stops by itself after 30 minutes with no typing. Those 30 minutes still use your hours |

A lab that runs servers (`mcp`, `tool_management`, `product_specs`) works as its `LAB.md` says. Open a second terminal with the **+** in the terminal panel when a step says to keep a server running. The lab agent and Claude Code reach the servers at `127.0.0.1` inside the codespace. If a lab's web page should open in your browser, use the **Ports** tab, as for the lesson site.

## After the workshop

- **Your codespace is not kept forever.** GitHub deletes a stopped codespace after about 30 days with no use. Keep your own copy on your laptop: `git clone` it (the setup pages, part 2)
- **Save your work** before it is deleted. In the codespace, right-click a file or folder in the file list, then **Download…**
- Every lab still runs with `--offline` and no key, in the codespace or on your laptop

## Common problems

| What you see | Cause | Fix |
|---|---|---|
| There is no **Codespaces** tab under the **Code** button | You are not signed in to GitHub | Sign in, then open the repository again |
| `uv: command not found` | The first start has not finished, or it failed | Wait for `== Done`. If it failed, run `bash .devcontainer/post-create.sh` in the terminal, then open a new terminal |
| `hello_agent_world.py` says "OpenRouter API key not found" | No `OPENROUTER_API_KEY` secret, or it is not given to this repository | Do step 1 again, then stop the codespace and start it again, so it reads the secret |
| Claude Code asks you to log in, or `/status` shows no OpenRouter base URL | The secret was added after the codespace started | Stop the codespace and start it again |
| The lesson site does not open from the Ports tab | The site is not running, or the port is set to another protocol | Check that `uv run lab-site` is still running in a terminal. In the Ports tab, right-click port 8602, then **Change Port Protocol**, then **HTTP** |
| "You have used all your included hours" | 60 hours on a 2-core machine are used up for this month | Work on your laptop with its setup page until next month |
| The codespace is slow to type in | Distance to the cloud data center, or the room's Wi-Fi | Use VS Code on your laptop (step 3): typing stays on your laptop |
