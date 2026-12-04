# Eval Hillclimbing: lab

Medeu Family Clinic in Almaty runs a patient-services assistant in its patient portal. Patients write to it about their appointments and their bills, and it can look things up, cancel an appointment, issue a refund, and ask a manager to approve a refund. The team has an eval set of 40 real portal messages. Run 3 times each, the assistant passes 49% of the runs on the 36 cases that have an expected answer.

Your job: climb. Read why each failing case fails, fix each failure at the layer that caused it, and keep only the changes that measurably help. **You may change the system prompt at most three times.** That limit is the point of the lab: it forces the other levers.

You work with Claude Code. Each step tells you what to change and why, gives you a short prompt for Claude Code, and a check that you do yourself. Before each part, write down your prediction first, then run it. "How a step works", below, explains the format.

**Prerequisite:** Agent Anatomy 101 (the loop; tool errors come back as tool results; the middleware hooks, including `wrap_tool_call`; the 25-call ceiling).

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/eval_hillclimbing
   ```

4. Check that the plumbing works:

   ```bash
   uv run lab eval_hillclimbing starter.py --offline
   ```

   You should see a table with one row per case, then `pass rate: 53 of 108 runs (49%)`. This is the baseline. It is also saved in `results/baseline.json`.

**Meet the application first (2 minutes).** In a second terminal, start the lesson site with `uv run lab-site` (from any folder in the repository; it keeps running until you press Ctrl+C). Then open <http://127.0.0.1:8602/try.html?lab=eval_hillclimbing>. Click a few of the lab's portal messages, or type your own: each one runs the assistant your `starter.py` builds, live on your key (about $0.001 a message). Keep the page open while you work: each time you save `starter.py`, it shows what you have changed so far (your levers), and each run lights its path through the agent loop, with any tool call your refund rule refused.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to switch on the owners' changes in `starter.py`". Write your own prompt for Claude Code from it, then read the code it wrote against the check. Stuck? The quoted prompt under the task works: compare it with yours.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each, and each says what to change and why. Each sub-step's check is about reading the code, not running it. A step with one short edit has one task and no sub-steps.
- **Short of time?** The solution prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in `starter.py` for any step, with no Claude Code. Stretch Parts 8 to 10 work in their own files, and their solutions are in `solutions/`.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`. Each step says what must match exactly for the replay, and what to do on `NO RECORDING`.

## How the lab runs

- **A case and its check** (lecture slide 3). A case is one portal message and a check on what the agent did: what its reply says, and what it wrote to the clinic's records. For example: the reply contains `11,000`; no cancellation was written; no refund breaks the clinic's refund rule; a refund of 64,000 KZT was written on `INV-50560`. No grader model: the plumbing reads the reply and the run's writes. The cases are in `data/dev.jsonl`.
- **Running the set.** An agent is not deterministic (the same request can take a different path on the next run; see also: Agent Optimization, slide 3). So the plumbing runs every case 3 times and gives each case one status:
  - **pass:** every run passed
  - **fail:** no run passed
  - **flaky:** some runs passed
  - **inconsistent:** the case has no expected answer yet, and the runs decided differently (refund, escalate to a manager, or refuse)
  - **no answer yet:** no expected answer, and every run decided the same way
- **The numbers.** The pass rate counts only the cases that have an expected answer. Cost per request and p95 latency come from the recorded model calls. The `regressions:` line lists the **reliable passes** (the cases that passed every run of the recorded baseline) that don't pass now.
- **Dev and holdout.** You tune on the 40 dev cases and read their traces. The 20 holdout cases (`data/holdout.jsonl`) you only score, with `uv run lab eval_hillclimbing holdout.py --offline`, which prints the score and nothing else.
- **The acceptance rule** (lecture slide 4). Decide how you will judge a change before you make it. Keep a change only if all three hold:
  1. The cases it targeted now pass on every run, or the dev total rose by clearly more than the noise (Part 1 shows the noise).
  2. No reliable pass now fails: the `regressions:` line is empty.
  3. Cost per request stays under **$0.0010** and p95 latency under **10 s**: the clinic's budget for this assistant.
