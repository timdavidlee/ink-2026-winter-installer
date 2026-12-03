# Flow Patterns: lab

Shanyrak Insurance is an insurer. Its back-office staff ask an assistant about claims, policies, and payments to providers (clinics, hospitals, garages). Today every request goes through one **agent loop** on the large model: the model picks a tool, reads the result, and picks the next step until it answers. Even "what's the status of C-1042?" takes several model calls.

In this lab you build three of the talk's flow patterns for the same assistant, and measure each one against the agent loop on the same requests: **LLM calls** (model calls), tokens, cost, seconds, and pass rate.

| Step | Pattern (lecture slide) | Who picks the path |
|---|---|---|
| 1 | Fallback (slide 9): code first, the LLM only when code fails | code |
| 2 | LLM router (slide 7): one small call, then fixed code paths, and an unknown branch to the agent loop | code, after one LLM call |
| 3 | Fan out and rank (slide 8): search everywhere in parallel, then an LLM picks the best results | code |
| 4 | Compare all three with the agent loop (slide 14) | |
| 5 (stretch) | Escalation cascade (slide 10): a small model first, the large model only on doubt | code, after a check |

**About 35 minutes** for steps 1 to 4, and 10 more for the stretch.

**Prerequisite:** the talk "Agent Flow and Optimization Overview", and Agent Anatomy 101 (the agent loop, tool calls, the 25-call ceiling). You need no LangGraph: every pattern here is one plain Python function.

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/flow_patterns
   ```

4. Check that the plumbing works. This replays the baseline, the agent loop on all 14 requests, recorded for you:

   ```bash
   uv run lab flow_patterns starter.py --offline
   ```

   You should see one row per request, every run on the `loop` path, and then the mean per request: 42 of 42 runs pass, at 2.2 LLM calls, 3,467 tokens, $0.00872, and 5.80 seconds per request.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, after **Your turn: write the prompt**, such as "tell Claude to write `route` in `starter.py`". Write your own prompt for Claude Code from it, then read the code it wrote against the check under it: the check is about reading the code, not running it. Stuck? The quoted prompt under the task is one that works: compare it with yours.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each.
- **Short of time?** The prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in a step of `starter.py` with no Claude Code. `solutions/starter.py` has every step written, the stretch too.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`.

## How the lab runs

