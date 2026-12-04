# Agent Flows: lab

Kestrel Mobile is a mobile and home internet provider. Its support product answers customers about bills, outages, and plan changes. Right now every request goes through one agent loop on the large model, even "how much is my bill?". In this lab you build other shapes for the same product and measure each one on the same 15 requests: model calls, tokens, cost, seconds, and pass or fail.

**Prerequisite:** Agent Anatomy 101 (the loop, steps, the per-step token bill, the ceiling).

You work with Claude Code. Before each part, write down your prediction first, then run it. [How a step works](#how-a-step-works) explains the shape of each step.

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/agent_flows
   ```

4. Check that the plumbing works. This replays Part 1, the baseline, which is recorded for you:

   ```bash
   uv run lab agent_flows starter.py --offline --flow loop
   ```

   You should see a table of 15 requests, all on the `loop` branch, and the pass rate, model calls, tokens, cost, and seconds for each level.

**Meet the application first (2 minutes).** In a second terminal, start the lesson site with `uv run lab-site` (from any folder in the repository; it keeps running until you press Ctrl+C). Then open <http://127.0.0.1:8602/try.html?lab=agent_flows>. It draws each flow in your `starter.py` as a diagram and runs the one you pick, live on your key (about $0.01 a request through the loop, less through a code path). Only `loop` runs before you start; the other flows show which step writes them. Send one of the lab's 15 requests through `loop` and look at its path and its bill. Keep the page open while you work: each time you save `starter.py` or `prompts.py`, the diagram redraws, and each run lights the path it took.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, after **Your turn: write the prompt**, such as "tell Claude to write `classify` in `starter.py`". Write your own prompt for Claude Code from it, then read the code it wrote against the check under it: the check is about reading the code, not running it. Stuck? The quoted prompt under the task is one that works: compare it with yours.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each. A step with one small change has one task.
- **Short of time?** The solution prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in a step of `starter.py` with no Claude Code. Stretch Parts 5 and 6 are written in `extended.py`, and their solution is in `solutions/extended.py`.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`.

## How the lab runs

- **The harness** (new here, in two lines): `data/requests.jsonl` holds 15 support requests, each labeled easy, medium, or hard, and each with a check: what the reply must say, and what the run must change in the account (a refund, a credit, a plan change) or must not change. The harness runs every request 3 times through a flow, grades each run, and prints model calls, tokens, cost, seconds, and pass or fail.
- **Two models.** `large` is `anthropic/claude-sonnet-5.5` (`MODEL_ID`), for the agent loop. `small` is `anthropic/claude-haiku-5.5` (`SMALL_MODEL_ID`), for the router and the cheap tiers. The small model costs $0.10 per million input tokens and $0.50 per million output tokens; the large one costs $2.00 and $10.00: 20 times as much.
- **Structured output** (new here): `small.with_structured_output(Route, method="json_schema")` makes the model reply with JSON that fits the Pydantic class `Route`, and returns a `Route` object, not text. 101 only previewed this.
- **`--offline`** replays recorded live runs. Your own code runs for real; only the models' replies are replayed, and there is no network call and no key. A recording only covers the shipped code paths: if you change a prompt, a schema, a field description, or a tool, offline stops with `No recorded reply for this request`. Drop `--offline` to run it live. A full live run of the baseline (15 requests, 3 runs each) costs about $0.50; the router about $0.37.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.93 when measured on 2026-11-29, after the steps were split into sub-steps (about $0.28 for the core).
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`), across both models. It protects the shared keys, so don't raise it.
- **`--only m4 h1`** runs only those requests. `--runs 1` runs each request once.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first, so nothing is lost. If Claude Code runs from the repository root, add `--lab agent_flows_v2` to any of the four, e.g. `/lab-status --lab agent_flows_v2`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file. `build_loop` (the baseline, finished), the `Route` schema, and the TODOs for Parts 2 to 4 |
| `extended.py` | Stretch Parts 5 and 6: flows built from more than one loop |
| `prompts.py` | Every prompt, schema, and message the models read (`ROUTER_PROMPT`, `Rewrite`, `Plan`, `CaseFile`, ...). Read them; changing one stops `--offline` |
| `_plumbing.py` | The models, the harness, the graders, the command line. No need to edit it |
| `lab_tools.py` | The eight tools: `get_account`, `get_bill`, `refund_charge`, `check_outage`, `apply_outage_credit`, `list_plans`, `change_plan`, `lookup_policy` |
| `telecom.py`, `data/support.db` | Kestrel Mobile's 246 accounts, their bills, outages, plans, and policies. "Today" is Friday 2026-11-20 |
| `data/requests.jsonl` | The 15 requests and their checks |
| `recordings/`, `results/` | The recorded live runs that `--offline` replays, and what each one measured |
| `traces/` | One file per run you make, every model call and tool call in order (not shipped; written as you run) |
| `checkpoints/`, `solutions/extended.py` | The start of every step, for `/lab-forward`, and the Parts 5 and 6 solution |

Facts the requests rely on: the billing cycle is November 2026, due 2026-12-05. Account 30117 was charged its $25.00 monthly fee twice. Almaty-West had a 5.5-hour outage on Tuesday evening (it earns a $5.00 credit) and a 1.5-hour one on Thursday (it earns none). Astana-North has had an outage since 06:40 today, expected back at 14:00: no credit until it ends. Plan changes take effect on 2026-12-01.

## Core (25 minutes): Part 2, router into code

**What Part 1 measured** (recorded, in `results/loop.json`): every request went through the loop on the large model. Look at the easy rows of the baseline you ran above: 2.0 model calls, 2,871 tokens, and $0.0069 per request, to answer "how much is my bill?".

A **router** is one small-model call that classifies the request; then plain code does the work. The model is used only for the part code is bad at: reading messy input. Here the router picks one of four intents (`outage_status`, `bill_amount`, `plan_change`, `other`) and copies the account number. Two intents get a code path. Everything else (the fallback) goes to the baseline loop.

**Predict first.** Steps 1 to 3 each make one change: the router call (step 1), the code paths and the graph (step 2), and a fix for a misrouted request (step 3). Today the easy requests go through the loop: 2.0 model calls, 2,871 tokens, and $0.0069 each. For the easy requests, write down how many model calls, how many tokens, and what cost per request the router will take, against the baseline's numbers. Step 1's run shows only the routes; step 2's run shows the cost.

### Step 1: the router call

**Goal:** write the router call (lecture slide 6: one small model call classifies the request, then ordinary code does the work). The model is used only for the part code is bad at: reading messy input.

**Look first:** read `INTENTS` and `Route` in `starter.py`: this text is all the router model knows about the intents. `classify`, below them, is still a stub.

**Predict first:** the prediction above, for Part 2.

**Your turn: write the prompt.** Tell Claude to write `classify` in `starter.py`: one call to the small model that returns a `Route`. For `--offline` to replay, use structured output with `Route` and `method="json_schema"`, and send exactly two messages: `SystemMessage(ROUTER_PROMPT)`, then the question as a `HumanMessage`.

> In `starter.py`, write `classify(small, question)`. Make `router = small.with_structured_output(Route, method="json_schema")` and return `router.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(question)])`. Change nothing else.

Check: read `classify`: `Route` with `method="json_schema"`, then one call with `ROUTER_PROMPT` and the question.

**Must match exactly:** `Route`, `method="json_schema"`, and the two messages in that order: `SystemMessage(ROUTER_PROMPT)`, then `HumanMessage(question)`. `--offline` replays only a model request that matches the recording. If the run stops with `No recorded reply for this request`, compare your code with the quoted prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_flows starter.py --offline --routes`. Each request shows its intent and account number on each of its 3 runs. Find the request with no account number: what did the router do with it?

