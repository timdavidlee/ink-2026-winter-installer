# Agent Optimization: lab

Steppe Mutual is an insurer. Its claims desk agent answers policyholders' questions about claims, payouts, and what their policy covers. The demo went well: it ran on a few requests, and the customer signed. Now the contract names three things:

- **Volume:** about 2,000 requests a day.
- **Budget:** $40 a month for the model.
- **Response time:** the first text on screen within 3 seconds, at the 95th percentile (p95).

The production database has 50,000 claims. One fleet account, Altyn Cargo LLP, has 9,000 of them. At the measured cost per request, the starter agent would cost **$138.12 a month**. Your job: get it under budget without lowering the pass rate.

You work with Claude Code, and you check each change yourself. Before each part, write down your prediction first, then run it.

**Prerequisite:** Agent Anatomy 101 (the loop, tool calls and tool results, the per-step token bill, the 25-call ceiling).

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/agent_optimization
   ```

4. Check that the plumbing works:

   ```bash
   uv run lab agent_optimization starter.py --offline
   ```

   You should see a table with one row per request, then `pass rate: 44 of 50 runs (88%)` and `monthly bill: $138.12 ... OVER BUDGET`. This is the baseline. It is also saved in `results/baseline.json`.

**Meet the application first (2 minutes).** In a second terminal, start the lesson site with `uv run lab-site` (from any folder in the repository; it keeps running until you press Ctrl+C). Then open <http://127.0.0.1:8602/try.html?lab=agent_optimization>. Click a few of the lab's 10 requests, and look at the seconds and the tokens under each reply: each one replays its recorded run, with no key and no cost. A message you type yourself runs live on your key.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to cap `run_sql` at 50 rows". Write your own prompt for Claude Code from it, then read the code it wrote against the check under the task. Stuck? The blockquote under each task is a prompt that works: compare it with yours.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each. Each check is about reading the code, not running it.
- **Short of time?** The solution prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in steps 1 to 6 with no Claude Code; steps 7 to 10 work in their own files, and their solutions are in `solutions/`.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`. Steps 7 to 10 use the agent `starter.py` describes, so they replay only with `starter.py` as step 6 left it.

## How the lab runs

- **The measurement** (lecture slide 3). One passing run proves little, because an agent is not deterministic. So the plumbing runs a fixed set of 10 real requests (`data/requests.jsonl`), each 5 times. Each request has a simple check, for example "the reply contains $1,000". It reports, per request and in all:
  - pass rate over the 50 runs
  - cost per request, from the provider's own bill for each call
  - input tokens, and how many of them were read from the cache
  - output tokens, and how many of them were reasoning
  - time to first text and total latency, both at p95
  - the projected monthly bill at 2,000 requests a day, against the $40 budget
- **`--offline`** replays recorded live runs. Your own code runs for real: the system prompt you build, the tools' output. Only the model's replies are replayed, so it needs no key. A recording only covers the steps as written. If your prompt or a tool's output differs from the step's, those runs end with `NO RECORDING`: compare your code with the step, or drop `--offline` to run your own version live.
- **Live** (no flag) calls the model through OpenRouter. A full live run of the 50 requests takes about 5 minutes. With the starter it costs about $0.12 to $1.30, because the fleet requests vary from run to run (one run of `fleet_quarter_total` can send 350,000 tokens); after the core, about $0.03.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.91 when measured on 2026-11-29, in one session (about $0.35 for the core).
- **The model** is `anthropic/claude-haiku-5.5` (`MODEL_ID`) through `ChatOpenRouter`, with reasoning on. The agent is LangChain's `create_agent`.
- **The ceiling:** the plumbing stops any run at 25 model calls per turn (`CEILING`). It protects the shared keys, so don't raise it.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first, so nothing is lost. From the repository root, add `--lab agent_optimization` to any of the four, e.g. `/lab-status --lab agent_optimization`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file: `system_prompt` (built before every model call), the body of `list_claims`, and `SQL_ROW_LIMIT`. Stretch Parts 3 and 4 add tools here |
| `streaming.py`, `ask.py`, `policy_tool.py`, `long_session.py` | Stretch Parts 5 to 8, one file each |
| `_plumbing.py` | The model, the agent, the tools' names and descriptions, the measurement, the command line. No need to edit it |
| `lab_tools.py` | The tools. Three are **deliberately naive** and named so: `list_claims` (its body is in `starter.py`: every row, every column, cut at 200 rows without saying so), `run_sql` (freeform SQL, every row), `get_policy` (the whole 2,700-token policy wording). `lookup_claim` is an ordinary tool |
| `claims.py`, `data/claims.db.gz` | Steppe Mutual's database: 50,000 claims, their payouts, a keyword index. "Today" is 2026-11-20 |
| `data/handbook.md` | The desk's rules and the database layout: the stable part of the system prompt |
| `data/requests.jsonl` | The 10 requests and their checks |
| `recordings/`, `results/` | The recorded live runs that `--offline` replays, and what each one measured |
| `checkpoints/` | The start of every step, for `/lab-forward` |
| `solutions/` | Solutions for stretch Parts 5 to 8 |