- **The requests:** `data/requests.jsonl` holds 14 back-office requests, each with a check on the reply, such as "the reply contains $5,617.00". Each part has its own requests: `f1` to `f5` for the fallback, `r1` to `r5` for the router, `s1` to `s4` for fan out and rank. The agent loop and the stretch run all 14. Each request runs 3 times, because live replies vary.
- **What each run prints:** a row per request (the path each run took, how many runs passed, and the mean LLM calls, tokens, cost in dollars, and seconds), the failed runs, and the mean per request of your pattern against the **recorded agent loop on the same requests**.
- **Two models.** `office.large` is `anthropic/claude-sonnet-5.5` (`MODEL_ID`), for the agent loop. `office.small` is `anthropic/claude-haiku-5.5` (`SMALL_MODEL_ID`), for extraction, the router, and ranking. The small model costs 20 times less per token.
- **Structured output:** `office.small.with_structured_output(Route, method="json_schema")` makes the model reply with JSON that fits the Pydantic class `Route`, and returns a `Route` object, not text. The router and the ranker use it.
- **`--offline`** replays recorded live runs. Your own code runs for real (the regex, the SQL, the searches, the branches); only the models' replies are replayed, with no network call and no key. A recording only covers the requests the steps send: if your code sends a different prompt or a different message, the run stops with `No recorded reply for this request`. Drop `--offline` to run it live.
- **Live** (no flag) calls OpenRouter. A full live run of the agent loop (14 requests, 3 runs each) costs about $0.37; each pattern costs less.
- **Claude Code** spends on the same key. Not measured yet for this lab.
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`), across both models. It protects the shared keys, so don't raise it.
- **`--only f3 f4`** runs only those requests. `--runs 1` runs each request once.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first. If Claude Code runs from the repository root, add `--lab flow_patterns`, e.g. `/lab-status --lab flow_patterns`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file. `agent_loop` (the baseline, finished), each pattern's given glue, and the TODOs |
| `prompts.py` | Every prompt and schema the models read: `SYSTEM_PROMPT`, `EXTRACT_PROMPT` and `ClaimRef`, `ROUTER_PROMPT` and `Route`, `RANK_PROMPT`, `Ranked`, and `ANSWER_PROMPT`. Read them; changing one stops `--offline` |
| `_plumbing.py` | The models, the runner, the checks, the replies the code paths send (`claim_status_reply`, `ask_which`, `provider_total_reply`), and the command line. No need to edit it |
| `lab_tools.py` | The agent loop's eight tools (`get_claim`, `search_claims`, `get_policy`, `get_payments`, `get_adjustments`, `total_paid`, `search_notes`, `search_policy_docs`), and step 3's three searches (`SEARCHES`) |
| `insurer.py`, `data/backoffice.db` | Shanyrak Insurance's database: 10 providers, 80 policies, 309 claims, their invoices, payments, adjustments, staff notes, and 8 payment rules. "Today" is 2026-11-30 |
| `data/requests.jsonl` | The 14 requests and their checks |
| `recordings/`, `results/` | The recorded live runs that `--offline` replays, and what each one measured |
| `checkpoints/`, `solutions/starter.py` | The start of every step, for `/lab-forward`, and the finished file |

**Facts the requests rely on:**

- Claim C-1042 (Marat Abenov, knee MRI at Acme Clinic) is approved. C-2201 (Saule Nurlanova, emergency visit at Acme Clinic) is paid. C-3310 (Aigerim Bekova, water damage from a burst kitchen pipe) is in review. There is no claim C-9999.
- Aigerim Bekova has two claims: C-3310 (water damage) and C-1877 (hail damage to the roof). Daniyar Seitkali has three open claims: C-1505, C-2734, and C-3092.
- Acme Clinic was paid $5,617.00 in November 2026; PMT-912 was reversed and does not count. Baiterek Hospital was paid $4,895.00 in September 2026; PMT-950 was reversed.
- PMT-907 on C-2201 is $240.00 less than invoice INV-5520: a coding adjustment (ADJ-31). Acme Clinic also sent INV-5521, a duplicate, and was flagged for double billing.
- Policy P-77 (Aigerim Bekova) is active and renews on 2027-03-01. Out-of-network providers are paid at 70% of the network rate.

## Core

### Step 1: fallback

**Goal:** answer a claim-status request with plain code when the request has a claim ID, and use the model only when code fails (lecture slide 9: code first, the LLM only when code fails). The last step is a question, not a guess: asking beats returning the wrong claim.

**Look first:** read `find_claim` and `fallback` in `starter.py`. `fallback` is given: it calls your `find_claim` and turns its `Lookup` into a reply. Then read `CLAIM_ID` above `find_claim`, and `ClaimRef` in `prompts.py`. Then read requests `f1` to `f5` in `data/requests.jsonl`.

**Predict first:** the agent loop takes 2.3 LLM calls per request on `f1` to `f5`. For each of `f1` to `f5`, write down which step of the chain will find the claim (regex, the model, the search, or a question back), and how many LLM calls it takes.

**a. Code first:** a claim ID in the text goes straight to the database, with no model call.

**Your turn: write the prompt.** Tell Claude to write `find_claim` in `starter.py`. First search the text with `CLAIM_ID`; if it finds an ID and `office.store.claim(...)` finds that claim, return `Lookup("regex", claim=claim)`. Otherwise, for now, return `Lookup("ask")`.

> In `starter.py`, write `find_claim(office, text)`: `match = CLAIM_ID.search(text)`; if there is a match and `office.store.claim(match.group())` returns a claim, return `Lookup("regex", claim=claim)`. Otherwise return `Lookup("ask")`. Change nothing else.

Check: read `find_claim`: the regex, the lookup, and `Lookup("regex", ...)` before any model call; `Lookup("ask")` last.

**b. One small model call when code fails:** the model reads the messy text and copies out what identifies the claim.

**Your turn: write the prompt.** Tell Claude to add one call to the small model in `find_claim`, after the regex step: structured output with `ClaimRef`, then look up its `claim_id`; if that finds a claim, return `Lookup("extract", claim=claim)`. For `--offline` to replay, use `method="json_schema"` and send exactly two messages: `SystemMessage(EXTRACT_PROMPT)`, then the text as a `HumanMessage`.

> In `find_claim`, after the regex step and before the last return, add: `extract = office.small.with_structured_output(ClaimRef, method="json_schema")`, `ref = extract.invoke([SystemMessage(EXTRACT_PROMPT), HumanMessage(text)])`. If `office.store.claim(ref.claim_id)` returns a claim, return `Lookup("extract", claim=claim)`. Change nothing else.

Check: read `find_claim`: one `with_structured_output(ClaimRef, method="json_schema")` call with the two messages, after the regex step.

**c. Search, then ask:** search with what the model found; ask the user when it is not exactly one claim.

**Your turn: write the prompt.** Tell Claude to replace the last `return Lookup("ask")` in `find_claim` with a search: `office.store.find_claims(ref.holder, ref.policy_id, ref.words)`, and if that finds nothing, the same search without the words. One claim found: return `Lookup("search", claim=...)`. Otherwise return `Lookup("ask", candidates=...)` with at most 3 of the claims found.

> In `find_claim`, replace the last `return Lookup("ask")` with: `found = office.store.find_claims(ref.holder, ref.policy_id, ref.words) or office.store.find_claims(ref.holder, ref.policy_id)`. If `len(found) == 1`, return `Lookup("search", claim=found[0])`. Otherwise return `Lookup("ask", candidates=found[:3])`. Change nothing else.

Check: read the end of `find_claim`: two searches (with the words, then without), one claim returns `"search"`, anything else returns `"ask"` with at most 3 candidates.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, write `find_claim(office, text)`. Change nothing else.
1. `match = CLAIM_ID.search(text)`; if there is a match and `office.store.claim(match.group())` returns a claim, return `Lookup("regex", claim=claim)`.
2. `extract = office.small.with_structured_output(ClaimRef, method="json_schema")`, `ref = extract.invoke([SystemMessage(EXTRACT_PROMPT), HumanMessage(text)])`. If `office.store.claim(ref.claim_id)` returns a claim, return `Lookup("extract", claim=claim)`.
3. `found = office.store.find_claims(ref.holder, ref.policy_id, ref.words) or office.store.find_claims(ref.holder, ref.policy_id)`. If `len(found) == 1`, return `Lookup("search", claim=found[0])`. Otherwise return `Lookup("ask", candidates=found[:3])`.
```