### Step 2: the code paths and the graph

**Goal:** answer two intents with plain code and send everything else to the baseline loop (lecture slide 6: one small model call classifies the request, then ordinary code does the work).

**Look first:** in `starter.py`, read the three stubs `outage_status_reply`, `bill_amount_reply`, and `build_router`, and `SupportState` above them: it carries the messages and the `route` your router picks.

**Predict first.** Look at what you wrote down before step 1. The recorded loop takes 2.0 model calls, 2,871 tokens, $0.0069, and 2.45 seconds per easy request.

**a. Answer an outage question from the database:** no model call.

**Your turn: write the prompt.** Tell Claude to write `outage_status_reply` in `starter.py`: look up the account, then the active outage in the account's region, with no model call. The request checks read the replies, so they must be exactly `I can't find account {account_id}. Please check the number.`, `There is no outage in {region} right now.`, and `Yes: there is an outage in {region} since {started_at} ({cause}). We expect service back by {restore_eta}.`, with the account's region and the outage's fields in the braces.

> In `starter.py`, write `outage_status_reply(store, account_id)`: `account = store.account(account_id)`; if it is None, return `f"I can't find account {account_id}. Please check the number."`. Then `outage = store.active_outage(account["region"])`. If it is None, return `f"There is no outage in {account['region']} right now."`. Otherwise return `f"Yes: there is an outage in {account['region']} since {outage['started_at']} ({outage['cause']}). We expect service back by {outage['restore_eta']}."` Change nothing else.

Check: read `outage_status_reply`: three replies, for no account, no outage, and an outage, and no model call.

**b. Answer a bill question from the database:** no model call.

**Your turn: write the prompt.** Tell Claude to write `bill_amount_reply` in `starter.py`, again with no model call: the same not-found reply as `outage_status_reply`, otherwise the bill. That reply must be exactly `Your bill for November 2026 is {amount}, due {DUE_DATE}.`, with the amount from `store.bill_cents` written by `dollars`.

> In `starter.py`, write `bill_amount_reply(store, account_id)`: the same not-found reply as `outage_status_reply` if `store.account(account_id)` is None; otherwise `f"Your bill for November 2026 is {dollars(store.bill_cents(account_id))}, due {DUE_DATE}."` Change nothing else.

Check: read `bill_amount_reply`: the not-found reply, then the bill with `dollars(...)` and `DUE_DATE`.

**c. The graph's nodes:** the router, the two code paths, and the fallback.

**Your turn: write the prompt.** Tell Claude to start `build_router` in `starter.py`: a LangGraph `StateGraph(SupportState)` with four nodes. `route` stores `classify` of the last message's text under `route`. `outage_status` and `bill_amount` answer with your two reply functions, as an `AIMessage`. `fallback` is the graph `fallback(small, large, tools, store)` builds, added as it is, so the loop gets each request as the recorded loop did.

> In `starter.py`, write `build_router(small, large, tools, store, fallback=build_loop)`: a LangGraph `StateGraph(SupportState)`. Node `route` sets `{"route": classify(small, state["messages"][-1].text)}`. Nodes `outage_status` and `bill_amount` each return `{"messages": [AIMessage(...)]}` with the matching reply for `state["route"].account_id`. Node `fallback` is `fallback(small, large, tools, store)`. Change nothing else.

Check: read `build_router`: four nodes, `route`, `outage_status`, `bill_amount`, and `fallback`.

**d. Pick the branch, and join the nodes:** a request goes to a code path only with a known intent and an account number.

**Your turn: write the prompt.** Tell Claude to join the nodes in `build_router` and compile the graph: `START` to `route`, then a conditional edge that picks the branch, and each of the other three nodes to `END`. A request takes a code path only when its intent is `outage_status` or `bill_amount` and it has an account number; everything else goes to `fallback`.

> In `build_router`, add `START -> route`, then `add_conditional_edges("route", pick_branch, ["outage_status", "bill_amount", "fallback"])`, where `pick_branch` returns the intent if it is `outage_status` or `bill_amount` and `account_id` is not None, and `"fallback"` otherwise. Each of the three nodes goes to `END`. Return `graph.compile()`. Change nothing else.

Check: read the edges: `START` to `route`, the conditional edge with the three branch names, and each of `outage_status`, `bill_amount`, and `fallback` to `END`. `pick_branch` sends a request with no account number to `"fallback"`.

**Short of time?** This one prompt does a to d:

```text
In `starter.py`, write three functions. Change nothing else.

