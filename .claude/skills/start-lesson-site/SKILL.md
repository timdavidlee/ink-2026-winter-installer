---
name: start-lesson-site
description: Start the local lesson site (the lesson pages and the live lab tracker) and give the participant the links to open. Use when the participant asks to open the lessons, the lesson site, a lesson page, or the lab tracker. Takes an optional lab name, to link straight to that lab.
argument-hint: "[lab name]"
allowed-tools: Bash(uv run lab-site *), Bash(uv run lab-site), Bash(curl -s -o /dev/null -w * http://127.0.0.1:*)
---

# Start the lesson site

The participant typed: `/start-lesson-site $ARGUMENTS`

The lesson site runs on the participant's own computer. It serves the lesson pages and the lab tracker, and it reads the lab files as they are now. It needs no API key and makes no model calls.

## 1. Is it running already?

```bash
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8602/lab.html
```

If this prints `200`, the site is running: skip to step 3. Don't start a second one.

## 2. Start it

Run this **in the background**, from any folder of the repository, so that Claude Code stays free:

```bash
uv run lab-site
```

Then run the check from step 1 again. If it does not print `200`:

- **"Address already in use"** in the site's output: another program has port 8602. Start the site on another port with `uv run lab-site --port 8700`, and use that port in every link below
- **`uv: command not found`:** point the participant to "Common problems" in `SETUP-macos-linux.md` or `SETUP-windows.md`

## 3. Give the links

Don't open a browser. Give the links for the participant to click:

- The jump page, with every session: http://127.0.0.1:8602/
- With a lab name, also that lab's pages:
  - its lesson page: `http://127.0.0.1:8602/<lab folder>.html`
  - its tracker: `http://127.0.0.1:8602/lab.html?lab=<lab name>`
  - its "Try the application" page, for the six labs that have one: `http://127.0.0.1:8602/try.html?lab=<lab folder>`
- With no lab name, the tracker's list of labs: http://127.0.0.1:8602/lab.html

The lab folders are `agent_anatomy_101`, `agent_flows`, `agent_optimization`, `code_review`, `decision_extract`, `eval_driven_ai_design`, `eval_hillclimbing`, `flow_patterns`, `hallucination`, `mcp`, `product_specs`, `search_and_agents`, and `tool_management`. The lab name is the same word as the folder, with one exception: Agent Flows has the page `agent_flows.html` and the tracker `lab.html?lab=agent_flows_v2`. Flow Patterns has the lesson page `agent_flow_and_optimization_overview.html`; its tracker is `lab.html?lab=flow_patterns`.

Two labs have a lesson page and no tracker: `decision_extract` and `product_specs`. Give only the lesson page for them.

Six labs have a "Try the application" page: `agent_anatomy_101`, `agent_optimization`, `hallucination`, `mcp`, `eval_hillclimbing`, and `decision_extract`. On it, the lab's own requests replay with no key, and a message the participant types runs live on their key.

End with one line: the site runs until Claude Code closes, and the participant can ask to stop it.