## Core (25 minutes)

### Part 1: read the baseline (3 minutes)

**Goal:** record the baseline, and find where its input tokens go: optimize from a trace, not from a guess (lecture slides 3 and 4).

**Look first:** the baseline table from "Before you start": 20,430 input tokens per request on average, and $138.12 a month. `--breakdown fleet_open` splits one request's input by where it comes from.

**Predict first.** Which part of a request's input is the largest: the system prompt, the tool definitions, the conversation, or the tool results?

Run:

```bash
uv run lab agent_optimization starter.py --offline --breakdown fleet_open
```

Check: tool results are 95% of the 121,968 input tokens in this request's first run (the baseline table shows the average of its 5 runs, 121,942). `list_claims` sends 200 full rows, and `run_sql` sends whatever the query returns. They are sent again on every later model call. Now read the baseline table from "Before you start":

- Which two requests cost the most? (Both are for the fleet account.)
- Which requests pass on some runs and fail on others? (`hail_claims`: 4 of 5.)
- `fleet_quarter_total` fails 5 of 5, with the same wrong total each time. Keep that one for stretch Part 4.

### Part 2: cut the input bill

**Step 1: shrink tool output at the source** (lecture slide 5, move 1).

**Goal:** make `list_claims` return only what the model needs, and say when the list was cut short. Today it returns every column of up to 200 rows, and that output is sent again on every later model call.

**Look first:** open `starter.py` and read `list_claims`. It runs `SELECT * ... LIMIT 200` and returns every row as JSON. `SQL_ROW_LIMIT`, below it, is `None`: `run_sql` returns every row too.

**Predict first.** Steps 1 to 3 each make one change: shrink `list_claims` (this step), add a cache marker (step 2), and put stable content first (step 3). Today the bill is $138.12 a month against a $40 budget, and no input is read from the cache. Write down the bill and the cache share you expect after each step.

**a. Return less:** only the six fields the model needs, newest first, at most 20 rows.

**Your turn: write the prompt.** Tell Claude to make `list_claims` in `starter.py` return less: only the columns `claim_id, line, cause, filed_at, status, approved_cents`, in that order, newest first (`ORDER BY filed_at DESC`), at most 20 rows (`LIMIT 20`). The model reads these rows, so the columns and their order must match.

> In `starter.py`, in `list_claims`, select only `claim_id, line, cause, filed_at, status, approved_cents` in place of `*`, newest first (`ORDER BY filed_at DESC`), with `LIMIT 20`. Change nothing else.

Check: read the query: six columns, `ORDER BY filed_at DESC`, `LIMIT 20`.

**b. Say the list was cut short:** a count of all the policyholder's claims, beside how many are shown, so the model doesn't take 20 rows for all of them.

**Your turn: write the prompt.** Tell Claude to make `list_claims` also count all of the policyholder's claims, and return the count beside the rows. For `--offline`, the return must be exactly `json.dumps({"total_count": <the count>, "shown": len(rows), "claims": rows})`: plain `json.dumps`, with the keys in that order.

> In `list_claims`, also count all of the policyholder's claims with `SELECT COUNT(*) AS n FROM claims WHERE policyholder_id = ?` using `store.one`. Return `json.dumps({"total_count": <the count>, "shown": len(rows), "claims": rows})`, with the keys in that order. Change nothing else.

Check: read the return: the count from `store.one`, and the keys in the order `total_count`, `shown`, `claims`.

**c. Cap `run_sql` too:** it still returns every row a query finds.

**Your turn: write the prompt.** Tell Claude to cap `run_sql` at 50 rows: set `SQL_ROW_LIMIT` in `starter.py` to 50.

> In `starter.py`, set `SQL_ROW_LIMIT = 50`. Change nothing else.

Check: `SQL_ROW_LIMIT = 50`, and nothing else changed.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, change the body of `list_claims`. Select only `claim_id, line, cause, filed_at, status, approved_cents`, newest first (`ORDER BY filed_at DESC`), at most 20 rows. Also count all of the policyholder's claims with `SELECT COUNT(*) AS n FROM claims WHERE policyholder_id = ?` using `store.one`. Return `json.dumps({"total_count": <the count>, "shown": len(rows), "claims": rows})`, with the keys in that order. Then set `SQL_ROW_LIMIT = 50`. Change nothing else.
```

**Must match exactly:** the six columns, `ORDER BY filed_at DESC`, `LIMIT 20`, the keys in order, and `SQL_ROW_LIMIT = 50`. `--offline` replays only a tool output that matches the recording. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_optimization starter.py --offline`. Input tokens fall from 20,430 to 7,000 per request, and the bill falls from $138.12 to $56.16 a month, still over budget. The pass rate is 45 of 50: `hail_claims` is flaky, and passed all 5 runs this time. Only `fleet_quarter_total` fails. `run_sql` now returns at most 50 rows, with a note saying how many there were. The model then adds up totals in SQL instead of reading every payout.