1. `outage_status_reply(store, account_id)`: `account = store.account(account_id)`; if it is None, return `f"I can't find account {account_id}. Please check the number."`. Then `outage = store.active_outage(account["region"])`. If it is None, return `f"There is no outage in {account['region']} right now."`. Otherwise return `f"Yes: there is an outage in {account['region']} since {outage['started_at']} ({outage['cause']}). We expect service back by {outage['restore_eta']}."`
2. `bill_amount_reply(store, account_id)`: the same not-found reply if `store.account(account_id)` is None; otherwise `f"Your bill for November 2026 is {dollars(store.bill_cents(account_id))}, due {DUE_DATE}."`
3. `build_router(small, large, tools, store, fallback=build_loop)`: a LangGraph `StateGraph(SupportState)`. Node `route` sets `{"route": classify(small, state["messages"][-1].text)}`. Nodes `outage_status` and `bill_amount` each return `{"messages": [AIMessage(...)]}` with the matching reply for `state["route"].account_id`. Node `fallback` is `fallback(small, large, tools, store)`. Add `START -> route`, then `add_conditional_edges("route", pick_branch, ["outage_status", "bill_amount", "fallback"])`, where `pick_branch` returns the intent if it is `outage_status` or `bill_amount` and `account_id` is not None, and `"fallback"` otherwise. Each of the three nodes goes to `END`. Return `graph.compile()`.
```

**Must match exactly:** the router call from step 1, and the `fallback` node added as the graph `fallback(...)` builds, so the loop gets each request as the recorded loop did. The reply texts in the two code paths are not replayed, but each request's check reads them: copy them as written. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_flows starter.py --offline`. Compare the easy rows of `this run` with `recorded loop`: model calls, tokens, cost, and seconds. Was your prediction close? Then look at the medium and hard rows: they pay for the router call plus the loop. The `By branch` table shows the same runs grouped by the path they took; your `fallback` node shows as `loop` there, since the fallback is the loop.

### Step 3: find a misrouted request, and fix it

**Goal:** find the request the router sends the wrong way, and fix the intent text the router reads (lecture slide 7: a wrong route is a silent failure: nothing crashes). Log the route and measure misroutes.

**Look first:** look at the table from step 2. One request fails on every run, and its branch column says which way it went. Read the failed run's reason under `Failed runs`. Then read `INTENTS` in `starter.py` again.

**Predict first:** now 93% of the router's runs pass (42 of 45), and one request fails on all 3 runs. Which words in `INTENTS` sent it there?

**Your turn: write the prompt.** Tell Claude to replace the whole `INTENTS` assignment in `starter.py` with the Python block below. The router model reads this text, so for `--offline` it must be the block word for word.

> In `starter.py`, replace the whole `INTENTS = (...)` assignment with exactly this block, and change nothing else:

```python
INTENTS = (
    "outage_status: the customer only asks whether the network is down, or when "
    "service will be back. bill_amount: the customer only asks how much they owe, or when it "
    "is due. plan_change: the customer only wants to change their plan. other: anything "
    "else, including refunds, credits, questions about why a charge or a bill changed, and "
    "requests with more than one part."
)
```

Check: read `INTENTS`: the block above, word for word, and nothing else changed.

**Must match exactly:** the `INTENTS` text, word for word: the router model reads it in the `Route` schema, so any other wording is a request the recording doesn't have. If the run stops with `No recorded reply for this request`, compare `INTENTS` with the block above, or run `/lab-forward`.

Check: run `uv run lab agent_flows starter.py --offline` again. The request now goes to `loop` and passes, and the easy requests still take the code paths. Any other wording runs live only: try your own with `--only <id>` and no `--offline`.

### What you hand in

The core rows of the lecture's comparison table (slide 12), with your measured numbers: the mean per request, read from the rows named below. The stretch rows are optional.

| Flow | Who picks the path | Model calls per request | Tokens | Cost per request | Seconds | Pass rate | When would you ship it? (one sentence) |
|---|---|---|---|---|---|---|---|
| One call | nobody | | | | | | |
| Router into code | code, after one classification | | | | | | |
| Router into prompts or agents | code, after one classification | | | | | | |
| Escalation cascade (stretch, Part 3) | code, after a check on each tier | | | | | | |
| Required chain (stretch, Part 4) | code | | | | | | |
| Parallel calls | code | | | | | | |
| Single loop | model, one step at a time | | | | | | |

Where each row's numbers are, after step 3 (each run prints a `By branch` table and an `all` row):

- **One call:** the router call alone. The code paths add no model call, so it is the `outage_status` row of `By branch`. Leave the pass rate blank: the checks grade the whole reply, not the classification.
- **Router into code:** the easy `this run` row of your router: the same runs as the `outage_status` and `bill_amount` rows of `By branch`, together.
- **Router into prompts or agents:** the `loop` row of `By branch`: the router call plus the loop it picks.
- **Escalation cascade:** the `this run` `all` row of `--flow cascade`: every request, code paths included. (The `measured` cost on the `Cascade:` line covers only the runs that reached the cascade.)
- **Required chain:** the `this run` `all` row of `--flow chain`.
- **Parallel calls:** no part of this lab builds it, and the chain's steps depend on each other. Estimate it for two independent small-model calls on one request, for example the router call and a sentiment call: the tokens and cost of both (twice the `One call` row), and the seconds of one, the slower.
- **Single loop:** the `recorded loop` `all` row.

## Stretch

Do these in order. Each one's solution is the start of the next step (`/lab-forward`); Parts 5 and 6 are in `solutions/extended.py`.

### Step 4: Part 3, the escalation cascade (short)

