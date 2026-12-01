# Lab: Decision, Extract, and Other LLMs

Steppe Freight is a road carrier between Almaty, Astana, and Shymkent. Every exception email (late, damaged, short, or lost goods) needs three steps: pull five facts, decide what operations does under the policy, and write a reply. You compare two ways to run the first two steps on the same 24 emails:

- **LLM-only:** one chat model (Haiku 5.5) pulls the facts and decides, in one call. Recorded for you, with thinking on and with thinking off.
- **Mixed:** an **extraction model** (Clairic) pulls the facts, and a **decision model** (Clef) decides. Both are forward-pass models: they read the email once and answer, with no writing loop. You build this one.

You work with Claude Code. "How a step works", under Before you start, explains how each step is laid out. Before each part, write down your prediction first, then run it.

## Before you start

- **Run from the lab folder:** `cd src/ink_2026_winter_ai_course/workshops_v2/decision_extract`.
- **Read `policy.md` first** (two minutes). It is the answer key's rulebook: the five facts, the five rules, and the severity levels. Both pipelines read the same option text from `prompts.py`, so the comparison is fair.
- **`--offline`** replays recorded runs, with no key and no network call. A recording covers the shipped code only: your own field specs or questions stop with `No recorded reply for this request`. Then drop `--offline` to run them live.
- **Live costs little.** Without `--offline`, the decision and extraction calls run live on your key: about $0.03 for all 24 emails, 5 runs each. The LLM-only rows always replay from recordings.
- **Claude Code** spends on the same key. Doing the core of this lab with Claude Code on Sonnet 5.5 cost about $0.37 when measured (2026-11-29).
- **`--only FX-40817`** runs one email. `--runs 1` runs each email once instead of 5 times.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. From the repository root, add `--lab decision_extract`.

**Meet the application first (2 minutes).** In a second terminal, start the lesson site with `uv run lab-site` (from any folder in the repository; it keeps running until you press Ctrl+C). Then open <http://127.0.0.1:8602/try.html?lab=decision_extract>. Click a few of the lab's 24 emails: each one runs through both pipelines from its recorded run, with no key and no cost. Then change a number in an email and run it again: an edited email runs live on your key (about $0.0005).

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to add a `severity` question to `DECIDE_QUESTIONS`". Write your own prompt for Claude Code from it, then read the code it wrote against the check under the task. Stuck? Read the prompt that works, under the task, and compare it with yours. Each check is about reading the code, not running it.
- **A bigger edit comes in small sub-steps,** one task each. Part 4's edit comes in two (a, b).
- **Short of time?** In Part 4, the solution prompt under "Short of time?" does the whole edit at once. `/lab-forward` fills in a step of `starter.py` with no Claude Code.
- **Run the command at the end of the step,** after the edit, never between sub-steps. Part 4 also runs once before the edit, to show where you start. Your own code runs live. `--offline` replays only the solution's code, after `/lab-forward`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file. The parts marked `TODO` are yours |
| `policy.md` | The five facts, the five rules, the severity levels |
| `company_rules.md` | Steppe Freight's own rules and codes. In no prompt until Part 4 |
| `prompts.py` | The option text both pipelines use, and the LLM-only prompt. Read it; don't edit it (the LLM-only rows replay this exact text) |
| `data/emails.jsonl` | The 24 emails and their answer keys |
| `results/` | What each recorded pipeline scored, and every answer it gave, per email and run (`llm_on.json` is LLM-only, thinking on) |
| `freight.py` | Loads the emails, applies the policy, scores a fact |
| `_plumbing.py` | The models, record and replay, the harness, the table. You don't edit it |

**The table.** One row per pipeline, for the facts-and-decision steps:

| Column | What it means |
|---|---|
| Cost /1,000 | Dollars for 1,000 emails. Banded against LLM-only, thinking off: half or less is `[good]`, up to equal is `[fair]`, more is `[poor]` |
| Median wait, Slowest | Seconds per email. Extract and decide run side by side, so the mixed pipeline waits for the slower one, not both. Median wait is banded like cost; Slowest has no band |
| Fields | Share of the five facts right (numbers may be 0.5% off). `[good]` at 90% or more, `[fair]` at 75% |
| Action, Severity | Share of emails with the policy's action, and its severity level. Same bands |
| Stable | Share of emails with the same answer in all 5 runs. `[good]` at 100%, `[fair]` at 90% |