**Must match exactly:** `ClaimRef`, `method="json_schema"`, and the two messages in that order: `SystemMessage(EXTRACT_PROMPT)`, then `HumanMessage(text)`. The step names (`"regex"`, `"extract"`, `"search"`, `"ask"`) show in the table. If the run stops with `No recorded reply for this request`, compare your code with the quoted prompts, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab flow_patterns starter.py --offline --part fallback`. `f1` and `f2` stop at the regex, with 0 LLM calls. `f3` has no claim ID: the model reads the name and "water", and the search finds C-3310 (1 LLM call). `f4` (three open claims) and `f5` (no claim C-9999) end with a question, not a guess. All 15 runs pass, at 0.6 LLM calls and $0.00005 per request, against 2.3 calls and $0.00850 for the agent loop on the same requests: about 170 times cheaper, and 1.64 seconds against 6.17.

### Step 2: LLM router with an unknown branch

**Goal:** one small model call picks the request's intent and says how sure it is; known intents take a fixed code path, and everything else goes to the agent loop (lecture slide 7: the router's unknown branch matters most).

**Look first:** read `Route` and `ROUTER_PROMPT` in `prompts.py`: the router has two known intents, `claim_status` and `provider_total`, and `unknown`. Then read `CONFIDENCE`, `route`, and `router` in `starter.py`, and `provider_total_reply` in `_plumbing.py`: it returns `None` when the route has no single known provider or no dates. Then read requests `r1` to `r5`.

**Predict first:** the agent loop takes 2.0 LLM calls per request on `r1` to `r5`. For each of `r1` to `r5`, write down the path the router will pick, and how many LLM calls the request will take.

**a. The router call:** one call to the small model that returns a `Route`.

**Your turn: write the prompt.** Tell Claude to write `route` in `starter.py`: one call to the small model that returns a `Route`. For `--offline` to replay, use structured output with `Route` and `method="json_schema"`, and send exactly two messages: `SystemMessage(ROUTER_PROMPT)`, then the question as a `HumanMessage`.

> In `starter.py`, write `route(small, question)`: `router_model = small.with_structured_output(Route, method="json_schema")`, and return `router_model.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(question)])`. Change nothing else.

Check: read `route`: `Route` with `method="json_schema"`, then one call with `ROUTER_PROMPT` and the question.

**b. Pick the path:** code decides, from the route.

**Your turn: write the prompt.** Tell Claude to write `router` in `starter.py`. Call `route` once. If the intent is `unknown` or the confidence is below `CONFIDENCE`, return `agent_loop(office, question)`: the unknown branch. For `claim_status`, reuse step 1: return `fallback`'s text as a `Reply` with the path `"claim_status"`. For `provider_total`, return `provider_total_reply(office.store, route)`, or the agent loop if it returns `None`.

> In `starter.py`, write `router(office, question)`: `r = route(office.small, question)`. If `r.intent == "unknown"` or `r.confidence < CONFIDENCE`, return `agent_loop(office, question)`. If `r.intent == "claim_status"`, return `Reply(fallback(office, question).text, "claim_status")`. Otherwise `reply = provider_total_reply(office.store, r)`, and return `reply` if it is not None, else `agent_loop(office, question)`. Change nothing else.

Check: read `router`: one `route` call; the unknown branch first; `claim_status` reuses `fallback`; `provider_total` falls back to the agent loop on `None`.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, write two functions. Change nothing else.
1. `route(small, question)`: `router_model = small.with_structured_output(Route, method="json_schema")`, and return `router_model.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(question)])`.
2. `router(office, question)`: `r = route(office.small, question)`. If `r.intent == "unknown"` or `r.confidence < CONFIDENCE`, return `agent_loop(office, question)`. If `r.intent == "claim_status"`, return `Reply(fallback(office, question).text, "claim_status")`. Otherwise `reply = provider_total_reply(office.store, r)`, and return `reply` if it is not None, else `agent_loop(office, question)`.
```