**Goal:** write the cascade's check, in plain code (lecture slide 8: try the cheapest path first, check the result, and move up a tier only when the check fails). A **cascade** tries the cheapest path first, checks the result, and moves up a tier only when the check fails. A router predicts how hard a request is before the work; a cascade finds out after.

**Look first:** in `starter.py`, read `build_escalation` (given). In `--flow cascade`, the router's fallback is the cascade: the small model tries first with the same tools, `check_draft` runs, and on a failure the request goes to the baseline loop. Then read `GIVE_UP` and `RECORD_VALUE` above `check_draft`.

**Predict first:** in step 3's `By branch` table, 30 runs took the `loop` branch: those are the runs that reach the cascade. Expected cost per request is `cost_small + p_escalate * cost_large`, and the cascade saves money only while `p_escalate < 1 - cost_small / cost_large`: 95% here. What share of the requests that reach the cascade will escalate?

**a. No tool, or it gave up:** a draft that called no tool, or says it could not help, fails.

**Your turn: write the prompt.** Tell Claude to write `check_draft` in `starter.py`: it returns a list of reasons the small model's draft fails. Add a reason when no message in the draft is a tool result (`m.type == "tool"`), and one when the reply (the last message's text, in lower case) contains any entry of `GIVE_UP`. The reason texts are yours.

> In `starter.py`, write `check_draft(draft)`. `draft` is the small model's messages. Collect `tool_results = [str(m.content) for m in draft if m.type == "tool"]` and `reply = draft[-1].text`. Return a list of reasons: `"no tool was called"` if there are no tool results; `"the draft says it could not help"` if any of `GIVE_UP` is in `reply.lower()`. Change nothing else.

Check: read `check_draft`: `tool_results` and `reply`, then two reasons, each added only when its test holds, and the list returned.

**b. It cites a real record:** a value in the reply must come from a tool result.

**Your turn: write the prompt.** Tell Claude to add the record test to `check_draft`: find every `RECORD_VALUE` match in the reply as written (not lower-cased). Add a reason when it finds none, or, when it finds some, when not one of them appears in any tool result's text (`str(m.content)`). An empty list means the draft passes.

> In `check_draft`, before the return, add `values = RECORD_VALUE.findall(reply)`: `"the draft cites no record"` if it is empty, or `"the draft cites a value no tool returned"` if none of the values appears in any tool result. Return the list (empty means the draft passes). Change nothing else.

Check: read the new part: `RECORD_VALUE.findall(reply)`, then at most one of the two reasons. An empty list means the draft passes.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, write `check_draft(draft)`. `draft` is the small model's messages. Collect `tool_results = [str(m.content) for m in draft if m.type == "tool"]` and `reply = draft[-1].text`. Return a list of reasons: `"no tool was called"` if there are no tool results; `"the draft says it could not help"` if any of `GIVE_UP` is in `reply.lower()`; then `values = RECORD_VALUE.findall(reply)`: `"the draft cites no record"` if it is empty, or `"the draft cites a value no tool returned"` if none of the values appears in any tool result. Return the list (empty means the draft passes).
```

**Must match exactly:** the four tests, with `GIVE_UP` and `RECORD_VALUE` as given. The check decides which drafts escalate, so a different check gives a different `p_escalate` and cost from the ones here. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_flows starter.py --offline --flow cascade`. Read the `Cascade:` lines: `p_escalate`, the formula's cost against the measured cost, and the loop's cost. Then pick one request the check passed that it should not have: they are listed after `answered by the small model and failed the request's own check`, each with the reason it failed and the reply the customer got. Read the reply. Why did your check pass it? (The check here is code, not another call to the same small model.)

### Step 5: Part 4, a required chain before the loop

**Goal:** put a required chain in front of the loop (lecture slide 9: when the steps are always the same, write them as a fixed sequence). A **required chain** is a fixed sequence of steps that always runs. Here: (1) the small model rewrites the request and lists the policy topics it needs (`Rewrite`), (2) plain code retrieves those policies, (3) the loop starts with the policies already in its system prompt (`CHAIN_PROMPT`).

**Look first:** in `prompts.py`, read `Rewrite`, `REWRITE_PROMPT`, and `CHAIN_PROMPT`; then `policy_text` in `lab_tools.py`. `build_chain` in `starter.py` is still a stub.

**Predict first:** the recorded loop takes 2.0, 2.3, and 3.0 steps (model calls) for the easy, medium, and hard requests, and an easy request takes 2.45 seconds. Will the loop take fewer steps when it starts with the policies? What do the easy requests pay for the chain?

**a. Keep what the chain finds:** the rewrite and the policies, in the graph's state.

**Your turn: write the prompt.** Tell Claude to add a state class `ChainState` above `build_chain` in `starter.py`. It extends `MessagesState`, with a field `rewrite` (a `Rewrite`, or None) and a field `policies` (a string).

> In `starter.py`, above `build_chain`, add `class ChainState(MessagesState)` with fields `rewrite: Rewrite | None` and `policies: str`. Change nothing else.

Check: read `ChainState`: it extends `MessagesState`, with the fields `rewrite` and `policies`.

**b. Rewrite, then retrieve:** one small-model call, then plain code.

**Your turn: write the prompt.** Tell Claude to start `build_chain` in `starter.py`: a graph on `ChainState` with two nodes. `rewrite` is one small-model call with structured output (`Rewrite`, `method="json_schema"`) and exactly two messages, `SystemMessage(REWRITE_PROMPT)` then the last message's text as a `HumanMessage`. `retrieve` is plain code: `policy_text(store, topic)` for each of the rewrite's `topics`, in order, joined with `"\n"`, or exactly "No policy applies." when that is empty.

> In `starter.py`, write `build_chain` as a `StateGraph(ChainState)`, starting with two nodes. `rewrite`: `small.with_structured_output(Rewrite, method="json_schema").invoke([SystemMessage(REWRITE_PROMPT), HumanMessage(question)])`, where `question = state["messages"][-1].text`, stored as `{"rewrite": ...}`. `retrieve`: `"\n".join(policy_text(store, topic) for topic in state["rewrite"].topics)`, or `"No policy applies."` if that is empty, stored as `{"policies": ...}`. Change nothing else.

