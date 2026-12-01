# Product Specs: lab

## Write the spec for "Support partial credits"

**25 minutes, in pairs.** One person is the **PM** (writes Rules and Scenarios, decides each assumption). The other is the **engineer** (talks to Claude Code, writes Boundaries). Two of the same kind: choose, and swap roles in the stretch parts.

A food supplier's `invoices-service` bills restaurants. Restaurants ask for credits through the **credit desk assistant** (a LangGraph app), which calls the service. The ticket is one line: **"Support partial credits."**

You get the agent's assumptions list and a throwaway prototype of that one-line ticket. Try the prototype, decide each assumption, and find the one that breaks the policy. Then write a one-page spec, have Claude Code build it once, and see how it scores, including on scenarios the build never saw.

**You do everything by talking to Claude Code** in the VS Code panel. It runs the commands and explains what they print. The decisions are yours: it won't mark your rows or write your rules unless you ask.

**Prerequisites:** none.

## Before you start

1. From the repository root, run `uv sync`.
2. Open **this folder** as its own VS Code window, so Claude Code reads this lab's instructions and settings:

   ```bash
   code src/ink_2026_winter_ai_course/workshops_v2/product_specs
   ```

   If VS Code or Claude Code asks whether you trust this folder, say yes. Until you do, Claude Code asks before every lab command.

3. Your course key already works for this lab: Claude Code uses it through your setup from the SETUP page, and the lab's own model calls read the repository's `.env`. If the facilitator gives you a different key on the day, type `./lab key` in VS Code's terminal, paste the key, and reload the window (Command Palette: "Reload Window"). That is the only thing you type in a terminal.
4. Open the Claude Code panel. **Your turn: write the prompt.** Tell Claude to check your setup, and to tell you whether the lab runs in live mode or replay mode. Stuck? Say: **"Check my setup."** Claude Code runs `./lab check` and reports **live** mode or **replay** mode. Replay mode is fine: the whole lab works in it.

A week before, you can run the offline part of the check yourself: `./lab check --offline` prints `OK  offline check passed`.

**How a part works:**

- **Each part** has a goal and something to look at first. Parts 1 and 3 have a prediction to write down.
- **You write the prompts.** Each action is a short task in plain words, such as "tell Claude to run the hidden scenarios against the prototype". Write your own sentence for Claude Code from it, then read what it ran against the check under the task. Stuck? The sentence that works is the quote under the task: compare it with yours. Claude Code knows which command each sentence runs (the table under "What to say to Claude Code"). The decisions and the writing are yours.
- **Part 2's writing comes in small sub-steps,** one section of the spec each: a. Rules, b. Scenarios, c. Boundaries.
- **Short of time?** In Part 2, the checkpoint spec skips the sub-steps.
- **The run comes once, at the end of each part:** the hidden scenarios against the prototype, the check of your scenarios, the score of your build. Nothing has to match a recording. Only B1 and the scenario form (Part 2) must match exactly.

## How the lab runs

**Two kinds of Claude Code session.** Keep them apart:

| | Your session | The build |
|---|---|---|
| What it is | The Claude Code panel you talk to in VS Code | A separate, headless Claude Code run (no window) |
| Started by | You | Your session, when you say "Build my spec." |
| Use it to | Run the lab's commands, explain their output, draft if you ask | Nothing: it builds on its own |
| What it sees | This lab folder, except `grader/` and `recordings/` | Only a fresh copy of `service/` and your spec, as `SPEC.md` |

**Why `grader/` counts as hidden.** The hidden scenarios are in `grader/hidden.yaml`, in this folder. The build can't see them: it runs in a copy of `service/` outside this repository (`~/spec-lab-runs/<pair>/build-<n>/`), in Claude Code's safe and restricted modes: its file tools reach only that folder, it may not edit `checks/`, and of the commands that change things it may run only `./checks/run` (Claude Code still lets it run read-only ones such as `ls` and `cat`). Your own session's settings deny reading `grader/` and `recordings/`. You could open the file yourself; the lab works better if you don't.

