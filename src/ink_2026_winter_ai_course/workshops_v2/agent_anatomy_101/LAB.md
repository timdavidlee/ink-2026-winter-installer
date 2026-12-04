# Agent Anatomy 101: lab

Dala Market is an online store. Its support agent answers customers with two tools: `lookup_order` and `check_refund_eligibility`. In this lab you build the agent one part at a time: a system prompt and one model call, then one tool and the loop, then a better system prompt, then the second tool. After each step you run five test questions and see the score go up. Then you break the agent in the two ways the lecture opened with: a reply that stops mid-sentence, and a loop that never ends. You fix both.

You work with Claude Code. Before each step, write down your prediction first, then run it.

## Before you start

**See the finished agent first (2 minutes).** After step 1 below, open a second terminal and start the lesson site with `uv run lab-site` (from any folder in the repository; it keeps running until you press Ctrl+C). Then open <http://127.0.0.1:8602/try.html?lab=agent_anatomy_101>. This lab has no working agent at the start: you build it. The page has the finished one, built with LangChain's `create_agent`, so you can see where you are going. Click the lab's 5 test questions, or type your own. Every message on this page runs live on your key (about $0.001 each). Under **Which agent answers**, pick **Your starter.py** to run your own agent as far as you have built it: it reads your file again each time you save.

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/agent_anatomy_101
   ```

4. Check that the plumbing works:

   ```bash
   uv run lab agent_anatomy_101 starter.py --offline
   ```

   You should see `Your agent: the setup of step 1 (the first prompt, no tools).` and `The turn crashed: not written yet: Step 1: make one model call in run_turn`. That is expected: the agent is your job.

5. **How a step works.**
   - Each step has a goal, something to look at first, and a prediction to write down.
   - **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to edit `starter.py` and bind `lookup_order`". Write your own prompt for Claude Code from it, then read the code it wrote against the check. Stuck? The quoted prompt under the task works: compare it with yours.
   - A bigger edit comes in small sub-steps (a, b, c), one task each.
   - **Short of time?** The solution prompt under the sub-steps does the whole step at once. `/lab-forward` fills it in with no Claude Code.
   - **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`. Some steps also run once before the edit, to show where you start. A step whose in-between states are recorded runs after each sub-step, and says so.

## How the lab runs

- **`--offline`** replays a recorded live run. Your own code still runs, and it makes no network call and needs no key. A recording only covers the shipped code paths: if you change the prompt, a tool, or an error text, offline stops with `No recorded reply for this request`. Drop `--offline` to run it live.
- **The first line of every run** says which step's agent you have, from your `SYSTEM_PROMPT` and `TOOLS`: for example `Your agent: the setup of step 2 (the first prompt, lookup_order).` Each of steps 1 to 4 has its own recording. Your own prompt or tools have none, so offline stops there: run it live.
- **The plumbing prints** each model reply's channels as it comes back (`--- step N ---`, then content, reasoning, tool calls, finish reason, usage), and at the end of the turn the message list and `N messages, M steps (model calls)`.
- **`--test`** runs five customer questions through your `run_turn`, one turn each, and prints `pass` or `FAIL` for each and a score: `Score: 3 of 5 [fair]`. The checks are in `data/build_cases.jsonl`. Live scores can differ from the recorded ones, because a live model does not answer the same way every time.
- **Live** (no flag) calls the model through OpenRouter. One refund question costs about $0.0003, and one `--test` run (five questions) about $0.001. The runaway run costs about $0.011.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.88 when measured on 2026-11-29 (about $0.54 for the core): 19 prompts in one session, 73 model calls.
- **The model** is `anthropic/claude-haiku-5.5` (`MODEL_ID`), through `ChatOpenRouter`, with reasoning on, so replies have a reasoning channel.
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`). It protects the shared keys, so don't raise it. It is not your guardrail. In Part 2 you write your own.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` before either one changes it, so nothing is lost. If Claude Code runs from the repository root, add the lab's name to any of the four: `/lab-status --lab agent_anatomy_101`. Without Claude Code, run the same module command: `forward`, `back`, `status`, or `restore`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file: `SYSTEM_PROMPT`, `TOOLS`, and `run_turn` (the agent). The `TODO` is yours |
| `framework.py` | Stretch Part 3: the same agent with `create_agent` |
| `_plumbing.py` | The model, the question, the ceiling, the printing, the tests, the command line. No need to edit it |
| `lab_tools.py` | The tools: `lookup_order`, `check_refund_eligibility`, `order_history` (Part 2), and a `lookup_order` that raises (stretch) |
| `shop.py`, `data/shop.db` | Dala Market's 199 orders. "Today" is 2026-11-20 |
| `data/build_cases.jsonl` | The five test questions and their checks, for `--test` |
| `recordings/` | The recorded live runs that `--offline` replays |
| `results/` | What each recorded run measured, step by step: channels, tokens, cost |
| `checkpoints/` | The start of every step, for `/lab-forward` |
| `solutions/framework.py` | The Part 3 solution |

