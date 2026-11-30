---
name: check-step
description: Check whether the lab step the participant is on works - run the step's own command offline and compare the output with what the step says they should see. Use when the participant asks "is this right?", "did it work?", "am I done with this step?", or "can I go to the next step?". Takes an optional lab name or step number.
argument-hint: "[lab name] [step number]"
allowed-tools: Read, Grep, Glob, Bash(uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status *), Bash(uv run lab-site --show *), Bash(git status *), Bash(ls -lt *), Bash(cd *), Bash(uv run python *--offline*), Bash(uv run lab *--offline*)
---

# Check my step

The participant typed: `/check-step $ARGUMENTS`

Say whether the step they are on works. The lab tracker only says a part is *written*; this says whether it *works*. Change no file. Give a verdict, not a hint and not a fix.

## 1. Find the lab and the step

1. **The lab:** a name the participant typed, then the lab folder Claude Code is running in, then the lab they edited last (`git status --short -- src/ink_2026_winter_ai_course/workshops_v2`, then `ls -lt` on the changed files). If none gives one lab, ask which lab
2. **The step:** a number the participant typed. With none, run both (Agent Flows is named `agent_flows_v2`):

   ```bash
   uv run python -m ink_2026_winter_ai_course.workshops.lab_steps status --lab <name>
   uv run lab-site --show <name>
   ```

   The first marks the current step with `->`. If it says the step is unknown, or the marked step's parts are all written already, take the **last step whose parts are all written**: that is the one the participant just finished. The second command's `steps` list has `written` out of `parts` for each step
3. Say in one line which lab and step you are checking

**Decision Extract** and **Product Specs** have no tracker. Product Specs also differs: its step 3 check, `./lab build`, builds with Claude Code, which costs money in live mode: don't run it. Give the "I can't tell" verdict and point to the check in its `LAB.md`.

## 2. Know what "works" means for this step

Read two places:

- **`checkpoints/steps.toml` in the lab's folder:** the step's `run` (the command) and `expect` (what the participant should see). `expect` often has two halves: what the output is *before* the step is written ("... now"), and what it is *once it works*
- **The step in `LAB.md`:** its "Check" line, which has the exact numbers or lines to look for

Note that the output of a model changes from run to run in a live run. Offline, it is the recorded run, so the numbers in `LAB.md` should match exactly.

## 3. Run the command

Run the step's `run` command as it is written. `uv run lab` works from any folder in the repository:

```bash
uv run lab <lab folder> starter.py --offline
```

- Run only commands that have `--offline`. A `run` line may hold several commands, with `;` between them: run each one that has `--offline`
- **Don't run a command without `--offline`** (for example one with `serve`, a `curl` command, or a script that changes files). Tell the participant to run that one themselves and to paste the output, then compare it
- Never drop `--offline`: a live run costs money and its output varies

## 4. Give the verdict

Lead with one of these three, in bold:

| Verdict | When | Then say |
|---|---|---|
| **This step works** | The output has what `expect` and the "Check" line name | The line or number that proves it. Then the next step's title, and that the "Check" questions in `LAB.md` are theirs to answer |
| **Not yet** | The output still shows the "before" half of `expect`, an error, or a number that differs | What you expected and what you saw, side by side, with the output line quoted. Nothing more |
| **I can't tell** | `NO RECORDING` or `No recorded reply for this request`, or the step has no command to run offline | Why. For a missing recording: the code sends something the step as written does not, so the recorded run does not cover it |

- For **Not yet**, don't explain the cause and don't suggest code. End with: `/give-me-a-hint` for a hint, or `/lab-forward` to fill in the step
- A step with nothing to write (a "predict" or "read the output" step) works when its command runs: say that it has nothing to write
- Don't run the checks of other steps, and don't comment on code the step did not ask for
- Use short sentences and plain words
- **Last line:** the last line of the `lab_steps status` output from section 1, as it is: "See it on the tracker:" with the lab's link, or how to start the lesson site. Run that command now if you did not run it in section 1. Don't start the site yourself. Decision Extract and Product Specs have no tracker, so leave this line out for them
