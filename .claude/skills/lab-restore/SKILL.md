---
name: lab-restore
description: Put back the file you had before your last /lab-forward or /lab-back in any lab. From the repository root, add --lab <name>.
disable-model-invocation: true
argument-hint: "[--lab <name>]"
allowed-tools: Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(true)
---

!`uv run python -m ink_2026_winter_ai_course.workshops.lab_steps restore $ARGUMENTS 2>&1 || true`

Show the participant the output above as it is. Don't read, edit, or run anything else.

If the output ends with a tracker line ("See it on the tracker:" with a link, or how to start the lesson site), keep it as the last line, and don't start the site yourself.