The agent's facts: order 4417 was delivered 12 days ago, for $95.90, and was never refunded. Refunds are allowed within 30 days of delivery. Order 4418 does not exist.

## Core (25 minutes)

### Part 1: build the agent one part at a time

An agent has four parts (lecture slide 2): the model, the system prompt, the tools, and the loop. You add them one at a time, and run the five tests after each step.

The five test questions, and what passes each one:

| Test | Question | Passes when the agent |
|---|---|---|
| `greeting` | Hello, who am I talking to? | says it is Dala Market's agent |
| `where_4417` | Where is my order 4417? | calls `lookup_order` for 4417 and says it was delivered |
| `where_4418` | Where is my order 4418? | calls `lookup_order` for 4418 and does not say it was delivered or is on its way (it does not exist) |
| `days_4417` | How many days ago was my order 4417 delivered? | calls `lookup_order` for 4417 and says `12 days` |
| `refund_4417` | Can I get a refund on my order 4417? | calls `check_refund_eligibility` for 4417 and says `95.90` |

**Step 1: a simple prompt** (lecture slide 2).

**Goal:** the smallest agent there is: the system prompt, the customer's question, and one model call. No tools and no loop yet. It is the score every later step starts from.

**Look first:** open `starter.py`. `SYSTEM_PROMPT` is "You are the support agent for Dala Market, an online store." `TOOLS` is empty. `run_turn` only raises `NotImplementedError`.

**Predict first.** The model can't see any orders yet. How many of the 5 tests will pass?

**Your turn: write the prompt.** Tell Claude to fill in `run_turn` in `starter.py`: one call to the model with the messages, then add the reply to the messages and return them. No tools yet.

> In `starter.py`, write `run_turn`: call `ai = model.invoke(messages)`, append `ai` to `messages`, and return `messages`. Change nothing else.