**Replay mode.** With no working key or no network, a build is a recorded one, chosen by what your spec contains, and the scoreboard says **replay**. Probing and scoring are real, and run offline.

## What's here

| Path | What |
|---|---|
| `service/` | `invoices-service`, with the credit desk assistant in `service/assistant/`. The credits endpoint is a stub: `service/credits/handlers.py` |
| `prototype/` | A throwaway prototype of the one-line ticket. Its behavior is fixed, so every pair sees the same one |
| `notes/interview.md` | The interview the agent ran with the PM |
| `notes/assumptions.md` | The agent's assumptions list. You mark it here |
| `notes/policy-excerpt.md` | The credit desk's policy. The facilitator hands it out when you ask the credit desk. On your own, read it after you write your yes/no question |
| `probes.yaml` | The test inputs from the assumptions list |
| `specs/template.md` | The one-page template: Rules, Scenarios, Boundaries |
| `specs/mine.md` | Your spec, a copy of the template |
| `specs/checkpoint.md` | A finished spec, for a stuck pair |
| `grader/` | The hidden scenarios. Don't open it |
| `PROMPTS.md` | The prompt card: seven prompts to keep |
| `lab`, `labtools/` | The helper commands Claude Code runs for you |

## What to say to Claude Code

| When | Say | Claude Code runs |
|---|---|---|
| 0:00 | **"Check my setup."** | `./lab check` |
| 0:02 | **"Show me what the prototype does with the test inputs."** | `./lab probe` |
| | "Explain the call log on P5." (or any line you don't follow) | nothing: it reads the output and the code |
| 0:08 | **"Run the hidden scenarios against the prototype."** | `./lab score --target prototype` |
| 0:15 | **"Check that my scenarios are in the right form."** | `./lab scenarios specs/mine.md` |
| | "Does every line of my spec fit one of the three sections?" | nothing: it reads the spec |
| 0:17 | **"Build my spec."** | `./lab build specs/mine.md` |
| 0:20 | **"Score my build."** | `./lab score` |
| any time | "Draft Rules from our marks in notes/assumptions.md." (You check every line.) | nothing: it drafts |

**Stuck at 0:15?** Say "Copy the checkpoint spec into mine.md", delete one line you disagree with, and build.

## Part 1. Find the gaps (0:02 to 0:10)

**Goal:** decide each assumption the agent made for the one-line ticket, and find the one that breaks the policy (slide 11: go through what it would assume, and decide each one; slide 12: one assumption looks fine and breaks the policy).

**The invoice (INV-1001):**

| Line | Price per case | Ordered | Delivered | Billed |
|---|---|---|---|---|
| `tomatoes` Roma tomatoes | $50.00 | 10 | **8** | $400.00 |
| `salmon` Salmon fillets | $100.00 | 4 | 4 | $400.00 |

Delivered 2 hours ago. **What the interview settled:** a restaurant has 24 hours from delivery to ask for a credit. Delivery fees can't be credited. Whole cases only. The interview is in `notes/interview.md`.

The credit desk assistant calls `POST /invoices/{id}/credits`. That call is B1 in your template. Don't change it.

**Look first:** ask to see what the prototype does with the test inputs from the assumptions list (`probes.yaml`):

**Your turn: write the prompt.** Tell Claude to send the test inputs in `probes.yaml` to the prototype, and to show you what the prototype does with each one.

> Show me what the prototype does with the test inputs.

Check: one line per test input, P1 to P6: the request, the HTTP status, the reply, and `calls:` (what the credit called inside the service). A second call in the same test input is on the next line, starting `Then`.

Ask about any line you don't follow. For example:

**Your turn: write the prompt.** Tell Claude to explain a line of that output you don't follow, such as the call log on P5.

> Explain the call log on P5.

Open `notes/assumptions.md`. It lists six open decisions, the agent's pick for each, and the test input that shows it. Row 1 is done for you.

| # | Open decision | Agent's pick | Another pick | Test input | Your mark |
|---|---|---|---|---|---|
| 1 | Cases ordered but not delivered | "Cap at the cases on the line" | Cap at cases delivered | Tomatoes, 8 delivered. Credit 9 | **Rule + Scenario** (done) |
| 2 | Credit for 0 cases | Reject, HTTP 422 | Reject with 400, or accept | Credit 0 tomatoes | |
| 3 | Repeated credits on one line | Cap at the cases left | Check each credit alone | Salmon: credit 2, then 3 | |
| 4 | $500 approval limit | Per credit | Per invoice, running total | Credit 3 salmon, then 5 tomatoes | |
| 5 | Where credits are written | Reuse `legacy/adjustments.py` | Call `issue_credit` | Any credit; look at the call log | |
| 6 | Wording of the internal audit note | "Credit issued" | Any other wording | none | |

**Predict first.** Row 1 is overruled for you (**Rule + Scenario**): money would go out for food that never arrived. Of the other five rows, which of the agent's picks would you overrule? Write down the row numbers.

**Mark each row:** in `notes/assumptions.md`, mark each row **Rule**, **Scenario**, **Boundary** or **fine as is** (more than one is fine). For each row, ask the two questions from the lecture: if the agent gets it wrong, is it cheap to redo or costly? Would a check catch it?

| | A check would catch it | No check would catch it |
|---|---|---|
| **Cheap to redo** | Leave it out of the spec | Leave it out, and read a sample |
| **Costly or permanent** | A Rule or a Scenario, with its check | Write it down, and a person signs off |

**Nothing has to match exactly.** The marks are your decisions: Claude Code won't mark the rows for you, so there is no solution prompt. The test inputs and the hidden scenarios run against the real prototype, the same in live and in replay mode.

Run the hidden scenarios against the prototype:

**Your turn: write the prompt.** Tell Claude to run the hidden scenarios against the prototype. Say "the prototype": without it, the lab scores a build, and you don't have one yet.

> Run the hidden scenarios against the prototype.

Check: a scoreboard titled `Prototype`: hidden scenarios passed, the ones that failed, the rules broken, and one example line for each failure. `Rules broken` uses the lab's fixed names for its checks (R1, R2, B2), not the numbers in your spec. The example line under each says what broke.

Next to each failure, write the row it comes from. Claude Code won't tell you which row: ask yourself which test input the failure looks like.

H__ → row __  H__ → row __  H__ → row __  H__ → row __

**One row looked fine and still breaks the policy.** Write the yes/no question you'd send the credit desk lead, who doesn't read code. Describe a real invoice and what the system will do with it, then ask if that's right.

_____________________________________________________________________________

**Studying on your own?** There is no credit desk lead to ask. Once you have written your question, open `notes/policy-excerpt.md`. It is what the credit desk would send back.

**Check it yourself:** every row in `notes/assumptions.md` has a mark. Each failing hidden scenario has a row next to it. You have one yes/no question, and you checked it against `notes/policy-excerpt.md`.

## Part 2. Write (0:10 to 0:17)

**Goal:** fill in the template from your Part 1 marks. One page, at most 6 scenarios, at least one Boundary about scope (slide 15: three sections; every sentence fits one, or it's deleted).

**Look first:** open `specs/mine.md`. It is already a copy of `specs/template.md`: B1 and the example scenario S1 are written, and R1, S2 and B2 are empty. On the `Pair:` line, put your pair number, or your name if you work alone.

**B1 is fixed. Don't change it.** The template's B1 is how the credit desk assistant and the lab call your build: `POST /invoices/{id}/credits` with `{"line": "tomatoes", "cases": 2}`. If B1 changes, your scoreboard comes out empty.

**No prediction in this part.** You predict your scoreboard in Part 3, while the build runs.

**a. Rules:** one sentence each, a real number, and where it comes from (a policy line or an interview answer). Ask: *what would fail this?*

For a draft, say this, or paste prompt 3 from `PROMPTS.md`. You check every line:

**Your turn: write the prompt.** Tell Claude to draft Rules for your spec from your marks in `notes/assumptions.md`, each Rule with its source.

> Draft Rules from our marks in notes/assumptions.md.

Check: read each Rule: it names a source, and it has a real number.

**b. Scenarios:** real numbers and an exact result, in this form:

```
S1. Tomatoes $50.00/case, 10 ordered, 8 delivered. Credit 9 tomatoes:
    refused, reply says "Only 8 cases were delivered on this line."
S2. Credit 2 salmon: credited $200.00. Then credit 3 salmon:
    refused, reply says "2 cases left to credit".
S3. Invoice INV-1003. Credit 1 tomatoes: refused, reply says "24 hours".
```

- **No setup line means INV-1001.** `Invoice INV-1003.` uses INV-1003, delivered 25 hours ago. A setup line such as `Tomatoes $50.00/case, 10 ordered, 8 delivered.` builds a one-off invoice.
- **More than one call:** end a call with a full stop, and start the next with `Then`.
- **Results you can use:** `credited $X.XX`, `cases_left N`, `refused`, `refused with HTTP <code>`, `reply says "<text>"`, `not issued, request_approval called once`.

**c. Boundaries:** what the build should and shouldn't touch, and what's out of scope. **Leave out** how to build it (classes, columns, files), and anything you marked fine as is.

Check the sections:

**Your turn: write the prompt.** Tell Claude to check that every line of your spec fits one of the three sections: Rules, Scenarios, Boundaries.

> Does every line of my spec fit one of the three sections?

**Stuck at 0:15? Skip a to c with the checkpoint spec.** `specs/checkpoint.md` is a finished spec any pair can fall back to. Say this, then delete one line you disagree with, and build:

```text
Copy the checkpoint spec into mine.md
```

**Must match exactly:** B1, as the template has it, and each scenario in the form above. The rest of the wording is yours. A scenario that is not in the form gets a line that says so: rewrite it in the form.

Check your scenarios:

**Your turn: write the prompt.** Tell Claude to check that the scenarios in `specs/mine.md` are in the form the lab can run.

> Check that my scenarios are in the right form.

Check: one `ok` line per scenario, showing how the lab read it: the setup, the actions, and what it expects. A scenario that is not in the form gets a line that says so.

**Check it yourself:** every Rule names a source. Every Scenario has real numbers and an exact result, and gets an `ok`. B1 is the template's B1. There is a scope line under Boundaries. The page has at most 6 scenarios.

## Part 3. Build and score (0:17 to 0:22)

**Goal:** one agent builds your spec once, and you see how it scores, including on scenarios the build never saw (slide 30: say "Build my spec.", and predict your scoreboard while it runs; slide 21: keep some scenarios where the agent can't see them).

**Look first:** open `specs/mine.md` once more. B1 is the template's B1, and there are at most 6 scenarios. The build sees only this spec and a fresh copy of `service/`.

Start the build:

**Your turn: write the prompt.** Tell Claude to run the lab's build on `specs/mine.md`. Ask for the lab's build: Claude Code must not write the code itself.

> Build my spec.

Check:

- **Live mode:** a line with the model and the estimated time and cost, then each step the build takes, then the build's summary and its time and cost.
- **Replay mode:** a line starting `REPLAY:` that names the recorded build it used. There is no summary in replay mode.
- Both end with `Next: say "Score my build."`

**Predict first, while it runs.** Write down your scoreboard in the table below. Start from the one-line ticket's build in the lecture: 3 of 6 hidden scenarios passed, from a spec of 1 line.

| | Your prediction | Actual |
|---|---|---|
| Your scenarios passed (of how many) | | |
| Hidden scenarios passed (of 6) | | |
| Rules broken | | |
| Files changed out of scope | | |
| Spec length (lines) | | |
| Cost | | |

**Nothing has to match exactly.** A live build is built from your spec. In replay mode the build is a recorded one, chosen by what your spec contains, and your own scenarios still run against it.

Score it:

**Your turn: write the prompt.** Tell Claude to score your build, and to show the scoreboard row you can copy.

> Score my build.

Check: a block titled with your pair, the build number and the mode (live or replay): visible scenarios, hidden scenarios, rules broken, out of scope, spec length, time and cost. The last line is the same row, separated by tabs, to copy.

- In live mode the build ends with a summary of what it says it did. The scoreboard is what it did. Fill in the Actual column above.
- **Spec length** counts the lines of your spec, without blank lines and without the `<!-- ... -->` comments.
- **In replay mode** the scoreboard shows the recorded build's time and cost. You pay nothing.

**If your build fails:** sign-in, a rate limit or the network can stop a build. Nobody waits: say "Build my spec in replay mode.", or fall back to the checkpoint spec (Part 2).

**Recorded builds, to compare with your row:**

| Spec | Visible | Hidden | Out of scope | Spec length | Time |
|---|---|---|---|---|---|
| The one-line ticket | none in the spec | 3 of 6 | `app.py` | 1 line | 54 s |
| The checkpoint spec | 5 of 5 | 6 of 6 | none | 34 lines | 58 s |

The checkpoint spec was built 10 times. All six hidden scenarios passed in 10 of 10 builds.

## Debrief (0:22 to 0:25)

In the room, paste the last line of "Score my build" into the shared sheet. On your own, keep it with your spec.

| What you hand in | Where |
|---|---|
| Your scoreboard row | The shared sheet, or with your spec |
| Your one-page spec | `specs/mine.md` |
| One assumption you left out of your spec on purpose, and why | Under your row |

1. Which assumption row did you mark differently from the pair next to you? On your own: compare your marks with the choices in `specs/checkpoint.md`.
2. **One thing you left out of your spec on purpose, and why:**

_____________________________________________________________________________

**One build per pair.** Compare specs across pairs in the debrief, not as a pass rate. One build is too few to rank two specs.

## Finished early?

- **Change request:** the credit desk raises the limit to $750. Change your spec, then tell Claude to run the lab's build on your changed `specs/mine.md`, and to score the new build with the $750 limit. Say "$750": without it, the score uses the $500 limit. (Stuck? "Build my spec" and "Score my build with the $750 limit.") How many places did the build change? (Live mode only: replay has no recorded $750 build, so in replay mode change the spec and count the lines only.)
- **Talk to the assistant:** tell Claude you want to talk to the credit desk assistant, against your build. (Stuck? "Let me talk to the credit desk assistant against my build.") Ask it for 9 cases of tomatoes on INV-1001. (Live mode only.)
- **The interview, live:** tell Claude to interview you about the ticket, one question at a time. (Stuck? "Interview me about this ticket.") Does it ask about missing cases this time? Compare with `notes/interview.md`.
- **Too big:** try to spec *"Credits by case or by weight, for damage, spoilage, missing cases and substitutions, including delivery fees and pickups of returned goods."* Where does it stop fitting on a page?

**Take home:** the prompt card (`PROMPTS.md`), and this method on a ticket from your own backlog.

## Cost

Measured on 27 Nov 2026 through OpenRouter, from the key's usage:

- **Live:** one build on Haiku 5.5 costs about $0.01 (13 builds: $0.01 to $0.04, the 1,200-line spec the most) and takes 44 seconds to 2.4 minutes. Replay mode costs nothing
- **Claude Code:** the whole lab as one pair's session on Sonnet 5.5, from "Check my setup." to "Score my build." (8 prompts, the stuck pair's path): $0.19 with the prompt cache warm, $0.29 cold. Each pause of more than 5 minutes adds about $0.10
- **Per pair:** about $0.20 to $0.30 with one build. Claude Code's own figure reads high ($0.29 for the session, about $0.24 for a build), because it doesn't know OpenRouter's prices for these models; the scoreboard shows the tokens at OpenRouter's prices