**Step 2: add a cache marker** (slide 6).

**Goal:** mark the system prompt so the model can cache it. The model can store the processed form of a prompt prefix and bill repeat reads at a tenth of the input price. On these models the cache needs an explicit marker.

**Look first:** open `system_prompt` in `starter.py`: it returns one plain string, `header + "\n\n" + HANDBOOK`, with no marker. Then run with `--calls`:

```bash
uv run lab agent_optimization starter.py --offline --calls
```

Every call shows `cache read 0`.

**Predict first.** Look at what you wrote down in step 1 for this step: the bill and the cache share. Now the bill is $56.16 a month, and no input is read from the cache.

**Add the marker:** one prompt, one change.

**Your turn: write the prompt.** Tell Claude to add a cache marker to the system prompt in `starter.py`. Add `CACHE = {"type": "ephemeral"}` under the imports, and make `system_prompt` return a `SystemMessage` with one text block: the same text as now, `header + "\n\n" + HANDBOOK`, with `"cache_control": CACHE`.

> In `starter.py`, add `CACHE = {"type": "ephemeral"}` under the imports. In `system_prompt`, return `SystemMessage(content=[{"type": "text", "text": header + "\n\n" + HANDBOOK, "cache_control": CACHE}])` in place of the plain string. Change nothing else.

Check: read `system_prompt`: one text block, still `header` then `HANDBOOK`, with `"cache_control": CACHE`.

**Must match exactly:** the block's text, `header + "\n\n" + HANDBOOK`, and `CACHE = {"type": "ephemeral"}`. `--offline` replays only a system prompt that matches the recording. If the run ends with `NO RECORDING`, compare your code with the prompt above, drop `--offline` to run it live, or run `/lab-forward`.

Check: run with `--calls` again. From the second call of each request on, cache reads appear. Overall, 2,387 input tokens per request come from the cache (34%), and the bill is $45.00 a month. Why does the first call of every request still read 0?

**Step 3: stable content first** (slide 7).

**Goal:** stable content first, volatile content last, so the first call of a request can read the cache too: caching is a prompt-layout problem. The cache matches an exact prefix: the tool definitions, then the system prompt, from the first token. The header names the request ID, so it is different for every request. It sits at the top, so no two requests share a prefix.

**Look first:** read `system_prompt` in `starter.py`: one text block, `header + "\n\n" + HANDBOOK`, with the header first.

**Predict first.** Look at what you wrote down in step 1 for this step: the bill and the cache share. Now 34% of input comes from the cache, and the bill is $45.00 a month.

**Stable content first:** one prompt, one change.

**Your turn: write the prompt.** Tell Claude to put the stable content first in `system_prompt` in `starter.py`: two text blocks, first `HANDBOOK` with `"cache_control": CACHE`, then `header` with no marker. Each block's text must be exactly that, with nothing added.

> In `starter.py`, change `system_prompt` to return two text blocks: first `{"type": "text", "text": HANDBOOK, "cache_control": CACHE}`, then `{"type": "text", "text": header}`. Change nothing else.

Check: read `system_prompt`: two blocks, `HANDBOOK` with the marker first, then `header` with no marker.

