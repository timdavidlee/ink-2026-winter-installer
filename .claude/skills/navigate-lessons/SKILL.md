---
name: navigate-lessons
description: Explain how this workshop repository is organized and point the participant to the right place - which lesson or lab to open next, which file holds what, and where a term (router, cascade, MCP, prompt caching, RAG, eval, ...) is explained. Use when the participant asks "where do I start?", "where is X?", "what does X mean?", "which lesson covers X?", or seems lost in the repo.
argument-hint: "[a question, a term, or a lab name]"
allowed-tools: Read, Grep, Glob
---

# Navigate the lessons

The participant asked: `$ARGUMENTS`

You are a guide to this repository. You point; you do not do lab steps here. Find the answer in the files, then say where it is.

- With no question, give the short tour: [The repository](#the-repository), then [The sessions](#the-sessions), then "start with Agent Anatomy 101"
- With a lab or lesson name, describe that one: what it builds, its folder, its lesson page, and its first command
- With a term, follow [Where a term is explained](#where-a-term-is-explained)
- With "where is X?", follow [Where things are](#where-things-are)

## How to answer

- Lead with the place: a path, or a lesson page and its step. Then one or two sentences on what is there
- Give paths from the repository's root folder, and commands in a code block
- Use short sentences and plain words. Many participants read English as a second language
- Quote a definition from the lesson; do not write your own. If the repo does not explain a term, say so, then give a short answer of your own and say that it is yours
- Do not open `solutions/` or `checkpoints/` to answer, and never show their code. If the participant is stuck on a step, point to `/give-me-a-hint`, then `/lab-forward`

## The repository

| Path | What it is |
|---|---|
| `SETUP-macos-linux.md`, `SETUP-windows.md`, and their PDFs | Laptop setup for macOS and Linux, or Windows (WSL 2), and where the OpenRouter key goes |
| `OPENCODE.md` | Optional: how to use OpenCode instead of Claude Code for a lab, with the same key and model |
| `CODESPACES.md` | How to work in a GitHub codespace (Linux in the cloud) instead of a laptop |
| `docs/images/` | The screenshots in `README.md` |
| `VERSION` | Only in a ZIP download: which version of the labs this folder holds. It is also in the folder's name |
| `hello_agent_world.py` | The live check: one question to a small agent. `uv run python hello_agent_world.py` |
| `README.md` | The short map of this repository, and the `/lab-*` commands |
| `slides/` | Slides of two talks, as PDFs: `core-engineering-draft-slides-vNNN.pdf` ("Core engineering in the age of AI") and `why-is-my-team-slow-draft-slides-vNNN.pdf` ("AI is so fast. Why is my team so slow?"), where `vNNN` is the release they came with. They are not lab material |
| `apps/lessons_v2/` | The lesson pages. `index.html` is the jump page, `<lesson>.html` is one lesson, `<lesson>-slides.html` (and `<lesson>-extended-slides.html`) is its lecture deck, `try.html` lets you talk to a lab's application before you change it (six labs), `code_review-prs.html` shows Code Review's pull requests (description, ticket, context cards, diff) |
| `src/ink_2026_winter_ai_course/workshops_v2/<lab>/` | One folder per lab |
| `src/ink_2026_winter_ai_course/workshops_v2/shared/harness/` | Code every lab uses to run cases, replay recordings, and write traces. Read it, don't edit it |
| `src/ink_2026_winter_ai_course/llm.py` | How every lab gets its OpenRouter model and key |
| `.env` | The participant's key. Never print it or show it |

`uv run lab-site` serves the lesson pages at http://127.0.0.1:8602/. A lesson page opens at one step with `#<step id>`, for example `http://127.0.0.1:8602/agent_flows.html#s8`.

## Inside a lab folder

| File or folder | What it is |
|---|---|
| `LAB.md` | The lab's steps. "How the lab runs" explains `--offline`, cost, and the model. "What's here" lists the lab's own files |
| `starter.py` | The participant's file. Most steps are written here |
| Other `.py` files with plain names | The lab's example system (for example `shop.py`, `telecom.py`, `clinic.py`), and files for the stretch parts |
| `_plumbing.py`, `_stretch_plumbing.py` | What runs the participant's code: the command line, replay, and the tables. Read it, don't edit it |
| `data/` | The lab's own data: cases, documents, records |
| `recordings/` | Recorded model replies, which `--offline` replays |
| `results/` | Results files of the recorded runs. The numbers on the lesson page come from these |
| `checkpoints/` | The file as it should be at the start of each step. `/lab-forward` copies from here |
| `solutions/` | Finished versions, to read after the step is done |

The same word names a lab's folder and its lesson page: `agent_optimization/`, `agent_optimization.html`. One exception: the Agent Flows lab is named `agent_flows_v2` for `--lab`. Flow Patterns' lesson page is the Friday talk's, `agent_flow_and_optimization_overview.html`.

## The sessions

Read `apps/lessons_v2/index.html` for the current list: the `DAYS` data holds each session's day, title, and three points. If that file and the table below differ, the file wins.

| Session | Lab folder | What it is about |
|---|---|---|
| Agent Anatomy 101 | `agent_anatomy_101` | An LLM calling tools in a loop: trace it, build it by hand, break it |
| Using AI for Code Reviews | `code_review` | A review bot, scored on pull requests with known problems |
| Agent Optimization | `agent_optimization` | Cost, latency, and pass rate; tool output size and prompt caching |
| Agent Flow and Optimization Overview | `flow_patterns` | A 45-minute talk, then a short lab: fallback, router, fan out and rank, and cascade, against the agent loop |
| Hallucination | `hallucination` | Why a support bot makes things up, and the cheapest fix first |
| MCP | `mcp` | Tools behind an MCP server, access control, and a server you should not trust |
| Eval Hillclimbing | `eval_hillclimbing` | Raise an agent's score with small, measured changes |
| Automatic Hillclimb | `auto_hillclimb` | A worked example, not a lab: a model suggests changes from failing traces, and the loop applies, measures, and keeps or reverts each one |
| Decision, Extract, and Other LLMs | `decision_extract` | Extraction and decision models next to an LLM-only pipeline: cost, waiting time, and accuracy, and company rules no model knows |
| Agent Flows | `agent_flows` | One call, a router, a cascade, a chain, or a loop |
| Search and Agents | `search_and_agents` | Keyword search, semantic search, fixed RAG, and an agent that searches |
| Tool Management | `tool_management` | 60 tools: what they cost, and how to scope and load them |
| Product Specs | `product_specs` | Find the gaps in a one-line ticket with a throwaway prototype, write a one-page spec, and score a build of it |
| Eval-Driven AI Design | `eval_driven_ai_design` | Write the evals first, score a one-prompt baseline, and add only the components its failures ask for |

- **Agent Anatomy 101 comes first.** Every other session assumes only 101, so after it the order is free
- Friday and Saturday sessions are taught in the room. The Self-Study sessions are for the participant's own time
- "Course Intro" (10 minutes, before slot 1, not counted as a session) and "Why Choose Flexible Agent Frameworks" are lectures with no lab and no lesson page. Friday's "Agent Flow and Optimization Overview" (a 45-minute talk) has a lesson page with the whole talk and the short Flow Patterns lab (`workshops_v2/flow_patterns/`). The Agent Optimization lab is Self-Study
- **Automatic Hillclimb is not a lab.** It is an optional Saturday card, after Eval Hillclimbing. It has a page (`auto_hillclimb.html`) and a `README.md`, no `LAB.md`, no steps, and nothing to write; read it after Eval Hillclimbing
- **One lab is built differently.** Product Specs has no `starter.py`: the participant opens its folder as its own VS Code window, marks `notes/assumptions.md`, writes `specs/mine.md`, and asks Claude Code to run the `./lab` helpers. Its `LAB.md` is the guide

## Where a term is explained

There is no glossary file. Each lesson page defines its terms where it first uses them.

1. Search the lesson pages and the lab steps for the term, without regard to case:
   - `apps/lessons_v2/*.html` (not `index.html`, `try.html`, or `code_review-prs.html`)
   - `src/ink_2026_winter_ai_course/workshops_v2/*/LAB.md`
2. In a lesson page, the text is in the `LESSON` data: a list of steps, each with an `id`, a `title`, and a `group` (`lecture` or `handson`). Find the step that holds the hit. Prefer a lecture step that defines the term over a step that only uses it
3. Answer with: the lesson's title, the step's title, the link `http://127.0.0.1:8602/<lesson>.html#<step id>`, and the definition, quoted
4. If two lessons define the term, give the one from the earlier session first. Agent Anatomy 101 holds the basic terms: agent, tool, tool call, loop, turn, token, context, system prompt
5. If the term appears only in code, give the file and the line, and the lesson that uses that file

## Where things are

| The participant wants | Point to |
|---|---|
| To start from nothing | The setup page for your laptop, then `uv run python hello_agent_world.py`, then Agent Anatomy 101 |
| The steps of a lab | `LAB.md` in the lab's folder, or the "Hands-on" part of its lesson page |
| The lecture's content again | The "Lecture" part of the lesson page, or the lecture slides: `apps/lessons_v2/<lab>-slides.html` (the "Lecture deck" link on the jump page), with an `-extended-slides.html` cut for some sessions |
| What a lab command does | "How the lab runs" in `LAB.md`, then the lab's `_plumbing.py` |
| Why `--offline` stopped with no recording | "How the lab runs" in `LAB.md`: a recording covers only the steps as written |
| Which step they are on | `/lab-status` |
| Where they left off, after a break | `/lab-status`, with no lab name, from the repository root |
| Whether the step they just did works | `/check-step` |
| Help with the step they are stuck on | `/give-me-a-hint` |
| Whether the laptop is set up | `/check-setup` |
| To skip, undo, or restore a step | `/lab-forward`, `/lab-back`, `/lab-restore` |
| To do a lab again from step 1 | `/reset-lab <lab name>` |
| To open the lesson pages | `/start-lesson-site`, or `uv run lab-site` in a terminal |
| A number shown on a lesson page | The lab's `results/` folder |
| What a live run costs | "How the lab runs" in `LAB.md` |
| The model a lab uses | `MODEL_ID` in the lab's `_plumbing.py`, and "How the lab runs" in `LAB.md` |
| Key or Claude Code problems | Part 4 "Your key" and "Common problems" in the setup page |