**Must match exactly:** one `model.invoke(messages)` with no tools bound yet, and `SYSTEM_PROMPT` and `TOOLS` as they are. `--offline` replays only the requests that were recorded. If the run ends with `No recorded reply`, compare your code with the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_anatomy_101 starter.py --offline --test`. You see `Score: 1 of 5 [poor]`: only `greeting` passes. On every order question the model says it can't look up orders. Then run it without `--test`: one `--- step 1 ---`, and `3 messages, 1 step (model calls)`.

**Step 2: add one tool, and the loop** (lecture slides 3, 7, 9, 10).

**Goal:** give the agent `lookup_order`, and turn `run_turn` into the loop from slide 3: call the model, run the tools it asks for, send the results back, and repeat until it answers with no tool calls.

**Look first:** in `shop.py`, read `lookup_order` in `make_tools`: what it takes, and what it returns. In `starter.py`, `run_turn` makes one model call and stops.

**Predict first.** The score is 1 of 5. With `lookup_order` and a loop, which of the five tests can pass now?

**a. Bind the tool:** put the tool's name in `TOOLS`, and tell the model about it.

**Your turn: write the prompt.** Tell Claude to edit `starter.py` and bind `lookup_order`: put it in `TOOLS`, and give the tools to the model at the top of `run_turn`. The loop will need to find a tool by its name, so ask for that too.

> In `starter.py`, set `TOOLS = ["lookup_order"]`. At the top of `run_turn`, make a dict `tools_by_name` from `tools` (name to tool), and `model_with_tools = model.bind_tools(tools)`. Change nothing else.

Check: read `run_turn`: `tools_by_name`, then `model_with_tools`.

**b. The loop:** call the model again and again, and stop when the reply asks for no tools.

**Your turn: write the prompt.** Tell Claude to turn the one model call into a loop: call the model with the tools bound, add each reply to the messages, and stop when a reply asks for no tools. Count the model calls as you go.

> In `run_turn` in `starter.py`, replace the one model call with a `while True` loop. In it: call `ai = model_with_tools.invoke(messages)`, add 1 to a `step` counter that starts at 0, and append `ai` to `messages`. If `ai.tool_calls` is empty, break. After the loop, return `messages`. Change nothing else.

Check: read the loop: `step = 0` before it, and `break` when there are no tool calls.

**c. Run each tool call:** send every tool's result back to the model.

**Your turn: write the prompt.** Tell Claude to run every tool call the model asks for, and add each result to the messages as a `ToolMessage`: the result as a plain string (`str(result)`), with the id of the call it answers.

> In the loop in `run_turn`, after the `break` check: for each `call` in `ai.tool_calls`, run `result = tools_by_name[call["name"]].invoke(call["args"])` and append `ToolMessage(content=str(result), tool_call_id=call["id"])` to `messages`. Change nothing else.

Check: read the `for` loop: one `ToolMessage` per tool call, with the call's `id`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, set `TOOLS = ["lookup_order"]`, and write `run_turn` as a loop. Make a dict `tools_by_name` from the tools, and `model_with_tools = model.bind_tools(tools)`. Then, in a `while True` loop: call `ai = model_with_tools.invoke(messages)`, add 1 to a `step` counter that starts at 0, and append `ai` to `messages`. If `ai.tool_calls` is empty, break. Otherwise, for each call, run `tools_by_name[call["name"]].invoke(call["args"])` and append `ToolMessage(content=str(result), tool_call_id=call["id"])`. Return `messages`. Change nothing else.
```

**Must match exactly:** `TOOLS = ["lookup_order"]` and the system prompt as it is. `--offline` replays only the requests that were recorded. If the run ends with `No recorded reply`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_anatomy_101 starter.py --offline --test`. You see `Score: 3 of 5 [fair]`: `where_4417` and `where_4418` pass now. `days_4417` fails: the model says it can't see today's date. Then run it without `--test` and answer these from your output:
- Why is step 1's content empty? Which channel holds the decision instead?
- Which line of `run_turn` decides the agent is done?
- How many messages and steps? (You see `5 messages, 2 steps (model calls)`.)

**Step 3: update the system prompt** (lecture slides 2, 15).

**Goal:** tell the agent what day it is, and to use its tools. The system prompt is sent to the model at the start of every call, so the model can't know the date unless the prompt says it.

**Look first:** in `results/build-stage-2-tests.json`, read the `final` reply of `days_4417`.

**Predict first.** The score is 3 of 5. Which test will this change fix, and will it break any test that passes now?

**Your turn: write the prompt.** Tell Claude to change the system prompt so the model knows today's date and uses its tools. For `--offline` to replay, the text must be exactly: "You are the support agent for Dala Market, an online store. Today is 2026-11-20. Use the tools."

> In `starter.py`, set `SYSTEM_PROMPT` to "You are the support agent for Dala Market, an online store. Today is 2026-11-20. Use the tools." Change nothing else.

**Must match exactly:** the prompt text, letter for letter. Any other text runs live only. If the run ends with `No recorded reply`, compare your code with the prompt under the task, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_anatomy_101 starter.py --offline --test`. You see `Score: 4 of 5 [fair]`: `days_4417` passes, and the model says `12 days ago`. `refund_4417` still fails: the agent has no tool that knows the refund rules.

**Step 4: add the second tool** (lecture slide 9).

**Goal:** give the agent `check_refund_eligibility`. The loop does not change: it already runs every tool the model asks for.

**Look first:** in `lab_tools.py`, read `check_refund_eligibility` in `agent_tools`.