**Must match exactly:** `Route`, `method="json_schema"`, the two messages in that order, and `agent_loop(office, question)` for the unknown branch, so the loop gets each request as the recorded loop did. If the run stops with `No recorded reply for this request`, compare your code with the quoted prompts, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab flow_patterns starter.py --offline --part router`. `r1` to `r3` take a code path: 1 LLM call and $0.00011 each. `r4` (why a payment was lower) and `r5` (a policy question: no intent fits) go to the unknown branch: the router call plus the agent loop, 3.0 LLM calls, one more than the loop alone. All 15 runs pass, at $0.00326 per request against $0.00814 for the agent loop. Both reach the loop because the router says `unknown` (with confidence 0.90 and 0.95); no request here falls below `CONFIDENCE`. A request it is unsure of would take the same branch.

### Step 3: fan out and rank

**Goal:** run three searches at the same time with no model call, then let one small model call pick the best results (lecture slide 8: the parallel searches run with no LLM, and latency is set by the slowest search).

**Look first:** read `SEARCHES` and `SEARCH_SECONDS` in `lab_tools.py`: three searches (claim notes, payments, payment rules), each a separate service with its own wait. Then read `fan_out`, `rank`, and `fan_out_and_rank` in `starter.py`: `fan_out_and_rank` is given and times your `fan_out`. Then read requests `s1` to `s4`.

**Predict first:** the three searches wait 0.30 s, 0.20 s, and 0.10 s. Write down how long the searches take per request if they run one after another, and if they run in parallel. Then: how many LLM calls per request does fan out and rank take? The agent loop takes 2.2 on `s1` to `s4`.

**a. Fan out:** the three searches at once, results kept in a fixed order.

**Your turn: write the prompt.** Tell Claude to write `fan_out` in `starter.py`: run each search in `SEARCHES` as `search(store, question)` in a `ThreadPoolExecutor`, at the same time, and return all their hits in one list. For `--offline` to replay, keep the hits in the order of `SEARCHES` (notes, then payments, then rules), whatever search finishes first: the rank call reads them in this order.

> In `starter.py`, write `fan_out(store, question)`: `with ThreadPoolExecutor(max_workers=len(SEARCHES)) as pool: results = pool.map(lambda search: search(store, question), SEARCHES)`, then return `[hit for hits in results for hit in hits]`. Change nothing else.

Check: read `fan_out`: a `ThreadPoolExecutor`, `pool.map` over `SEARCHES` (it keeps their order), and one flat list.

**b. Rank:** one small model call picks at most 3 hits, best first.

**Your turn: write the prompt.** Tell Claude to write `rank` in `starter.py`: one call to the small model with structured output `Ranked`, then return the hits whose ids it picked, in its order, at most 3, skipping any id that is not in `hits`. For `--offline` to replay, use `method="json_schema"` and send exactly two messages: `SystemMessage(RANK_PROMPT)`, then `HumanMessage(f"Question: {question}\n\nResults:\n{hits_text(hits)}")`.

> In `starter.py`, write `rank(small, question, hits)`: `ranker = small.with_structured_output(Ranked, method="json_schema")`, `ranked = ranker.invoke([SystemMessage(RANK_PROMPT), HumanMessage(f"Question: {question}\n\nResults:\n{hits_text(hits)}")])`. Make `by_id = {hit.id: hit for hit in hits}` and return `[by_id[i] for i in ranked.ids if i in by_id][:3]`. Change nothing else.

Check: read `rank`: one call with the two messages, then the hits in the model's order, ids not in `hits` skipped, at most 3.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, write two functions. Change nothing else.
1. `fan_out(store, question)`: `with ThreadPoolExecutor(max_workers=len(SEARCHES)) as pool: results = pool.map(lambda search: search(store, question), SEARCHES)`, then return `[hit for hits in results for hit in hits]`.
2. `rank(small, question, hits)`: `ranker = small.with_structured_output(Ranked, method="json_schema")`, `ranked = ranker.invoke([SystemMessage(RANK_PROMPT), HumanMessage(f"Question: {question}\n\nResults:\n{hits_text(hits)}")])`. Make `by_id = {hit.id: hit for hit in hits}` and return `[by_id[i] for i in ranked.ids if i in by_id][:3]`.
```

