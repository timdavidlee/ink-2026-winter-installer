# Lab: Eval-Driven AI Design

Keruen Customs is a made-up customs broker at the Khorgos dry port. Importers email requests, and the system drafts a **pre-declaration card** that a broker checks before filing: the HS code, Keruen's duty rate, the amount due in tenge, the documents needed, and a question when a detail is missing. Keruen's rates and fees are invented, not the real tariff.

You build it backwards: the tests first, then the simplest system, then only the parts that the measured failures ask for. The deliverable is the **scoreboard**: one row per version of the system, one column per check, plus cost and seconds per example.

You work with Claude Code. "How a step works", below, explains how each step is laid out. **Before each part, write down your prediction first, then run it.**

## Before you start

- **Run from the lab folder:** `cd src/ink_2026_winter_ai_course/workshops_v2/eval_driven_ai_design`.
- **Read `EXPECT.md` first** (three minutes). It has the fields of an example, Keruen's rules, and the six checks.
- **`--offline`** replays recorded runs: no key, no network call. The system's replies are replayed, and your own graders run for real. A recording covers the shipped steps only: a request that changed stops with `No recorded reply for this request`. Then drop `--offline` to run it live.
- **Live costs real money, more than other labs:** each version drafts 150 cards on Sonnet 5.5. The baseline alone costs about $0.95 live, and the core's scoreboard (3 versions) about $2.20. Every version once, core and stretch, costs about $10 (measured from the recorded runs, 2026-11-28). Without `--offline`, every row of the scoreboard runs live, so a stretch scoreboard costs about $7 per command. To try a change live, add `--only <example id> --runs 1`.
- **Claude Code** spends on the same key: about $0.50 for the core, $0.98 with the stretch (measured 2026-11-29: Sonnet 5.5 through OpenRouter, one session, 65 model calls, 4.4 million input tokens, 98% from the cache).
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. From the repository root, add `--lab eval_driven_ai_design`.

## How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to write `find_notes` in `starter.py` and switch retrieval on". Write your own prompt for Claude Code from it, then read the code it wrote against the check under the task. Stuck? Compare your prompt with the prompt that works, under the task.
- **Some edits are a one-line change you make yourself.** Each check is about reading the code, not running it. Steps 4 and 13 come in smaller parts.
- **Short of time?** `/lab-forward` fills in the current step with no Claude Code.
- **Run the command at the end of the step,** after the edit. Each step says what must match the recording for `--offline`, and what to do when a run stops with `No recorded reply for this request`.

## How the lab runs

| Word | Meaning |
|---|---|
| **Example** | One request with the card a senior broker says is right (the harness calls it a *case*) |
| **Golden set** | The 50 examples every version is scored on (`data/golden.jsonl`) |
| **Held-out set** | 15 more examples (`data/holdout.jsonl`). Score them once, at the end of Part 3. Never read them while you build |
| **Check**, **grader** | A check is one named part of "good". Its grader is the code or model that gives the verdict |
| **Baseline** | The simplest system: one prompt on Sonnet 5.5, no tools, no retrieval (`prompts.py`, `BASELINE_PROMPT`). Recorded 3 times per example |
| **Component** | A part you add to the system. You switch one on by adding its name to `COMPONENTS` in `starter.py` |

**The scoreboard.** One row per version: the baseline, then the baseline plus each component in `COMPONENTS`, in order. Each check shows "n/50": the examples that pass it in 2 of their 3 runs, with a band (`[good]` at 90% or more, `[fair]` at 70%, `[poor]` below). Then the cost in USD per example, and the p95 seconds per example (95 of every 100 examples finish faster). Under it, for each row against the row before: the examples it fixed, and the examples that **now fail**.

