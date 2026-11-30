---
name: lab-restore
description: Put back the file you had before your last /lab-forward or /lab-back in any lab. From the repository root, add --lab <name>.
disable-model-invocation: true
argument-hint: "[--lab <name>]"
allowed-tools: Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(true)
---

!`uv run python -m ink_2026_winter_ai_course.workshops.lab_steps restore $ARGUMENTS 2>&1 || true`

Show the participant the output above as it is. Don't read, edit, or run anything else.

The output's last line is the link to the lab tracker ("See it on the tracker:"), or how to start the lesson site. Keep it as the last line. Don't start the site yourself. Decision Extract and Product Specs have no tracker, so their output has no such line.