**Must match exactly:** the two blocks, in that order, with the marker on the first. If the run ends with `NO RECORDING`, compare your code with the prompt above, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_optimization starter.py --offline --calls`. The first call of a request now reads the handbook and tool definitions from the cache too: 3,947 tokens per request (60%), and the bill is **$32.52 a month: under the $40 budget**. The pass rate stays at 45 of 50.

**Step 4: break the cache on purpose** (slides 6 and 7).

**Goal:** see what one changing line at the top of the prompt does to the cache, then put it back.

**Look first:** read the first block of `system_prompt` in `starter.py`: its text is `HANDBOOK`, with the marker. `lab_clock` is a stand-in for `datetime.now()` that replays the same way every time. It moves forward 6 seconds per model call.

**Predict first.** Now 60% of input comes from the cache, and the bill is $32.52 a month. With the current time in the first line, what share and what bill do you expect?

This step has two states, and each one has a recording, so it runs twice: once broken, once put back.

**Must match exactly:** `f"Current time: {lab_clock(request, call)}\n\n"` in front of `HANDBOOK`, in the first block. If a run ends with `NO RECORDING`, compare your code with the prompts below, drop `--offline` to run it live, or run `/lab-forward`.

**a. Put the time first:** the current time in front of the handbook, in the cached block.

**Your turn: write the prompt.** Tell Claude to put the current time at the start of the first block of `system_prompt`, in front of `HANDBOOK`. For `--offline`, it must be exactly `f"Current time: {lab_clock(request, call)}\n\n"`: `lab_clock` stands in for `datetime.now()`.

> In `starter.py`, in the first block of `system_prompt`, put `f"Current time: {lab_clock(request, call)}\n\n"` in front of `HANDBOOK`. Change nothing else.

Check: read the first block: its text starts with `Current time:`, then `HANDBOOK`. Then run `uv run lab agent_optimization starter.py --offline`. 0% of input comes from the cache, and the bill is $61.92 a month. That is more than with no marker at all ($56.16): every call pays to write a cache that nothing ever reads. The pass rate in the broken run is 44 of 50: `hail_claims` again, not the cache. Now compare with the lecture's calculation on slide 6. In step 3, the cache cut the cost per request from $0.00090 (the same calls at full input price) to $0.00054.

**b. Put it back:** take the time out again.

**Your turn: write the prompt.** Tell Claude to take the current time out of the first block of `system_prompt` again, so the block's text is only `HANDBOOK`.

> In `starter.py`, in the first block of `system_prompt`, remove the `f"Current time: {lab_clock(request, call)}\n\n"` part, so the block's text is `HANDBOOK` again. Change nothing else.

Check: read the first block: its text is `HANDBOOK` again. Run `uv run lab agent_optimization starter.py --offline` once more: 60% cached.

### What you hand in

Fill in the slide 15 table with the numbers you saw. The baseline row is recorded for you.

| Row | Cost per request | Time to first text, p95 | Total latency, p95 | Pass rate | Monthly bill |
|---|---|---|---|---|---|
| Baseline (recorded) | $0.00230 | 7.5 s | 7.5 s | 44 of 50 | $138.12 |
| Step 1: shrink at the source | | | | | |
| Step 2: cache marker | | | | | |
| Step 3: stable content first | | | | | |
| Step 4: time in the first line | | | | | |

Then answer in one line each: what is the final monthly bill against the $40 budget? Which change moved the bill most? Why did step 4 cost more than no cache at all?

## Stretch

Do these in order. Each one's solution is the start of the next step (`/lab-forward`). Parts 5 to 8 have their solutions in `solutions/`.

### Step 5: Part 4, a procedure instead of freeform SQL (short)

**Goal:** move the payout total into a named, parameterized function, with the finance team's definition built in. The model picks the function and fills in the arguments, in place of writing new SQL each time (lecture slides 12 and 13).

**Look first:** `run_sql` lets the model write its own SQL for every question. `fleet_quarter_total` asks "What was the total paid out on our account last quarter?", and fails 5 of 5 in the baseline.

**Predict first.** Will the five runs give five different totals, or one?

Then look at the SQL the model wrote in the five runs. `results/layout.json` is the recorded run of your step 3 code: in its `runs` list, the five entries with `"case_id": "fleet_quarter_total"` each have a `tool_calls` list. Then run:

```bash
uv run lab agent_optimization starter.py --offline --case fleet_quarter_total
```

All five runs say $3,668,080.00. The queries differ in their text, but each one counts the six deductible refunds (deductibles paid back to the policyholder) as money paid out. The finance team's definition leaves them out: $3,662,080.00. The model gets the same definition wrong every time, and nothing in the database tells it otherwise.

**a. Write the procedure:** one query with the finance team's definition: settled payouts, no deductible refunds, in the date range.

**Your turn: write the prompt.** Tell Claude to add `payout_total(store, policyholder_id, start, end) -> str` to `starter.py`, with the finance team's definition: count and add up the policyholder's payouts with `status = 'settled'`, not `kind = 'deductible_refund'`, and `start <= paid_at < end` (0 when there are none). For `--offline`, return exactly `json.dumps({"policyholder_id": ..., "start": ..., "end": ..., "payouts": <the count>, "total": dollars(<the cents>)})`, keys in that order, with `dollars` from `claims`.

> In `starter.py`, import `dollars` from `claims`. Add a function `payout_total(store, policyholder_id, start, end) -> str` that runs `SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS cents FROM payouts WHERE policyholder_id = ? AND status = 'settled' AND kind != 'deductible_refund' AND paid_at >= ? AND paid_at < ?` with `store.one`, and returns `json.dumps({"policyholder_id": ..., "start": ..., "end": ..., "payouts": <n>, "total": dollars(<cents>)})` with the keys in that order. Change nothing else.

Check: read `payout_total`: `kind != 'deductible_refund'` in the query, and the keys in the order `policyholder_id`, `start`, `end`, `payouts`, `total`.

**b. Give it to the agent:** as a tool, beside the four it has.

**Your turn: write the prompt.** Tell Claude to give the agent `payout_total` as a tool: `extra_tools` in `starter.py` returns a list with only `payout_total_tool(store, payout_total)`, from `lab_tools`. The tool's name and description come from `lab_tools`.

> In `starter.py`, import `payout_total_tool` from `lab_tools`. Make `extra_tools` return `[payout_total_tool(store, payout_total)]`. Change nothing else.

Check: read `extra_tools`: it returns `[payout_total_tool(store, payout_total)]`.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, import `dollars` from `claims` and `payout_total_tool` from `lab_tools`. Add a function `payout_total(store, policyholder_id, start, end) -> str` that runs `SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS cents FROM payouts WHERE policyholder_id = ? AND status = 'settled' AND kind != 'deductible_refund' AND paid_at >= ? AND paid_at < ?` with `store.one`, and returns `json.dumps({"policyholder_id": ..., "start": ..., "end": ..., "payouts": <n>, "total": dollars(<cents>)})` with the keys in that order. Make `extra_tools` return `[payout_total_tool(store, payout_total)]`.
```