Under the table: the reply step's cost and time (the same in every pipeline), every fact a pipeline filled in that the email does not give, and every action that breaks the policy, with the decision model's probability for it.

## Part 1: read the baseline (5 minutes, no Claude Code)

**Goal:** read the recorded LLM-only pipeline, with thinking on and with thinking off (lecture slide 14: the scoreboard's first two rows).

**Look first:** open `prompts.py` and read `LLM_PROMPT`: the one prompt the LLM-only pipeline sends, for both rows. The only difference between the rows is thinking.

1. **Predict:** what share of the thinking-on row's cost is thinking tokens? Write a number. Start from 0%: with thinking off, no thinking tokens are paid.
2. Run:

   ```bash
   uv run lab decision_extract starter.py --offline
   ```

3. **Check yourself:** compare the two LLM-only rows. The only difference is thinking. What did thinking buy in accuracy, and what did it cost in dollars and seconds?
4. Find the line "Facts filled in that the email does not give". It says `none` for both rows: on these 24 emails, the LLM left every missing fact empty. Open FX-41202 in `data/emails.jsonl`: it gives an invoice number and an order reference but no PO number, and the LLM kept both out of `po_number`. But the Fields column is not 100%. Open `results/llm_on.json`, search for `FX-42318`, and compare each run's `claim_usd` with the email. What did the LLM fill in, and where did it come from?

## Part 2: build the mixed pipeline (10 minutes)

**Step 1: the extraction fields** (lecture slide 9).

**Goal:** fill in the typed fields the extraction model reads: the four facts in `policy.md` after `shipment_id` (slide 9: you send the text and typed fields). Until all five are there, the table has no Mixed row.

**Look first:** open `starter.py` and read `EXTRACT_FIELDS`. It has one field so far, the `shipment_id` example.

**Predict first.** Which fact will the extraction model leave empty most often? In Part 1, both LLM-only rows got 99% of the facts right, and their line "Facts filled in that the email does not give" said `none`.

**Your turn: write the prompt.** Tell Claude to fill in `EXTRACT_FIELDS` in `starter.py` with the four facts after `shipment_id` in `policy.md`, following the `shipment_id` example. The harness and the scorer read the names, so they must be exactly `weight_kg` (a number in kg), `days_late` (an integer), `claim_usd` (a number in USD), and `po_number` (text). Each field's `instructions` sentence is yours, from `policy.md`.

> In `starter.py`, fill in `EXTRACT_FIELDS` for the four facts after `shipment_id` that are listed in `policy.md`: `weight_kg` and `claim_usd` as numbers with units, `days_late` as an integer, and `po_number` as text. Follow the `shipment_id` example, and give each field an `instructions` sentence taken from `policy.md`. Change nothing else.

Check: read each field Claude Code wrote against `policy.md`. Is every unit right? Would `weight_kg`'s instructions handle "3.4 tonnes" (email FX-41377)? Would `po_number`'s keep an invoice number out (FX-41202)?

**Nothing has to match exactly:** your own fields have no recording, so both commands run live, on your key. With no key, run `/lab-forward`: it writes the solution's fields, and `--offline` then replays them.

Check: run

```bash
uv run lab decision_extract starter.py --only FX-40817 FX-41202 FX-41377
```

`po_number` should be empty for FX-40817 and FX-41202, and `weight_kg` 3400 for FX-41377. Then run all 24:

```bash
uv run lab decision_extract starter.py
```

A third row, `Mixed: clairic + clef`, under the two LLM-only rows. Its Severity shows a dash until step 2. Compare the Mixed row with the LLM-only rows.

**Step 2: the severity question** (lecture slide 6).

**Goal:** add the severity question the decision model answers (slide 6: you send the text and questions, and each question has a type). Until it is there, the Mixed row shows a dash under Severity.

**Look first:** open `starter.py` and read `DECIDE_QUESTIONS`. It has the `action` question as an example. A `choice` question picks one option; a `score` question rates on an ordered list of levels, lowest first.

**Predict first.** Both LLM-only rows score 100% on Severity. Will the Mixed row score higher, lower, or the same?

**Your turn: write the prompt.** Tell Claude to add a `severity` question to `DECIDE_QUESTIONS` in `starter.py`, next to the `action` example. The harness looks for the name `severity`, and both pipelines must read the same words: a `score` question with `SEVERITY_QUESTION` as its instructions and `SEVERITY_LEVELS` as its criteria.

> In `starter.py`, add a `severity` question to `DECIDE_QUESTIONS`: a `score` question with `SEVERITY_QUESTION` as its instructions and `SEVERITY_LEVELS` as its criteria, next to the `action` example. Change nothing else.

Check: the question uses the same `SEVERITY_LEVELS` text as the LLM's prompt (`prompts.py`), so both pipelines read the same words.

**Nothing has to match exactly:** the command runs live, on your key. `--offline` replays only the solution's code: with no key, run `/lab-forward`, then add `--offline`.

Check: run `uv run lab decision_extract starter.py`. The Mixed row now has a Severity score. Read the Severity column against the LLM-only rows.

## Part 3: a cascade (5 minutes)

**Step 3: a cascade** (lecture slide 7).

**Goal:** a decision model gives a probability for its answer. A **cascade** keeps the answer when the model is sure, and hands the email to the LLM when it is not (slide 7: above a threshold, act automatically; below it, send the case to the LLM).

**Look first:** open `starter.py` and read `decide_or_hand_on`: it raises `NotImplementedError`. Above it, `CASCADE_AT` is `None`: no cascade.

**Predict first.** What share of emails falls under a threshold of 0.8? Today no email is handed on: 0%. After step 2, the Mixed row's Action is 88% in the recording.

**Your turn: write the prompt.** Tell Claude to turn on the cascade in `starter.py`: set `CASCADE_AT` to 0.8, and write `decide_or_hand_on` so it keeps `decision` when `decision.top_probability("action")` is at least `CASCADE_AT`, and otherwise hands the email to the LLM. The LLM's answer is always replayed from a recording, so that call must be exactly `lab.llm.facts_and_decision(email, run, thinking="off")`, with no other arguments.

> In `starter.py`, set `CASCADE_AT = 0.8` and write `decide_or_hand_on`: return `decision` when `decision.top_probability("action")` is at least `CASCADE_AT`, and otherwise return `lab.llm.facts_and_decision(email, run, thinking="off")`. Change nothing else.

Check: read `decide_or_hand_on`: it returns `decision` when `decision.top_probability("action")` is at least `CASCADE_AT`, and the LLM's answer otherwise. `CASCADE_AT = 0.8`.

**Nothing has to match exactly:** the command runs live, on your key. `--offline` replays only the solution's code: with no key, run `/lab-forward`, then add `--offline`.

Check: run `uv run lab decision_extract starter.py`. A cascade row, `Mixed, cascade at 0.8`, and under the table the share of runs handed on to the LLM. Read the cascade row and the line under it, "handed on to the LLM". What did the hand-on add in cost and waiting time, and what did it fix?

## Part 4: a rule the model can't know (5 minutes)

**Step 4: a rule the model can't know** (lecture slide 7).

**Goal:** write Steppe Freight's rules into the text the models read (slide 7: a cascade catches doubt, not ignorance; when the rule is your company's, write it into the option text). Three of the emails need Steppe Freight's own rules, in `company_rules.md`: a P account (FX-42230), a quote in tenge (FX-42318), and status code DNR (FX-42407). No model learned these rules in training, and at the start they are in no prompt.

