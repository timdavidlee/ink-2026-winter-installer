# ink-2026-winter-ai-course: workshop labs

**Version v321**, released 2026-12-04.

The lab code, lesson pages, and recorded runs for the workshop. Every lab runs offline from its recorded runs, so you can redo a lab at home with no API key.

## Set up

**Before the workshop, follow the setup page for your laptop:**

- macOS or Linux: [SETUP-macos-linux.md](SETUP-macos-linux.md) (as a PDF: [SETUP-macos-linux.pdf](SETUP-macos-linux.pdf))
- Windows, through WSL 2: [SETUP-windows.md](SETUP-windows.md) (as a PDF: [SETUP-windows.pdf](SETUP-windows.pdf))

Each has the steps for git, uv, VS Code, Claude Code, and your key.

**Or work in the cloud, with nothing to install:** [CODESPACES.md](CODESPACES.md) sets up a GitHub codespace, a Linux machine in the cloud that you open in a browser or in VS Code. It uses your free GitHub hours.

**Optional: try OpenCode instead of Claude Code.** [OPENCODE.md](OPENCODE.md) sets up OpenCode, an open-source coding agent that uses the same OpenRouter key and model. The lab prompts work in it too. The workshop itself uses Claude Code.

If your laptop is already set up, you need [uv](https://docs.astral.sh/uv/) and Python 3.13 or newer:

```bash
uv sync
```

To check all of it at once, type `/check-setup` in Claude Code: it tests uv, Python, the packages, a lab, the lesson site, and your key, and gives the fix for anything that fails.

A lab's own runs need no key with `--offline`. To call a real model, copy `.env.example` to `.env` and put your OpenRouter key in it. Never commit `.env`. Claude Code needs the key too: see "Your key" in [SETUP-macos-linux.md](SETUP-macos-linux.md#4-your-key) or [SETUP-windows.md](SETUP-windows.md#4-your-key).

## Find your way

| What | Where |
|---|---|
| Lesson pages | Run `uv run lab-site`, then open http://127.0.0.1:8602/ (or open `apps/lessons_v2/index.html` in a browser). In Claude Code, `/start-lesson-site` starts it and gives you the links |
| Lecture slides | Each session's lecture, as slides: the "Lecture deck" link on its card on the jump page, or `apps/lessons_v2/<lab>-slides.html`. Arrow keys move between slides, F is full screen. Sessions with an extended cut have a second deck, `<lab>-extended-slides.html` |
| Lab tracker | A live view of which lab parts you have written. Each lab's card, except Decision Extract and Product Specs, shows a "Lab tracker" link. The lesson pages of labs with a tracker also have a Lab tracker button in the top bar. It needs `uv run lab-site` |
| Try the application | Talk to a lab's application before you change it. Six labs' cards show a "Try the application" link. It needs `uv run lab-site`. The lab's own requests replay with no key; a message you type runs live on your key |
| The latest lessons | `git pull`, then `uv sync`, in the repository's folder. Part 2.4 of the setup page says what to do if git refuses. The top of this README, under the title, says which version you have |
| Talk slides | `slides/`: two talks as PDFs, "Core engineering in the age of AI" and "AI is so fast. Why is my team so slow?" |
| A lab | `src/ink_2026_winter_ai_course/workshops_v2/<lab>/` |
| A lab's steps | `LAB.md` in the lab's folder |
| Your file | `starter.py` in the lab's folder |
| Hackathon contest | The analytics agent race: `contests/analytics_race/PLAYERS.md` |

Run a lab's script from any folder inside the repository. `uv run lab` lists the labs:

```bash
uv run lab agent_anatomy_101 starter.py --offline
```

## What the lesson site looks like

Run `uv run lab-site`, then open http://127.0.0.1:8602/. The pictures show Agent Anatomy 101, and the MCP lab for the tracker:

- **Jump page** (`/`): every session by day; open a lesson, its lab tracker, or "Try the application" from its card.

  ![The jump page: one column per day, one card per session](docs/images/jump-page.png)

- **Lesson page** (click "Open lesson" on a card): the lecture and the lab steps in the left rail, each step with the request to give Claude Code and a way to check it.

  ![A lesson page: lab step 2 of Agent Anatomy 101](docs/images/lesson-page.png)

- **Lab tracker** (click "Lab tracker" on a card): which parts of the lab you have written, live, with the next step's command.

  ![The lab tracker for the MCP lab: the next step, a map of the lab's parts, and the list of steps](docs/images/lab-tracker.png)

- **Try the application** (click "Try the application" on a card): talk to the finished application before you build it. A test question replays with no key.

  ![Try the application: a replayed test question, with the tool call and the answer](docs/images/try-the-application.png)

## If you are lost

In Claude Code, type `/navigate-lessons`, alone or with a question:

| You type | What you get |
|---|---|
| `/navigate-lessons` | A short tour: how this repository is organized, and where to start |
| `/navigate-lessons what is a cascade?` | The lesson and the step that explain the term |
| `/navigate-lessons where are the recordings?` | The file or folder, and what is in it |

## If you get stuck

In Claude Code, from a lab's folder (from the repository root, add the lab's name: `/lab-status --lab mcp`, `/reset-lab mcp`):

| Command | What it does |
|---|---|
| `/check-step` | Runs the step's command offline and says whether the step works, with the line that proves it |
| `/give-me-a-hint` | Looks at the step you are on and gives a hint, not the answer. Ask again for a bigger hint |
| `/lab-status` | Shows which step you are on, which parts are written, and what to run next. From the repository root with no lab name, it finds the lab you worked on last |
| `/lab-forward` | Fills in the current step and moves you to the start of the next one |
| `/lab-back` | Undoes your edits on the current step |
| `/lab-restore` | Puts your last saved file back |
| `/reset-lab` | Puts the whole lab back to step 1, to do it again. Asks before it resets a file other than `starter.py` |

Your own file is saved to `.lab_backups/` before it is replaced, so nothing you wrote is lost.

## License

[CC BY-NC 4.0](LICENSE): share and adapt it for non-commercial use, with credit. Selling it or teaching it in a paid course needs the author's written permission.