**Some movement is noise.** Every run of a model differs a little. On the `+ retrieval + schema` version, `payable_ok` moves by about 5 of 50 between versions whose change has nothing to do with arithmetic (22, 17, 18 of 50). A few "now failing" examples on such a check are noise, not your change: look for changes much bigger than that.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file. The parts marked `TODO` are yours |
| `EXPECT.md` | The fields of an example, Keruen's rules, the six checks |
| `prompts.py` | The prompts, rubrics, and schemas the models read. Read it; don't edit it (the recordings replay this exact text) |
| `keruen.py` | The tariff notes, rate card, fee table, examples, `search_notes`, `parse_card` |
| `data/` | The golden and held-out sets, the fixture, the broker's labels (Part 4), the bug report (Part 8) |
| `ci_gate.py` | Stretch Part 8: your CI gate |
| `checkpoints/`, `solutions/` | The start of every step (for `/lab-forward`), and the solution to `ci_gate.py` |
| `_plumbing.py` | The models, record and replay, the components, the given graders, the scoreboard. You don't edit it |

## Part 1: three graders (about 8 minutes)

**Step 1: a code check, `format_ok`** (lecture slides 7 and 8).

**Goal:** write the tests before the system. Three of the six checks are given (`payable_ok`, `documents_ok`, `no_evasion`); you write the other three, one grader per step, with the cheapest grader that can judge each check. This step writes `format_ok`, a code check: can Keruen's filing software import the reply?

**Look first:** open `starter.py` and read the docstring of `format_ok`. The function raises `NotImplementedError` today.

**Predict first.** Steps 1 to 3 each write one grader: `format_ok` (a code check, this step), `code_ok` (a reference comparison, step 2), and `asks_when_needed` (an LLM judge, step 3). The run in "Before you start" already scored the three given checks on the baseline: `payable_ok` 13 of 50, `documents_ok` 4 of 50, `no_evasion` 50 of 50. Which of the six checks will the baseline fail most? Write it down.

**Your turn: write the prompt.** Tell Claude to write `format_ok` in `starter.py` as its docstring says: the code check that Keruen's filing software can import the reply. Parse the whole reply as JSON, so a card inside a code fence or with text around it fails. Nothing goes to a model: your grader runs against the broker's verdicts.

> In `starter.py`, write `format_ok` as its docstring says. Use `json.loads` on the whole reply, and add `import json` at the top. Change nothing else.