**Look first:** read the three rules in `company_rules.md`. Then open `starter.py` and read `ACTION_CRITERIA`: it is `dict(ACTION_OPTIONS)`, the plain policy options from `prompts.py`, with no company rules.

**Predict first.** Under "Actions that break the policy", which pipelines get FX-42230 wrong, and how sure is the decision model? In Part 1, both LLM-only rows gave FX-42230 `refund` in 5 of 5 runs. Run `uv run lab decision_extract starter.py` and check (live: your own Part 2 and Part 3 code has no recording. After `/lab-forward`, `--offline` replays it with no key). Did the cascade from Part 3 catch it?

**a. Write the rules into the options:** the P-account rule and the DNR code in `reship`, and the tenge rate in `carrier_claim` and `refund`.

**Your turn: write the prompt.** Tell Claude to write Steppe Freight's rules from `company_rules.md` into `ACTION_CRITERIA` in `starter.py`: start from `ACTION_OPTIONS`, keep every option and its text, and only add to the descriptions. The P-account rule and the DNR code go in `reship`, and the company rate, 520 KZT per USD, goes in `carrier_claim` and `refund`. The wording is yours.

> In `starter.py`, write Steppe Freight's rules from `company_rules.md` into the option text. Set `ACTION_CRITERIA` to `ACTION_OPTIONS` with the P-account rule and the DNR code added to the `reship` description, and the tenge rate (520 KZT per USD) added to the `carrier_claim` and `refund` descriptions. Change nothing else.

