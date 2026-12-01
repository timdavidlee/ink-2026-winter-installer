# Tool Management: lab

Tengri Group is a company with offices in Almaty, Astana, and Shymkent. Its internal helpdesk agent answers employees' IT and HR questions: accounts and access, laptops and software, the VPN, helpdesk tickets, leave, pay, and policy. Nobody decided to give it 60 tools. Each connection was a reasonable request:

- the helpdesk team wrote **14 functions** of its own (`helpdesk`)
- IT operations connected its server, **20 tools** (`itops`)
- the vendor HR suite, PeopleHub, connected its server with **every tool it offers, 26** (`peoplehub`)

The last two are MCP servers. MCP (the Model Context Protocol) is a standard way for a system to offer its tools to any agent: the server publishes each tool's name, description, and arguments, and an MCP client in the agent loads them and calls them. Both servers run on your laptop. Before each measurement the plumbing starts them on free ports on 127.0.0.1 and connects to them, so there is nothing to start by hand and you need no MCP experience. To look at them yourself, run `uv run lab tool_management servers.py`: it serves them on ports 8101 and 8102 until you press Ctrl+C. The helpdesk team's own 14 functions are not on a server: they are the agent's own code.

Your job: get the tool-definition tokens down and the selection accuracy up, without losing the prompt cache.