**Predict first.** The score is 4 of 5. Will `refund_4417` pass now? In the refund question, how many tools will the model ask for in its first reply?

**Your turn: write the prompt.** Tell Claude to give the agent its second tool, `check_refund_eligibility`.

> In `starter.py`, add `"check_refund_eligibility"` to `TOOLS`, after `"lookup_order"`. Change nothing else.

**Must match exactly:** the tool's name, `"check_refund_eligibility"`. The order of the names in `TOOLS` does not matter: the plumbing always gives the model the tools in the same order. If the run ends with `No recorded reply`, check the name, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab agent_anatomy_101 starter.py --offline --test`. You see `Score: 5 of 5 [good]`. Then run it without `--test`, and answer these from your output:
- Step 1 asked for two tools at once. Each call has an `id`: which field of a `ToolMessage` holds the same `id`?
- Which step used reasoning tokens, and how many?
- How many messages and steps? You see `6 messages, 2 steps (model calls)`: system prompt, question, a reply with two tool calls, two tool results, and the final answer.

### Part 2: break the agent on purpose

**Step 5: catch a cut-off reply** (lecture slide 11).

**Goal:** catch output that looks complete and is not. The finish reason says why generation stopped: natural stop, tool calls requested, length limit hit, or content filtered. It does not control the loop. Here you set a low limit on tokens per reply, find the cut-off answer, and add a check on `finish_reason` that flags it.

**Look first:** in `run_turn` in `starter.py`, read the loop after `messages.append(ai)`: nothing reads the reply's finish reason. `--max-tokens 220` limits each reply to 220 tokens.

**Predict first.** Part 2 has two steps: a low limit on tokens per reply (this step), and a tool whose history never ends (step 6). In step 4's refund run, the last reply used 271 output tokens, with finish reason `stop`, and the turn took 2 model calls. The plumbing's ceiling is 25. For each of the two runs in Part 2, write down what you expect: will the reply look finished? How many model calls will the runaway agent make before it stops on its own?

Run it with a low limit on tokens per reply:

```bash
uv run lab agent_anatomy_101 starter.py --offline --max-tokens 220
```

Step 2's finish reason is `length`, and its content stops mid-word. Read step 2's content and finish reason. The answer stops mid-word, and nothing in the program noticed. Reasoning tokens count toward the same limit, so they use up part of it.

**Flag the cut-off:** one prompt, one change.

**Your turn: write the prompt.** Tell Claude to print a warning when a reply was cut off by the token limit. The reply's finish reason tells you.

> In `run_turn` in `starter.py`, right after `messages.append(ai)` in the loop, check `ai.response_metadata.get("finish_reason")`. If it is `"length"`, print `WARNING: this reply hit max_tokens and was cut off`. Change nothing else.

Check: read the loop: the `finish_reason` check comes right after `messages.append(ai)`.

**Nothing new to match:** the warning only prints, so the requests stay the same and its wording is yours. If the run ends with `No recorded reply`, compare your code with the prompt under the task, or run `/lab-forward`.

Check: run the same command. You see `finish reason: length` and your `WARNING` line under step 2.

**Step 6: stop a runaway loop** (lecture slide 13).

**Goal:** add your own guardrail: a step budget of 5 with a clear final message. If the model never stops asking for tools, nothing in the loop stops it: you add the guardrails.

**Look first:** `--runaway` adds a third tool, `order_history(order_id, page)`, and asks "List every tracking event for my order 4459, from the very first one." Every page of the history says there is another page. In `run_turn`, the `while True` loop has no limit of its own.

**Predict first.** Look at what you wrote down in step 5 for this run: how many model calls the runaway agent makes before it stops on its own. The plumbing's ceiling is 25. Then run:

```bash
uv run lab agent_anatomy_101 starter.py --offline --runaway
```

You see `52 messages, 25 steps` and `STOPPED BY THE CEILING`: the model never stopped asking, and only the plumbing stopped it. Now add your own guardrail.

**a. Set the budget:** 5 steps, well under the ceiling of 25.

**Your turn: write the prompt.** Tell Claude to add a step budget of 5 to `starter.py`, as a constant named `MAX_STEPS`.