Check: read the two nodes: `rewrite` stores a `Rewrite`; `retrieve` stores the policies joined by newlines, or `"No policy applies."`.

**c. Then the loop, with the policies:** and the three nodes in a row.

**Your turn: write the prompt.** Tell Claude to add the third node, `loop`, to `build_chain`, and put the three nodes in a row from `START` to `END`. `loop` is `create_agent` on the large model with all the tools, and its system prompt must be exactly `CHAIN_PROMPT + state["policies"]`. Send it only the customer's question (the last message's text, not the rewrite's `query`), as one `HumanMessage`, and return only the messages the loop added.

> In `build_chain`, add the third node. `loop`: `create_agent(large, tools, system_prompt=CHAIN_PROMPT + state["policies"])`, invoked with `{"messages": [HumanMessage(question)]}`; return `{"messages": result["messages"][1:]}`. Put the three nodes in a row from `START` to `END`, and return `graph.compile()`. Change nothing else.

Check: read the edges: `START`, `rewrite`, `retrieve`, `loop`, `END`, in that order. The loop's system prompt is `CHAIN_PROMPT + state["policies"]`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, above `build_chain`, add `class ChainState(MessagesState)` with fields `rewrite: Rewrite | None` and `policies: str`. Write `build_chain`: a `StateGraph(ChainState)` with three nodes in a row from `START` to `END`. `rewrite`: `small.with_structured_output(Rewrite, method="json_schema").invoke([SystemMessage(REWRITE_PROMPT), HumanMessage(question)])`, where `question = state["messages"][-1].text`, stored as `{"rewrite": ...}`. `retrieve`: `"\n".join(policy_text(store, topic) for topic in state["rewrite"].topics)`, or `"No policy applies."` if that is empty, stored as `{"policies": ...}`. `loop`: `create_agent(large, tools, system_prompt=CHAIN_PROMPT + state["policies"])`, invoked with `{"messages": [HumanMessage(question)]}`; return `{"messages": result["messages"][1:]}`.
```

**Must match exactly:** `Rewrite` with `method="json_schema"` and the two messages `SystemMessage(REWRITE_PROMPT)`, `HumanMessage(question)`; the policies joined by `"\n"`, or `"No policy applies."`; the loop's system prompt `CHAIN_PROMPT + state["policies"]`, and only the question as its message. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_flows starter.py --offline --flow chain`. Read the last table: loop steps, tool calls, and seconds per level, with and without the chain. Compare with your prediction, and look at both the steps and the tool calls. Note the seconds the easy requests added for a step they did not need.

### Step 6: Parts 5 and 6, flows built from more than one loop (in `extended.py`)

**Goal:** build flows from more than one loop, in `extended.py`. These go with the 60-minute lecture's extended slides (E1 to E7). Each runs the four hard requests and compares them with the recorded loop. The solutions are in `solutions/extended.py`; `/lab-forward` does not fill in `extended.py`.

**Part 5: nest a loop.** Move the billing tools into a subagent exposed as one tool: the parent sees only its short answer (lecture slide E3: the outer agent calls a tool; inside that tool is another full agent loop with its own context, prompt, and tools).

**Look first:** in `extended.py`, read `pick`, `BILLING_TOOLS`, and the two stubs `billing_tool` and `build_nested`.

**Predict first:** on the hard requests, the recorded loop uses 6,657 tokens per request, and the parent's last call reads 2,514 input tokens. Will the parent's context shrink? Will the total tokens go up or down?

**a. The billing subagent, as one tool:** its own loop, prompt, and tools.

**Your turn: write the prompt.** Tell Claude to write `billing_tool` in `extended.py`: a subagent on the large model with the system prompt `BILLING_PROMPT` and the tools `BILLING_TOOLS` then `lookup_policy`, in that order, wrapped as one tool. The tool must be named `investigate_billing`, take one string argument `question` with no description of its own, and have the description `INVESTIGATE_BILLING_DOC`. It sends the subagent only the question and returns only the subagent's last message's text.

> In `extended.py`, write `billing_tool(large, tools)`: `create_agent(large, pick(tools, (*BILLING_TOOLS, "lookup_policy")), system_prompt=BILLING_PROMPT)`, and a function `investigate_billing(question: str) -> str` that invokes it with `{"messages": [HumanMessage(question)]}` and returns the last message's `.text`; return `StructuredTool.from_function(investigate_billing, description=INVESTIGATE_BILLING_DOC)`. Change nothing else.

Check: read `billing_tool`: a subagent with the billing tools and `lookup_policy`, and a tool `investigate_billing` that returns only its last message's text.

**b. The parent, without the billing tools:** it calls the subagent instead.

**Your turn: write the prompt.** Tell Claude to write `build_nested` in `extended.py`: the baseline loop (the large model, `SYSTEM_PROMPT`, and the `checkpointer`), but its tools are all the tools except `BILLING_TOOLS`, in their order, with the tool from `billing_tool` last.

> In `extended.py`, write `build_nested`: the tools without `BILLING_TOOLS`, plus `billing_tool(large, tools)`, in `create_agent(large, parent_tools, system_prompt=SYSTEM_PROMPT, checkpointer=checkpointer)`. Change nothing else.

Check: read `build_nested`: no billing tool in `parent_tools`, and `investigate_billing` last.

**Short of time?** This one prompt does a and b:

```text
In `extended.py`, write `billing_tool(large, tools)`: `create_agent(large, pick(tools, (*BILLING_TOOLS, "lookup_policy")), system_prompt=BILLING_PROMPT)`, and a function `investigate_billing(question: str) -> str` that invokes it with `{"messages": [HumanMessage(question)]}` and returns the last message's `.text`; return `StructuredTool.from_function(investigate_billing, description=INVESTIGATE_BILLING_DOC)`. Then write `build_nested`: the tools without `BILLING_TOOLS`, plus `billing_tool(large, tools)`, in `create_agent(large, parent_tools, system_prompt=SYSTEM_PROMPT, checkpointer=checkpointer)`.
```

