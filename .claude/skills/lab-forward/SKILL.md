---
name: lab-forward
description: Stuck in a lab? Fill in the current step and move to the start of the next one, or jump to step N. From the repository root, add --lab <name>.
disable-model-invocation: true
argument-hint: "[step number] [--lab <name>]"
allowed-tools: Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(true)
---

!`uv run python -m ink_2026_winter_ai_course.workshops.lab_steps forward $ARGUMENTS 2>&1 || true`

Show the participant the output above as it is. Don't show or explain the code that changed, and don't read, edit, or run anything else.

If the output asks which step they are on, ask for the step number (from `/lab-status`'s list: `LAB.md`'s numbered steps first, then the stretch steps), then tell them to type `/lab-forward N`, plus the same `--lab <name>` if they gave one.

The output's last line is the link to the lab tracker ("See it on the tracker:"), or how to start the lesson site. Keep it as the last line. Don't start the site yourself. Decision Extract and Product Specs have no tracker, so their output has no such line.
