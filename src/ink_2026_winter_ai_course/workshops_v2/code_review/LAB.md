# Using AI for Code Reviews: lab

Tulpar Pay runs card payments, refunds, and payouts for online merchants in Kazakhstan. Its API is `payments-service`, a Python repo. Eight pull requests are open against it, and Tulpar Pay wants a review bot. In this lab you score the bot on PRs whose problems are known, then make the numbers move, cheapest change first.

You work with Claude Code, and you check each change yourself. Before each part, write down your prediction first, then run it.

**Prerequisite:** Agent Anatomy 101 (the model call, structured output, the ceiling, `create_agent`).

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/code_review
   ```

4. Build the repo you review (one command, about two seconds):

   ```bash
   uv run lab code_review prs.py
   ```

   You should see `Built payments-service/ with 10 branches: main, one per PR, and pr-6-partial-refunds-fixes (PR 6 after the author's fixes)`, then the eight PRs and the fixes branch. `payments-service/` is a real git repo on your laptop: every PR is a branch on top of `main`, and its diff is `git diff main...<branch>`. No GitHub, no token.

Run `prs.py` again only to start over: it rebuilds `payments-service/` from scratch and deletes anything you changed there. `uv run lab code_review ...` works from any folder in the course repo, but staying in this folder is simplest: Claude Code finds the lab files here. Never run `uv` inside `payments-service/`: it is a separate project, and `uv` would try to install its packages.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to set `VERIFY_PROMPT` in `starter.py`". Write your own prompt for Claude Code from it, then read the code it wrote against the check under the task. Stuck? Compare your prompt with the prompt that works, under the task.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each, and each says what to change and why. Each sub-step's check is about reading the code, not running it.
- **Short of time?** The solution prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in steps 1 to 7 with no Claude Code; the stretch parts' solutions are in `solutions/stretch.py`.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`.

## How the lab runs

- **`--offline`** replays recorded live runs. Your own code still runs, with no network call and no key. A recording covers only the shipped code: if you change a prompt or a schema, offline stops with `No recorded reply for this request`. Drop `--offline` to run it live.
- **Live** (no flag) calls the model through OpenRouter. One review costs well under a cent; a 10-run command about $0.01. PR 6 is the expensive one: about 21,000 input tokens per review.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.41 when measured on 2026-11-29, after the steps were split into sub-steps (about $0.35 for the core).
- **The model:** `anthropic/claude-haiku-5.5` (`MODEL_ID`), reasoning off, in every part. Its replies vary from run to run at any temperature, so every command reviews a PR 10 times (`RUNS`) and reports how many runs did what.
- **The ceiling:** the plumbing stops any command at 25 model calls per review (`CEILING`). It protects the shared keys, so don't raise it.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first. If Claude Code runs from the repository root, add `--lab code_review` to any of the four.

## What's here

| Path | What |
|---|---|
| `starter.py` | Your file for the core: the context block (Part 1), group, vote, and verify (Part 5). The `TODO`s are yours |
| `stretch.py` | Your file for the stretch parts, with `solutions/stretch.py` beside it |
| `prs.py` | Builds `payments-service/` and gives you each PR: `prs.diff(n)` (numbered), `prs.pull_file(n, "ticket.md")` |
| `payments-service/` | The repo you review (built by `prs.py`, not committed). Each PR's description, ticket, and context card are in `.pulls/pr-<n>/` on `main` |
| `answer_keys/` | What is planted in each PR. **Do not open it before you finish Part 0** |
| `pools/` | 30 recorded baseline reviews per PR (Part 5 samples from them) |
| `_plumbing.py`, `_stretch_plumbing.py` | The model, schemas, harness, ceiling, and command lines. No need to edit them |
| `recordings/`, `results/` | The recorded replies `--offline` replays, and what each recorded run measured |
| `checkpoints/` | The start of every step, for `/lab-forward` |

**The PRs.** PR 0 is a small, correct change: the clean control. PRs 1 to 6 each have planted problems in money arithmetic, time zones, retry safety, access, or scale. PR 7 is for stretch Part 7.

**The harness, in two lines.** Every PR has an answer key: each planted problem has a file, a range of new-file lines, and a few words a finding must use. A finding that matches is a **keyed hit**; every other finding is **valid** (a real problem nobody planted) or **noise**, and that label is a person's call.

The diff the reviewer gets is numbered: each line shows its line number in the new file, so a finding can name a line. The recorded runs' valid and noise labels come from a Sonnet judge, run once by the maintainers; `?` means nobody has labeled that finding yet.

## Part 0: the baseline (recorded, about 3 minutes of the 25-minute core)

**Step 1: predict, then read the baseline** (lecture slides 3 and 4).

**Goal:** run the baseline on PRs 0 to 6 and record the scores, including the noise count on PR 0. The baseline (slide 3) is one model call per review that returns typed findings: file, line, severity (`blocking`, `should_fix`, `nit`), what is wrong, and a concrete failure scenario. An empty list is a valid answer. Its 30 runs per PR are recorded.

**Look first:** read PR 4's description and diff:

```bash
cat payments-service/.pulls/pr-4/description.md
git -C payments-service diff main...pr-4-merchant-refunds
```

To read it in a browser instead, open `apps/lessons_v2/code_review-prs.html` (from the repository root) and pick PR 4 in the list. It shows every PR's description, ticket, context cards, and diff, with new-file line numbers. It needs no server and no build.

**Predict first.** Write down every problem you see in PR 4, and how many of them one review will find.

**Nothing to match:** this step has no edit. The baseline runs are recorded, so `--offline` always replays them.

Check: run

```bash
uv run lab code_review starter.py baseline --offline
uv run lab code_review starter.py show --pr 4 --offline
```

PR 0 has nothing wrong, and `15 of 30` reviews commented on it anyway. Under PR 4, the line `planted problems caught` shows the missing owner check (printed as `ownership`) in 2 of 30 reviews, the missing timeout in 30 of 30, and the missing retry safety (printed as `idempotency`: there is no idempotency key, so a retried request refunds twice) in 14 of 30. `show` prints one review: its keyed hits, then its other findings marked `other`. Write down valid or noise for each, then compare with the judge's labels: add `--labels`. Then open the key and compare it with your list:

```bash
cat answer_keys/pr-4.json
```

## Core (25 minutes with Part 0)

### Part 1: give it what it is missing: context (PR 1, about 8 minutes)

PR 1 adds a CSV export of a merchant's payments. It loads every payment into memory and runs one refunds query per payment. Whether that matters depends on who uses the export, and that is not in the diff. PR 1 has two context cards, short files about the change that say who uses it, its traffic, and what breaks if it fails.

Context card A: an internal finance tool, 3 users, weekly. Context card B: a merchant-facing button, merchants with millions of payments, on the same workers as checkout.

**Step 2: predict, then add the context block** (lecture slides 5 and 6).

**Goal:** add the typed context block, run under both context cards, and confirm the severity changes. Severity depends on context, and context is not in the diff.

**Look first:** read the two context cards:

```bash
cat payments-service/.pulls/pr-1/context-a.md payments-service/.pulls/pr-1/context-b.md
```

Then open `starter.py`: `ReviewContext` has no fields yet, `render_context` raises `NotImplementedError`, and `CONTEXT_RULE` is `""`.

**Predict first:** under each context card, approve or block? Write the severity you expect for the scale finding under A and under B. The baseline rated it `should_fix` in 29 of 30 runs, with no basis.

**a. Type the context:** the context card's six fields.

**Your turn: write the prompt.** Tell Claude to give `ReviewContext` in `starter.py` the context card's six fields, all `str`, and keep its docstring. The model reads the fields in this order, so for `--offline` the names and order must be exactly: `who_uses_it`, `traffic`, `data`, `if_it_fails`, `rollout`, `urgency`.

> In `starter.py`, give `ReviewContext` six `str` fields, in this order: `who_uses_it`, `traffic`, `data`, `if_it_fails`, `rollout`, `urgency`. Keep its docstring. Change nothing else.

Check: read `ReviewContext`: six `str` fields in that order, and its docstring.

**b. Render it into the prompt:** the context block the reviewer reads before the diff.

**Your turn: write the prompt.** Tell Claude to write `render_context(ctx)` in `starter.py`: the context block the reviewer reads before the diff. The model reads it, so for `--offline` it must return exactly `"Context:\n"`, then one line per field in the order of `ctx.model_dump()`: the field name as it is, a colon, one space, the value. Join the lines with `"\n"`, with nothing after the last one.

> In `starter.py`, write `render_context(ctx)` so it returns `"Context:\n"` followed by one line per field, `f"{name}: {value}"` for each `name, value` in `ctx.model_dump().items()`, joined with `"\n"`. Change nothing else.

Check: read `render_context`: `"Context:\n"`, then one `name: value` line per field.

**c. Rate severity from the context:** and name the context field that justifies it.

**Your turn: write the prompt.** Tell Claude to set `CONTEXT_RULE` in `starter.py`: a rule that rates severity from the context block. It goes at the end of the system prompt, so for `--offline` it must be exactly this string, leading space included: `" Rate each finding's severity from the context block: blocking only if the context says that failure matters here. In context_field, name the context field that justifies the severity, or none."`

> In `starter.py`, set `CONTEXT_RULE` to this string, leading space included: `" Rate each finding's severity from the context block: blocking only if the context says that failure matters here. In context_field, name the context field that justifies the severity, or none."` Change nothing else.

Check: read `CONTEXT_RULE`: it starts with a space, and the words are exactly the ones in the task.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, give `ReviewContext` six `str` fields, in this order: `who_uses_it`, `traffic`, `data`, `if_it_fails`, `rollout`, `urgency`. Keep its docstring. Write `render_context(ctx)` so it returns `"Context:\n"` followed by one line per field, `f"{name}: {value}"` for each `name, value` in `ctx.model_dump().items()`, joined with `"\n"`. Set `CONTEXT_RULE` to this string, leading space included: `" Rate each finding's severity from the context block: blocking only if the context says that failure matters here. In context_field, name the context field that justifies the severity, or none."` Change nothing else.
```

**Must match exactly:** the six field names in order, the `Context:` line and one `name: value` line per field, and `CONTEXT_RULE` word for word, leading space included. `--offline` replays only a request that matches the recording. If the run ends with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run

```bash
uv run lab code_review starter.py context --pr 1 --card a --offline
uv run lab code_review starter.py context --pr 1 --card b --offline
```

Under context card A: `approve 10`, and the scale finding is a `nit` in 8 of 9. Under context card B: `request_changes 10`, and the scale finding is `blocking` in 10 of 10, citing `if_it_fails`. Each finding now shows the context field in brackets. Same diff, same prompt, two right answers: severity was a guess until the reviewer had context. No extra model call.

**Step 3: score the context block on clean PR 0** (lecture slide 4).

**Goal:** score the context block on the clean PR too: the noise count on PR 0. A context block is more text for the reviewer to react to.

**Look first:** your step 1 numbers for PR 0, which has nothing wrong: 15 of 30 baseline reviews commented, 0.6 noise per review.

**Predict first:** with the context block, will the reviewer be quieter, louder, or the same on PR 0? Write down the noise per review you expect.

**Nothing new to match:** this step has no edit. It replays with the code step 2 left.

Check: run

```bash
uv run lab code_review starter.py context --pr 0 --offline
```

Compare the noise per review with the baseline's on PR 0 (both are printed). Did the context block make the reviewer quieter, louder, or the same? Write the number in your hand-in.

### Part 5: spend more calls: repeat, vote, verify (PR 5, about 14 minutes)

PR 5 refuses refunds more than 30 days after capture. It compares `clock.now()` with `payment.captured_at`. In this service `captured_at` is stored as naive UTC (no time zone attached), and `clock.now()` returns naive Almaty time (UTC+5). So the window closes 5 hours early. The diff does not show `clock.py`.

**Step 4: one review is one sample** (lecture slide 13).

**Goal:** see that one review is one sample.

**Look first:** read PR 5's description and diff, in the browser (`apps/lessons_v2/code_review-prs.html`, PR 5) or in the terminal:

```bash
git -C payments-service diff main...pr-5-refund-window
```

**Predict first:** the same prompt and the same diff, 30 runs. In how many is the time-zone bug found? In step 1, the baseline caught PR 4's missing retry safety in 14 of 30.

**Nothing to match:** this step has no edit. It reads the recorded pool.

Check: run

```bash
uv run lab code_review starter.py pool --pr 5 --offline
```

`found in 9 of 30`. Each `+` is a review that found it.

**Step 5: group the findings and vote** (lecture slide 14).

**Goal:** run N reviews and group matching findings, then vote. Keeping anything any run found cuts misses and adds noise. Keeping what k of N found does the reverse.

To vote, you need to know when two reviews report the same thing: the same file, a line close by, and a similar claim. `similar(a, b)` (in `_plumbing.py`) says whether two claims share at least 20% of their words.

**Look first:** open `starter.py`: `group` and `vote` only raise `NotImplementedError`. In `_plumbing.py`, read `NEAR` (3 lines) and `similar`.

**Predict first:** in step 4, one review found the time-zone bug in 9 of 30. Draw groups of five reviews from the pool: in what share of groups will "any run" keep the bug, and in what share will "3 of 5"? And will each keep more or fewer other findings than one review?

**a. Walk the findings:** every finding of every review, in order, each remembered with its run number.

**Your turn: write the prompt.** Tell Claude to start `group(reviews)` in `starter.py`: walk every finding of every review in order, and use the review's index as its run number. A group holds a list of findings and a set of run numbers; for now, each finding starts its own group. Return the groups' lists of findings, in the order the groups were made. Keep the findings in the order they arrive: a group's first finding is the one step 7 sends to the model.

> In `starter.py`, write `group(reviews)`. Keep a list of groups; each group is a list of findings and a set of run numbers. Walk the reviews in order, with `run` as the review's index, and each review's findings in order. For now, start a new group for each finding. Return the groups' lists of findings, in the order the groups were made. Change nothing else.

Check: read `group`: `enumerate(reviews)` gives `run`, and each group holds its findings and a set of run numbers.

**b. Join the same finding:** the same file, a line close by, a similar claim, and at most one finding per run in a group.

**Your turn: write the prompt.** Tell Claude to make `group` join findings that say the same thing. Put a finding `f` in the first group whose first finding `first` has the same `file`, `abs(f.line - first.line) <= NEAR`, and `similar(f, first)`, and that has no finding from this run yet; add the run to that group's set. If no group fits, start a new one. Step 7 sends the kept findings to the model, so for `--offline` the rule must be exactly this.

> In `group`, put a finding `f` in the first group whose first finding `first` has the same `file`, `abs(f.line - first.line) <= NEAR`, and `similar(f, first)`, and whose run numbers do not include `run`; add `run` to that group's set. If no group fits, start a new group. Change nothing else.

Check: read `group`: the first group that fits wins, and a new group starts only when none fits.

**c. Vote:** keep a finding when at least `k` reviews found it.

**Your turn: write the prompt.** Tell Claude to write `vote(reviews, k)` in `starter.py`: keep a finding when at least `k` reviews found it. Use `group(reviews)`, and return the first finding of each group that has at least `k` findings, in group order. The first finding is the one step 7 sends to the model.

> In `starter.py`, write `vote(reviews, k)`: return the first finding of every group from `group(reviews)` that has at least `k` findings. Change nothing else.

Check: read `vote`: it calls `group(reviews)` and keeps each group's first finding.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, write `group(reviews)`. Keep a list of groups; each group is a list of findings and a set of run numbers. Walk the reviews in order, with `run` as the review's index, and each review's findings in order. Put a finding `f` in the first group whose first finding `first` has the same `file`, `abs(f.line - first.line) <= NEAR`, and `similar(f, first)`, and whose run numbers do not include `run`; add `run` to that group's set. If no group fits, start a new group. Return the groups' lists of findings, in the order the groups were made. Then write `vote(reviews, k)`: return the first finding of every group from `group(reviews)` that has at least `k` findings. Change nothing else.
```

**Must match exactly:** the grouping rule (the first group that fits, the same `file`, `NEAR`, `similar`, one finding per run) and the order of groups. `vote` makes no model call: it draws from the recorded pool with a fixed random seed, so any difference in your numbers comes from your code. Step 7 verifies the findings your `vote` keeps, so a different grouping there ends with `No recorded reply for this request`. If your numbers differ, compare your code with the solution prompt, or run `/lab-forward`.

Check: run `uv run lab code_review starter.py vote --pr 5 --offline`. It draws 1,000 groups of five reviews from the pool and votes each. The `utc kept` column goes from `30%` for one review to `85%` when any run's finding is kept, and down to `12%` for 3 of 5; the other findings kept go from 1.5 to 4.4 to 0.9. Keeping what any run found cuts misses and adds noise; keeping what most runs found does the reverse.

**Step 6: one live batch of five reviews** (lecture slide 14).

**Goal:** make one live batch of five, and vote on it with your `vote`.

**Look first:** the plumbing runs five reviews in one call: `reviewer.batch([messages] * 5, config={"max_concurrency": 5})`. Then it calls your `vote` with `k` = 1 (any run) and `k` = 3 (3 of 5).

**Predict first:** the pool found the time-zone bug in 9 of 30. How many of these five reviews will find it, and which of the two votes will keep it?

**Nothing new to match:** this step has no edit. The five reviews are recorded and always replay; the vote counts come from your step 5 code.

Check: run

```bash
uv run lab code_review starter.py batch --pr 5 --offline
```

`utc ++...` (2 of the 5 reviews found it), then `any run keeps 6 findings, 3 of 5 keeps 1`, then `Not written yet: Step 7b: write verify`. Two of the five reviews found the bug: which vote keeps it, and why does the other drop it?

**Step 7: verify** (lecture slide 14).

**Goal:** a separate call takes each finding "any run" kept and tries to refute it. Give the verifier more than the finder had, or it repeats the same mistake: here, the whole changed files and the service modules they import, `clock.py` included. This is the evaluator from Agent Flows in one line: one call produces, another checks (see also: Agent Flows, the evaluator loop).

**Look first:** open `starter.py`: `VERIFY_PROMPT` is `""` and `verify` raises `NotImplementedError`. In `_plumbing.py`, read `Verdict`: `real` (true if the finding holds up against the code) and `reason`.

**Predict first:** in step 6, "any run" kept 6 findings. Of the findings "any run" kept, how many true ones (keyed hits) will the verifier remove?

**a. Tell the verifier its job:** try to refute the finding, not repeat it.

**Your turn: write the prompt.** Tell Claude to set `VERIFY_PROMPT` in `starter.py`: the verifier's system prompt, which tells it to try to refute the finding, not repeat it. The model reads it, so for `--offline` it must be exactly: `"You check one finding from an automated review of a payments-service pull request. You get the finding, and the whole files it concerns with the service modules they import. Try to refute it: read the code and decide whether the claim is true and the failure scenario can happen. Set real to true only if the finding holds up."`

> In `starter.py`, set `VERIFY_PROMPT` to this string: `"You check one finding from an automated review of a payments-service pull request. You get the finding, and the whole files it concerns with the service modules they import. Try to refute it: read the code and decide whether the claim is true and the failure scenario can happen. Set real to true only if the finding holds up."` Change nothing else.

Check: read `VERIFY_PROMPT`: the words are exactly the ones in the task.

**b. Make the call:** one finding and the whole files in, a typed `Verdict` out.

**Your turn: write the prompt.** Tell Claude to write `verify(model, finding, files)` in `starter.py`: one call to the `model` passed in that returns the `Verdict` itself. The model reads the schema and the messages, so for `--offline` use `model.with_structured_output(Verdict, method="json_schema")` with no other arguments, and send exactly two messages: `SystemMessage(VERIFY_PROMPT)`, then `HumanMessage(f"Finding:\n{format_finding(finding)}\n\nFiles:\n{files}")`.

> In `starter.py`, write `verify(model, finding, files)`: `checker = model.with_structured_output(Verdict, method="json_schema")`, then return `checker.invoke([SystemMessage(VERIFY_PROMPT), HumanMessage(f"Finding:\n{format_finding(finding)}\n\nFiles:\n{files}")])`. Change nothing else.

Check: read `verify`: `Verdict` with `method="json_schema"`, then the system message and one human message with the finding, then the files.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, set `VERIFY_PROMPT` to this string: `"You check one finding from an automated review of a payments-service pull request. You get the finding, and the whole files it concerns with the service modules they import. Try to refute it: read the code and decide whether the claim is true and the failure scenario can happen. Set real to true only if the finding holds up."` Write `verify(model, finding, files)`: `checker = model.with_structured_output(Verdict, method="json_schema")`, then return `checker.invoke([SystemMessage(VERIFY_PROMPT), HumanMessage(f"Finding:\n{format_finding(finding)}\n\nFiles:\n{files}")])`. Change nothing else.
```

**Must match exactly:** `VERIFY_PROMPT` word for word, `method="json_schema"`, and the human message `Finding:`, the finding, a blank line, `Files:`, the files. The findings sent come from your `vote`, so `group` and `vote` must be as step 5 left them. If the run ends with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab code_review starter.py batch --pr 5 --offline` again. Each finding shows `kept` or `removed` and the verifier's reason. The last line: `The verifier removed 2 other findings and 2 keyed findings (true findings lost)`, with `5 reviews + 6 verifier calls`. Both keyed findings it removed were the time-zone bug. Read its reasons: one says the code compares "naive Almaty time" with `captured_at`, and still calls the finding a nit with no defect. A verifier removes true findings as well as false ones. Count both before you trust it.

### What you hand in

One row per technique. Write "caught" as runs, like `9 of 30`. A dash means the cell does not apply.

| Technique | Extra model calls | Seeded issues caught, before and after | Noise per review, before and after | Noise on PR 0 | Use when (one sentence) |
|---|---|---|---|---|---|
| Typed findings (Part 0, recorded) | 0 (1 call) | – | – | | |
| Context block (Part 1) | 0 | PR 1 severity under A and under B | | | |
| Repeat and vote (Part 5) | | `utc`: one review, any of 5, 3 of 5 | other findings kept | – | |
| Verify (Part 5) | | true findings lost | other findings removed | – | |
| Repo conventions (stretch Part 2) | | | | | |
| Plan then implementation (stretch Part 3) | | | | | |
| Focused reviewers (stretch Part 4) | | | | | |
| Scoped re-review and splits (stretch Part 6) | | | | – | |

Also hand in: your PR 4 list from step 1 and how much of it the key confirmed; your valid or noise labels for `show --pr 4`.

## Stretch

Do these in order, in `stretch.py`. Each part's solution is in `solutions/stretch.py`. **Offline replays only the solution's exact prompts and schemas:** to run a part offline, copy its values from `solutions/stretch.py`. Your own wording is a different request, so run it live (drop `--offline`; it needs a key, about $0.01 per command). `/lab-forward` covers `starter.py` only. Every command prints the reviewer before the change (from the recorded results) and after it. `/lab-forward` from step 7 gives you the finished core; `stretch.py` imports the finished core from the checkpoints, so it works whatever state `starter.py` is in.

### Part 2: fix the repo, not the PR (PR 2, short)

PR 2 adds an FX quote endpoint. `fx.get_rate` returns `None` for a pair the provider has no rate for, and the quote multiplies it. **Predict first:** of the comments the reviewer makes on PR 2, how many would a linter catch for free? Run `uv run lab code_review stretch.py lint --pr 2 --offline`, then compare with `uv run lab code_review starter.py show --pr 2 --offline`. A comment the reviewer keeps making is a rule missing from the repo. Put each one in the cheapest place that can enforce it: a linter rule (run in CI before the model), then a conventions file the reviewer loads, then the prompt. Coding agents read the same file, so the next PR arrives closer to right.

**Your turn: write the prompt.** Tell Claude to fill in Part 2 in `stretch.py`: add ruff's pep8-naming rules with `LINT_EXTEND = ["N"]`, and set `CONVENTIONS` and `LINTER_RULE`. The linter output, the conventions file, and the rule all reach the model, so for `--offline` copy `CONVENTIONS` and `LINTER_RULE` from `solutions/stretch.py`, character for character. Your own conventions are a different request: drop `--offline` to run them live.

Paste: *"In `stretch.py`, set `LINT_EXTEND = ["N"]` (ruff's pep8-naming rules). Set `CONVENTIONS` and `LINTER_RULE` to the values in `solutions/stretch.py`, character for character. Change nothing else."* (Read the conventions file first: it lists the team's decisions, not instructions to the reviewer.) Run `uv run lab code_review stretch.py lint --pr 2 --offline`, then `uv run lab code_review stretch.py conventions --pr 2 --offline` and `--pr 0`. The "before" row is the reviewer with the context block (Part 1). Record the other findings per review before and after, and whether the `None` bug is the first finding.

What we measured: on PR 0, noise went from 0.6 to 0 per review. On PR 2 it did not go down (1.8 to 2.1 other findings per review), and some findings still say "per the conventions, this is acceptable" and are reported anyway. A first draft of the file, written as rules ("tests patch their collaborators"), was worse: the reviewer checked every test against it and added comments. A conventions file is more text to react to: measure it on a clean PR before you trust it.

### Part 3: plan and implementation (PR 3)

PR 3 caches payment statuses for 5 minutes, in process. The service runs on 6 replicas, and captures read the status before they move money. None of that is in the diff: the replicas are only in the context card, and the capture code that reads the status (`payments/api/payments.py`) is a file the PR does not touch. The diff also raises `MAX_ATTEMPTS` from 3 to 6, which the description does not mention. **Predict first:** which pass catches which problem? Pass A gets the ticket, the description, the context card, and the file list, but no diff: is this the right approach? Pass B gets the plan and the diff: does the diff do what the plan says, all of it, and nothing else? Write `PLAN_PROMPT`, `IMPL_RULE`, `plan_messages`, and `impl_messages` (the docstrings and `solutions/stretch.py` say what each is). Run `uv run lab code_review stretch.py plan --pr 3 --offline`. The cheapest moment for pass A is before the code exists.

### Part 4: focused reviewers (PR 4)

One reviewer looks for everything a little. **Predict first:** which pass catches the owner check? Write `FOCUS` (access control, failure behavior, maintainability: what to look for, and what to ignore), `focused_messages`, and `merge` (drop a finding another pass already reported). Run `uv run lab code_review stretch.py focused --pr 4 --offline`, then `--pr 0`: a pass told to find problems finds some whether or not they exist. Then run `uv run lab code_review stretch.py roles --pr 4 --offline`: each pass with only its focus list, and with a role sentence ("You are a security engineer.") before it. Does the role add anything the focus list does not? Variant: a different model is a different reviewer; with OpenRouter it is a one-line change to `MODEL_ID` (live only).

### Part 6: split verdicts and a scoped re-review (PR 6)

PR 6 mixes a rename, a dependency bump, and partial refunds, in 814 diff lines. Round one draws a long list; the author pushes fixes (the branch `pr-6-partial-refunds-fixes`); a fresh round two draws a new list. **Predict first:** how many of round two's findings are new? Give `SplitReview` two more verdicts, `approve_with_followups` and `split_first`, and a `proposed_split: list[str]` field. Write `SPLIT_RULE` and `size_check` (in code, before any model call: over `MAX_CHANGED_LINES`, the verdict is `split_first`). Run `uv run lab code_review stretch.py split --pr 6 --offline`. Then write `RE_REVIEW_PROMPT` and `rereview_messages`: round two reads only the first round's blocking findings and the new commits. Run `uv run lab code_review stretch.py rereview --pr 6 --offline`.

### Part 7: the bug is not in the diff (PR 7)

Not covered in the lecture. PR 7 changes `fees.merchant_fee` to return major units (tenge) instead of minor units (tiyin). It updates the tests, but two callers it does not touch, `settlement.py` and `reports.py`, still treat the fee as minor units: every payout would be wrong. A reviewer that sees only the diff cannot see those files. Give it two tools over the PR's branch: `read_file(path)` and `search(pattern)` (`git grep`), already written in `make_tools`. **Predict first:** how many model calls will a review take? Write `TOOLS_RULE` and `build_agent`: `create_agent(model, make_tools(pr), system_prompt=BASELINE_PROMPT + TOOLS_RULE, response_format=ProviderStrategy(Review), middleware=[ModelCallLimitMiddleware(run_limit=CEILING, exit_behavior="end")])`. Run `uv run lab code_review stretch.py tools --pr 7 --offline` and compare with the diff-only pool (0 of 30).

## Open challenge (no solution)

Slide 17 says most PRs need only the first half of the pipeline: decide per PR which stages to run, from its risk. Write a router that looks at a PR (its files, its size, its context card) and picks which stages to run: the one-call reviewer with context and conventions, or the full pipeline (`solutions/pipeline.py`: plan pass, focused passes three times, vote, verify; about 16 model calls on PR 4). Beat the full pipeline's model calls across PRs 0 to 6 while catching as many planted problems. Your own code paths run live, so they cost real money: keep the ceiling in place.
