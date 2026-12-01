---
name: give-me-a-hint
description: Give the participant a hint on the lab step they are stuck on - a nudge, not the answer. Finds the lab and the step from the files they edited last, or asks. Use when the participant says they are stuck, asks for a hint, or asks why a lab step does not work. Takes an optional lab name or a question.
argument-hint: "[lab name, or what you are stuck on]"
allowed-tools: Read, Grep, Glob, Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status *), Bash(uv run lab-site --show *), Bash(git status *), Bash(ls -lt *), Bash(uv run python *--offline*), Bash(uv run lab *--offline*)
---

# Give me a hint

The participant typed: `/give-me-a-hint $ARGUMENTS`

The participant is stuck on a lab step. Help them take the next small step **themselves**. A hint points at the place and the idea. It is not the code.

Change no file. This skill only reads, and runs the step's own command with `--offline`.

## 1. Find the lab and the step

1. **The lab.** Use, in this order:
   - a lab name in what the participant typed
   - the lab folder Claude Code is running in
   - the lab they edited last: run `git status --short -- src/ink_2026_winter_ai_course/workshops_v2` for the changed files, then `ls -lt` on those files; the newest one names the lab. With no git, run `ls -lt src/ink_2026_winter_ai_course/workshops_v2/*/starter.py` and take a file that is newer than the rest
   - if none of these gives one lab, **ask**: "Which lesson are you on?" and list the labs
2. **The step.** Run both, with the lab's name (Agent Flows is `agent_flows_v2`):

   ```bash
   uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status --lab <name>
   uv run lab-site --show <name>
   ```

   The first marks the current step with `->`, with its command and what the participant should see. The second prints the tracker's data: under `steps`, each step's `state` and how many of its parts are `written`. If the first says the step is unknown, take the first step whose parts are not all written, and **say which step you took**. If the participant named a step, use theirs.
3. Tell the participant in one line which lab and step you are looking at, so they can correct you.

Two labs have no tracker (`lab-site --show` says "No tracker"): for **Decision Extract** and **Product Specs**, use the first command alone. Product Specs' files are `notes/assumptions.md` and `specs/mine.md`, not `starter.py`.

## 2. Look at what they have

1. Read that step in the lab's `LAB.md`: what it asks for, its "Check" line, and its task ("**Your turn: write the prompt.**"), the plain-words line above each prompt
2. Read the participant's file for that step (`starter.py` in most labs; `LAB.md` and the status output name the file when it is another one). Read only the function or the lines the step is about
3. Run the step's own command, always with `--offline`, and read the output: an error, a "not written yet" line, a `NO RECORDING` line, or a number that differs from the "Check" line
4. To know what the step should end as, you may read the next step's file in `checkpoints/`. **Read it for yourself only. Never show it, copy from it, or quote it**

## 3. Give one hint

Start with the smallest hint that can help. Give one, then stop and let the participant try.

| Level | What the hint is | Example |
|---|---|---|
| 1. Where | The function, the line, or the output line to look at, and what is odd there | "Look at where `run_turn` decides to stop. What does `ai.tool_calls` hold on the last reply?" |
| 2. What | The idea that is missing, in words, with the name of the thing to use | "The loop must end when a reply has no tool calls. Right now it checks the text." |
| 3. How | The shape of the fix: which lines change and in which order, without the finished code | "Before the `for` loop over the tool calls, return `ai.text` if the list is empty." |

- The first time, give level 1. If the participant asks again on the same step, give the next level
- After level 3, don't write the code. Say that `/lab-forward` fills in this step and moves to the next one, and that their file is saved first
- **Stuck on writing the prompt** (the step's "Your turn: write the prompt" task): hint at what the task pins, such as the file, the function, or the exact text it gives, and ask what their prompt said. After level 3, point to "Stuck? Show a prompt that works" under the task before `/lab-forward`
- If what they typed is a question ("why is the content empty?"), answer that question at level 1 or 2, from the lesson's own words where the lesson has them
- Name the lesson step that teaches the idea, when there is one: the "Lecture" part of the lab's lesson page, or `/navigate-lessons <term>`

## Common causes that are not a wrong idea

Check these before you give a hint about the code:

- **`No recorded reply for this request` or `NO RECORDING`:** the code sends something different from the step as written (a changed prompt, a tool's text, a schema). The recording covers only the step as written. Say which text differs if you can see it. The fix is to match the step, or to run without `--offline`, which needs a key and costs money
- **Product Specs' `./lab` was run from the wrong folder:** it runs from `product_specs/`. Other labs' `uv run lab <lab> …` works from any folder
- **A step that has nothing to write** (a "predict" or "read the output" step): say so, and point to the next step
- **A key error on a live run:** point to part 4 "Your key" in the setup page (`SETUP-macos-linux.md` or `SETUP-windows.md`)

## How to say it

- Short sentences and plain words. Many participants read English as a second language
- One hint, then one question or one thing to try. No list of every problem you saw
- Don't praise or judge the code. Don't fix things the step did not ask for
- **Last line:** the last line of the `lab_steps status` output from section 1, as it is: "See it on the tracker:" with the lab's link, or how to start the lesson site. Don't start the site yourself. Decision Extract and Product Specs have no tracker, so leave this line out for them
