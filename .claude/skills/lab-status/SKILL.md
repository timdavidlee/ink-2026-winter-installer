---
name: lab-status
description: Show where you are in a lab - which step you are on, which parts are written, and what to run next. With no lab named, and outside a lab folder, it finds the lab you worked on last. Use when the participant asks "where was I?", "which step am I on?", or "what is next?". From the repository root, add --lab <name>.
argument-hint: "[--lab <name>]"
allowed-tools: Glob, Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(true), Bash(uv run lab-site --show *), Bash(git status *), Bash(ls -lt *)
---

!`uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status $ARGUMENTS 2>&1 || true`

Tell the participant where they are in the lab. Change no file, don't run the lab, and don't read or explain their code.

## If the output above lists a lab's steps

1. Show the output as it is
2. Ask the lab's tracker which parts are written. The lab's name is on the output's `Lab:` line:

   ```bash
   uv run lab-site --show <name>
   ```

   Under `steps`, each step has `written` out of `parts`. Under `nodes`, each part has a `state` and a `detail`. If this says "No tracker", the lab has none: stop here
3. Add at most three short lines below the output:
   - **Written so far:** the steps whose parts are all written, as one line ("steps 1 to 3")
   - **Still missing in this step:** the parts of the current step that are not written, by their labels
   - If the output says the step is unknown: the first step whose parts are not all written, as the step they are probably on

"Written" means the code changed from where the step starts. It does not mean the code works.

**Last line, in every case:** the status output's last line, as it is. It is either "See it on the tracker:" with a link the participant can click, or how to start the lesson site. Don't start the site yourself. Decision Extract and Product Specs have no tracker, so their output has no such line.

## If the output says "Not in a lab folder"

The participant named no lab, so find the lab they worked on last.

1. Run `git status --short -- src/ink_2026_winter_ai_course/workshops_v2`. Lines with ` M` are lab files they changed; lines with `??` are files they made
2. Run `ls -lt` on those files. The newest one is the last thing they worked on: note its lab, its name, and its date and time
3. Look for `src/ink_2026_winter_ai_course/workshops_v2/*/.lab_backups/state.json` with the Glob tool. A lab with this file is one where they moved between steps
4. With no git (a ZIP download), run `ls -lt src/ink_2026_winter_ai_course/workshops_v2/*/starter.py` and take the files that are newer than the rest

Then:

- **One lab was worked on last:** say which, with the file and the time. Run the status command for it, `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status --lab <name>`, and carry on as in the section above. The name is the lab's folder, except Agent Flows: its folder is `agent_flows` and its name is `agent_flows_v2`
- **Other labs were touched too:** add one line for each, with its title and its step
- **No lab was touched:** say so, list the lab names from the output above, and point to Agent Anatomy 101 as the first lab

End with the command to run next, in a code block, and the folder to run it from.

## If the output is a usage error

The command takes only `--lab <name>`. If the participant typed words after `/lab-status` ("where was I?"), the output starts with `usage:` and ends with an `error:` line. Don't show it. Treat it as no lab named: run `uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status` yourself, with `--lab <name>` if their words name a lab, and carry on from that output.

## If the output says "No lab at ..."

Show it as it is. It lists the lab names.