**Must match exactly:** the hits in the order of `SEARCHES`, `Ranked` with `method="json_schema"`, and the two messages, word for word. The rank call reads the hits, and the answer call reads the top 3: a different order or a different top 3 is a request the recording doesn't have. If the run stops with `No recorded reply for this request`, compare your code with the quoted prompts, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab flow_patterns starter.py --offline --part fan_out`. Every request takes 2 LLM calls (rank, then answer), and all 12 runs pass, at $0.00014 per request against $0.00972 for the agent loop. The searches take 0.30 s a request, not the 0.60 s they take one after another: the slowest search sets the wait. Most of the 5.04 seconds is the two model calls.

### Step 4: compare the patterns

**Goal:** see the three patterns and the agent loop side by side (lecture slide 14: prefer patterns where code picks the path; let the model pick the path only when code cannot).

**Look first:** look back at the three tables you printed in steps 1 to 3.

**Predict first:** which pattern saves the most cost per request against the agent loop on its own requests? Which one is slowest?

Check: run `uv run lab flow_patterns starter.py --offline --compare`. Each pattern's row is followed by the recorded agent loop on the same requests. Per request: the fallback costs $0.00005 against $0.00850 for the agent loop, the router $0.00326 against $0.00814, and fan out and rank $0.00014 against $0.00972. Every pattern passes as often as the loop on its own requests (15 of 15, 15 of 15, 12 of 12). The router is the dearest pattern because two of its five requests still go to the loop.