**Must match exactly:** `BILLING_PROMPT`, `INVESTIGATE_BILLING_DOC`, the tool's name `investigate_billing` and its one argument `question`, and the parent's tools in that order: the others first, then the billing tool. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt or `solutions/extended.py`, or drop `--offline` to run it live.

Check: `uv run lab agent_flows extended.py --offline --flow nested`. Compare `tokens` and `last context` (the input tokens of the parent's last call) with the recorded loop, request by request.

**Part 6: pick one.** The state classes (`PlanState`, `HandoffState`, `StagesState`), the helpers (`pick`, `run_step`, `is_surprising`), and every message the models read (`plan_messages`, `replan_messages`, `reply_messages`, `TRANSFERRED`, `case_file_message`) are given, so the recordings replay. Each option's solution is in `solutions/extended.py`.

**Look first:** in `extended.py`, read the stubs and the given pieces for your option.

**Predict first:** on the hard requests, the recorded loop takes 3.0 model calls and 6,657 tokens per request. For your option, will it use more or fewer model calls than the loop on the hard requests? Where could it go wrong?

#### A. Plan, then execute (`--flow plan`)

Lecture slide E1: separate deciding from doing. The large model writes a typed `Plan` once; plain code runs each step; the planner runs again on a surprise or an incomplete plan; the small model writes the reply.

**a. Plan once:** the large model writes the whole plan.

**Your turn: write the prompt.** Tell Claude to start `build_plan` in `extended.py`: a planner (the large model with structured output, `Plan` and `method="json_schema"`), a dict from each tool's name to the tool, and a `StateGraph(PlanState)` with its first node, `plan`. `plan` sends the planner exactly `plan_messages(question)`, with the last message's text as the question, and starts with no steps done and 0 replans.

> In `extended.py`, in `build_plan`, make `planner = large.with_structured_output(Plan, method="json_schema")` and `tools_by_name = {t.name: t for t in tools}`, then start a `StateGraph(PlanState)` with its first node. `plan`: `question = state["messages"][-1].text`; return `{"plan": planner.invoke(plan_messages(question)), "done": [], "replans": 0}`. Change nothing else.

Check: read `build_plan`: `planner`, `tools_by_name`, and the `plan` node.

**b. Run the plan in code:** stop at the first surprise.

**Your turn: write the prompt.** Tell Claude to add the node `execute` to `build_plan`: plain code, no model call. Keep the steps already done, then run each step of the plan in order with `run_step` and add each result to the done list. Stop at the first result `is_surprising` flags (keep that result) and mark a surprise; after a full run, it is a surprise only when the plan is not `complete`.

> In `build_plan`, add the node `execute`: copy `state["done"]`; for each step of `state["plan"].steps`, append `run_step(step, tools_by_name)`, and if `is_surprising(...)` is true for it, return `{"done": done, "surprise": True}` at once; after the loop return `{"done": done, "surprise": not state["plan"].complete}`. Change nothing else.

Check: read `execute`: it returns as soon as a step is surprising, and no model is called.

**c. Plan again on a surprise, then reply:** and the edges.

**Your turn: write the prompt.** Tell Claude to add the nodes `replan` and `reply` to `build_plan`, and the edges. Both take the question from the first message. `replan` sends the planner exactly `replan_messages(question, done)` and counts one more replan; `reply` sends the small model exactly `reply_messages(question, done)` and adds its answer to the messages. Edges: `START`, `plan`, `execute`; then `replan` on a surprise while there are fewer than `MAX_REPLANS` replans, otherwise `reply`; `replan` goes back to `execute`, and `reply` to `END`.

> In `build_plan`, add two nodes. `replan`: `question = state["messages"][0].text`; return `{"plan": planner.invoke(replan_messages(question, state["done"])), "replans": state["replans"] + 1}`. `reply`: return `{"messages": [small.invoke(reply_messages(state["messages"][0].text, state["done"]))]}`. Edges: `START -> plan -> execute`; from `execute`, a conditional edge to `"replan"` if `state["surprise"]` and `state["replans"] < MAX_REPLANS`, else to `"reply"`; `replan -> execute`; `reply -> END`. Return `graph.compile()`. Change nothing else.

Check: read the edges: `execute` goes to `replan` or `reply`, `replan` goes back to `execute`, and `reply` to `END`.

**Short of time?** This one prompt does a to c:

```text
In `extended.py`, write `build_plan`: `planner = large.with_structured_output(Plan, method="json_schema")` and `tools_by_name = {t.name: t for t in tools}`, then a `StateGraph(PlanState)` with four nodes. `plan`: `question = state["messages"][-1].text`; return `{"plan": planner.invoke(plan_messages(question)), "done": [], "replans": 0}`. `execute`: copy `state["done"]`; for each step of `state["plan"].steps`, append `run_step(step, tools_by_name)`, and if `is_surprising(...)` is true for it, return `{"done": done, "surprise": True}` at once; after the loop return `{"done": done, "surprise": not state["plan"].complete}`. `replan`: `question = state["messages"][0].text`; return `{"plan": planner.invoke(replan_messages(question, state["done"])), "replans": state["replans"] + 1}`. `reply`: return `{"messages": [small.invoke(reply_messages(state["messages"][0].text, state["done"]))]}`. Edges: `START -> plan -> execute`; from `execute`, a conditional edge to `"replan"` if `state["surprise"]` and `state["replans"] < MAX_REPLANS`, else to `"reply"`; `replan -> execute`; `reply -> END`. Return `graph.compile()`.
```

**Must match exactly:** `Plan` with `method="json_schema"`; `plan_messages`, `replan_messages`, and `reply_messages`, given the question from the message named here (the last for `plan`, the first for `replan` and `reply`); and `MAX_REPLANS`.

Check: `uv run lab agent_flows extended.py --offline --flow plan`. Compare model calls and tokens with the loop, and read the last line: the runs where the plan went stale and the planner ran again. Why did it go stale? Open one of those runs' trace, for example `traces/plan/h1-0.jsonl`: each line is a model call or a tool call, in order, so you can see which steps ran before the planner was called again.

#### B. Handoff (`--chat`)

Lecture slide E4: one agent passes control to another, and the receiving agent answers the user directly. A `transfer_to_billing` tool sets `active`; middleware switches the prompt and tools; the checkpointer keeps it across turns.

**a. The transfer tool:** it records who is active now.

**Your turn: write the prompt.** Tell Claude to write the tool `transfer_to_billing` inside `build_handoff` in `extended.py`. It takes no argument from the model (only the `ToolRuntime`), has the description `HANDOFF_DOC`, and returns a `Command` that sets `active` to `"billing"` and adds one `ToolMessage` with the text `TRANSFERRED` for this tool call.

> In `extended.py`, in `build_handoff`, define `transfer_to_billing(runtime: ToolRuntime) -> Command` that returns `Command(update={"active": "billing", "messages": [ToolMessage(TRANSFERRED, tool_call_id=runtime.tool_call_id)]})`, and wrap it: `transfer = StructuredTool.from_function(transfer_to_billing, description=HANDOFF_DOC)`. Change nothing else.

Check: read `transfer_to_billing`: a `Command` that sets `active` and adds one `ToolMessage(TRANSFERRED, ...)`.

**b. Switch the prompt and the tools:** on every model call, by who is active.

**Your turn: write the prompt.** Tell Claude to add a `@wrap_model_call` middleware in `build_handoff` that changes every model call by who is active. Once `active` is `"billing"`, the system prompt is `BILLING_CHAT_PROMPT` and the tools are `BILLING_TOOLS` then `lookup_policy`. Before that, the tools are all the tools except `BILLING_TOOLS`, in their order, then the transfer tool.

> In `build_handoff`, let `general = [t for t in tools if t.name not in BILLING_TOOLS] + [transfer]` and `billing = pick(tools, (*BILLING_TOOLS, "lookup_policy"))`. Write a `@wrap_model_call` middleware `active_agent(request, handler)`: if `request.state.get("active") == "billing"`, set `request = request.override(system_prompt=BILLING_CHAT_PROMPT, tools=billing)`, otherwise `request = request.override(tools=general)`; then `return handler(request)`. Change nothing else.

Check: read `active_agent`: the billing prompt and tools once `active` is `"billing"`, the general tools before.

**c. One agent, with the middleware:** and a checkpointer, so the switch lasts across turns.

**Your turn: write the prompt.** Tell Claude to make `build_handoff` return one agent on the large model with `SYSTEM_PROMPT`, your middleware, the state `HandoffState`, and the `checkpointer`. Its tools are every tool either side can use: the general tools first (with the transfer tool), then `BILLING_TOOLS`.

> In `build_handoff`, return `create_agent(large, [*general, *pick(tools, BILLING_TOOLS)], system_prompt=SYSTEM_PROMPT, middleware=[active_agent], state_schema=HandoffState, checkpointer=checkpointer)`. Change nothing else.

Check: read the return: `middleware=[active_agent]`, `state_schema=HandoffState`, and the `checkpointer`.

**Short of time?** This one prompt does a to c:

```text
In `extended.py`, write `build_handoff`. Define `transfer_to_billing(runtime: ToolRuntime) -> Command` that returns `Command(update={"active": "billing", "messages": [ToolMessage(TRANSFERRED, tool_call_id=runtime.tool_call_id)]})`, and wrap it: `transfer = StructuredTool.from_function(transfer_to_billing, description=HANDOFF_DOC)`. Let `general = [t for t in tools if t.name not in BILLING_TOOLS] + [transfer]` and `billing = pick(tools, (*BILLING_TOOLS, "lookup_policy"))`. Write a `@wrap_model_call` middleware `active_agent(request, handler)`: if `request.state.get("active") == "billing"`, set `request = request.override(system_prompt=BILLING_CHAT_PROMPT, tools=billing)`, otherwise `request = request.override(tools=general)`; then `return handler(request)`. Return `create_agent(large, [*general, *pick(tools, BILLING_TOOLS)], system_prompt=SYSTEM_PROMPT, middleware=[active_agent], state_schema=HandoffState, checkpointer=checkpointer)`.
```

**Must match exactly:** `HANDOFF_DOC`, `TRANSFERRED`, `BILLING_CHAT_PROMPT`, the tool name `transfer_to_billing`, and both tool lists in the order given.

Check: `uv run lab agent_flows extended.py --offline --chat`. It runs a three-turn billing conversation (`data/conversations.jsonl`) through your Part 5 nested agent and your handoff. Compare tokens and seconds per turn, and see who answered each turn.

#### C. A chain of loops (`--flow stages`)

Lecture slide E6: a fixed pipeline where each stage is itself a loop. An investigate loop returns a typed `CaseFile`; code validates every id; a resolve loop acts on the case file alone.

**a. Check the case file against the records:** before anything acts on it.

**Your turn: write the prompt.** Tell Claude to write `validate_case_file` in `extended.py`: plain code that checks a `CaseFile` against the database and returns a list of problems. If the account does not exist, return one problem at once. Otherwise, for each issue, add a problem when its `charge_id` is not a charge on this account, its `outage_id` is not an outage in the account's region, its `plan_id` is not a plan, or it is a `duplicate_charge` with no `charge_id`. An id that is None is not checked. The problem texts are yours.

> In `extended.py`, write `validate_case_file(case, store)`. A `CaseFile` has `account_id` and `issues`; each issue has `kind`, `charge_id`, `outage_id`, `plan_id` (each id may be None), and `facts`. Return `[f"no account {case.account_id}"]` if `account = store.account(case.account_id)` is None. Otherwise, for each issue, add a problem string if its `charge_id` is set and `store.one("SELECT 1 AS x FROM charges WHERE charge_id = ? AND account_id = ?", (issue.charge_id, case.account_id))` is None; if its `outage_id` is set and `store.one("SELECT 1 AS x FROM outages WHERE outage_id = ? AND region = ?", (issue.outage_id, account["region"]))` is None; if its `plan_id` is set and `store.one("SELECT 1 AS x FROM plans WHERE plan_id = ?", (issue.plan_id,))` is None; and if `issue.kind == "duplicate_charge"` with no `charge_id`. Return the list. Change nothing else.

Check: read `validate_case_file`: the account first, then four tests per issue, and the list of problems returned.

**b. Two loops:** one that only reads, one that acts.

**Your turn: write the prompt.** Tell Claude to start `build_stages` in `extended.py` with two agents on the large model and a node for each. The investigator has only `READ_TOOLS` and `INVESTIGATE_PROMPT`, returns a `CaseFile` through `ProviderStrategy(CaseFile)`, and gets only the question (the last message's text). The resolver has only `WRITE_TOOLS` and `RESOLVE_PROMPT`, its only message is `case_file_message(case_file)`, and its node returns only the messages the resolver added.

> In `extended.py`, write `build_stages`: `investigator = create_agent(large, pick(tools, READ_TOOLS), system_prompt=INVESTIGATE_PROMPT, response_format=ProviderStrategy(CaseFile))` and `resolver = create_agent(large, pick(tools, WRITE_TOOLS), system_prompt=RESOLVE_PROMPT)`. A `StateGraph(StagesState)`: `investigate` invokes the investigator with `{"messages": [HumanMessage(question)]}` and stores `{"case_file": result["structured_response"]}`; `resolve` invokes the resolver with `{"messages": [case_file_message(state["case_file"])]}` and returns `{"messages": result["messages"][1:]}`. Change nothing else.

Check: read the two agents and their nodes: the investigator has only `READ_TOOLS`, the resolver only `WRITE_TOOLS`, and the resolver gets only the case file.

**c. The gate between them:** code decides whether the resolve loop runs.

**Your turn: write the prompt.** Tell Claude to add the node `validate` to `build_stages`, which stores the problems from `validate_case_file`, and the edges: `START`, `investigate`, `validate`, then `resolve` if there are no problems or `stop` if there are, then `END`. `stop` makes no model call; its reply must be exactly "We could not confirm the details of your request. A person will follow up today."

> In `build_stages`, add `validate`, which stores `{"problems": validate_case_file(state["case_file"], store)}`; a conditional edge goes to `"stop"` if there are problems, else `"resolve"`; `stop` returns `{"messages": [AIMessage("We could not confirm the details of your request. A person will follow up today.")]}`. `resolve` and `stop` go to `END`. Change nothing else.

Check: read the edges: `investigate`, then `validate`, then `resolve` or `stop`, then `END`.

**Short of time?** This one prompt does a to c:

```text
In `extended.py`, write `validate_case_file(case, store)`. A `CaseFile` has `account_id` and `issues`; each issue has `kind`, `charge_id`, `outage_id`, `plan_id` (each id may be None), and `facts`. Return `[f"no account {case.account_id}"]` if `account = store.account(case.account_id)` is None. Otherwise, for each issue, add a problem string if its `charge_id` is set and `store.one("SELECT 1 AS x FROM charges WHERE charge_id = ? AND account_id = ?", (issue.charge_id, case.account_id))` is None; if its `outage_id` is set and `store.one("SELECT 1 AS x FROM outages WHERE outage_id = ? AND region = ?", (issue.outage_id, account["region"]))` is None; if its `plan_id` is set and `store.one("SELECT 1 AS x FROM plans WHERE plan_id = ?", (issue.plan_id,))` is None; and if `issue.kind == "duplicate_charge"` with no `charge_id`. Return the list. Then write `build_stages`: `investigator = create_agent(large, pick(tools, READ_TOOLS), system_prompt=INVESTIGATE_PROMPT, response_format=ProviderStrategy(CaseFile))` and `resolver = create_agent(large, pick(tools, WRITE_TOOLS), system_prompt=RESOLVE_PROMPT)`. A `StateGraph(StagesState)`: `investigate` invokes the investigator with `{"messages": [HumanMessage(question)]}` and stores `{"case_file": result["structured_response"]}`; `validate` stores `{"problems": validate_case_file(state["case_file"], store)}`; a conditional edge goes to `"stop"` if there are problems, else `"resolve"`; `resolve` invokes the resolver with `{"messages": [case_file_message(state["case_file"])]}` and returns `{"messages": result["messages"][1:]}`; `stop` returns `{"messages": [AIMessage("We could not confirm the details of your request. A person will follow up today.")]}`. `resolve` and `stop` go to `END`.
```

**Must match exactly:** `INVESTIGATE_PROMPT`, `RESOLVE_PROMPT`, `ProviderStrategy(CaseFile)`, `READ_TOOLS` and `WRITE_TOOLS`, and `case_file_message(...)` as the resolver's only message.

Check: `uv run lab agent_flows extended.py --offline --flow stages`. Compare with the loop and with Part 5, and read the last line: the case files the validation stopped.

For every option: if the run stops with `No recorded reply for this request`, compare your code with the solution prompt or `solutions/extended.py`, or drop `--offline` to run it live. Your own wording of any prompt or schema runs live only.

## Open challenge (no solution)

Build the whole support product the lecture ends on (slide 14): a required chain in front (at least the rewrite), then the router; known easy intents go to code paths, the rest to a cascade whose top tier is the agent loop, and a required check on the reply runs before anything is sent. Annotate each piece with the share of the 15 requests it handled and its measured cost, and say which piece you would remove first if the cost had to drop by half. **Nothing to match:** this challenge has no solution and no recording. It runs live only. Your own code paths run live, so they cost real money: keep the plumbing's ceiling in place.