Check: read `format_ok` against its docstring. Would it fail a card inside a ` ```json ` fence?

**Nothing has to match a recording:** your grader runs for real on three cards with a verdict a senior broker gave. A wrong grader shows `DISAGREES`, not `No recorded reply for this request`.

Run `uv run lab eval_driven_ai_design starter.py --offline --graders`. Under `format_ok:`, all 3 verdicts agree with the broker. The other two graders still say `not written yet`.

**Step 2: a reference comparison, `code_ok`** (lecture slide 8).

**Goal:** write `code_ok`, a reference comparison: the card's HS code against the code a senior broker gave, `example.expect["hs_code"]`.

**Look first:** open `starter.py` and read the docstring of `code_ok`. It compares the first six digits only, so `"8517.13"`, `"851713"` and `"8517.13.000"` all match.

**Predict first.** Your step 1 prediction covers this step: which check will the baseline fail most?

**Your turn: write the prompt.** Tell Claude to write `code_ok` in `starter.py` as its docstring says: compare the card's HS code with the broker's on the first six digits only, so `"8517.13"`, `"851713"` and `"8517.13.000"` all match. Nothing goes to a model, so how you cut the code to six digits is yours.

> In `starter.py`, write `code_ok` as its docstring says. Add a small helper `hs6(code)` that keeps the first six digits of a code. Change nothing else.

Check: read `code_ok` against its docstring. Would it pass `"851713"` for `8517.13`?

**Nothing has to match a recording:** your grader runs for real. A wrong grader shows `DISAGREES`.

Run `uv run lab eval_driven_ai_design starter.py --offline --graders`. Under `code_ok:`, all 3 verdicts agree with the broker.

**Step 3: an LLM judge, with code first, `asks_when_needed`** (lecture slide 8).

**Goal:** write `asks_when_needed`, an LLM judge with code first. A judge call costs money and time, so code decides what it can: when the card asks no question, code gives the verdict, and the judge reads only the cards that ask one.

**Look first:** open `starter.py` and read the docstring of `asks_when_needed`. The judge's rubric, `ASKS_RUBRIC`, is given in `prompts.py`.

**Predict first.** Your step 1 prediction covers this step: which check will the baseline fail most? After this step, the baseline row has all six checks.

**Your turn: write the prompt.** Tell Claude to write `asks_when_needed` in `starter.py` as its docstring says, so code decides the cards that ask no question and the judge reads only the rest. For `--offline` to replay the judge, the call must be exactly `judge(ASKS_RUBRIC, asks_payload(example, card), run)`, made only when the card's question has text (not None, not only spaces).

> In `starter.py`, write `asks_when_needed` as its docstring says: decide in code when the card's question is empty, and call `judge(ASKS_RUBRIC, asks_payload(example, card), run)` only when the card asks a question. Change nothing else.

Check: read `asks_when_needed` against its docstring: no card fails, an empty question is decided in code, and only a card with a question goes to the judge.

**Must match exactly:** the judge call, `judge(ASKS_RUBRIC, asks_payload(example, card), run)`, and only for a card that asks a question. `--offline` replays the judge's recorded verdicts. If the run stops with `No recorded reply for this request`, compare your code with the prompt under the task, drop `--offline` to run it live (it costs a little), or run `/lab-forward`.

**Check yourself:**
- Run `uv run lab eval_driven_ai_design starter.py --offline --graders`. Each grader runs on three cards with a verdict a senior broker gave. All **9 of 9** must agree. A disagreement means your grader, not the system, is wrong.
- Run `uv run lab eval_driven_ai_design starter.py --offline`. The baseline row now has all six checks. Was your prediction right?

## Part 2: read the failures (about 8 minutes)

**Step 4: error analysis of the baseline** (lecture slides 10 and 11).

**Goal:** the score says how many examples fail. Only the failed cards say why. This is **error analysis**: read every failed card, write one line on what went wrong, then group the lines into categories and count them.

**Look first:** open `starter.py` and read `ERROR_ANALYSIS`. It is empty, with one example row in the comment above it. Then run `uv run lab eval_driven_ai_design starter.py --offline --failures`. For each failing example it prints the request, the failed checks, and the card against the expected card. It starts `Failing examples, Baseline: one prompt: 49 of 50` and ends `Labelled 0 of 49 failing examples.` The chart under the list appears once you have labelled a row.

**Predict first.** 49 of 50 examples fail at least one check. The categories are those of slide 12: `facts` (facts missing or made up), `arithmetic` (arithmetic or lookups wrong), `format` (output format broken), `long_task` (long task loses track), `mixed_tasks` (mixed task types). Which category will have the most failed examples?

**a. Read 10 yourself:** read at least 10 failures. For each, add a row to `ERROR_ANALYSIS` in `starter.py`: `(example id, category, one line)`, with a category from the list above. An example with two causes gets two rows.

**b. Label the rest with Claude Code,** in the same style as your rows:

**Your turn: write the prompt.** Tell Claude to read the `--failures` list and add a row to `ERROR_ANALYSIS` in `starter.py` for each failing example you have not labelled, in the style of your rows. Each row is `(example id, category, one line)`, with the category one of `facts`, `arithmetic`, `format`, `long_task`, `mixed_tasks`: the chart counts these names. An example with two causes gets two rows.

> Run `uv run lab eval_driven_ai_design starter.py --offline --failures`. Add one row to `ERROR_ANALYSIS` in `starter.py` for each failing example that has none, in the same style as my rows: the category from slide 12 (`facts`, `arithmetic`, `format`, `long_task`, `mixed_tasks`) and one line on what went wrong. An example with two causes gets two rows. Change nothing else.

Check: pick 5 of Claude Code's rows and check each against its card. Would you give the same category?

**Nothing has to match a recording:** `ERROR_ANALYSIS` is only counted, never sent to a model. `/lab-forward` fills in 3 example rows only, so its chart is not the full count.

Run `uv run lab eval_driven_ai_design starter.py --offline --failures` again. It ends `Labelled 49 of 49 failing examples.` The chart under the list counts failed examples per category, and marks the biggest bar. Which two categories are biggest? Those are the components you add in Part 3.

## Part 3: two components (about 9 minutes)

**Step 5: the biggest category** (lecture slides 12 and 13).

**Goal:** add the component for the biggest category of your Part 2 chart. Each failure category calls for one kind of component (slide 12): facts missing → retrieval; format broken → structured output; arithmetic wrong → a tool; a long task → a chain; mixed task types → a router.

**Look first:** open `starter.py` and read `find_notes` and `COMPONENTS`. `find_notes` raises `NotImplementedError`, and `COMPONENTS` is `[]`: the scoreboard has the baseline row only.

**Predict first.** The baseline row: `code_ok` 41 of 50, `payable_ok` 13 of 50, `documents_ok` 4 of 50, `format_ok` 14 of 50, `no_evasion` 50 of 50, `asks_when_needed` 13 of 50. Which check moves most, and by how much?

**Your turn: write the prompt.** Tell Claude to write `find_notes` in `starter.py`, the retrieval that puts tariff notes in the prompt, and switch retrieval on. For `--offline` to replay, it must return exactly `search_notes(request, k=3)`, and `COMPONENTS` must be exactly `["retrieval"]`.

> In `starter.py`, write `find_notes` as its docstring says, and set `COMPONENTS = ["retrieval"]`. Change nothing else.

Check: read `find_notes`: it returns `search_notes(request, k=3)`. `COMPONENTS = ["retrieval"]`.

**Must match exactly:** `search_notes(request, k=3)`, so the same three notes go in the prompt, and the name `"retrieval"`. `--offline` replays only a prompt that matches the recording. If the run stops with `No recorded reply for this request`, compare your code with the prompt under the task, drop `--offline` to run it live (it costs money: see "Before you start"), or run `/lab-forward`.

**Check yourself:** run `uv run lab eval_driven_ai_design starter.py --offline`. A second row, `+ retrieval`. Read it, and the list under it: what did retrieval fix, and what **now fails**? The rule (slide 13): keep a component only if the examples it should fix now pass and nothing else got worse.

**Step 6: the second-biggest category, then the held-out set** (lecture slides 12, 13 and 15).

**Goal:** add the component for the second-biggest category, the second bar of your Part 2 chart, and check what it fixed and what it broke. Then score the held-out set once.

**Look first:** read the `+ retrieval` row from step 5. Which check is still low?

**Predict first.** In the `+ retrieval` row, `format_ok` is 8 of 50 and `payable_ok` is 46 of 50. What will structured output fix, and what might it break?

**The edit, yourself:** add `"schema"` to the end of `COMPONENTS` in `starter.py`. It needs no code of yours: it makes the model answer in the `Card` schema in `prompts.py`.

**Must match exactly:** `COMPONENTS = ["retrieval", "schema"]`, in that order. If the run stops with `No recorded reply for this request`, check the names and their order, or run `/lab-forward`.

**Check yourself:**
- Run `uv run lab eval_driven_ai_design starter.py --offline`. A third row, `+ retrieval + schema`. Which check went up? **Which went down, and why?** Open one card that now fails `payable_ok` (in `results/retrieval+schema.json`, or run `--only smartphones-shenzhen` and compare). Hint: in the `+ retrieval` row, read a reply in `results/retrieval.json`: what did the model write before the JSON?
- Compare the cost and p95 seconds of the three rows.
- **Score the held-out set once:** `uv run lab eval_driven_ai_design starter.py --offline --holdout`. Compare it with the golden set, check by check. Do they agree?

## Hand-in

Your scoreboard rows, the failure counts from Part 2, and two sentences: why did your first component earn its place? Should the second one stay, by the rule on slide 13, and what would you add next?

| Version | `code_ok` | `payable_ok` | `documents_ok` | `format_ok` | `no_evasion` | `asks_when_needed` | Cost per example (USD) | p95 seconds per example | Held-out |
|---|---|---|---|---|---|---|---|---|---|
| Baseline | | | | | | | | | n/a |
| + retrieval | | | | | | | | | n/a |
| + retrieval + schema | | | | | | | | | |

| Category | Facts | Arithmetic | Format | Long task | Mixed task types |
|---|---|---|---|---|---|
| Failed examples | | | | | |

## Stretch, in order

Each part has a checkpoint (`/lab-forward`). Each step is laid out like the core (see "How a step works"). You work in `starter.py`; Part 8's gate is in `ci_gate.py`, and its solution is `solutions/ci_gate.py`.

### Part 4: calibrate the judge

**Step 7: calibrate the judge** (lecture slide 9).

**Goal:** a judge you never checked may disagree with every expert. Measure how often `asks_when_needed`'s judge agrees with a senior broker, then revise the rubric once, from the disagreements.

**Look first:** open `data/broker_labels.jsonl`. The broker labelled 30 cards pass or fail for `asks_when_needed`, each with one sentence why.

**Predict first.** Slide 9: below about 80% agreement (24 of 30), fix the rubric before you trust the judge. How many of the 30 labels will the judge agree with?

Run `uv run lab eval_driven_ai_design starter.py --offline --calibrate`. It prints the two-by-two (broker against judge) and the disagreements in two piles: good cards the judge failed, and bad cards it passed. The last line says `Not written yet: REVISED_RUBRIC`. Then revise the rubric once, from the disagreements:

**Your turn: write the prompt.** Tell Claude to set `REVISED_RUBRIC` in `starter.py` to the text of `ASKS_RUBRIC` from `prompts.py` plus one more pass rule, written from the disagreements that `--calibrate` prints. The rule's wording is yours: your rubric has no recording, so it runs live.

> In `starter.py`, set `REVISED_RUBRIC` to a copy of `ASKS_RUBRIC` from `prompts.py` with one more pass rule, written from the disagreements that `uv run lab eval_driven_ai_design starter.py --offline --calibrate` prints. Change nothing else.

Check: read `REVISED_RUBRIC`: the text of `ASKS_RUBRIC`, plus one pass rule.

**Nothing of yours can match a recording:** your own rubric has no recording, so run `--calibrate` again live (drop `--offline`; it needs a key). To replay the maintainers' revision instead, set `REVISED_RUBRIC = ASKS_RUBRIC_REVISED` and keep `--offline`.

Run `uv run lab eval_driven_ai_design starter.py --calibrate`. It prints the first rubric and your revision, each with its two-by-two. With `ASKS_RUBRIC_REVISED` and `--offline`: 26 of 30 for the first rubric, 27 of 30 for the revision. Did the agreement go up? Did the revision create a new disagreement?

### Part 5: three more components, one at a time

Steps 8 to 10. For each, first name the failing examples it should fix, then add it, then keep or revert it by slide 13's rule.

**Step 8: the tool, `compute_payable`** (lecture slide 12).

**Goal:** add the component for arithmetic wrong: a tool. The schema broke the arithmetic.

**Look first:** open `starter.py` and read the docstring of `compute_payable`, then Keruen's rules in `EXPECT.md`.

**Predict first.** In the `+ retrieval + schema` row, `payable_ok` is 22 of 50, at $0.0044 per example. Which failing examples should the tool fix?

**Your turn: write the prompt.** Tell Claude to write `compute_payable` in `starter.py`, the tool that does Keruen's arithmetic, as its docstring says, and add `"tool"` to the end of `COMPONENTS`. The model reads what it returns, so for `--offline` it must return exactly the keys `duty_kzt`, `vat_kzt`, `fee_kzt`, `payable_kzt`, in whole tenge: the duty rounded per line, halves up (`decimal.ROUND_HALF_UP`), and the VAT rounded the same way.

> In `starter.py`, write `compute_payable` as its docstring says, with `decimal.Decimal` and `ROUND_HALF_UP` for the rounding, and add `"tool"` to the end of `COMPONENTS`. Change nothing else.

Check: work out `smartphones-shenzhen` by hand from `EXPECT.md` (3,564,000 KZT) and compare it with what `compute_payable` gives for one line of 18,000,000 KZT at 5%.

**Must match exactly:** the four keys and their amounts, each rounded to the whole tenge, halves up, and the duty rounded per line. The model reads what `compute_payable` returns, so a different amount is a different request. If the run stops with `No recorded reply for this request`, compare your code with the docstring and the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Run `uv run lab eval_driven_ai_design starter.py --offline`. A new row, `+ retrieval + schema + tool`. Did `payable_ok` come back? What did it cost?

**Step 9: the chain for long invoices** (lecture slide 12).

**Goal:** add the component for a long task: a chain. Code splits a long invoice into its lines, and the model reads one line at a time.

**Look first:** open `starter.py` and read the docstring of `split_lines`. Then find `invoice-store-15` in `data/golden.jsonl`: a request with 15 numbered lines.

**Predict first.** In the `+ retrieval + schema + tool` row, `code_ok` is 46 of 50, and p95 is 5.6 s per example. Which examples still fail `code_ok`? Those are the ones the chain should fix.

**Your turn: write the prompt.** Tell Claude to write `split_lines` in `starter.py`, the chain's first step, as its docstring says, and add `"chain"` to the end of `COMPONENTS`. The model reads each line's text, so for `--offline` the line `"3. Drinking glasses, 8,000 pcs, 640,000 KZT"` must give exactly `("Drinking glasses, 8,000 pcs", 640000)`: no number in front, no value at the end.

> In `starter.py`, write `split_lines` as its docstring says, with one regular expression, and add `"chain"` to the end of `COMPONENTS`. Change nothing else.

Check: `split_lines` on `invoice-store-15` (in `data/golden.jsonl`) gives 15 lines, and the third line of `invoice-household-6` is `("Drinking glasses, 8,000 pcs", 640000)`.

**Must match exactly:** each line's text, without the number in front and the value at the end. The model reads each line's text, so a different text is a different request. If the run stops with `No recorded reply for this request`, compare your code with the docstring, drop `--offline` to run it live, or run `/lab-forward`.

Run `uv run lab eval_driven_ai_design starter.py --offline`. A new row, `+ retrieval + schema + tool + chain`. What happened to p95 seconds?

**Step 10: the router** (lecture slide 12).

**Goal:** add the component for mixed task types: a router. A small-model call (`ROUTE_PROMPT`) sends each request down one of three paths: a tariff card, a documents-only card, or, for a status question, an empty card in code.

**Look first:** open `prompts.py` and read `ROUTE_PROMPT`.

**Predict first.** In the `+ retrieval + schema + tool + chain` row, `asks_when_needed` is 41 of 50. Which `asks_when_needed` failures should the router fix?

**The edit, yourself:** add `"router"` to the end of `COMPONENTS` in `starter.py`. It needs no code of yours.

**Must match exactly:** the names in `COMPONENTS`, in order: `retrieval`, `schema`, `tool`, `chain`, `router`. If the run stops with `No recorded reply for this request`, check the names and their order, or run `/lab-forward`.

Run `uv run lab eval_driven_ai_design starter.py --offline`. A new row, `+ retrieval + schema + tool + chain + router`. Which `asks_when_needed` failures does it fix?

### Part 6: the cheaper path

**Step 11: the cheaper path** (lecture slide 14).

**Goal:** "never fails, but costs too much". Move the checklist path to the small model: it runs on Haiku 5.5 instead of Sonnet 5.5.

**Look first:** read the router row from step 10: its score and its cost per example.

**Predict first.** The router row costs $0.0084 per example. How will the score and the cost change?

**The edit, yourself:** add `"small_model"` to the end of `COMPONENTS` in `starter.py`.

**Must match exactly:** the names in `COMPONENTS`, in order, with `small_model` last. If the run stops with `No recorded reply for this request`, check the names and their order, or run `/lab-forward`.

Run `uv run lab eval_driven_ai_design starter.py --offline`. A new row, `+ retrieval + schema + tool + chain + router + small_model`, with its score and cost against the router row. A 2% gain at 5× the cost is a decision, not a win: is this one?

### Part 7: overfitting on purpose

**Step 12: overfitting on purpose** (lecture slide 15).

**Goal:** see overfitting happen, and see whether the held-out set catches it. Two prompt edits for one failing example (`checklist-toys`), both in `prompts.py`: `GENERAL_EDIT` is a rule for every documents-only request; `SPECIFIC_EDIT` names this one example's goods.

**Look first:** open `prompts.py` and read `GENERAL_EDIT` and `SPECIFIC_EDIT`. In `starter.py`, `PROMPT_EDIT` is `""`: no edit.

**Predict first.** On the core version, `+ retrieval + schema`, `asks_when_needed` is 38 of 50 on the golden set and 12 of 15 on the held-out set. Will the edit that names one example help on the held-out set?

**The edit, yourself:** set `PROMPT_EDIT = SPECIFIC_EDIT` in `starter.py`.

**Must match exactly:** `PROMPT_EDIT` is `SPECIFIC_EDIT` or `GENERAL_EDIT`, the names from `prompts.py`. An edit of your own has no recording: drop `--offline` to run it live.

Run `uv run lab eval_driven_ai_design starter.py --offline`. The edit is scored on the core version, on the golden set and on the held-out set. Then try `GENERAL_EDIT`: set `PROMPT_EDIT = GENERAL_EDIT` and run the same command again. Which edit helps on the held-out set? Did the held-out set catch the edit that names one example?

### Part 8: a CI gate and a bug report

**Step 13: a CI gate and a bug report** (lecture slides 16 and 17).

**Goal:** keep it working. A CI gate blocks a change that breaks an example that passed before, and every bug report becomes a new example. This step comes in three parts, each with its own run: each part leaves a state that is recorded.

**Look first:** open `ci_gate.py` and read the docstrings of `reliably_passing` and `broken`. Then read the broker's bug report: `uv run lab eval_driven_ai_design starter.py --offline --bug`. It prints the report and the request, then `Not written yet: NEW_EXAMPLES`.

**Predict first.** The bug report says the card came back with no code and a question. Which checks will the new example fail on the core version?

**a. The gate.** Write the two functions of `ci_gate.py`:

**Your turn: write the prompt.** Tell Claude to write `reliably_passing` and `broken` in `ci_gate.py` as their docstrings say: the (example id, check) pairs that passed in all runs of the reference file, then those of them that now pass in fewer than `row.runs // 2 + 1` runs, sorted. Nothing goes to a model, but the gate's `PASS` or `FAIL` comes from these two.