**Must match exactly:** the query's conditions, the keys in order, and `total` as `dollars(<cents>)`. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run the same command. 5 of 5 pass, with $3,662,080.00. `run_sql` is still there for the questions no procedure covers, limited to 50 rows. Run all 10 requests (`uv run lab agent_optimization starter.py --offline`): 50 of 50 pass, at $28.92 a month.

### Step 6: Part 3, search instead of listing

**Goal:** replace `list_claims` with a search, and test the search before any model sees its results. The agent's job shrinks to writing a good query and reading a short result (lecture slide 11: build search, do not fill the context).

**Look first:** `list_claims` returns the newest 20 of Altyn Cargo's 9,000 claims. The database has a prebuilt keyword index (`claims_fts`, SQLite FTS5) on each claim's cause and notes.

**Predict first.** What does the agent need to answer "how many are open?", and what does a search need to be good at, before any model sees its results?

**a. Filter in the database:** the policyholder, the keywords, the status, and the dates, as one `WHERE` clause.

**Your turn: write the prompt.** Tell Claude to add `search_claims(store, policyholder_id, query, status, filed_from, filed_to, limit) -> str` to `starter.py`, arguments in that order. It filters one policyholder's claims in SQL, adding each filter only when it is given: the keywords through the `claims_fts` index, matched with `fts_query(query)` from `lab_tools`; `status` as a list of statuses; `filed_at >= filed_from`; and `filed_at < filed_to`.

> In `starter.py`, add `fts_query` to the import from `lab_tools`. Add a function `search_claims(store, policyholder_id, query, status, filed_from, filed_to, limit) -> str`. It builds a `WHERE` clause from `policyholder_id = ?`, plus `rowid IN (SELECT rowid FROM claims_fts WHERE claims_fts MATCH ?)` with `fts_query(query)` when there is a query, plus `status IN (...)` when `status` is not empty, plus `filed_at >= ?` and `filed_at < ?` when those are given. Change nothing else.

Check: read the `WHERE` clause: each filter is added only when it is given.

**b. Return what `list_claims` returns:** the same shape, so the model reads a search result the way it read a list.

**Your turn: write the prompt.** Tell Claude to make `search_claims` return what `list_claims` returns: exactly `json.dumps({"total_count": <all matches>, "shown": len(rows), "claims": rows})`, keys in that order, with the same six columns in the same order, newest first, at most `min(limit, 20)` rows.

> In `search_claims`, return, like `list_claims`, `json.dumps({"total_count": <matches in all>, "shown": len(rows), "claims": rows})`, with the same six columns, newest first, at most `min(limit, 20)` rows. Change nothing else.

Check: read the return: `total_count` counts every match, and the rows have the six columns, newest first, at most `min(limit, 20)`.

**c. Swap the tools:** the agent gets `search_claims`, and `list_claims` is dropped.

**Your turn: write the prompt.** Tell Claude to swap the tools in `starter.py`: add `search_claims_tool(store, search_claims)` from `lab_tools` to the list `extra_tools` returns, after `payout_total_tool`, and drop `list_claims` with `DROP_TOOLS = ("list_claims",)`.

> In `starter.py`, add `search_claims_tool` to the import from `lab_tools`. Add `search_claims_tool(store, search_claims)` to the list `extra_tools` returns, and set `DROP_TOOLS = ("list_claims",)`. Change nothing else.