Check: read `ACTION_CRITERIA`: `reship` names the P account and the DNR code, `carrier_claim` and `refund` name the 520 tenge-per-dollar rate (for example, divide by 520), and the other options are as in `ACTION_OPTIONS`.

**b. The tenge rate for the extracted quote too:** the extraction model reads `claim_usd`'s instructions, not the options.

**Your turn: write the prompt.** Tell Claude to add the company rate, 520 KZT per USD, to the `claim_usd` field's instructions in `EXTRACT_FIELDS`, so the extraction model converts a quote in tenge. The wording is yours.

> In `starter.py`, add the tenge rate (520 KZT per USD) to the `claim_usd` field's instructions. Change nothing else.

Check: read `claim_usd` in `EXTRACT_FIELDS`: its instructions name the 520 tenge-per-dollar rate (for example, divide by 520).

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, write Steppe Freight's rules from `company_rules.md` into the text the models read. Set `ACTION_CRITERIA` to `ACTION_OPTIONS` with the P-account rule and the DNR code added to the `reship` description, and the tenge rate (520 KZT per USD) added to the `carrier_claim` and `refund` descriptions. Add the tenge rate to the `claim_usd` field's instructions too. Change nothing else.
```

**Nothing has to match exactly:** your own option text has no recording, so the command runs live, on your key. With no key, run `/lab-forward`: it writes the solution's rules, and `--offline` then replays them.

Check: run `uv run lab decision_extract starter.py`. New rows are marked "company rules", and one LLM-only row gets the same rules in its prompt. Which emails are fixed now? Is any email that was right before now wrong? Rule text changes what the model reads for every email, so measure again after every rule.

## Hand-in

Copy your table's rows. **Copy the plain rows before Part 4:** once the company rules are written in, the table shows the rows with the rules instead.

| Pipeline | Cost /1,000 | Median wait | Fields | Action | Severity | Stable |
|---|---|---|---|---|---|---|
| LLM-only, thinking on | | | | | | |
| LLM-only, thinking off | | | | | | |
| Mixed: clairic + clef | | | | | | |
| Mixed, cascade at 0.8 | | | | | | |
| LLM-only, thinking off, company rules | | | | | | |
| Mixed: clairic + clef, company rules | | | | | | |
| Mixed, cascade at 0.8, company rules | | | | | | |

And two sentences: which step in this pipeline needs a model that writes? And why didn't the cascade catch FX-42230?

## Stretch, in order

Each is a prompt to Claude Code and a check, like the core. Part 5 has a checkpoint; Parts 6 to 10 do not yet.

- **Part 5: another maker.** Many companies now make decision models, and on OpenRouter they take the same request. Predict which is cheapest and which most accurate, then write the prompt.

  **Your turn: write the prompt.** Tell Claude to compare two more decision models in `starter.py`: set `DECIDE_MODELS` to these OpenRouter model IDs, exactly and in this order: `typesafe/jev-1.14`, `cloudflare/clef-flash`.

  > In `starter.py`, set `DECIDE_MODELS = ["typesafe/jev-1.14", "cloudflare/clef-flash"]`. Change nothing else.

  Check: `git diff starter.py` shows only the model list changed. Which maker reads your company rules best?
- **Part 6: calibration per maker.** Ask Claude Code to sort two makers' action probabilities into buckets (0.5 to 0.7, 0.7 to 0.9, above 0.9) and print the accuracy in each. Is a 0.9 right about 90% of the time?
- **Part 7: a rule in code.** Ask Claude Code to convert tenge and apply the 500 USD rule in code, on the extracted `claim_usd`, instead of asking the decision model. Check FX-42318 and FX-41533 (exactly 500 USD).
- **Part 8: an estimate field.** Ask Claude Code to add an extraction field of type `estimate` for "days until the receiver pays", and the same question to the LLM. Run each 5 times and compare the spread.
- **Part 9: a second extraction maker.** Ask Claude Code to switch `EXTRACT_MODEL` to `liquid/d1.2`. Compare Fields and cost with Clairic.
- **Part 10: an embedding step.** Ask Claude Code to find the most similar earlier email with `openai/text-embedding-3-small` on OpenRouter, and use its action. Compare with the decision model.

## Open challenge

Find the cheapest pipeline whose Action score is at least that of LLM-only with thinking off. Any mix of models, rules in code, and thresholds. Hand in the diff and the table. There is no provided solution.