You work with Claude Code. Before each part, write down your prediction first, then run it. [How a step works](#how-a-step-works) explains the shape of each step.

**Prerequisite:** Agent Anatomy 101 (the loop; every tool's definition is sent again on every model call; the middleware hooks, including `wrap_model_call`; the 25-call ceiling).

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/tool_management
   ```

4. Check that the plumbing works:

   ```bash
   uv run lab tool_management starter.py --offline
   ```

   You should see a table with one row per request, then `pass rate: 95 of 100 runs (95%)` and `definition tokens/step: 6,338`. This is the baseline. It is also saved in `results/baseline.json`.

### How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to add the `hr_people` group to the `access` route in `ROUTES`". Write your own prompt for Claude Code from it, then read the code it wrote against the check. The check is about reading the code, not running it. Stuck? The quoted prompt under the task works: compare it with yours.
- **A bigger edit comes in small sub-steps (a, b),** one task each: steps 3, 5, and 6 split the edit this way. A step with one small change has one task.
- **Short of time?** In steps 3, 5, and 6, the solution prompt under "Short of time?" does the whole edit at once. `/lab-forward` fills in a step of `starter.py` (steps 1 to 4) with no Claude Code. Stretch steps 5 to 11 work in their own files, and their answers are in `solutions/`.
- **Run the command once, at the end of the step,** never between sub-steps: a half-finished step can't be replayed `--offline`. Steps 5 and 8 also run once before the edit, to show where you start.

## How the lab runs

- **The measurement** (lecture slides 2 and 3). One passing run proves little, because an agent is not deterministic. So the plumbing runs a fixed set of 20 real requests (`data/requests.jsonl`), each 5 times. Each request lists the tools that are a right way in (often more than one), and a simple check on the reply, for example "the reply contains 17". It reports five numbers:
  - **definition tokens per step:** what the tool definitions cost on each model call, in input tokens, and their share of all input tokens. Measured once per tool list by the plumbing, outside your runs
  - **selection accuracy:** in how many runs the first tool call that is not a tool search is one of the request's acceptable tools, with the right arguments. No grader model: the plumbing reads `ai.tool_calls`
  - **cached share:** the share of input tokens read from the prompt cache
  - **pass rate:** the share of runs whose reply passes the check
  - **tools visible at step 1:** how many tool definitions the first model call carried
- **The confusion table** (`--confusion`) counts each request's expected tool (rows) against the tool the model called first (columns). Cells off the diagonal are the tools that get mixed up. The table and the "first pick" column always use the as-shipped names, so rows compare across catalogs: after Part 2, `hr_get_payslip` still shows as `get_payslip`, and `helpdesk_search_tickets` as the lookup it replaced.
- **The prompt cache.** The provider can store the processed form of a prompt's opening tokens, and bill a repeat of exactly those tokens at a tenth of the input price. The match is on an exact prefix, and the tool definitions come first. The plumbing puts a cache marker on the system prompt and on the newest message, so a model call can read everything before it from the cache.
- **The helpdesk form.** Each request arrives through a form: the employee's name, employee ID, email, and a category they picked (`access`, `devices`, `tickets`, `leave`, `pay`, `policy`) head the message. The category is what a router would give you: a step that classifies a request before the agent runs.
- **`--offline`** replays recorded live runs. Your own code runs for real: the tool list your code builds, and the tools' output. Only the model's replies are replayed, so it needs no key. A recording only covers the steps as written. If your code sends a different tool list, those runs end with `NO RECORDING`: compare your code with the step, or drop `--offline` to run your own version live.
- **Live** (no flag) calls the model through OpenRouter. A full live run of the 100 runs takes about 2 minutes and costs about $0.04.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.66 when measured on 2026-11-29, after the step reshape (about $0.32 for the core).
- **The model** is `anthropic/claude-haiku-5.5` (`MODEL_ID`) through `ChatOpenRouter`, with reasoning on. The agent is LangChain's `create_agent`, with every tool of the catalog registered, so any of them can run.
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`). It protects the shared keys, so don't raise it.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first, so nothing is lost. From the repository root, add `--lab tool_management` to any of the four, e.g. `/lab-status --lab tool_management`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file: the catalog choice (`CATALOG`), the routes (`ROUTES`), and `scope_tools`, the middleware that narrows what the model sees |
| `search.py`, `subagent.py`, `selector.py`, `first_step.py`, `usage_log.py` | Stretch Parts 4 to 8, one file each |
| `servers.py` | The two MCP servers, `itops` and `peoplehub`, built from the catalog. `uv run lab tool_management servers.py` runs them on ports 8101 and 8102. A write on a server (an access request, a leave booking) returns the ID it would create and changes nothing, so every run starts from the same data |
| `lab_tools.py` | The 60 tools as shipped, from three systems. Three are **deliberately bad**: `get_ticket`, `find_ticket`, and `lookup_ticket_by_email`, three lookups for the same thing. `get_ticket` reads an old reporting copy of the tickets that stopped updating on 13 November, and nothing in its name or description says so. More lookalikes: `get_user` (the IT directory, whose manager field stopped updating in August) beside PeopleHub's `get_reporting_line`, `create_case` beside `create_ticket`, and `search_policies` (archived policies too) beside `get_policy` |
| `catalog.py`, `PART2.diff` | The Part 2 catalog edit, finished for you, and the same edit tool by tool as a diff |
| `_plumbing.py`, `_stretch_plumbing.py` | The model, the agent, the MCP client, the tool groups (`GROUPS`), the measurement, the command line. No need to edit them |
| `helpdesk.py`, `data/helpdesk.db.gz` | Tengri Group's records: about 245 employees, 1,200 tickets, devices, leave, and payslips. "Today" is Friday 2026-11-20 |
| `data/handbook.md` | The assistant's rules: the system prompt |
| `data/requests.jsonl` | The 20 requests: the form, the message, the acceptable tools, and the check |
| `recordings/`, `results/` | The recorded live runs that `--offline` replays, and what each one measured |
| `checkpoints/` | The start of every step, for `/lab-forward` |
| `solutions/` | Solutions for stretch Parts 4 to 8 |

## Core (25 minutes)

### Part 1: read the baseline (4 minutes)

**Step 1: read the baseline** (lecture slides 2 and 3).

**Goal:** measure the agent before you change it (slides 2 and 3: the measurement, and the two numbers to watch). Record the numbers, and name the three worst pairs in the confusion table.

**Look first:** open `data/requests.jsonl`: 20 requests, each with the form, the message, the acceptable tools, and the check on the reply. The agent sends all 60 tool definitions on every model call: 14 helpdesk functions, 20 `itops` tools, and 26 `peoplehub` tools.

**Predict first.** 60 tools are visible on every model call. What share of the agent's input tokens are tool definitions? And which tools will the model mix up?

**Nothing has to match:** this step changes no code, so the run replays as recorded.

Run:

```bash
uv run lab tool_management starter.py --offline --confusion
```

Check:

- **Tokens:** 6,338 definition tokens on every model call, **85% of all input tokens**. 60 tools are visible at step 1. The cache hides part of the bill (95% of input is read from it), not the size: those tokens still fill the context on every call.
- **Picks:** selection accuracy is 88 of 100, and the pass rate 95 of 100. Read the confusion table and name the three worst pairs. The worst one: `ticket_status` asks for HD-20418, and the model calls `get_ticket` in 5 of 5 runs. `get_ticket` reads the stale copy, so the agent says "in progress" about a ticket that was resolved on 18 November. Nothing throws an error. The answer is just wrong.

### Part 2: edit the catalog (5 minutes)

**Step 2: switch to the edited catalog** (lecture slide 4).

**Goal:** before any mechanism, edit the list (slide 4: edit the catalog). The edit is done for you; you switch the agent to it.

**Look first:** read `PART2.diff`. It makes four changes:

1. **Allowlist** PeopleHub: the MCP client keeps the 8 tools the requests need, of the 26 the server offers. The server does not change; the allowlist is the client's setting.
2. **Prefix** them with their system, `hr_`, so the name says where the tool comes from. Also a client setting: a client that connects several servers at once can prefix every name with its server.
3. **Merge** the three ticket lookups into one `helpdesk_search_tickets`, with filters and a description that says when to use it and what it does not cover (a tie-breaker).
4. **Delete** the 11 helpdesk and IT tools that no request in the baseline traces called.

**Predict first.** The baseline sends 6,338 definition tokens per step, with selection accuracy 88 of 100. Write down the definition tokens per step and the selection accuracy you expect after the edit.

**Your turn: write the prompt.** Tell Claude to switch the agent in `starter.py` from the 60-tool catalog to the edited one. For `--offline`, `CATALOG` must be exactly `"edited"`.

> In `starter.py`, set `CATALOG = "edited"`. Change nothing else.

Check: `CATALOG = "edited"`, and nothing else changed.

**Must match exactly:** the value `"edited"`. `--offline` replays only a tool list that matches the recording. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab tool_management starter.py --offline --confusion`. 29 tools at step 1, 3,794 definition tokens per step (77% of input), 94% of input cached, and `ticket_status` passes 5 of 5. Selection accuracy is 95 of 100 and the pass rate 100 of 100. The remaining wrong picks are one lookalike pair: `get_mfa_status` (and once `get_user`) before `reset_mfa`.

### Part 3: scope the tools in code (16 minutes)

**Step 3: a route per form category** (lecture slide 5).

**Goal:** if your code can know which tools a request may need, don't ask the model to work it out (slide 5: static scoping, decide the set in code). The form's category already says what the request is about, so each category sees only its tool groups. The category does not change during a conversation, so the set is picked once per conversation and the cache still works.

**Look first:** open `starter.py` and read `ROUTES` and `scope_tools`. `ROUTES` is empty, and `scope_tools` returns `handler(request)`: the model sees all 29 tools. Every tool stays registered with `create_agent`; a `wrap_model_call` middleware narrows what the model is shown, with `request.override(tools=...)`.

- `ticket_of(request)` returns the form behind this model call (`.category`, `.employee_id`, `.name`, ...).
- `tools_in(groups)` returns the set of tool names in those groups, and `pick(tools, names)` keeps the tools with those names, in their order. All three are in `_plumbing.py`.
- `GROUPS` in `_plumbing.py` lists 7 tool groups of the edited catalog: `helpdesk` (3 tools), `it_accounts` (8), `it_devices` (8), `hr_people` (2), `hr_time_off` (3), `hr_pay` (2), and `knowledge` (3).

**Predict first.** After step 2: 3,794 definition tokens per step, selection accuracy 95 of 100, 94% cached, pass rate 100 of 100. Which number moves most: definition tokens, selection accuracy, cached share, or pass rate?

**a. A route per category:** the tool groups each of the six form categories sees. Every route keeps `helpdesk`, so any request can still open a ticket.

**Your turn: write the prompt.** Tell Claude to fill in `ROUTES` in `starter.py`: for each form category, the tool groups it sees, one route per line, `helpdesk` first. For `--offline`, the groups must be exactly: `access`: `helpdesk`, `it_accounts`; `devices`: `helpdesk`, `it_devices`; `tickets`: `helpdesk`; `leave`: `helpdesk`, `hr_time_off`; `pay`: `helpdesk`, `hr_pay`; `policy`: `helpdesk`, `knowledge`.

> In `starter.py`, set `ROUTES` (one route per line) to `{"access": ["helpdesk", "it_accounts"], "devices": ["helpdesk", "it_devices"], "tickets": ["helpdesk"], "leave": ["helpdesk", "hr_time_off"], "pay": ["helpdesk", "hr_pay"], "policy": ["helpdesk", "knowledge"]}`. Change nothing else.

Check: read `ROUTES`: six categories, one per line, each with `helpdesk` first.

**b. Show the model only its route:** `scope_tools` reads the form's category and keeps only that route's tools.

**Your turn: write the prompt.** Tell Claude to write `scope_tools` in `starter.py`: read the form's category with `ticket_of`, and show the model only the tools of that category's route, with `tools_in` and `pick(request.tools, ...)` (it keeps the tools in their order) and `request.override(tools=...)`. Remove the `# noqa: F401` comments on those three imports.

> In `starter.py`, in `scope_tools`, get the ticket with `ticket = ticket_of(request)`, set `allowed = tools_in(ROUTES[ticket.category])`, and return `handler(request.override(tools=pick(request.tools, allowed)))`. Remove the three `# noqa: F401` comments on the imports. Change nothing else.

Check: read `scope_tools`: three lines, `ticket_of`, `tools_in(ROUTES[ticket.category])`, and `request.override(tools=pick(...))`. The three imports have no `# noqa` comment.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, set `ROUTES` (one route per line) to `{"access": ["helpdesk", "it_accounts"], "devices": ["helpdesk", "it_devices"], "tickets": ["helpdesk"], "leave": ["helpdesk", "hr_time_off"], "pay": ["helpdesk", "hr_pay"], "policy": ["helpdesk", "knowledge"]}`. In `scope_tools`, get the ticket with `ticket = ticket_of(request)`, set `allowed = tools_in(ROUTES[ticket.category])`, and return `handler(request.override(tools=pick(request.tools, allowed)))`. Remove the three `# noqa: F401` comments on the imports. Change nothing else.
```

**Must match exactly:** the groups in each of the six routes. Their order inside a route doesn't matter: `pick` keeps the tools in the catalog's order. `--offline` replays only a tool list that matches the recording. If the run ends with `NO RECORDING`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab tool_management starter.py --offline --confusion`. Definition tokens fall to 1,523 per step, with 7.8 tools at step 1 on average, and 88% of input is cached: each route has its own prefix, so the first request of each route writes its own cache. Selection accuracy is 85 of 100 and the pass rate 90 of 100.

**Step 4: fix the route that hid a needed tool** (lecture slide 5).

**Goal:** find a request the routes broke by hiding a needed tool, and fix the grouping (slide 5: static scoping; a route can hide a needed tool).

**Look first:** read the per-request table from step 3. Two `access` requests that passed before now fail: `who_is_my_manager` (0 of 5) and `drive_access` (0 of 5). Both come from Dana Akhmetova (E-1042), who changed teams on 1 September. The confusion table shows why they fail: the model now calls `get_user` for her manager, because PeopleHub's tools are hidden, and the IT directory still names her old manager, Marat Nurlanov. HR has the new one, Arman Seitkali, which is what the check looks for.

**Predict first.** Step 3: pass rate 90 of 100, 1,523 definition tokens per step. The fix shows the `access` route the two `hr_people` tools too. What will the pass rate be, and how far will the definition tokens rise?

**Your turn: write the prompt.** Tell Claude to show the `access` route the two PeopleHub tools too: add the `hr_people` group to that route in `ROUTES` in `starter.py`, and leave the other five routes as they are.

> In `starter.py`, add `"hr_people"` to the `"access"` route in `ROUTES`. Change nothing else.

Check: read `ROUTES`: the `"access"` route is `["helpdesk", "it_accounts", "hr_people"]`, and the other five are as in step 3.

**Must match exactly:** the groups in each route, as in step 3. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab tool_management starter.py --offline --confusion`. Both requests pass again: the pass rate is 100 of 100 and selection accuracy 94 of 100. Definition tokens rise a little, from 1,523 to 1,574 per step, for the two tools the access route now shows; 88% of input is cached. A route that hides a needed tool fails silently, like a wrong pick.

### What you hand in

One table, a row per part, five columns. The baseline row is recorded for you.

| Row | Definition tokens per step | Selection accuracy | Cached share | Pass rate | Tools visible at step 1 |
|---|---|---|---|---|---|
| Part 1: baseline (recorded) | 6,338 | 88 of 100 | 95% | 95 of 100 | 60 |
| Part 2: edit the catalog | | | | | |
| Part 3: routes, step 3 | | | | | |
| Part 3: routes fixed, step 4 | | | | | |

Then answer in one line each: which change moved the definition tokens most? Which change moved the selection accuracy, and why so little or so much? What did the broken route have in common with a wrong pick?

## Stretch

Do these in order. Parts 4 to 8 have their solutions in `solutions/`. Each part works in its own file; `starter.py` stays as Part 3 left it. `/lab-forward` fills in `starter.py` only, so for these steps it does not write your file: compare with the solution prompt, or with the file in `solutions/`.

### Step 5: Part 4, a tool search with a growing list (short)

**Goal:** the router cannot predict everything (slide 6: tool search, let the model ask for tools). What if the catalog were 500 tools? Give the model a small core set, always visible, and `search_tools(query)`, a keyword search over the names and descriptions of the rest (no model). In this step, every tool a search finds joins the tool list for the next model call.

**Look first:** open `search.py` and read `CORE` (the ten tools the baseline traces called most) and `visible_tools`, which returns `handler(request)`. The agent gets all 60 tools back, as shipped. Each time `search_tools` runs, it adds the names it found to the agent's state; your middleware reads them as `request.state["discovered"]` on the next model call. Then run `uv run lab tool_management search.py --offline --list grows` before you write anything: the model sees all 60 tools and `search_tools`, 61 tools visible, 95% cached.

**Predict first.** Today 95% of input is read from the cache. The cache matches an exact prefix, and the tool definitions come first. What happens to the cached share when a search adds two tools at the end of the list?

**a. Show only the core:** the model sees the `CORE` tools and `search_tools`, nothing else.

**Your turn: write the prompt.** Tell Claude to make `visible_tools` in `search.py` show the model only the `CORE` tools and `search_tools`. Choose them with `pick(request.tools, ...)`, so they keep the order of the tool list, and pass them with `request.override(tools=...)`. Remove the `# noqa: F401` comment on the `pick` import.

> In `search.py`, in `visible_tools`, set `shown = pick(request.tools, [*CORE, "search_tools"])` and return `handler(request.override(tools=shown))`. Remove the `# noqa: F401` comment on the `pick` import. Change nothing else.

Check: read `visible_tools`: `shown` from `pick(request.tools, [*CORE, "search_tools"])`, and `request.override(tools=shown)`. The `pick` import has no `# noqa` comment.

**b. Add what the search found, at the end:** each tool `search_tools` found so far joins the list once, in the order it was found.

**Your turn: write the prompt.** Tell Claude to add each tool `search_tools` has found to the end of that list in `visible_tools`. The names are in `request.state["discovered"]` (it may be missing). Add each one once, in the order it was found; skip a name that is not in `request.tools` or is already shown.

> In `search.py`, in `visible_tools`, before the return, set `found = request.state.get("discovered", [])` and build `by_name = {t.name: t for t in pick(request.tools, found)}`. Then, for each name in `found`, append `by_name[name]` to `shown` if it exists and is not already in `shown`. Change nothing else.

Check: read `visible_tools`: `found` from `request.state`, `by_name`, and a loop over `found` that appends each tool once, after the core tools.

**Short of time?** This one prompt does a and b:

```text
In `search.py`, write `visible_tools`. Set `found = request.state.get("discovered", [])` and `shown = pick(request.tools, [*CORE, "search_tools"])`. Build `by_name = {t.name: t for t in pick(request.tools, found)}`. Then, for each name in `found`, append `by_name[name]` if it exists and is not already in `shown`. Return `handler(request.override(tools=shown))`. Remove the `# noqa: F401` comment on the `pick` import.
```

**Must match exactly:** the tool list: the core tools and `search_tools` as `pick` returns them, then each found tool once, in the order it was found. If the run ends with `NO RECORDING`, compare your code with the solution prompt, or drop `--offline` to run it live. `/lab-forward` fills in `starter.py` only; the answer for this file is in `solutions/search.py`.

Check: run `uv run lab tool_management search.py --offline --list grows --calls`. Step 1 carries 11 tools. The cached share is 86%, against 95% before your change, and 46% of runs searched. The `list changes` line counts the model calls whose tool list differed from the call before: 47, and 19 of them read 0 from the cache. The tool list grew, so the prefix changed from the first tool definition on. The other 28 hit a cache that an earlier run had written with the same grown list: a changing list caches only when another conversation happened to send the same one.

### Step 6: Part 4, the same search with a tool list that never changes

**Goal:** keep the cache while you search (slide 7: do not break the cache while you do it). The tool list never changes: it holds the core tools and three fixed ones, `search_tools`, `describe_tool(name)` (returns one tool's full definition, as a tool result), and `call_tool(name, arguments)` (runs it). Definitions now arrive in the message history, which only grows, so the prefix holds.

**Look first:** open `search.py` and read `call_tool`. It returns `"call_tool is not written yet."`, so every call through it fails. `tools` is every tool the agent may run, by name.

**Predict first.** Step 5 read 86% of input from the cache, with a list that grew. Is the cached share with the fixed list higher or lower? And what does `call_tool` lose that a direct tool call had?

**a. Run only a tool the agent may run:** a name that is not in `tools` gets a message the model can act on.

**Your turn: write the prompt.** Tell Claude to write `call_tool` in `search.py`: run the tool called `name` from `tools` with `arguments`, and return its result as a string, `str(result)`. For a name that is not in `tools`, return a message instead; for `--offline` it must be exactly `f"No tool {name}. Use search_tools to find one."`.

> In `search.py`, write `call_tool`. If `name` is not in `tools`, return `f"No tool {name}. Use search_tools to find one."`. Otherwise return `str(tool.invoke(arguments))`, where `tool = tools[name]`. Change nothing else.

Check: read `call_tool`: the "No tool" message for an unknown name, then `str(tool.invoke(arguments))`.

**b. Check the arguments first:** the provider no longer checks them against the schema, so `call_tool` does, and says what is wrong.

**Your turn: write the prompt.** Tell Claude to check the arguments in `call_tool` against the tool's schema (`tool.args_schema`) before the tool runs, and run the tool with `arguments` as given. On a pydantic `ValidationError` only, return the problems instead; for `--offline` it must be exactly `f"Wrong arguments for {name}: {problems}. Call describe_tool for its schema."`. `problems` is each error as its location parts joined with `.`, then `: `, then its message, and the errors joined with `"; "`.

> In `search.py`, in `call_tool`, before `tool.invoke`, validate the arguments with `tool.args_schema.model_validate(arguments)`; on a `pydantic.ValidationError` `e`, return `f"Wrong arguments for {name}: {problems}. Call describe_tool for its schema."`, where `problems` joins `f"{'.'.join(map(str, x['loc']))}: {x['msg']}"` for each `x` in `e.errors()` with `"; "`. Import `ValidationError` from `pydantic`. Change nothing else.

Check: read `call_tool`: `model_validate` inside a `try`, the "Wrong arguments" message on `ValidationError`, and `tool.invoke` only after the check.

**Short of time?** This one prompt does a and b:

```text
In `search.py`, write `call_tool`. If `name` is not in `tools`, return `f"No tool {name}. Use search_tools to find one."`. Otherwise validate the arguments with `tool.args_schema.model_validate(arguments)`; on a `pydantic.ValidationError` `e`, return `f"Wrong arguments for {name}: {problems}. Call describe_tool for its schema."`, where `problems` joins `f"{'.'.join(map(str, x['loc']))}: {x['msg']}"` for each `x` in `e.errors()` with `"; "`. Then return `str(tool.invoke(arguments))`. Import `ValidationError` from `pydantic`.
```

**Must match exactly:** the two messages, word for word: the model reads them as tool results. If the run ends with `NO RECORDING`, compare your code with the solution prompt, or drop `--offline` to run it live. The answer for this file is in `solutions/search.py`.

Check: run `uv run lab tool_management search.py --offline --list fixed --calls`. The cached share is 93% (step 5: 86%), with 13 tools visible on every call. The provider no longer checks the arguments against a schema, so your `call_tool` does. It must also enforce the same allowlist and approvals as a direct call: `tools` holds only the tools this agent may run. Hiding a tool is not the same as forbidding it.

### Step 7: Part 4, a request that never found its tool

**Goal:** find a request where the model never searched, and fix it in the system prompt (slide 6: two new ways to fail; for "never searching", the system prompt must say that more tools are available and when to look).

**Look first:** open `search.py` and read `SEARCH_HINT`. It is empty: nothing in the handbook says that more tools are available, or when to search.

**Predict first.** Step 6: pass rate 95 of 100, and 44% of runs searched. Search adds two new ways to fail: the model never searches, or it searches and the search misses. Which one shows here? Write it down, then read the table.

Read the per-request table from step 6. About half the runs never search, and most need not: the core set has their tool. Only one failing run never searched: `new_phone_mfa` (4 of 5 pass) once opened a ticket instead of looking for `reset_mfa`. That is the "never searched" failure, measured at 1 run in 100 on this model. The bigger failure is a search that finds the wrong tool: `ticket_status` passes 1 of 5, because the search lists the stale `get_ticket` next to the live lookups, and the model uses it. (The `searched` line counts that run as found: a right tool was in the results, and the wrong one was picked.) Paste:

**Your turn: write the prompt.** Tell Claude to set `SEARCH_HINT` in `search.py`, the line in the system prompt that says when to search. For `--offline`, the text must be exactly: "You see only some of the tools. Before you tell an employee you cannot do something, call search_tools with words for the task, and use what it finds."

> In `search.py`, set `SEARCH_HINT` to `"You see only some of the tools. Before you tell an employee you cannot do something, call search_tools with words for the task, and use what it finds."`

Check: read `SEARCH_HINT`: the sentence as given, word for word.

**Must match exactly:** the hint, word for word: it is part of the system prompt. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, or drop `--offline` to run it live.

Check: run `uv run lab tool_management search.py --offline --list fixed`. `new_phone_mfa` passes 5 of 5, and the pass rate is 95 of 100. `ticket_status` passes 0 of 5 (step 6: 1 of 5): the hint makes the model search, not search well. A rule in the system prompt can fix "never searched". It cannot fix a search that misses: that fix belongs in the catalog and the search (delete or rename the stale tool, write better descriptions), measured with no model in the loop.

### Step 8: Part 5, a sub-agent for the HR tools

**Goal:** hide a group of tools behind one tool that is itself an agent (slide 8: a sub-agent per domain). The main agent sees `ask_hr(question)`; the 8 HR tools and their results live in the inner loop. Your Part 3 routes still apply.

**Look first:** open `subagent.py` and read `ask_hr`: it returns `"ask_hr is not written yet."`. `hr_agent` is the inner agent, with the HR tools. Then run `uv run lab tool_management subagent.py --offline` before you write anything: every question to `ask_hr` gets "not written yet", and the pass rate is 63 of 100.

**Predict first.** Your Part 3 agent: main-agent input 6,302 tokens per request, all of it in one loop, p95 latency 5.7 s. With `ask_hr`: main-agent input tokens, total input tokens (main plus inner), and latency. Which go up?

**Your turn: write the prompt.** Tell Claude to write `ask_hr` in `subagent.py`: send `question` to `hr_agent` unchanged, as its only message (a `HumanMessage`), and return the `.text` of the last message in the result.

> In `subagent.py`, write `ask_hr`: `result = hr_agent.invoke({"messages": [HumanMessage(question)]})`, then return `result["messages"][-1].text`. Import `HumanMessage` from `langchain_core.messages`.

Check: read `ask_hr`: one `hr_agent.invoke` with the question as a `HumanMessage`, and the last message's `.text` returned.

**Must match exactly:** the question goes to the inner agent unchanged, and `ask_hr` returns only the last message's text. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, or drop `--offline` to run it live. The answer is in `solutions/subagent.py`.

Check: run `uv run lab tool_management subagent.py --offline`. Main-agent input is 6,096 tokens per request (Part 3: 6,302); all input, the inner agent included, is 7,429; p95 latency is 8.3 s (Part 3: 5.7 s), on the `inner agent` and `latency` lines. `drive_access` passes 0 of 5: the manager lookup is behind `ask_hr` now, and the main agent takes the stale manager from `get_user` instead of asking. `who_is_my_manager` passes, but its first pick is `get_user`: the main agent reads the IT directory before it asks HR. The inner agent knows only what the question string tells it: the output ends with one question the main agent sent to `ask_hr`.

### Step 9: Part 6, a built-in selector

**Goal:** try the built-in tool-selection middleware, and measure the model calls it adds and its effect on the cache (slide 5). LangChain's `LLMToolSelectorMiddleware` asks a small model to pick the tools the agent's model may see, before each model call. Here it works on the 29 tools of the edited catalog, with no routes.

**Look first:** open `selector.py` and read `selector`: it returns `[]`, no middleware. `small_model` is Haiku: the selector forces a tool call, which Sonnet 5.5 rejects.

**Predict first.** Without a selector, the edited catalog takes 2.35 model calls per request, and 94% of input is cached. What does the selector add, and what does it do to the cache?

**Your turn: write the prompt.** Tell Claude to make `selector` in `selector.py` return a list with LangChain's `LLMToolSelectorMiddleware`. For `--offline`, it takes exactly these four arguments and no others: `model=small_model`, `max_tools=6`, `always_include=["create_ticket"]`, `on_parsing_failure="all"`.

> In `selector.py`, make `selector` return `[LLMToolSelectorMiddleware(model=small_model, max_tools=6, always_include=["create_ticket"], on_parsing_failure="all")]`, imported from `langchain.agents.middleware`.

Check: read `selector`: one `LLMToolSelectorMiddleware` with the four arguments as given.

**Must match exactly:** the four arguments. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, or drop `--offline` to run it live. The answer is in `solutions/selector.py`.

Check: run `uv run lab tool_management selector.py --offline`. 4.99 model calls per request (without it: 2.35): one more per step, for the selector. 45% of input is read from the cache (without it: 94%), because the tool list changes on every step. Pass rate 100 of 100. This is exhibit 3 on lecture slide 1.

### Step 10: Part 7, force the first step

**Goal:** use `tool_choice` to make every conversation start with an employee lookup, and measure the effect on steps per request (slide 5: the bluntest lever, force one tool on the first step). Haiku 5.5 accepts a tool name; Sonnet 5.5 accepts only `auto` and `none`.

**Look first:** open `first_step.py` and read `first_step`: it returns `handler(request)`, unchanged.

**Predict first.** Without it, the agent takes 2.35 model calls per request. If every conversation must start with an employee lookup, do the steps per request go up or down?

**Your turn: write the prompt.** Tell Claude to make `first_step` in `first_step.py` force the tool `hr_get_employee` on the first model call of a request only, with `request.override(tool_choice="hr_get_employee")`. The first call is the one where no message in `request.messages` is an `AIMessage` yet.

> In `first_step.py`, in `first_step`, if no message in `request.messages` is an `AIMessage` (the first model call), set `request = request.override(tool_choice="hr_get_employee")`. Then return `handler(request)`. Import `AIMessage` from `langchain_core.messages`.

Check: read `first_step`: `tool_choice="hr_get_employee"` only when no message is an `AIMessage`, then `handler(request)`.

**Must match exactly:** the tool name `hr_get_employee`, forced on the first model call only. If the run ends with `NO RECORDING`, compare your code with the prompt under the task, or drop `--offline` to run it live. The answer is in `solutions/first_step.py`.

Check: run `uv run lab tool_management first_step.py --offline`. 2.52 model calls per request (without it: 2.35), and the pass rate is 100 of 100. The lookup is forced on requests that never needed it. Selection accuracy skips the forced call and scores the first call after it: 91 of 100, against 95 without it, because the extra lookup changes what the model does next.

### Step 11: Part 8, a usage log

**Goal:** count calls per tool from the traces of every run, and list what you would delete (slide 10: a usage log from traces; zero calls for a month is a deletion candidate).

**Look first:** open `usage_log.py` and read `calls_per_tool`: it returns an empty `Counter()`. Each results file holds `runs`, and each run its `tool_calls`.

**Predict first.** The agent ships with 60 tools. Of the 60 tools as shipped, how many did no recorded run call?

**Your turn: write the prompt.** Tell Claude to write `calls_per_tool` in `usage_log.py`: count the calls to each tool, by tool name, over every tool call of every run in every results file, and return them as a `Counter`.

> In `usage_log.py`, make `calls_per_tool` return a `Counter` of `call["name"]` for every call in `run["tool_calls"]`, for every run in `result["runs"]`, for every `result` in `results`.

Check: read `calls_per_tool`: one `Counter` over the three loops, counting `call["name"]`.

**Nothing has to match:** this step reads the results files the lab ships, with no model and no `--offline`. The answer is in `solutions/usage_log.py`.

Check: run `uv run lab tool_management usage_log.py`. It reads every results file the lab ships, including the lecture's experiments. 31 of the 60 as-shipped tools were never called in any recorded run. Deleting them saves 2,964 definition tokens on every model call of the 60-tool agent. A tool nobody calls for a month is a deletion candidate (slide 10).

## Open challenge (no solution)

Get selection accuracy to 100 of 100 with fewer than 1,000 definition tokens per step, without lowering the pass rate, using only what the lecture covered. For example: a tie-breaker sentence in the descriptions of the pairs the confusion table still mixes up, a sharper route, or a phase rule that shows write tools only after a lookup. Every description edit is a prompt edit: measure it over all 100 runs, live, with its row in your table. Keep the plumbing's ceiling in place.