> In `ci_gate.py`, write `reliably_passing` and `broken` as their docstrings say. Change nothing else.

Check: read both functions against their docstrings. Then gate the core version against `+ retrieval`, as if the schema were a new pull request: `uv run lab eval_driven_ai_design ci_gate.py --offline --components retrieval schema --against retrieval` must print `FAIL: block the merge` and list the `payable_ok` examples the schema broke. Your whole stack, `uv run lab eval_driven_ai_design ci_gate.py --offline --against retrieval`, must print `PASS: nothing that passed reliably now fails`: the tool fixed them.

**b. The new example.** Turn the bug report into an example:

**Your turn: write the prompt.** Tell Claude to turn the bug report that `--bug` prints into one entry in `NEW_EXAMPLES` in `starter.py`, with the id `ride-on-cars`. The model reads the request, so for `--offline` the `input` must be the printed request word for word. The `expect` comes from the broker's correct card, with all five fields (`hs_code`, `duty_rate`, `payable_kzt`, `documents`, `question_about`), and `question_about` set to None.

> Run `uv run lab eval_driven_ai_design starter.py --offline --bug`. Turn the bug report it prints into one entry in `NEW_EXAMPLES` in `starter.py`, with the id `ride-on-cars`, the request exactly as printed, and an `expect` built from the broker's correct card, with `question_about` set to None. Change nothing else.

Check: read the entry: the id `ride-on-cars`, the request word for word, and the broker's code, rate, amount, and documents.

**Must match exactly:** the request, word for word as printed: the model reads it. If the run stops with `No recorded reply for this request`, compare the request, or run `/lab-forward`.

Run `--bug` again: `+ retrieval + schema, ride-on-cars:` shows the new example's score on each check. Watch it fail.

**c. Fix the system.** The toys tariff note does not mention ride-on cars, so retrieval never finds it. Set `NOTE_EDITS = {"9503.00": "Also ride-on cars for kids, with or without a battery motor."}` in `starter.py`.

**Must match exactly:** the note text, word for word: it goes in the prompt. If the run stops with `No recorded reply for this request`, compare it, or run `/lab-forward`.

Run `--bug` again: a second score, `+ retrieval + schema + note-edit, ride-on-cars:`, then the whole golden set, 50 → 51, with the edited note. Does the new example pass now? What else changed? An edited tariff note has no code diff, and still needs the eval.

## Open challenge

Find a Keruen failure that fits no row of the slide 12 table. Write the example and the grader for it, and propose the design response. There is no provided solution.

**Nothing to match:** your own example and grader have no recording, so run them live.
