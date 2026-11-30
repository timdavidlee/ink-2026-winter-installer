---
name: check-setup
description: Check that the participant's laptop is ready for the workshop - uv and Python, the packages, an offline lab run, the lesson site, the OpenRouter key with one live agent call, and Claude Code's connection. Reports pass or fail for each, with the fix. Use when the participant asks "is my setup right?", "am I ready?", or has a setup problem.
argument-hint: "[--no-live]"
allowed-tools: Read, Bash(uname *), Bash(uv --version), Bash(uv run python --version), Bash(uv run python -c *), Bash(uv run lab agent_anatomy_101 starter.py --offline), Bash(uv run lab-site --show *), Bash(test *), Bash(grep -cE *), Bash(uv run python hello_agent_world.py)
---

# Check my setup

The participant typed: `/check-setup $ARGUMENTS`

Run the checks below in order, from the repository's root folder, and report each one. Don't stop at the first failure: run every check you can, so the participant sees all the problems at once. Change no file and install nothing.

**Never print the key.** Don't read `.env`, don't `cat` it, and don't echo a variable that holds a key. The checks below only count lines and test whether a variable is set.

## The checks

| # | Check | Command | Passes when |
|---|---|---|---|
| 1 | The shell | `uname -sr` | It prints `Darwin` (macOS) or `Linux`. On Windows it must be Linux with `microsoft` in the line: that is WSL. Anything else (`MINGW`, `MSYS`, or the command is not found) means the terminal is not WSL |
| 2 | uv | `uv --version` | It prints a version |
| 3 | Python | `uv run python --version` | 3.13 or newer |
| 4 | The packages | `uv run python -c "import ink_2026_winter_ai_course, langchain, langchain_openrouter; print('ok')"` | It prints `ok` |
| 5 | A lab, offline | `uv run lab agent_anatomy_101 starter.py --offline` | The command ends with no error. "Not written yet" in the output is fine: the lab has not been done |
| 6 | The lesson site | From the root: `uv run lab-site --show agent_anatomy_101` | It prints JSON that starts with `"lab": "agent_anatomy_101"`. This reads the lab's files and starts no server |
| 7 | The key file | `test -f .env && grep -cE "^OPEN_?ROUTER_API_KEY=.+" .env` | It prints `1` or more. `0`, or nothing, means no key yet |
| 8 | The key, live | `uv run python hello_agent_world.py` | It prints two `Tool:` lines and an `Agent:` answer. This calls a real model once and costs well under one cent |
| 9 | Claude Code's connection | `uv run python -c "import os; print('token', 'set' if os.environ.get('ANTHROPIC_AUTH_TOKEN') else 'not set'); print('base URL', os.environ.get('ANTHROPIC_BASE_URL') or 'not set')"` (one command, as it is: it prints `set`, never the token) | It prints `token set` and `base URL https://openrouter.ai/api`. See the note below |

- **Skip check 8** when check 7 fails, or when the participant typed `--no-live`. Say that it was skipped, and why
- **Check 9 can fail for a good reason.** In the workshop, Claude Code runs through OpenRouter, so the token is set and the base URL is OpenRouter's. At home, a participant who logged in to Claude Code with their own Claude account sees `not set` for both, and that is fine: report it as "not set (fine with your own Claude account)", not as a failure. Since Claude Code is running this check, Claude Code works either way. When check 2, 3, or 4 fails, check 9 cannot run (it uses `uv run python`): report it as **skipped**, not as a failure

## The report

First, one line with the labs' version: read the file `VERSION` in the repository's root folder (a ZIP download has one; a git clone has none, and then say nothing).

Then a table, one row per check: the check, **pass**, **fail**, or **skipped**, and one short line of what you saw. Then:

- **All pass:** one line, "Your laptop is ready", and the first thing to do: open Agent Anatomy 101 (`/start-lesson-site agent_anatomy_101`)
- **Any fail:** for each failed check, the fix. Take it from the setup page for this laptop: `SETUP-windows.md` on WSL, `SETUP-macos-linux.md` otherwise. Read "Common problems" and the part that covers the check (on Windows: 1.1 for WSL, 1.4 for uv; on macOS and Linux: 1.2 for uv; on both: 2.2 for `uv sync`, part 4 "Your key" for checks 7 to 9). Name the part and the step, such as "part 2.2, step 2", so the participant can tell the instructor where they are stuck. Quote the fix; don't invent one. If the setup page has no fix for what you saw, show the error's last lines and say the participant should bring it to the instructor before the day

Common fixes, to recognize the case:

| What you saw | The fix is in |
|---|---|
| Check 1 is not WSL on Windows | `SETUP-windows.md`, part 1.1: install WSL, and open the folder with `code .` from Ubuntu |
| `uv: command not found` | Part 1.2 (macOS, Linux) or 1.4 (Windows), and "Common problems" (VS Code was open before uv was installed) |
| Check 4 fails with `ModuleNotFoundError` | Part 2.2, step 2: run `uv sync` at the repository's root folder |
| Check 7 prints `0` or nothing | Part 4.1: copy `.env.example` to `.env` and put the key in it |
| Check 8 fails with a 401 or "key" error | The key in `.env` is wrong or switched off: ask the instructor |
| Check 8 times out | The network: a company proxy or the Wi-Fi. "Common problems" in the setup page |

Use short sentences and plain words. Don't run anything that is not in the table.