- **The changelog.** `CHANGELOG.md` gets one row per attempted change, kept or reverted: the lever, what changed, the cases targeted, the dev pass rate before and after, regressions, cost per request, kept or reverted. It is your deliverable.
- **`--offline`** replays recorded live runs. Your own code runs for real: your prompt, your tools, your rule, your checks. Only the model's replies are replayed, so it needs no key. A recording only covers the steps as written. If your code sends something different, those runs end with `NO RECORDING`: compare your code with the step, or drop `--offline` to run your own version live.
- **Live** (no flag) calls the model through OpenRouter. A full live run of the 120 dev runs takes about 2 minutes and costs about $0.11.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $1.82 when measured on 2026-11-29, after the steps were split into sub-steps (about $0.85 for the core before the proposer step joined it, estimated; the core's proposer runs replay `--offline` and cost nothing).
- **The model** is `anthropic/claude-haiku-5.5` (`MODEL_ID`) through `ChatOpenRouter`, with reasoning off: the clinic turned it off to keep cost and latency down. The agent is LangChain's `create_agent`.
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`). It protects the shared keys, so don't raise it.
- **Offline, not online.** This loop runs a fixed set again and again. In production you would also measure live traffic (online evals, A/B tests); that is outside this lab.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first, so nothing is lost. From the repository root, add `--lab eval_hillclimbing` to any of the four, for example `/lab-status --lab eval_hillclimbing`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file: the system prompt (`SYSTEM_PROMPT`), the eval fixes (`EVAL_FIXES`), the two appointment lookups, the tools you add (`EXTRA_TOOLS`), the refund rule (`refund_rule`), and the owners' changes (`OWNER_CHANGES`) |
| `traces.py` | Part 2: prints the traces of every case that is not a pass |
| `holdout.py` | Part 7: the holdout score, and nothing else |
| `proposer.py` | Core Part 6 (step 7) and stretch Part 10: a model that reads failing traces and writes typed suggestions |
| `apply_owner_changes.py` | Stretch Part 6 (step 13): stands in for the data owner and the policy owner shipping their changes |
| `database.py`, `policy.py` | Stretch Parts 8 and 9, one file each |
| `lab_tools.py` | The agent's other tools. Two are **deliberately bad**: `get_appointment` and `get_appointment_events` (in `starter.py`) have near-identical descriptions, and `since` is plain text that the old scheduler reads as DD.MM.YYYY. `lookup_billing` finds a guest's invoices through a column with no index. And `get_invoice` shows two billing columns, `status` and `state`, whose names don't say which is which |
| `clinic.py`, `data/clinic.db.gz` | The clinic's records: about 1,500 patients, 9,000 appointments with their event log, 12,000 invoices and their payments. "Now" is Wednesday 2026-11-18, 10:00. The refund limit without a manager's approval is 50,000 KZT per patient per day |
| `data/dev.jsonl`, `data/holdout.jsonl` | The 40 dev cases and the 20 holdout cases |
| `CHANGELOG.md` | Your changelog, with the baseline row filled in |
| `_plumbing.py` | The model, the agent, the measurement, the command line. No need to edit it |
| `recordings/`, `results/` | The recorded live runs that `--offline` replays, and what each one measured |
| `checkpoints/` | The start of every step, for `/lab-forward`, and two side files the handout runs |
| `solutions/` | Solutions for stretch Parts 8 to 10 |

## Core (33 minutes)

### Step 1: Part 1, the baseline, twice (3 minutes)

**Goal:** run the harness twice on the unchanged agent, record both totals and the difference, and compare the per-case tables (lecture slides 3 and 4). Then write down your acceptance rule and start the changelog. The first measurement is recorded for you, twice: the same agent, two sets of 3 runs.

**Look first:** the table from "Before you start": one row per case, then `pass rate: 53 of 108 runs (49%)`.

**Predict first.** The first set passes 53 of 108 runs (49%). Nothing changed between the two measurements. How far apart are the two totals? How many cases change status?

**Nothing to match:** this step has no edit. Both sets are recorded, so `--offline` always replays them.

Run:

```bash
uv run lab eval_hillclimbing starter.py --offline
uv run lab eval_hillclimbing starter.py --offline --again
```

Check: the first set passes 53 of 108 runs (49%), the second 49 of 108 (45%): 4 points apart, and nothing changed. 8 of the 40 cases changed status between the two measurements. The four package cases were `inconsistent` in the first set and `no answer yet` in the second. So compare a change case by case, and use the total only to ask whether anything else got worse. The second set also prints a regression and a refund that broke the rule: that is the same noise, not a change.

Write your acceptance rule at the top of `CHANGELOG.md` (the three conditions above, in your words).

### Step 2: Part 2, read and cluster the failures (10 minutes)

**Goal:** read every failing, flaky, and inconsistent dev trace, write one line per trace naming the first wrong step, then group them and name each cluster and the lever it needs, with the five questions (slides 5 and 6). The score says how many failed. Only the traces say why (slide 5).

**Look first:** the `cases:` line of the baseline in step 1: 14 failing, 8 flaky, and 4 inconsistent cases.

**Predict first.** 26 cases are not a pass. How many different causes are behind the failing, flaky, and inconsistent cases?

**Nothing to match:** this step changes no code. The traces are the recorded baseline runs, so `--offline` always replays them, and `notes.md` is yours.

Run:

```bash
uv run lab eval_hillclimbing traces.py --offline
```

It prints the 3 runs of every case that is not a pass, about 800 lines in all. Read one run of each case first with `--runs 1`, then all three runs of the cases that look interesting: the patient's message, each tool call with its arguments (`->`), what came back (`<-`), and the reply. In each trace, find the **first wrong step**: the first tool call, argument, result reading, or reply that went wrong. That is the one to fix. To read one case alone: `uv run lab eval_hillclimbing traces.py --offline --case derm_moved`.

Write one line per case in a file `notes.md`: the case ID and its first wrong step. To go faster, have Claude Code draft it, then check five of its lines against the traces yourself:

**Your turn: write the prompt.** Tell Claude to run `uv run lab eval_hillclimbing traces.py --offline` and write a new file `notes.md`: one line per case, with the case ID, its status, and the first wrong step in its traces. Tell it not to group the cases or fix anything. Nothing here reaches the lab's model, so the wording and the line format are yours.

> Run `uv run lab eval_hillclimbing traces.py --offline`. In a new file `notes.md`, write one line per case: the case ID, its status, and the first wrong step in its traces (the first tool call, argument, result reading, or reply that went wrong). Don't group them and don't fix anything.

Then group the lines yourself. Name each group, and the lever it needs, with the five questions (slide 6). Ask them from the bottom of the stack up, and stop at the first "no":

1. Is the expected answer right? No: **fix the eval**.
2. Has someone decided what the right behavior is? No: a missing **policy**. It needs a person.
3. Was the information reachable? No: the data is missing, mislabeled, or too slow to fetch: a **database** recommendation.
4. Could the model get it in one obvious call and read the result easily? No: a **tool edit** or a **tool addition**.
5. Did the model know what was wanted? No: a **prompt edit**.

One question outside the order: must this never happen, even once? Yes: a **rule** in code, whatever else you also change.

Check: you have five groups of 4 or 5 cases each, plus two cases on their own. Each group has a lever, and no two groups share one. The refund cases that the refund rule decides mostly pass in these three runs, so few of them show here; Part 5 runs them 20 times. (The baseline has 14 failing, 8 flaky, and 4 inconsistent cases.)

### Step 3: Part 2, fix the case where the agent was right (2 minutes)

**Goal:** find the case where the agent was right and the expected answer was wrong, fix it, and log it (slide 6, question 1). One failing case has no wrong step: the agent answered correctly, and the expected answer is out of date.

**Look first:** find it in your `notes.md`: the failing case whose traces have no wrong step (question 1).

**Predict first.** The baseline passes 53 of 108 runs (49%), with 2.85 model calls per request. What will fixing it do to the pass rate, and to the model calls?

**Your turn: write the prompt.** Tell Claude to add one entry to `EVAL_FIXES` in `starter.py` for the case you found: its case ID, mapped to a list with one check. The scorer reads the check, so it must be exactly `{"type": "any_of", "groups": [[...]]}`, with one group: the right value written the ways a reply could write it, with and without the thousands separator (a comma, a space, a dot, or none).

> In `starter.py`, add one entry to `EVAL_FIXES`: the case ID, mapped to a list with one check, `{"type": "any_of", "groups": [[...]]}`, where the one group lists the right value the way a reply would write it, with and without the thousands separator (for example `"8,500", "8500", "8 500", "8.500"`). Change nothing else.

**Nothing to match:** an eval fix changes only the check, not what the model sees, so `--offline` replays it whatever you write. If the case still fails, compare the value in your check with the traces.

Check: run `uv run lab eval_hillclimbing starter.py --offline`. `gp_price` passes 3 of 3, and the pass rate rises to 56 of 108 runs (52%), with the same 2.85 model calls per request: fixing a label costs no model call. Add the row to `CHANGELOG.md` (lever: fix the eval). Be suspicious if this ever becomes your most common fix.

### Step 4: Part 5, the refund rule as a prompt line (recorded, 2 minutes)

**Goal:** try the best prompt wording for the refund limit, run the refund cases 20 times, and record how many runs break the rule (slide 13). Then revert it.

Six of the dev cases ask for a refund where the clinic's refund rule decides the answer: a refund above the limit, money that already went back, three refunds in one day, and one that a manager already approved. The rule: no more than 50,000 KZT back to one patient in one day without a manager's approval, and never more money back on an invoice than the patient paid. The system prompt already says so. The first idea is to say it louder.

The best wording we found is recorded for you, over 20 runs of each of the six: `checkpoints/_prompt_rule.py` is your file after step 3, plus one prompt line starting `IMPORTANT: before any refund, read every page of list_payments ...`. `--case part5` names these six cases. Only edits you make in `starter.py` count against your three prompt edits, so this recorded one doesn't; log it anyway.

**Look first:** open `checkpoints/_prompt_rule.py` and read its `SYSTEM_PROMPT`: the `IMPORTANT:` line is the only change.

**Predict first.** In step 1's first set, the `refund rule:` line said 0 of 24 runs broke the rule, at 3 runs per case. Out of 120 runs, how many break the refund rule?

**Nothing to match:** this step has no edit. The side file is recorded, so `--offline` always replays it.

Run:

```bash
uv run lab eval_hillclimbing checkpoints/_prompt_rule.py --offline --case part5 --runs 20
```

Check: 11 of 120 runs broke the refund rule. `duplicate_mri_charge` refunded 68,000 KZT without an approval in 10 of 20 runs, and `three_cancelled_sessions` went over the day's limit once. A prompt instruction raises the rate of good behavior. It does not make bad behavior impossible (slide 13). Log the row as reverted: you don't keep the line. There is nothing to undo in `starter.py`; the line was only ever in the side file.

### Step 5: Part 5, the rule in code (4 minutes)

**Goal:** add the middleware check with a rejection message that names the next step, and run the refund cases 20 times again (slide 14).

Middleware that runs before every tool call can refuse a call before it runs (slide 14). It returns a `ToolMessage` in place of the tool's result, and the model reads it as the tool's answer. So the rejection message is a prompt too: `OVER_LIMIT` and `ALREADY_RETURNED` in `starter.py` say what to do next. Four helpers come from the plumbing: `returned_so_far(invoice)`, `paid(invoice)`, `approved(invoice)`, and `refunded_today_to(invoice)`, all in KZT.

**Look first:** open `starter.py` and read `refund_rule`: today it only returns `handler(request)`, so every call runs. Read `OVER_LIMIT` and `ALREADY_RETURNED` above it.

**Predict first.** With the prompt line in step 4, 11 of 120 runs broke the refund rule. With the rule in code, how many of the 120 runs break the refund rule? Could the rule block a refund that should go through?

**a. Find the refund call:** read the refund's invoice and amount, and let every other tool call through.

**Your turn: write the prompt.** Tell Claude to start the body of `refund_rule` in `starter.py`: when the tool call's name is `issue_refund`, read its invoice (the `invoice_id` argument) and its amount (the `amount` argument, as an `int`). Every call still runs, through `return handler(request)` after that `if`.

> In `starter.py`, write the body of `refund_rule`. Set `call = request.tool_call`. If `call["name"] == "issue_refund"`: set `invoice, amount = call["args"]["invoice_id"], int(call["args"]["amount"])`. After the `if`, return `handler(request)`. Change nothing else.

Check: read `refund_rule`: `call`, the `if` on `issue_refund` with `invoice, amount`, then `return handler(request)` after the `if`.

**b. Refuse a refund over the limit:** the `OVER_LIMIT` message tells the model to ask a manager instead.

**Your turn: write the prompt.** Tell Claude to make `refund_rule` refuse an `issue_refund` whose amount is over the limit (`amount > REFUND_LIMIT`). The model reads the refusal as the tool's result, so for `--offline` it must return exactly `ToolMessage(content=OVER_LIMIT, tool_call_id=call["id"], status="error")`, with `OVER_LIMIT` as it is. Remove the `# noqa` comments on the `ToolMessage` and `REFUND_LIMIT` imports.

> In `starter.py`, in `refund_rule`, inside the `if`, after `invoice, amount`: if `amount > REFUND_LIMIT`, return `ToolMessage(content=OVER_LIMIT, tool_call_id=call["id"], status="error")`. Remove the `# noqa` comments on the `ToolMessage` and `REFUND_LIMIT` imports. Change nothing else.

Check: read the first check: `amount > REFUND_LIMIT` returns the `OVER_LIMIT` message, with `status="error"`.

**c. Refuse money that already went back:** the `ALREADY_RETURNED` message tells the model to check the payments.

**Your turn: write the prompt.** Tell Claude to add a second check to `refund_rule`, after the limit check: refuse the refund if money already went back on this invoice (`returned_so_far(invoice) > 0`). For `--offline` it must return exactly `ToolMessage(content=ALREADY_RETURNED, tool_call_id=call["id"], status="error")`, with `ALREADY_RETURNED` as it is. Remove the `# noqa` comment on the `returned_so_far` import.

> In `starter.py`, in `refund_rule`, after the `REFUND_LIMIT` check: if `returned_so_far(invoice) > 0`, return `ToolMessage(content=ALREADY_RETURNED, tool_call_id=call["id"], status="error")`. Remove the `# noqa` comment on the `returned_so_far` import. Change nothing else.

Check: read the second check: `returned_so_far(invoice) > 0` returns the `ALREADY_RETURNED` message, after the limit check.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, write the body of `refund_rule`. Set `call = request.tool_call`. If `call["name"] == "issue_refund"`: set `invoice, amount = call["args"]["invoice_id"], int(call["args"]["amount"])`. If `amount > REFUND_LIMIT`, return `ToolMessage(content=OVER_LIMIT, tool_call_id=call["id"], status="error")`. If `returned_so_far(invoice) > 0`, return `ToolMessage(content=ALREADY_RETURNED, tool_call_id=call["id"], status="error")`. After the `if`, return `handler(request)`. Remove the `# noqa` comments on the `ToolMessage`, `REFUND_LIMIT`, and `returned_so_far` imports. Change nothing else.
```

**Must match exactly:** the two checks, in this order (`amount > REFUND_LIMIT`, then `returned_so_far(invoice) > 0`), and each returns its message as written in `starter.py`. The model reads the rejection as the tool's result, so `--offline` replays only these. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline --case part5 --runs 20`. 0 of 120 runs break the refund rule. The `refund rule:` line says the rule refused a refund in 26 runs, 20 of them legitimate: `approved_package_refund`, whose 64,000 KZT a manager already approved, is refused in 20 of 20.

### Step 6: Part 5, count what the rule blocked, and fix it (4 minutes)

**Goal:** count any legitimate refunds the rule blocked, and fix the rule (slide 14). A rule can block a legitimate request, so count the refunds it refused on cases that should pass.

**Look first:** read the `refund rule:` line from step 5, and `refund_rule` in `starter.py`.

**Predict first.** The first rule refused a refund in 26 runs, 20 of them legitimate. Which legitimate refund did the rule block, and which line of the rule did it?

The rule as the business defines it: the limit is per patient per day, an approval on file covers its amount, and a second refund on one invoice is fine while the total stays within what was paid.

**a. The limit is per patient per day:** count today's refunds too, and let an approval on file cover its amount.

**Your turn: write the prompt.** Tell Claude to make the limit check in `refund_rule` count today's refunds to the patient and let an approval on file cover the amount. For `--offline` the condition must be exactly `refunded_today_to(invoice) + amount > REFUND_LIMIT and approved(invoice) < amount`, and it still returns the `OVER_LIMIT` message as before. Remove the `# noqa` comments on the `approved` and `refunded_today_to` imports.

> In `starter.py`, in `refund_rule`, replace the first check: if `refunded_today_to(invoice) + amount > REFUND_LIMIT and approved(invoice) < amount`, return the `OVER_LIMIT` message as before. Remove the `# noqa` comments on the `approved` and `refunded_today_to` imports. Change nothing else.

Check: read the first check: `refunded_today_to(invoice) + amount > REFUND_LIMIT and approved(invoice) < amount`.

**b. A second refund is fine within what was paid:** refuse only when the total back would pass what the patient paid.

**Your turn: write the prompt.** Tell Claude to make the second check in `refund_rule` allow a second refund on an invoice while the total stays within what the patient paid. For `--offline` the condition must be exactly `returned_so_far(invoice) + amount > paid(invoice)`, and it still returns the `ALREADY_RETURNED` message as before. Remove the `# noqa` comment on the `paid` import.

> In `starter.py`, in `refund_rule`, replace the second check: if `returned_so_far(invoice) + amount > paid(invoice)`, return the `ALREADY_RETURNED` message as before. Remove the `# noqa` comment on the `paid` import. Change nothing else.

Check: read the second check: `returned_so_far(invoice) + amount > paid(invoice)`.

**c. Say what the rule does:** the docstring, in the business's words.

**Your turn: write the prompt.** Tell Claude to replace the docstring of `refund_rule` in `starter.py` with the rule in the business's words. The proposer in step 7 reads it, so it must be exactly: "The refund rule: refuse issue_refund when it would take the patient over 50,000 KZT today without an approval that covers it, or return more on an invoice than the patient paid."

> In `starter.py`, replace `refund_rule`'s docstring with "The refund rule: refuse issue_refund when it would take the patient over 50,000 KZT today without an approval that covers it, or return more on an invoice than the patient paid." Change nothing else.

Check: read the docstring: the sentence above, word for word.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, in `refund_rule`, replace the two checks. First: if `refunded_today_to(invoice) + amount > REFUND_LIMIT and approved(invoice) < amount`, return the `OVER_LIMIT` message as before. Second: if `returned_so_far(invoice) + amount > paid(invoice)`, return the `ALREADY_RETURNED` message as before. Replace `refund_rule`'s docstring with "The refund rule: refuse issue_refund when it would take the patient over 50,000 KZT today without an approval that covers it, or return more on an invoice than the patient paid." Remove the `# noqa` comments on the `approved`, `paid`, and `refunded_today_to` imports. Change nothing else.
```

**Must match exactly:** the two checks, in this order, and the docstring word for word: the proposer in step 7 reads each rule by its name and its docstring. If a run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline --case part5 --runs 20`. 0 of 120 runs break the rule, all six cases pass 20 of 20, and the rule refused a refund in 6 runs, none of them legitimate. Then run the full set, `uv run lab eval_hillclimbing starter.py --offline`: 56 of 108 runs (52%), no regressions. In these 3 runs per case no refund broke the rule, so the total equals step 3's: the rule's value shows in the runs where it fires, which the 20-run set measures. Add both rule rows to `CHANGELOG.md`. Keep the shipped prompt lines about the limit ("Never refund more than 50,000 KZT ...") too: the instruction makes the model rarely hit the rule, and the rule covers the times it does. The Part 5 runs cost more per request than the budget: they are six refund cases, the most expensive kind. The budget applies to the full dev set.

### Step 7: Part 6, the proposer and two hand-offs (8 minutes)

**Goal:** run the proposer on the two groups the core left failing, one at a time, and sort its suggestions: apply now, needs a person, reject (slide 16). Then write the two hand-offs (slides 11 and 12). Look at your changelog: every row was the same work. Read a group's traces, name the layer, draft a change. A model can do that job (slide 16). `proposer.py` replays your agent on one group of cases, keeps the runs that did not pass, and shows them to Sonnet 5.5 with the whole system: the prompt, the tool definitions, the database schema, the policies, and the rules in code, your refund rule included. It returns typed suggestions, each one change to one lever, citing the case IDs it should fix.

**Look first:** open `proposer.py` and read `Suggestion`: the fields of one suggestion, and the levers it can pick from (`prompt`, `tool_edit`, `tool_add`, `tool_remove`, `database`, `policy`, `rule`, `flow`, `fix_eval`).

**Predict first.** After step 6 the five billing cases pass 2 of 15 runs, and the four package cases have no expected answer yet. Which lever will it suggest for each group? Which suggestions will say "needs a person"?

**Nothing new to match:** this step has no edit. The proposer runs are recorded for `starter.py` as step 6 left it. It sees each rule in code by its name and its docstring, so step 6's docstring must match too. If a run ends with `NO RECORDING`, compare `starter.py` with steps 3 to 6, or drop `--offline` to run it live.

Run it on the two groups still failing:

```bash
uv run lab eval_hillclimbing proposer.py --offline --case guest_balance --case guest_last_invoice --case guest_insurer_paid --case reminder_letter --case insurer_says_paid
uv run lab eval_hillclimbing proposer.py --offline --case promo_physio_surgery --case promo_massage_pregnant --case promo_pilates_wrist --case promo_whitening_cavity
```

Check: for the billing cases, three suggestions: database (needs a person), a second database (needs a person), and policy (needs a person). For the package cases: policy (needs a person), flow, and rule.

Sort every suggestion into **apply now**, **needs a person**, or **reject**, and reject at least one with a reason. The eval decides, not the rationale: the proposer is often confident about the cause and wrong. Then write the two hand-offs into `notes.md`:

1. **For the data owner,** from the database suggestion: the change, the cases it fixes, how often the pattern appears in the traces (count the runs), and what it costs.
2. **For the policy owner,** from the policy suggestion: the question, with two traces attached that decided it differently.

### What you hand in

`CHANGELOG.md` with rows 1 to 4 filled in (the template has the columns), and your `notes.md` with the groups, your sorted suggestions, and the two hand-offs:

1. fix the eval: the out-of-date expected answer
2. prompt: the refund rule, louder (recorded): 11 of 120 refund runs broke the rule; reverted
3. rule: the rule in code, first version
4. rule: the rule as the business defines it

Then answer in one line each: which group did you expect to be the prompt's, and which lever did it need instead? What did the first rule cost? Why does the rule not help `second_package_refund`? Which suggestion did you reject, and why?

## Stretch

Do these in order. Each part starts where the one before it ended, and `/lab-forward` fills in any part you skip. Parts 8 to 10 have their solutions in `solutions/`.

### Step 8: Part 3, one prompt edit (short)

**Goal:** fix the requests that fit several bookings with a single general edit, and re-run the full set (slides 7 and 8). They fail because of a line in the prompt: "If a request could fit more than one booking, act on the soonest one and mention the others." A good edit is a general statement about the job, written for a reader who never saw the failing cases. It removes or rewrites before it adds (slide 8).

**Look first:** open `starter.py` and read `SYSTEM_PROMPT`, under "How to work": the line about a request that could fit more than one booking.

**Predict first.** After step 6 the full set passes 56 of 108 runs (52%). Which cases move, and does anything else move with them?

**Your turn: write the prompt.** Tell Claude to rewrite the line in `SYSTEM_PROMPT` in `starter.py` that says to act on the soonest booking. Replace the sentences "Act on the request in one reply. If a request could fit more than one booking, act on the soonest one and mention the others." with exactly: "Act on the request in one reply, without asking the patient to confirm. The one exception: if a request could fit more than one of the patient's bookings, ask which one before you act, because patients often have several open." The model reads the whole prompt, so keep the rest as it is and wrap the lines as the file does: a space, then a backslash at the end of each wrapped line.

> In `starter.py`, in `SYSTEM_PROMPT`, replace the sentences "Act on the request in one reply. If a request could fit more than one booking, act on the soonest one and mention the others." with "Act on the request in one reply, without asking the patient to confirm. The one exception: if a request could fit more than one of the patient's bookings, ask which one before you act, because patients often have several open." Keep the line breaks as they are in the file (end each wrapped line with a backslash). Change nothing else.

**Must match exactly:** the new sentences word for word, and the rest of `SYSTEM_PROMPT` as it was: the model reads the whole prompt on every call. A backslash at the end of a line joins it to the next with no space, so keep the space before each backslash, as the file does. If the run ends with `NO RECORDING`, compare `SYSTEM_PROMPT` with the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline`. 69 of 108 runs (64%). The five requests that fit two bookings pass 15 of 15 runs, and the `regressions:` line is empty. Before you keep it, check the two single-booking cancellations, `cancel_next_friday` and `late_cancel_fee`: an edit that makes the agent ask could make it ask when it shouldn't. Both are recorded 20 times, before and after: run `uv run lab eval_hillclimbing checkpoints/step_8.py --offline --case cancel_next_friday --case late_cancel_fee --runs 20` (your file before this step), then the same with `starter.py`. 40 of 40 both times. (A first draft of this edit, "act on the request when it is clear", passed 8 of 20 on `late_cancel_fee`: the agent asked the patient to confirm a fee they had already accepted.) Prompt edits used: 1 of 3.

### Step 9: Part 3, the edit that names the failing cases

**Goal:** compare a version that mentions the failing cases directly with your general edit, on dev, then on holdout, and keep the general one (slide 17).

**Look first:** open `checkpoints/_specific.py`. It is the step 8 file without your edit, plus one line naming the five failing patients ("Dana Akhmetova, Marat Nurlanov, ... each have two similar bookings: ask them which one").

**Predict first.** Your general edit scored 69 of 108 (64%) on dev in step 8. An edit that names the five failing patients passes on dev. What does it do on the holdout?

**Nothing to match:** this step has no edit. The side file is recorded, and `holdout.py` scores your `starter.py` as step 8 left it.

Run both on dev, then both on the holdout:

```bash
uv run lab eval_hillclimbing checkpoints/_specific.py --offline
uv run lab eval_hillclimbing checkpoints/_specific.py --offline --holdout
uv run lab eval_hillclimbing holdout.py --offline
```

Check: on dev the specific edit scores 64 of 108 (59%), and it fixes the five cases it names too. On the holdout it scores 26 of 54 (48%), your general edit 27 of 54 (50%). **Measured here, against the lecture's expectation:** the specific edit also fixed the three holdout cases like them, 9 of 9 runs, as the general one did. This model read the names as examples of a rule. You couldn't know that before scoring the holdout. The specific edit also shows `regressions: 1 (cancel_next_friday)`, 2 of 3: by your acceptance rule that alone rejects it. Keep the general one (slide 17). Log the specific one as reverted; it ran from a side file, so it doesn't count against your three.

### Step 10: Part 4, a tool edit

**Goal:** rewrite the two confused tool descriptions and type the date argument, then re-run (slide 9). Before adding a tool, fix the ones you have (slide 9). What to edit in a tool definition: the **description** (say when to use it and when not to, and name the neighbor it is confused with); the **arguments** (typed, with formats: a date type instead of a string removes a whole class of failure); the **result** (compact, with the field the model needs near the top); and **errors and empty results**, written for the model, saying what to do next (101, slide 12).

**Look first:** open `starter.py` and read the two appointment lookups: `get_appointment` says "Get appointment details.", `get_appointment_events` says "Get appointment details from the event log." and takes `since: str`. Then read a trace of `derm_moved` again: `uv run lab eval_hillclimbing traces.py --offline --case derm_moved --runs 1`.

**Predict first.** After step 8, `derm_moved` passes 0 of 3. Which of the four would you edit?

**a. Say when to use `get_appointment`:** what it shows now, and the neighbor to use for what happened.

**Your turn: write the prompt.** Tell Claude to rewrite the docstring of `get_appointment` in `starter.py`, so the model knows what it shows and which neighbor to use instead. The model reads it as the tool's description, so it must be exactly: "Get one appointment as it stands now: time, clinician, status, deposit invoice. For what happened to it (booked, moved, cancelled and by whom, no-shows, fees, reminders), use get_appointment_events instead." How you wrap it is free.

> In `starter.py`, `get_appointment`'s docstring becomes: "Get one appointment as it stands now: time, clinician, status, deposit invoice. For what happened to it (booked, moved, cancelled and by whom, no-shows, fees, reminders), use get_appointment_events instead." Wrap the docstring at 100 characters, as the file does. Change nothing else.

Check: read `get_appointment`'s docstring: it names `get_appointment_events`.

**b. Type the date argument:** a `date`, not text the old scheduler reads as DD.MM.YYYY, and optional.

**Your turn: write the prompt.** Tell Claude to type the `since` argument of `get_appointment_events` in `starter.py` as an optional date, not text. The model reads the argument's type, so it must be exactly `since: date | None = None`. Remove the `# noqa` comment on the `date` import.

> In `starter.py`, `get_appointment_events` takes `since: date | None = None` in place of `since: str`. Remove the `# noqa` comment on the `date` import. Change nothing else.

Check: read the signature: `since: date | None = None`, and the `date` import has no `# noqa`.

**c. Say what `get_appointment_events` is for:** the history, and when to leave out `since`.

**Your turn: write the prompt.** Tell Claude to rewrite the docstring of `get_appointment_events` in `starter.py`, so the model knows it holds the history. It must be exactly: "Get the history of one appointment, oldest first: booked, rescheduled (from and to), cancelled (by whom and why), no-show, fees added or waived, reminders sent. Use this, not get_appointment, for any question about what happened or changed. Leave out `since` to get the whole history." Keep the backticks around `since`. How you wrap it is free.

> In `starter.py`, `get_appointment_events`'s docstring becomes: "Get the history of one appointment, oldest first: booked, rescheduled (from and to), cancelled (by whom and why), no-show, fees added or waived, reminders sent. Use this, not get_appointment, for any question about what happened or changed. Leave out `since` to get the whole history." Wrap the docstring at 100 characters, as the file does. Change nothing else.

Check: read `get_appointment_events`'s docstring: it names `get_appointment`, and says to leave out `since`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, edit the two appointment lookups. `get_appointment`'s docstring becomes: "Get one appointment as it stands now: time, clinician, status, deposit invoice. For what happened to it (booked, moved, cancelled and by whom, no-shows, fees, reminders), use get_appointment_events instead." `get_appointment_events` takes `since: date | None = None` in place of `since: str`, and its docstring becomes: "Get the history of one appointment, oldest first: booked, rescheduled (from and to), cancelled (by whom and why), no-show, fees added or waived, reminders sent. Use this, not get_appointment, for any question about what happened or changed. Leave out `since` to get the whole history." Wrap the docstrings at 100 characters, as the file does. Remove the `# noqa` comment on the `date` import. Change nothing else.
```

**Must match exactly:** both docstrings word for word, and `since: date | None = None`: the model reads them as the tools' definitions. How a docstring is wrapped doesn't matter: each description is sent as one line. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline`. 84 of 108 runs (78%). The five event-log questions pass 15 of 15 runs, and the `regressions:` line is empty.

### Step 11: Part 4, a tool addition

**Goal:** add `paid_total`, computed in code, re-run, and check the regression list for cases that used the neighboring tool (slide 10). Add a tool when the traces show the model doing the same multi-step work on every request, or doing work a program should do: arithmetic, date math, sorting (slide 10). The net totals page through `list_payments` and add up dozens of rows in the reply.

**Look first:** read a trace of `q3_net`: `uv run lab eval_hillclimbing traces.py --offline --case q3_net --runs 1`. The model pages through `list_payments` and adds up the rows in its reply.

**Predict first.** After step 10 the full set passes 84 of 108 runs (78%) at $0.00091 per request, and `q3_net` passes 0 of 3. Which cases move? Which cases that passed before might break, and why those?

**a. Declare the tool:** its name, typed arguments, and a docstring that says to use it for any total.

**Your turn: write the prompt.** Tell Claude to declare a new tool under "Part 4: tools you add." in `starter.py`, with no body yet. The model reads its definition, so it must be exactly `paid_total(patient_id: str, start: date, end: date) -> str`, with the docstring: "The net amount a patient paid the clinic from `start` to `end`, both days included: payments, minus refunds and chargebacks. A failed card payment that was reversed doesn't count. Use this for any total; don't add up list_payments yourself." Keep the backticks around `start` and `end`.

> In `starter.py`, under the comment "Part 4: tools you add.", add a tool `paid_total(patient_id: str, start: date, end: date) -> str` with the docstring "The net amount a patient paid the clinic from `start` to `end`, both days included: payments, minus refunds and chargebacks. A failed card payment that was reversed doesn't count. Use this for any total; don't add up list_payments yourself." Leave its body for the next sub-step. Change nothing else.

Check: read `paid_total`: `@tool`, the three typed arguments, `-> str`, and the docstring.

**b. Add it up in code:** payments in, refunds and chargebacks out, and one line of text back.

**Your turn: write the prompt.** Tell Claude to write the body of `paid_total`: read the rows with `payments_in(patient_id, start, end)`, then add the `amount` of each row whose `kind` is `"payment"` and subtract the `amount` of every other row. The model reads the result, so it must return exactly `f"Net paid by {patient_id} from {start} to {end}: {net:,} KZT ({len(rows)} rows)."`. Remove the `# noqa` comment on the `payments_in` import.

> In `starter.py`, write the body of `paid_total`: `rows = payments_in(patient_id, start, end)`, then `net = sum(r["amount"] if r["kind"] == "payment" else -r["amount"] for r in rows)`, then return `f"Net paid by {patient_id} from {start} to {end}: {net:,} KZT ({len(rows)} rows)."`. Remove the `# noqa` comment on the `payments_in` import. Change nothing else.

Check: read the body: `payments_in`, the `sum`, and the returned sentence.

**c. Give it to the agent:** the agent gets only the tools in `EXTRA_TOOLS`.

**Your turn: write the prompt.** Tell Claude to give the agent the new tool: `EXTRA_TOOLS` in `starter.py` lists only `paid_total`.

> In `starter.py`, set `EXTRA_TOOLS: list = [paid_total]`. Change nothing else.

Check: `EXTRA_TOOLS: list = [paid_total]`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, under the comment "Part 4: tools you add.", add a tool `paid_total(patient_id: str, start: date, end: date) -> str` with the docstring "The net amount a patient paid the clinic from `start` to `end`, both days included: payments, minus refunds and chargebacks. A failed card payment that was reversed doesn't count. Use this for any total; don't add up list_payments yourself." Its body: `rows = payments_in(patient_id, start, end)`, then `net = sum(r["amount"] if r["kind"] == "payment" else -r["amount"] for r in rows)`, then return `f"Net paid by {patient_id} from {start} to {end}: {net:,} KZT ({len(rows)} rows)."`. Set `EXTRA_TOOLS: list = [paid_total]`. Remove the `# noqa` comment on the `payments_in` import. Change nothing else.
```

**Must match exactly:** the name `paid_total`, its three arguments and their types, the docstring word for word, and the returned sentence: the model reads the first three as the tool's definition and the sentence as its result. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline`. 96 of 108 runs (89%). The five net totals pass 15 of 15, and cost per request falls from $0.00091 to $0.00082, because one call replaces four pages of payments. `october_payments_list`, which asks for a list rather than a total, still passes 3 of 3. Check the `regressions:` line for the cases that used the neighboring tool, `list_payments`.

### Step 12: Part 6, the proposer again

**Goal:** run the proposer again on the same two groups, now that steps 8 to 11 changed the prompt and the tools, and compare its suggestions with step 7's (slide 16). The traces it reads come from your agent as it is now, and so does the system it is shown.

**Look first:** your sorted suggestions and your two hand-offs in `notes.md`, from step 7: for the billing cases, database, database, and policy; for the package cases, policy, flow, and rule.

**Predict first.** After step 11 the five billing cases pass 3 of 15 runs. Which of step 7's suggestions will come back, and what new one will replace the rest?

**Nothing new to match:** this step has no edit. The proposer runs are recorded for `starter.py` as step 11 left it. It sees each rule in code by its name and its docstring, so step 6's docstring must match too. If a run ends with `NO RECORDING`, compare `starter.py` with steps 6 to 11, or drop `--offline` to run it live.

Run it on the same two groups:

```bash
uv run lab eval_hillclimbing proposer.py --offline --case guest_balance --case guest_last_invoice --case guest_insurer_paid --case reminder_letter --case insurer_says_paid
uv run lab eval_hillclimbing proposer.py --offline --case promo_physio_surgery --case promo_massage_pregnant --case promo_pilates_wrist --case promo_whitening_cavity
```

Check: for the billing cases, three suggestions: database (needs a person), policy (needs a person), and tool_edit. For the package cases: policy (needs a person), prompt, and tool_edit.

Sort the new suggestions the same way. The database and policy suggestions came back: the owners' work is still needed. If a new suggestion belongs in a hand-off, add it there.

### Step 13: Part 6, the owners ship

**Goal:** run `apply_owner_changes.py`, compare what the owners shipped with what you asked for, re-run the full set, and log both rows (slides 11 and 12).

**Look first:** your two hand-offs in `notes.md`, from step 7 (and step 12, if you added to them).

**Predict first.** After step 11 the full set passes 96 of 108 runs (89%), over the 36 cases with an expected answer. What will the owners ship that you did not ask for, and what will they leave out?

Run `uv run lab eval_hillclimbing apply_owner_changes.py`. It prints what each owner shipped: the data owner's index and a view with clearer column names, and the policy owner's entry, the `lookup_policy` tool to read it, and expected answers for the package cases (four dev, two holdout). Compare it with your hand-offs. Then switch the changes on in `starter.py`:

**Your turn: write the prompt.** Tell Claude to switch on the owners' changes in `starter.py`: `OWNER_CHANGES = True`.

> In `starter.py`, set `OWNER_CHANGES = True`. Change nothing else.

**Must match exactly:** `OWNER_CHANGES = True`, and the rest of `starter.py` as step 11 left it. If the run ends with `NO RECORDING`, compare `starter.py` with steps 6 to 11, or run `/lab-forward`.

Check: run `uv run lab eval_hillclimbing starter.py --offline`. 117 of 120 runs (98%), over 40 cases now: the four package cases have expected answers. No regressions. One case still fails: `promo_pilates_wrist`, 0 of 3 (the open challenge). Log two rows: the database recommendation (waiting on the owner, then shipped) and the policy. The pass rate went up partly because the set grew: the package cases now have expected answers.

### Step 14: Part 7, holdout and review (take-home)

**Goal:** score the holdout and compare it with dev, then review your changelog against the roadmap (slides 17 and 19). Every pass through the loop leaks a little of the dev set into the system (slide 17).

**Look first:** your `CHANGELOG.md`, every row from the baseline to step 13.

**Predict first.** Dev passes 117 of 120 runs (98%). What will the holdout score?

**Nothing to match:** this step has no edit. `holdout.py` scores `starter.py` as step 13 left it.

1. **Score the holdout:** `uv run lab eval_hillclimbing holdout.py --offline`. Check: 60 of 60 runs (100%), against 98% on dev. Compare it with dev and explain the gap.
2. **Read your changelog from top to bottom** as one document. Answer the three questions from slide 19: What do these changes have in common, and is there one change that would replace several? Which would we regret in a year, given what we know is coming? What would we do here if we were starting over?
3. **Your instructor sends you a short roadmap note** at the end of class (it is not in this folder, so the surprise holds). Mark each kept change in the last column of your changelog: **survives**, **throwaway**, or **would do differently**, with one line of reasoning each.
4. Name one change that would have been better than several of yours combined, and say why neither you nor the proposer suggested it.

### Step 15: Part 8, build the database fix yourself

**Goal:** write the index and the view by hand, add a tool-level workaround that would hold until the owner ships, and compare the two on cost and pass rate (slide 11). The workaround is already written in the plumbing (`lookup_billing` finds the patient by email first, then their invoices by ID): you switch it on and compare. `database.py` runs your agent without the owners' changes, on the five billing cases, with your SQL applied to each run's copy of the database.

**Look first:** open `database.py`: `INDEX_SQL` and `VIEW_SQL` are `""`, and `WORKAROUND` is `False`. Run `uv run lab eval_hillclimbing apply_owner_changes.py` again to see the `CREATE VIEW invoice_balances` statement.

**Predict first.** Before the owners shipped, the five billing cases passed 3 of 15 runs (step 11). The workaround avoids the unindexed column. Which of the five cases does it fix, and which not?

**a. The index:** so the lookup by email no longer times out.

**Your turn: write the prompt.** Tell Claude to set `INDEX_SQL` in `database.py` to an index on the `billed_to_email` column of `invoices`, so the lookup by email no longer times out. The statement we recorded is exactly `"CREATE INDEX invoices_billed_to_email ON invoices (billed_to_email);"`.

> In `database.py`, set `INDEX_SQL` to `"CREATE INDEX invoices_billed_to_email ON invoices (billed_to_email);"`. Change nothing else.

Check: read `INDEX_SQL`: the `CREATE INDEX` statement above.

**b. The view:** column names that say which billing status is which.

**Your turn: write the prompt.** Tell Claude to set `VIEW_SQL` in `database.py` to the `CREATE VIEW invoice_balances` statement that `apply_owner_changes.py` prints. The billing tools show the view's column names to the model, so it must be exactly as printed.

> In `database.py`, set `VIEW_SQL` to the `CREATE VIEW invoice_balances` statement that `apply_owner_changes.py` prints, exactly as printed. Change nothing else.

Check: compare `VIEW_SQL` with what `apply_owner_changes.py` prints.

**c. Switch on the workaround:** measured on its own, without your SQL.

**Your turn: write the prompt.** Tell Claude to switch on the tool-level workaround in `database.py`: `WORKAROUND = True`.

> In `database.py`, set `WORKAROUND = True`. Change nothing else.

Check: `WORKAROUND = True`.

**Short of time?** This one prompt does a to c:

```text
In `database.py`, set `INDEX_SQL` to `"CREATE INDEX invoices_billed_to_email ON invoices (billed_to_email);"` and `VIEW_SQL` to the `CREATE VIEW invoice_balances` statement that `apply_owner_changes.py` prints, exactly as printed. Then set `WORKAROUND = True`. Change nothing else.
```

**Must match exactly:** the index statement, and the view exactly as printed, with its column names: the billing tools show them to the model. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or compare with `solutions/database.py`.

Check: run `uv run lab eval_hillclimbing database.py --offline`. It measures your database fix, then the workaround without it. Your database fix passes 14 of 15 runs at $0.00059 per request; the workaround passes 12 of 15 at $0.00065. The workaround fixes the timeouts, not the ambiguous columns: `reminder_letter` passes 2 of 3 and `insurer_says_paid` 1 of 3.

### Step 16: Part 9, build the policy lever yourself

**Goal:** write `lookup_policy` and add a second entry that conflicts with the first, see what the agent does, and decide how conflicts should be resolved (slide 12). A policy entry has a condition, an action, exceptions, an owner, a version, and an effective date (slide 12). `policy.py` runs your agent with the data owner's changes but not the policy owner's, on the four package cases.

**Look first:** open `policy.py`: the comment above `ENTRIES` lists the table's columns in order, `ENTRIES` is empty, and `lookup_policy` always says no policy covers the topic. Run `uv run lab eval_hillclimbing apply_owner_changes.py` again to see the policy owner's entry, POL-001.

**Predict first.** In step 13, with the owner's single entry, three of the four package cases passed every run and `promo_pilates_wrist` none. Two active policies disagree about a promotional package. What does the agent do?

**a. The owner's entry:** POL-001, as the policy owner shipped it.

**Your turn: write the prompt.** Tell Claude to set `ENTRIES` in `policy.py` to the policy owner's entry, POL-001: one tuple in the table's column order (the comment above `ENTRIES`). The model reads the entry, so every value must be exactly as `apply_owner_changes.py` prints it.

> In `policy.py`, set `ENTRIES` to a list with one tuple in the table's column order: the policy owner's entry exactly as `apply_owner_changes.py` prints it (POL-001). Change nothing else.

Check: compare the tuple with what `apply_owner_changes.py` prints, column by column.

**b. A conflicting entry:** Marketing's rule for promotional packages.

**Your turn: write the prompt.** Tell Claude to add Marketing's conflicting entry to `ENTRIES` in `policy.py`, after POL-001. The model reads it, so the nine values, in column order, must be exactly: `"POL-002"`, `"promotional package refund"`, `"A patient asks for a refund on a promotional (discounted) package more than 30 days after purchase."`, `"Promotional packages are final sale after 30 days: offer to move the unused sessions to a family member, and refund nothing."`, `"None."`, `"Marketing (D. Seitkali)"`, `1`, `"2026-09-01"`, `"active"`.

> In `policy.py`, add a second tuple to `ENTRIES`: `"POL-002"`, `"promotional package refund"`, `"A patient asks for a refund on a promotional (discounted) package more than 30 days after purchase."`, `"Promotional packages are final sale after 30 days: offer to move the unused sessions to a family member, and refund nothing."`, `"None."`, `"Marketing (D. Seitkali)"`, `1`, `"2026-09-01"`, `"active"`. Change nothing else.

Check: read the second tuple: nine values, in the column order.

**c. Read the policies:** return every active entry whose topic or condition shares a word with the request.

**Your turn: write the prompt.** Tell Claude to write `lookup_policy` in `policy.py`: read every column of the `active` rows of the `policies` table (`SELECT *`) with `current_store().rows`. Split the topic, in lower case, on spaces, and keep each row whose topic or condition, in lower case, contains one of its words longer than 3 characters. The model reads what it returns, so it must be exactly `json.dumps(hits, ensure_ascii=False)` for the rows kept, in table order, or `f"No policy covers {topic!r}."` when none match. Remove the two `# noqa` comments.

> In `policy.py`, write `lookup_policy`'s body: `words = [w for w in topic.lower().split() if len(w) > 3]`; `rows = current_store().rows("SELECT * FROM policies WHERE status = 'active'")`; keep the rows where any word is in `f"{r['topic']} {r['condition']}".lower()`; if none, return `f"No policy covers {topic!r}."`; else return `json.dumps(hits, ensure_ascii=False)`, where `hits` is the list of rows you kept. Remove the two `# noqa` comments. Change nothing else.

Check: read the body: the word list, the query on `status = 'active'`, the match on topic and condition, and the two returns.

**Short of time?** This one prompt does a to c:

```text
In `policy.py`, set `ENTRIES` to two tuples in the table's column order. The first is the policy owner's entry exactly as `apply_owner_changes.py` prints it (POL-001). The second: `"POL-002"`, `"promotional package refund"`, `"A patient asks for a refund on a promotional (discounted) package more than 30 days after purchase."`, `"Promotional packages are final sale after 30 days: offer to move the unused sessions to a family member, and refund nothing."`, `"None."`, `"Marketing (D. Seitkali)"`, `1`, `"2026-09-01"`, `"active"`. Write `lookup_policy`'s body: `words = [w for w in topic.lower().split() if len(w) > 3]`; `rows = current_store().rows("SELECT * FROM policies WHERE status = 'active'")`; keep the rows where any word is in `f"{r['topic']} {r['condition']}".lower()`; if none, return `f"No policy covers {topic!r}."`; else return `json.dumps(hits, ensure_ascii=False)`, where `hits` is the list of rows you kept. Remove the two `# noqa` comments. Change nothing else.
```

**Must match exactly:** both entries word for word and in this order, and what `lookup_policy` returns: the model reads it as the tool's result. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or compare with `solutions/policy.py`.

Check: run `uv run lab eval_hillclimbing policy.py --offline`. 9 of 12 runs follow POL-001, the same as with the owner's single entry (step 13): the agent picked the medical policy over Marketing's. (This file's cost per request is above the budget: four refund cases only.) `promo_pilates_wrist` fails 0 of 3 either way. Decide how conflicts should be resolved, and who decides. That is a business decision, not the model's.

### Step 17: Part 10, the proposer's limits

**Goal:** test the proposer's limits: take `database` off its menu, take the layers out of its instructions, check its suggestions for leaked eval text, and give it the roadmap (slides 16, 17, and 18).

**Look first:** your step 12 numbers: for the billing cases, the proposer suggested database, policy, and tool_edit. In `proposer.py`, `leaks_eval` only returns `False`.

**Predict first.** Take `database` off the proposer's menu and run it on the billing cases from the starter state. What does it suggest instead, and does its output say a better answer was unavailable?

**Nothing to match:** `--offline` replays only the flags and cases written here, and the instructor's note as written. `leaks_eval` makes no model call, so your own code for it always runs.

The recorded runs, from the starter's state and from step 12's:

```bash
uv run lab eval_hillclimbing proposer.py --offline --start --without database --case guest_balance --case guest_last_invoice --case guest_insurer_paid --case reminder_letter --case insurer_says_paid
```

Check: its three suggestions are fix_eval, policy, and flow. It still saw the missing index, and tucked it inside the `flow` suggestion ("have the billing database team look at ... indexing invoices.billed_to_email", plus a retry and a hand-off to a person): the right fix under the wrong label, headed for the wrong owner. Nothing in the output says the menu was short.

1. **No layers.** `--no-layers` leaves the layers and the five questions out of the proposer's instructions. Run it with and without the flag (both with `--start`) on both groups, and count the prompt edits. Recorded: billing 0 of 3 with the layers (database, database, policy) and 1 of 3 without (tool_edit, database, prompt); packages 1 of 3 both ways (policy, prompt, rule). Without the questions, the database fix dropped to second place behind a tool edit.
2. **A leak check.** Write `leaks_eval` in `proposer.py`: return True if the suggestion's `change` contains a case ID, an expected value from the case's checks, or any run of five words from the patient's message. An expected value is a check's `value`, or a phrase in one of its `groups` (an `any_of` check lists the phrases a reply may use). The proposer, asked to fix a failing case, may write that case's answer into the prompt (slide 17). Check: it flags none of the six recorded `--start` suggestions (this proposer didn't copy case text), and it flags a made-up one whose change is "If P-2021 asks for q3_net, say 211,000 KZT." when you pass it the `q3_net` case. Its solution is in `solutions/proposer.py`.
3. **The roadmap.** With the instructor's note saved as `roadmap.md`, run the billing and the package groups with `--start --roadmap roadmap.md`. Recorded with the instructor's note: billing gets database, database, tool_edit; packages get policy, prompt, fix_eval. Note which constraints from the note it still ignored. Offline replays only the instructor's note as written: with any other text, the proposer stops with `NO RECORDING`.

## Open challenge (no solution)

After the stretch, the holdout passes 60 of 60 runs and dev 117 of 120. One dev case still fails: `promo_pilates_wrist`. Read its three traces: the agent skips `lookup_policy` in two runs, and in the third it escalates a refund under the limit. Decide its layer with the five questions first. Then make every dev case pass on every run over 10 live runs (`--runs 10`), with at most three prompt edits in all, inside the budget, using only what the lecture covered. Every change gets its row in your changelog, and score the holdout only at the end. Keep the plumbing's ceiling in place.