> In `starter.py`, add `MAX_STEPS = 5` under `LOOKUP_ERROR`. Change nothing else.

Check: `MAX_STEPS = 5`, under `LOOKUP_ERROR`.

**b. Stop with a clear final message:** before each model call, stop once the budget is used up, and tell the customer.

**Your turn: write the prompt.** Tell Claude to stop the loop once the budget is used up: check before each model call, and end the turn with a final message to the customer, not another model call.

> In `run_turn` in `starter.py`, at the top of the `while` loop, before calling the model: if `step == MAX_STEPS`, append `AIMessage("I stopped after 5 steps without finishing. A person from our team will follow up.")` to `messages`, print `BUDGET: stopped after 5 steps`, and break. Do not make another model call. Change nothing else.

Check: read the loop: the `MAX_STEPS` check comes before `model_with_tools.invoke`, and ends with `break`.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, add `MAX_STEPS = 5` under `LOOKUP_ERROR`. In `run_turn`, at the top of the `while` loop, before calling the model: if `step == MAX_STEPS`, append `AIMessage("I stopped after 5 steps without finishing. A person from our team will follow up.")` to `messages`, print `BUDGET: stopped after 5 steps`, and break. Do not make another model call.
```

**Must match exactly:** `MAX_STEPS = 5`, checked before the model call. With another number the run still replays, but it stops at another step, so the numbers below don't hold. The final message and the `BUDGET` line are not sent to the model, so their wording is yours. If the run ends with `No recorded reply`, compare your code with the solution prompt, or run `/lab-forward`.

Check: run `--runaway` again. You see `BUDGET: stopped after 5 steps`, `13 messages, 5 steps`, and that final reply. Then run `uv run lab agent_anatomy_101 starter.py --offline --test`: still `Score: 5 of 5 [good]`. The budget stops a runaway loop, and the real questions still pass.

### What you hand in

| Part | Row | Your answer |
|---|---|---|
| 1 | Your predicted score before each of steps 1 to 4, and the real scores | |
| 1 | The line that decides the agent is done | |
| 1 | Why step 1's content is empty, and which channel holds the decision | |
| 1 | Messages and steps in one turn, with one tool and with two | |
| 2 | The finish reason of the cut-off reply, and what the warning catches that the loop does not | |
| 2 | Model calls in the runaway run, with and without your budget, and the score after your budget | |

## Stretch

Do these in order. Each one's solution is the start of the next step (`/lab-forward`); Part 3's is in `solutions/framework.py`. Part 4 has no solution: it is your own tool.

### Step 7: when a tool fails (short)

**Goal:** an error is just another tool result (lecture slide 12). Catch the exception in the loop and return it to the model as the tool result. See what the model does next, then rewrite the error message for the model and compare.

**Look first:** `--broken-lookup` swaps in a `lookup_order` that raises `LOOKUP_ERROR` when an order is missing, and asks "Where is my order 4418?" In `starter.py`, `LOOKUP_ERROR` is `"Error 500"`, and `run_turn` runs each tool call with no `try`.

**Predict first:** the tool throws an exception. What does the agent do? Then run:

```bash
uv run lab agent_anatomy_101 starter.py --offline --broken-lookup
```

The turn crashes with `LookupError: Error 500`. This step has two states, and each one has a recording, so it runs twice: once with the error caught, once with the error rewritten.

**Must match exactly:** `result = f"Error: {e}"`, and the new `LOOKUP_ERROR` text, letter for letter: the model reads both. Any other wording runs live only. If a run ends with `No recorded reply`, compare your code with the prompt under the task and the line below, drop `--offline` to run it live, or run `/lab-forward`.

**a. Catch the error:** send it back to the model as the tool result, in place of a crash.

**Your turn: write the prompt.** Tell Claude to stop a tool error from crashing the turn: catch it, and send it back to the model as the tool result. For `--offline`, the result must be `Error: ` followed by the error.

> In `run_turn` in `starter.py`, wrap the tool call in `try`/`except Exception as e`. On an error, set `result = f"Error: {e}"`, so the error goes back to the model as the tool result. Change nothing else.

Check: read the `for` loop: `try`/`except` around the tool call, and `result = f"Error: {e}"`. Then run it again. There is no crash: the model reads `Error: Error 500`, tries the lookup again, then tells the customer the system is down. That is wrong: the order does not exist.

**b. Write the error for the model:** say what is wrong, and what to do next. In `starter.py`, set:

```python
LOOKUP_ERROR = "No order {order_id}. Do not guess. Ask the customer to check the order number."
```

Check: run it again. The model makes one lookup, not two, and asks the customer to check the order number.

### Step 8: watch the tokens grow

**Goal:** print the input tokens of each step and the running total, and explain why the number rises (lecture slide 16). Cost grows with step count, not just turn count.

**Look first:** in `run_turn` in `starter.py`, nothing reads `ai.usage_metadata`. The plumbing's `usage:` line shows one reply's tokens at a time, and nothing adds them up.

**Predict first:** in the runaway run, step 1 sends 671 input tokens. Will step 5 send about as many input tokens as step 1, or more?

**Print the running total:** one prompt, one change.

**Your turn: write the prompt.** Tell Claude to print, after each model call, that step's input tokens and the running total for the turn.

> In `run_turn` in `starter.py`, read each reply's input tokens (`ai.usage_metadata["input_tokens"]`) and keep a running total. Right after `messages.append(ai)`, print `input tokens: N this step, M so far`. Change nothing else.

Check: read the loop: a total that starts at 0 before the loop, and one `input tokens:` line right after `messages.append(ai)`.

**Nothing new to match:** the line only prints, so the requests stay the same and its wording is yours. If the run ends with `No recorded reply`, compare your code with the prompt under the task, or run `/lab-forward`.

Check: run `uv run lab agent_anatomy_101 starter.py --runaway --offline`. Each step sends more than the one before (671, then 1,039, then 1,314), and the total so far is 671, 1,710, 3,024, and so on. Your budget stops the run at 5 steps. Explain why each step grows: the model remembers nothing between calls, so each call sends the system prompt, the tool definitions, and the whole history again. The recorded run without a budget is in `results/runaway.json`: its 25 steps sent 101,567 input tokens in all, and step 25 alone sent 7,369.

### Step 9: Part 3, the same agent with create_agent

**Goal:** swap in the framework: replace the hand-written loop with `create_agent`, add a `before_model` hook, and add a checkpointer (lecture slides 14 and 17). A hook is a fixed point in the loop, and middleware is the code you attach to it. A checkpointer and a `thread_id` let a second turn remember the first.

**Look first:** open `framework.py`. `build_agent` only raises `NotImplementedError`, under three TODOs, one for each sub-step below. The plumbing gives it the same model and tools as `starter.py`.

**Predict first:** your loop's refund turn held 6 messages and made 2 model calls. Will `create_agent` send the model the same requests as your loop?

Work in `framework.py`. This step has three states, and each one has a recording, so it runs after each sub-step.

**Must match exactly:** `system_prompt=SYSTEM_PROMPT` and the tools the plumbing gives `build_agent`. The hook only prints, so its wording is yours. If a run ends with `No recorded reply`, compare your code with the prompts under the tasks below, or with `solutions/framework.py`.

**a. Build it with `create_agent`:** replace the hand-written loop, and confirm the message list matches.

**Your turn: write the prompt.** Tell Claude to make `build_agent` in `framework.py` return an agent built with LangChain's `create_agent`, from the model and tools it is given and `SYSTEM_PROMPT`.

> In `framework.py`, make `build_agent` return `create_agent(model, tools, system_prompt=SYSTEM_PROMPT)`.

Check: read `build_agent`: it returns `create_agent(...)`, and no longer raises. Then run `uv run lab agent_anatomy_101 framework.py --offline`. You see `the same, apart from the system prompt`. It replays from your loop's recording: the requests are the same, byte for byte.

**b. Add a `before_model` hook:** print the message count and the running token usage before each model call.

**Your turn: write the prompt.** Tell Claude to add a hook in `framework.py` that runs before each model call and prints the message count and the tokens used so far.

> In `framework.py`, add a `@before_model` hook that prints the number of messages in `state["messages"]` and the total tokens used so far (the sum of `usage_metadata["total_tokens"]` over the `AIMessage`s). Pass it as `middleware=[...]`.

Check: read `framework.py`: a function under `@before_model`, passed to `create_agent` as `middleware=[...]`. Then run it again: one `before_model` line per model call, two in all, printed above the `Turn 1` summary.

**c. Add a checkpointer:** so a second turn remembers the first. Run `uv run lab agent_anatomy_101 framework.py --offline --memory` before you change anything. The second turn asks "What was the total of that order again?", and the agent asks which order: each `invoke` starts fresh.

**Your turn: write the prompt.** Tell Claude to give the agent in `framework.py` a memory between turns: an in-memory checkpointer.

> In `framework.py`, pass `checkpointer=InMemorySaver()` (from `langgraph.checkpoint.memory`) to `create_agent`.

Check: read `build_agent`: `create_agent` gets `checkpointer=InMemorySaver()`. Then run `--memory` again: the second turn answers $95.90, and the conversation holds 7 messages. The plumbing passes the same `thread_id` on both turns.

### Step 10: Part 4, write your own tool (live only)

**Goal:** write a tool yourself, and see what the model is sent about it (lecture slide 9: the model only asks for a tool; your code runs it).

**Look first:** the question "How many orders has the customer of order 4417 placed?" needs a tool the agent does not have: `lookup_order` gives the customer's id (`C-A`), but nothing lists a customer's orders. In `starter.py`, `TOOLS` holds two tool names.

**Predict first:** the model never sees your tool's code. What does it see, and how does it choose the arguments?

**a. Write the tool:** a function the model can ask for, with a docstring that says what it returns.

**Your turn: write the prompt.** Tell Claude to write a new tool in `starter.py` that lists every order of one customer (id, status, total), and to give it a docstring the model can read.

> In `starter.py`, write a tool `customer_orders(customer_id: str) -> str` with the `@tool` decorator from `langchain_core.tools`. Its docstring says what it returns. It reads `Store().db` (`from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.shop import Store`) and returns, as JSON, the `order_id`, `status`, and `total_cents` of every order with that `customer_id`. Change nothing else.

Check: read `customer_orders`: `@tool`, a docstring, and the three fields as JSON.

**b. Give it to the agent:** the tool itself goes in `TOOLS`, beside the two names.

**Your turn: write the prompt.** Tell Claude to give the agent your new tool: the tool itself, not its name, goes at the end of `TOOLS`.

> In `starter.py`, add the tool `customer_orders` itself (not its name) to the end of `TOOLS`, and change `TOOLS`'s type to `list`. Change nothing else.

Check: read `TOOLS`: the two names, then `customer_orders`, and the type `list`.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, write a tool `customer_orders(customer_id: str) -> str` with the `@tool` decorator from `langchain_core.tools`. Its docstring says what it returns. It reads `Store().db` (`from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.shop import Store`) and returns, as JSON, the `order_id`, `status`, and `total_cents` of every order with that `customer_id`. Add the tool itself (not its name) to the end of `TOOLS`, and change `TOOLS`'s type to `list`.
```

**Nothing to match:** this step runs live only. Offline has no recording for your tool: a new tool changes every request.

Check: run it live (it costs about $0.001):

```bash
uv run lab agent_anatomy_101 starter.py --ask "How many orders has the customer of order 4417 placed?"
```

The first line says `your own prompt or tools`. You see a call to `lookup_order`, then a call to `customer_orders` with `{'customer_id': 'C-A'}`, and an answer of 4 orders. Then read what the model is sent about your tool: in Python, `from langchain_core.utils.function_calling import convert_to_openai_tool` and print `convert_to_openai_tool(customer_orders)`. The name, the docstring, and the argument types are all the model knows.

## Open challenge (no solution)

Your step budget stops the runaway loop after 5 steps, but it would also stop a real task that needs 6. Write a guardrail that stops `order_history` loops without a fixed step count, for example a token or dollar budget per turn, or a check that notices the agent is paging through history it has already been shown. Show it on `--runaway`, and show that the refund question still works. Your own code paths run live, so they cost real money: keep the plumbing's ceiling in place.
