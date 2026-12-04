---
name: lab-back
description: Undo your edits and go back to the start of the current step of any lab, or to step N. Your file is saved first. From the repository root, add --lab <name>.
disable-model-invocation: true
argument-hint: "[step number] [--lab <name>]"
allowed-tools: Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(true)
---

!`uv run python -m ink_2026_winter_ai_course.workshops.lab_steps back $ARGUMENTS 2>&1 || true`

Show the participant the output above as it is. Don't read, edit, or run anything else.

If the output asks which step they are on, ask for the step number (from `/lab-status`'s list: `LAB.md`'s numbered steps first, then the stretch steps), then tell them to type `/lab-back N`, plus the same `--lab <name>` if they gave one.

If the output ends with a tracker line ("See it on the tracker:" with a link, or how to start the lesson site), keep it as the last line, and don't start the site yourself.
