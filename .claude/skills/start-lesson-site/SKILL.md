---
name: start-lesson-site
description: Start the local lesson site (the lesson pages and the "Try the application" pages) and give the participant the links to open. Use when the participant asks to open the lessons, the lesson site, or a lesson page. Takes an optional lab name, to link straight to that lab.
argument-hint: "[lab name]"
allowed-tools: Bash(uv run lab-site *), Bash(uv run lab-site), Bash(curl -s -o /dev/null -w * http://127.0.0.1:*)
---

# Start the lesson site

The participant typed: `/start-lesson-site $ARGUMENTS`

The lesson site runs on the participant's own computer. It serves the lesson pages and the "Try the application" pages. It needs no API key; only a message sent on a "Try the application" page makes a model call.

## 1. Is it running already?

```bash
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8602/api/labs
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
  - its "Try the application" page, for the seven labs that have one: `http://127.0.0.1:8602/try.html?lab=<lab folder>`

The lab folders are `agent_anatomy_101`, `agent_flows`, `agent_optimization`, `code_review`, `decision_extract`, `eval_driven_ai_design`, `eval_hillclimbing`, `flow_patterns`, `hallucination`, `mcp`, `product_specs`, `search_and_agents`, and `tool_management`. The lesson page has the folder's name, with one exception: Flow Patterns has the lesson page `agent_flow_and_optimization_overview.html`.

Seven labs have a "Try the application" page: `agent_anatomy_101`, `agent_optimization`, `hallucination`, `mcp`, `eval_hillclimbing`, `decision_extract`, and `agent_flows`. On most, the lab's own requests replay with no key, and a message the participant types runs live on their key. On `agent_flows`, `eval_hillclimbing`, and `mcp`, every message runs the participant's own `starter.py` live on their key.

End with one line: the site runs until Claude Code closes, and the participant can ask to stop it.
