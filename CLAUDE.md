# CLAUDE.md

This is a participant's copy of the workshop labs. The person you are working with is doing a lab: follow the lab's `LAB.md`, one step at a time.

## Layout

- `src/ink_2026_winter_ai_course/workshops_v2/<lab>/`: one folder per lab. `LAB.md` has the steps, and `starter.py` is the participant's file
- `apps/lessons_v2/`: the lesson pages. `index.html` is the jump page. `uv run lab-site` serves them at http://127.0.0.1:8602/, with a live tracker of which lab parts are written (`lab.html`) and a page to try a lab's application before changing it (`try.html`)
- `slides/`: slides of two talks, as PDFs. Not lab material
- `SETUP-macos-linux.md`, `SETUP-windows.md` (WSL 2): laptop setup, and how Claude Code gets the OpenRouter key
- `src/ink_2026_winter_ai_course/workshops_v2/shared/`: the harness every lab uses. Read it, don't edit it

When the participant asks where something is, what a term means, or which lesson to open, use the `/navigate-lessons` skill. When they ask whether a step works, use `/check-step`. When they are stuck on a step, use `/give-me-a-hint`: a hint first, not the answer. When they come back after a break or ask which step they are on, use `/lab-status`. When they ask to open the lessons or the lab tracker, use `/start-lesson-site`. Only the participant starts `/reset-lab`: never reset a lab on your own.

The lab step commands (`/lab-status`, `/lab-forward`, `/lab-back`, `/lab-restore`) end with one line about the lab tracker: a link to the lab's tracker page while `uv run lab-site` runs, or how to start it. Pass that line on as the last line of your answer. Don't start the site unless the participant asks. Decision Extract and Product Specs have no tracker, so their output has no such line.

## Running a lab

- Run lab scripts with `uv run lab <lab> <script> [arguments]`, for example `uv run lab code_review starter.py baseline --offline`. It works from any folder in the repository. `uv run lab` lists the labs
- Lab files (`starter.py`, `LAB.md`) are in `src/ink_2026_winter_ai_course/workshops_v2/<lab>/`
- `--offline` replays recorded runs and needs no API key. A live run needs `OPENROUTER_API_KEY` in `.env` at the repository root
- Never print or commit the key

## Rules for lab work

- Do the step the participant asks for, in the file `LAB.md` names. Don't work ahead
- Most steps give a task ("Your turn: write the prompt") and the participant writes the prompt from it. Do what their prompt says. If it leaves out text the step's task pins exactly (a prompt, a message, a name), say so before you fill it in: the offline replay needs that text as the step gives it
- Don't edit a lab's `_plumbing.py`, `checkpoints/`, `recordings/`, `results/`, or `data/`: the offline runs depend on them
- Don't copy from `checkpoints/` or `solutions/` unless the participant asks for the solution. `/lab-forward` is how a participant skips a step
- Product Specs (`product_specs/`) has no `starter.py`: the participant opens its folder as the VS Code window, and its own `CLAUDE.md` says which `./lab` command each sentence runs. The participant marks `notes/assumptions.md` and writes `specs/mine.md`. Don't edit its `service/`, `prototype/`, `grader/`, or `labtools/`, and don't read `grader/` or `recordings/`
- After each change, run the command the step gives and show the participant its output