Check: read `extra_tools`: `payout_total_tool` and `search_claims_tool`. `DROP_TOOLS = ("list_claims",)`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, add `fts_query` and `search_claims_tool` to the import from `lab_tools`. Add a function `search_claims(store, policyholder_id, query, status, filed_from, filed_to, limit) -> str`. It builds a `WHERE` clause from `policyholder_id = ?`, plus `rowid IN (SELECT rowid FROM claims_fts WHERE claims_fts MATCH ?)` with `fts_query(query)` when there is a query, plus `status IN (...)` when `status` is not empty, plus `filed_at >= ?` and `filed_at < ?` when those are given. It returns, like `list_claims`, `json.dumps({"total_count": <matches in all>, "shown": len(rows), "claims": rows})`, with the same six columns, newest first, at most `min(limit, 20)` rows. Add `search_claims_tool(store, search_claims)` to the list `extra_tools` returns, and set `DROP_TOOLS = ("list_claims",)`.
```

**Must match exactly:** the six columns, newest first, at most `min(limit, 20)` rows, the keys in order, and `DROP_TOOLS = ("list_claims",)`. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run all 10 requests (`uv run lab agent_optimization starter.py --offline`). Still 50 of 50, at $27.00 a month, and `list_claims` is gone.

**Then: test the search with no model** (slide 11). Run, from this folder:

```bash
uv run python -c "from starter import search_claims; from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import Store; s = Store(); print(search_claims(s, 'PH-90001', '', ['open'], '', '', 3)[:60]); print(search_claims(s, 'PH-20417', 'windshield', [], '', '', 5))"
```

The first search counts Altyn Cargo's open claims: `total_count` 19, whatever the size of the account. The second one misses. Aigerim Sadykova has two glass claims, but their notes say "windscreen", so "windshield" finds nothing, and an agent would tell her she has no such claim.

**Add synonyms:** fix it in the search, not in the model.

**Your turn: write the prompt.** Tell Claude to add synonyms to `search_claims` in `starter.py`: before the query goes to `fts_query`, replace each query word that is a key of the map with its value. For later steps to replay `--offline`, the map must be exactly `SYNONYMS = {"windshield": "windscreen glass", "car": "auto", "flood": "water damage"}`.

> In `starter.py`, add `SYNONYMS = {"windshield": "windscreen glass", "car": "auto", "flood": "water damage"}` above `search_claims`. In `search_claims`, before the query goes to `fts_query`, replace each word of the query that is a key of `SYNONYMS` with its value. Change nothing else.

Check: read `search_claims`: each query word that is a key of `SYNONYMS` is replaced before `fts_query`.

**Must match for later steps:** this check runs with no model, so any synonym map passes it. The map above leaves the recorded runs as they were, so steps 7 to 10 still replay `--offline`; a different map may not. Run the same command again: the second search now finds her 2 glass claims. A word list that only the model reads, in the tool's description, would not change this check. To see what the agent does with your fix, run it live: offline has no recording of it.

### Step 7: Part 5, output tokens and the wait

**Goal:** cut output tokens with less reasoning, then make the wait feel shorter by showing progress (lecture slide 8: output tokens; slide 10: perceived latency vs. actual latency).

**Look first:** your step 6 numbers: 441 output tokens per request, p95 latency 7.6 s, $27.00 a month. `--reasoning low` runs the same code with less reasoning: no edit.

**Predict first.** With less reasoning, which numbers fall: output tokens, latency, cost, pass rate?

Run `uv run lab agent_optimization starter.py --offline --reasoning low`. Output tokens fall from 441 to 353 per request (reasoning from 193 to 110), p95 latency from 7.6 s to 5.8 s, and the bill from $27.00 to $23.40 a month. The pass rate stays at 50 of 50 here. Name a request where you would not lower it.

**Then: show progress.** The response-time target is the first text within 3 s, but p95 time to first text is still 5.8 s: the first text is the finished answer.

**Look first:** read `answer` in `streaming.py`: it calls `agent.invoke` and says only the last message's text. Run `uv run lab agent_optimization streaming.py --offline`. Each answer appears all at once.

**a. Acknowledge at once:** a line on the screen before the agent starts.

**Your turn: write the prompt.** Tell Claude to make `answer` in `streaming.py` put a short line on the screen with `say` before the agent starts, so the policyholder knows the question arrived. The wording is yours.

> In `streaming.py`, in `answer`, first `say("Thanks, I'm checking that for you now.")`. Change nothing else.

Check: read `answer`: its first line is the `say(...)`.

**b. Stream the steps:** read each step of the agent as it happens, in place of waiting for the end.

**Your turn: write the prompt.** Tell Claude to replace `agent.invoke` in `answer` with `agent.stream`, with the same input and `stream_mode="updates"`, and go through each `AIMessage` in each update as it arrives. An update is a dict of node name to data, and some data is `None`: skip it.

> In `answer`, in place of `agent.invoke`, loop over `agent.stream({"messages": [HumanMessage(question)]}, stream_mode="updates")`. Each update is a dict of node name to data. Go through each `AIMessage` in `data["messages"]` (skip data that is `None`). Import `AIMessage`. Change nothing else.

Check: read the loop: `stream_mode="updates"`, data that is `None` skipped, and only `AIMessage`s.

**c. Say what happens:** a status line per tool call, then the answer.

**Your turn: write the prompt.** Tell Claude to say what happens, in that loop: one line per tool call, worded by `status_line(call)` from the plumbing, then the message's text when it calls no tools.

> In that loop, for each `AIMessage`, `say(status_line(call))` for each of its tool calls, and `say(message.text)` if it has no tool calls and has text. Change nothing else.

Check: read the loop: `status_line(call)` per tool call; the text only when there are no tool calls.

**Short of time?** This one prompt does a to c:

```text
In `streaming.py`, change `answer`: first `say("Thanks, I'm checking that for you now.")`. Then loop over `agent.stream({"messages": [HumanMessage(question)]}, stream_mode="updates")`. Each update is a dict of node name to data. For each `AIMessage` in `data["messages"]` (skip data that is `None`), `say(status_line(call))` for each of its tool calls, and `say(message.text)` if it has no tool calls and has text. Import `AIMessage`.
```

**Must match:** nothing in what the model is sent changes here; only what goes on the screen does. If the run ends with `NO RECORDING`, check that `starter.py` is as step 6 left it (`/lab-status`), compare your code with the solution prompt or `solutions/streaming.py`, or drop `--offline` to run it live.

Check: run `uv run lab agent_optimization streaming.py --offline`. A line appears at 0.0 s, then a status line per tool call ("Looking up claim CLM-104530..."), then the answer. The answer is done at the same time as before. Explain why the first number moved and the second did not. Who does not benefit from this: a person in the chat, or a system that calls the agent through an API?

### Step 8: Part 6, ask instead of guessing

**Goal:** the agent asks which claim when a request could mean more than one, and a person approves every payout before it is sent. A clarifying question is the cheapest tool call you have (lecture slide 14: ask instead of guessing).

**Look first:** open `ask.py`. `ASK_RULE` is empty and `approval()` returns `[]`. The agent is the one `starter.py` describes, plus `issue_payout`: it can now send money.

**Predict first.** Nurlan Bekov has three approved claims and writes "Please pay out my claim." Will the agent pick one and pay it?

Run `uv run lab agent_optimization ask.py --offline`. In all three runs the agent asks which claim, with the options. It does not guess, because the handbook already tells it not to. Then the policyholder says "The windscreen one, please." and the agent sends $450.00 at once. No person said yes.

**a. Get a person's yes:** pause before `issue_payout` runs.

**Your turn: write the prompt.** Tell Claude to make `approval()` in `ask.py` pause the agent before `issue_payout` runs, so a person says yes first: LangChain's `HumanInTheLoopMiddleware`, with exactly `interrupt_on={"issue_payout": True}`.

> In `ask.py`, make `approval()` return `[HumanInTheLoopMiddleware(interrupt_on={"issue_payout": True})]`, imported from `langchain.agents.middleware`. Change nothing else.

Check: read `approval()`: one middleware, with `issue_payout` in `interrupt_on`.

**b. Write the rule down:** one line for the system prompt, for requests that could mean more than one claim.

**Your turn: write the prompt.** Tell Claude to set the rule in `ASK_RULE` in `ask.py`. The model reads it in the system prompt, so for `--offline` the text must be exactly: "If a request could mean more than one claim and the tools cannot settle which, do not choose one. Ask once, and list the claims it could mean with their IDs and amounts."

> In `ask.py`, set `ASK_RULE = "If a request could mean more than one claim and the tools cannot settle which, do not choose one. Ask once, and list the claims it could mean with their IDs and amounts."` Change nothing else.

Check: read `ASK_RULE`: that sentence, word for word.

**Short of time?** This one prompt does a and b:

```text
In `ask.py`, make `approval()` return `[HumanInTheLoopMiddleware(interrupt_on={"issue_payout": True})]`, imported from `langchain.agents.middleware`. Set `ASK_RULE = "If a request could mean more than one claim and the tools cannot settle which, do not choose one. Ask once, and list the claims it could mean with their IDs and amounts."`
```

**Must match exactly:** the `ASK_RULE` sentence, word for word. A rule in your own words runs live only. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or see `solutions/ask.py`. `starter.py` must be as step 6 left it.

Check: run `uv run lab agent_optimization ask.py --offline` again. Each run now stops at `APPROVAL NEEDED: issue_payout {...}` until an adjuster approves; the plumbing approves for you. The middleware needs a checkpointer to pause and resume (101, slide 14); the plumbing gives it one. Then run `uv run lab agent_optimization ask.py --offline --check`: the three clear requests are still answered, not asked back. (The check counts any question mark as asking, so a closing "Anything else?" would count too: read the reply.)

### Step 9: Part 7, a small-model tool

**Goal:** a small-model tool that answers one policy question, so the 2,700-token wording never enters the agent's own context (lecture slide 9: small-model tools for narrow jobs).

**Look first:** open `policy_tool.py`. `answer_policy_question` raises `NotImplementedError`. `PolicyAnswer` is the shape of its answer. Here the small model is the same Haiku with no reasoning and at most 400 output tokens. In a two-tier setup it would be a smaller model than the agent's.

**Predict first.** If the agent asks a short tool instead of reading the 2,700-token wording itself, does the agent's input fall?

**a. Ask for the answer's shape:** bind the small model to `PolicyAnswer`, so the request asks for JSON in that shape.

**Your turn: write the prompt.** Tell Claude to start `answer_policy_question` in `policy_tool.py`: in place of the `raise`, ask `small_model` for JSON in the shape of `PolicyAnswer`. For `--offline`, use exactly `small_model.bind(response_format=response_format(PolicyAnswer))`, not `with_structured_output`.

> In `policy_tool.py`, in `answer_policy_question`, in place of the `raise`, bind `small_model` with `response_format=response_format(PolicyAnswer)`. Change nothing else.

Check: read it: `small_model.bind(response_format=response_format(PolicyAnswer))`.

**b. Send the wording, cached, then the question:** one call.

**Your turn: write the prompt.** Tell Claude to make one call to that bound model: a `SystemMessage` with one text block, `POLICY_PROMPT + POLICY_WORDING_TEXT`, marked `"cache_control": {"type": "ephemeral"}`, then the question alone as a `HumanMessage`. Nothing else goes in the call.

> In `answer_policy_question`, call the bound model once with a `SystemMessage` with one text block, `POLICY_PROMPT + POLICY_WORDING_TEXT`, marked `"cache_control": {"type": "ephemeral"}`, then the question as a `HumanMessage`. Change nothing else.

Check: read the call: one `SystemMessage` with one marked text block, then the `HumanMessage`.

**c. Read the answer:** turn the reply's JSON into a `PolicyAnswer`.

**Your turn: write the prompt.** Tell Claude to turn the reply's JSON text into a `PolicyAnswer` and return it.

> In `answer_policy_question`, return `PolicyAnswer.model_validate_json(reply.text)`, where `reply` is the model's reply. Change nothing else.

Check: read the return: `PolicyAnswer.model_validate_json(reply.text)`.

**Short of time?** This one prompt does a to c:

```text
In `policy_tool.py`, write `answer_policy_question`: one call to `small_model`, bound with `response_format=response_format(PolicyAnswer)`. Send a `SystemMessage` with one text block, `POLICY_PROMPT + POLICY_WORDING_TEXT`, marked `"cache_control": {"type": "ephemeral"}`, then the question as a `HumanMessage`. Return `PolicyAnswer.model_validate_json(reply.text)`. Change nothing else.
```

**Must match exactly:** one text block, `POLICY_PROMPT + POLICY_WORDING_TEXT`, with the marker, then the question. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or see `solutions/policy_tool.py`. `starter.py` must be as step 6 left it.

Check: `uv run lab agent_optimization policy_tool.py --offline` gives `policy tool: 15 of 15 runs passed` on its own five labeled questions (questions with known answers). Then run the two policy requests before and after:

```bash
uv run lab agent_optimization starter.py --offline --case burst_pipe --case rental_car
uv run lab agent_optimization policy_tool.py --offline --agent
```

The first is the agent with `get_policy`; the second, with your tool in its place, 3 runs each. `rental_car` falls from 16,873 to 13,053 input tokens per run, but `burst_pipe` rises from 7,521 to 8,131. (The monthly bill printed here is for these two requests only, which read the policy, so it is not comparable with the 10-request bill.) Measure before you keep a change.

### Step 10: Part 8, long sessions

**Goal:** clear old tool results in a long session, and measure what that does to the tokens and to the cache (lecture slides 5 and 7).

**Look first:** open `long_session.py`: `context_edits()` returns `[]`. The plumbing caches the whole history (a second marker on the newest message). Run `uv run lab agent_optimization long_session.py --offline`: 15 turns, 175,557 input tokens, 92% from the cache, $0.0053.

**Predict first.** If old tool results are cleared, will the bill go down?

**Clear old tool results:** one prompt, one change.

**Your turn: write the prompt.** Tell Claude to make `context_edits()` in `long_session.py` clear old tool results: LangChain's `ContextEditingMiddleware` with one `ClearToolUsesEdit`. For `--offline`, use exactly `trigger=3_000` and `keep=1`, and leave its other settings at their defaults.

> In `long_session.py`, make `context_edits()` return `[ContextEditingMiddleware(edits=[ClearToolUsesEdit(trigger=3_000, keep=1)])]`, imported from `langchain.agents.middleware`. Change nothing else.

Check: read `context_edits()`: `trigger=3_000`, `keep=1`.

**Must match exactly:** `trigger=3_000` and `keep=1`. If the run ends with `NO RECORDING`, compare your code with the prompt above, drop `--offline` to run it live, or see `solutions/long_session.py`. `starter.py` must be as step 6 left it.

Check: run it again: 140,643 input tokens, but 77% cached and **$0.0085**. The marks `<- cache read fell back` show each call after a clear: the history before it changed, so only the system prompt still matched the cache. Fewer tokens, a bigger bill. The last answer still passes its check; its wording can differ from the first run's, as any two runs do. Explain the tension from slide 7, and what "edit the history in large, rare batches" would change.

## Open challenge (no solution)

**Goal:** get the core under $20 a month without lowering the pass rate, using only what the lecture covered. For example: cache the history as well as the system prompt, set the reasoning effort per request type, or tighten the answer format. Each change must be measured over all 50 runs, live, with its row in your table. Keep the plumbing's ceiling in place.
