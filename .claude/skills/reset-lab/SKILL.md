---
name: reset-lab
description: Put a lab back to its start, to do it again from step 1. Saves the participant's own file first. Takes the lab's name, or runs in the lab's folder.
disable-model-invocation: true
argument-hint: "[lab name]"
allowed-tools: Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps *), Bash(git rev-parse *), Bash(git status *), Bash(mkdir *), Bash(cp *), Bash(git checkout -- *)
---

# Reset a lab to its start

The participant typed: `/reset-lab $ARGUMENTS`

Put one lab back to the start of step 1. Nothing the participant wrote is lost: every file is saved to the lab's `.lab_backups/` folder before it is replaced. Do only the steps below. Don't read or explain the lab's code, and don't run the lab.

## 1. Which lab

- With a name, use it. The names are the lab folders in `src/ink_2026_winter_ai_course/workshops_v2/`: `agent_anatomy_101`, `agent_flows`, `agent_optimization`, `code_review`, `decision_extract`, `eval_driven_ai_design`, `eval_hillclimbing`, `flow_patterns`, `hallucination`, `mcp`, `product_specs`, `search_and_agents`, `tool_management`
- **Agent Flows is the one exception:** its folder is `agent_flows`, and its name for `--lab` is `agent_flows_v2`. Accept either word from the participant
- With no name, use the lab folder that Claude Code is running in. If it is not in a lab folder, ask which lab, and list the names

## 2. Reset the participant's file

Run, from any folder:

```bash
uv run python -m ink_2026_winter_ai_course.workshops.lab_steps goto 1 --lab <name>
```

Show the output as it is. It says where the participant's file was saved, and what to run next.

## 3. Look for other changed files

Step 2 resets one file, the one the lab's steps are written in (`starter.py` in most labs; `specs/mine.md` in Product Specs). A participant who did stretch parts may have changed other files too.

1. Run `git rev-parse --is-inside-work-tree`. If this is not a git repository (the participant unzipped a ZIP file), say that only the one file was reset and that the other files are as the participant left them, then go to step 4
2. Run `git status --short -- src/ink_2026_winter_ai_course/workshops_v2/<lab folder>`
3. Lines that start with ` M` or `M` are the lab's own files that the participant changed. If there are none, say the lab is fully at its start
4. If there are some, list them and **ask** whether to reset them too. Reset only the ones the participant says yes to. For each one, save it first, then put the lab's version back:

   ```bash
   mkdir -p <lab folder>/.lab_backups
   cp <file> <lab folder>/.lab_backups/<file name>.<HHMMSS>
   git checkout -- <file>
   ```

5. Lines that start with `??` are new files the participant made. Leave them, and name them
6. Never touch `data/`, `recordings/`, `results/`, or `checkpoints/` unless `git status` shows them as changed and the participant says yes. Never use `git reset`, `git clean`, or `git stash`

## 4. Say what happened

In a few short lines:

- Which files are back at the lab's start, and where each saved copy is
- That `/lab-restore` puts the saved file back (add `--lab <name>` from the repository root)
- That `/lab-status` shows step 1, and the command to run first
- Last, the last line of the step 2 output, as it is: the link to the lab tracker, or how to start the lesson site. Decision Extract and Product Specs have no tracker, so leave this line out for them
