# Optional: use OpenCode instead of Claude Code

**OpenCode** is an open-source coding agent for the terminal, like Claude Code. It can use the same OpenRouter key and the same model. The lab prompts work the same way in it.

**This page is optional.** The workshop uses Claude Code, and the lesson pages and `LAB.md` files say "Claude Code". Use this page if you want to try OpenCode for a lab, or if Claude Code does not work on your laptop. Do the setup page for your laptop first ([macOS and Linux](SETUP-macos-linux.md), [Windows](SETUP-windows.md)), up to part 3: OpenCode replaces only Claude Code.

## What we tested

On 2026-11-30, the instructor ran the lab prompts in OpenCode 2.4.3 on macOS, without the interactive screen (`opencode run`):

| Test | Result |
|---|---|
| All of Agent Anatomy 101 (steps 1 to 10), OpenCode with Sonnet 5.5 | Every step's check passed, including the `--offline` replays. Cost $0.53. With Claude Code: about $0.88 |
| 9 prompts of the same lab: OpenCode with GPT-6.2 Sol, and with Gemini 4 Carbon | Every check passed. GPT-6.2 Sol cost a little less than Claude Code; Gemini 4 Carbon cost more |
| `/lab-status` | Works |

Not tested yet: the interactive screen (`opencode` with no command), Linux, and Windows (WSL).

## 1. Install OpenCode

- **macOS** (with [Homebrew](https://brew.sh)):

  ```bash
  brew install opencode
  ```

- **Linux, or Windows in the Ubuntu terminal (WSL):** OpenCode's own install script:

  ```bash
  curl -fsSL https://opencode.ai/install | bash
  ```

Check it: `opencode --version` prints a version number, such as `opencode v2.4.3`. If it says `command not found`, open a new terminal and try again.

## 2. Your key

OpenCode reads your key from `OPENROUTER_API_KEY` in your shell profile. It needs nothing else.

- **You did part 4.2 of your setup page:** the first line you added, `export OPENROUTER_API_KEY="<your key>"`, is the one OpenCode reads. Nothing to do.
- **You skipped Claude Code:** open your shell profile (`code ~/.zshrc` on macOS, `code ~/.bashrc` on Linux and WSL), add this line at the end with your key, save, and open a new terminal:

  ```bash
  export OPENROUTER_API_KEY="<your key>"
  ```

Your key also goes in `.env` for the lab's own model calls, as before (part 4.1 of your setup page).

## 3. The model, and asking before it acts

Make OpenCode's settings file, `~/.config/opencode/opencode.json`:

```bash
mkdir -p ~/.config/opencode
code ~/.config/opencode/opencode.json
```

Write this in it, and save:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "openrouter/anthropic/claude-sonnet-5.5",
  "permission": { "edit": "ask", "bash": "ask" }
}
```

- **`model`**: Sonnet 5.5 through OpenRouter, the model that Claude Code uses in the workshop. The costs in each `LAB.md` were measured with it
- **`permission`**: OpenCode asks you before it edits a file or runs a command. **Keep this line.** Without it, OpenCode runs commands with no question, so you don't see what it does
- **Another model:** `opencode models | grep openrouter/` lists them. `openrouter/openai/gpt-6.2-sol` and `openrouter/google/gemini-4-carbon` passed the same tests. A lab's cost on another model is not the cost in its `LAB.md`

## 4. Use it in a lab

1. Write your prompt from the step's task ("Your turn: write the prompt"), the same as you would for Claude Code. If you are stuck, open "Stuck? Show a prompt that works" under the task, on the lesson page or in `LAB.md`.
2. In VS Code's terminal, go to the repository's folder and give OpenCode the prompt:

   ```bash
   opencode run "<your prompt>"
   ```

   This is the way we tested. OpenCode's interactive screen (`opencode` with no command) should work the same, but nobody has tried it in the labs yet.
3. Answer each question it asks before an edit or a command. Read what it wants to do first.
4. Run the step's check command yourself, and compare with what the step says you should see.

OpenCode reads this repository's `CLAUDE.md` and the lab skills in `.claude/skills/`, as Claude Code does.

## 5. What is different from Claude Code

| In Claude Code | In OpenCode |
|---|---|
| `/lab-status`, `/check-step`, `/give-me-a-hint`, `/navigate-lessons`, `/check-setup`, `/start-lesson-site` | Ask in your own words, for example "Where am I in the mcp lab?" or "Give me a hint for this step". OpenCode finds the skill and follows it |
| `/lab-forward`, `/lab-back`, `/lab-restore`, `/reset-lab` | OpenCode does not show these four. Run the command yourself, from the repository's root folder, with your lab's name (the next table) |
| Asks before edits and commands that change something | Asks only with the `permission` line from part 3 |
| `/status` shows the key and the base URL | `opencode auth list` shows `OpenRouter  OPENROUTER_API_KEY  environment` |

The commands behind the four that OpenCode does not show. Put your lab's name in place of `<lab>`, for example `mcp`; run `uv run lab` for the list. Agent Flows is the one exception: its name here is `agent_flows_v2`.

| Instead of | Run |
|---|---|
| `/lab-forward` | `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps forward --lab <lab>` |
| `/lab-back` | `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps back --lab <lab>` |
| `/lab-restore` | `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps restore --lab <lab>` |
| `/reset-lab` | `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps goto 1 --lab <lab>` |

As with the skills, your file is saved to `.lab_backups/` before one of these replaces it.

## If something goes wrong

| What you see | What to do |
|---|---|
| OpenCode uses another model, or asks you to log in | Check part 3: the `model` line, and the file's path. Then check part 2: `opencode auth list` shows `OPENROUTER_API_KEY` |
| `No recorded reply for this request` when you run a check `--offline` | OpenCode changed more than the step asked for. Compare your file with the step's task and its folded prompt, or run the step's command without `--offline` |
| Error 402 from OpenRouter | Your key's daily limit is used up. Tell the instructor |
| Still stuck | Go back to Claude Code for this lab. Everything else in the repository works the same |