### What you hand in

Fill this table from the `--compare` run (the mean per request), and write one sentence per row.

| Pattern | Who picks the path | LLM calls | Cost per request | Seconds | Pass rate | When would you ship it? (one sentence) |
|---|---|---|---|---|---|---|
| Fallback | code | | | | | |
| Router | code, after one LLM call | | | | | |
| Fan out and rank | code | | | | | |
| Agent loop (all 14 requests) | the model, step by step | | | | | |
| Escalation cascade (stretch) | code, after a check | | | | | |

## Stretch

### Step 5: the escalation cascade's check

**Goal:** let the small model run the agent loop first, and send the request to the large model only when a plain-code check doubts the answer (lecture slide 10: the escalation rate sets the real cost, and the check is the cascade's weak point).

**Look first:** read `cascade` in `starter.py`: it is given. It runs the agent loop on `office.small`, calls your `check_answer` on its messages, and on any reason runs `agent_loop` (the large model) from the start. Then read `GIVE_UP` and `RECORD_VALUE` above `check_answer`. The cascade runs on all 14 requests.

**Predict first:** the large model's agent loop costs $0.00872 per request on all 14 requests. Write down how many of the 42 runs you expect to escalate, and whether the cascade will cost more or less than the loop alone.

**Your turn: write the prompt.** Tell Claude to write `check_answer` in `starter.py`. It returns a list of reasons: one if the answer (the last message's text) contains any of `GIVE_UP` (lower case), and one if none of the ids and amounts `RECORD_VALUE` finds in the answer appear in any tool result (`m.type == "tool"`). The check only decides the path, so the reason texts are free.

> In `starter.py`, write `check_answer(messages)`: `answer = messages[-1].text`. Add a reason if any word of `GIVE_UP` is in `answer.lower()`. Join the text of every message with `m.type == "tool"` into `seen`; add a reason if no value in `RECORD_VALUE.findall(answer)` is in `seen`. Return the reasons. Change nothing else.

Check: read `check_answer`: two reasons, the give-up words and an answer that cites nothing it looked up; an empty list passes.

**Must match exactly:** nothing. Both models' agent loops are recorded on all 14 requests, so any check you write replays `--offline`: try your own check, for free, until it catches the wrong answer below.

Check: run `uv run lab flow_patterns starter.py --offline --part cascade`. 3 of 42 runs escalate (p_escalate = 0.07): on `f5` the small model says it couldn't find claim C-9999, the check sees a give-up phrase, and the large model can't find it either. The cascade costs $0.00088 per request against $0.00872 for the agent loop. But 2 runs fail: on `s3` the small model gives Baiterek Hospital's total and never names the reversed payment PMT-950, and the check passes it because the total it cites is in a tool result (slide 10: a bad answer that passes the check reaches the user). What would the check need to catch it?

## Open challenge

Pick one request where the agent loop is the right pattern, and one where it is not, from your own team's work. For each, name the pattern you would use and the number of LLM calls it would make.
