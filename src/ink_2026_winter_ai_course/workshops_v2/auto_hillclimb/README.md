# Automatic hillclimb

A worked example, not a lab: the Eval Hillclimbing loop with no person in it. A proposer model reads failing traces, the loop applies its suggestions on its own, measures again, and keeps a change only if it helped. The page is [apps/lessons_v2/auto_hillclimb.html](../../../../apps/lessons_v2/auto_hillclimb.html) (served by `uv run lab-site`).

## The scenario

- **Kokzhal Ski Resort** (made up, above Almaty): a guest-services agent answers questions about lift passes, gear rental, the resort, and bookings
- **The agent:** `anthropic/claude-haiku-5.5`, reasoning off, four tools in [resort.py](resort.py). The tools' code is right; their descriptions start thin, and the prompt has one bad line ("answer general questions without calling a tool")
- **The eval:** 22 cases in [data/cases.jsonl](data/cases.jsonl), in four clusters, each run 3 times. A case passes when every run passes
- **Planted failures:** the resort's unusual age bands (`pass_price`), per-day rental prices (`rental_quote`), reference-page topics and the bad prompt line (`resort_info`), and booking IDs typed without their `KZ-` prefix (`find_booking`)
- **Two failures only a person can fix:** a case whose expected price is out of date (`lift_child_10`) and a student discount no rule supports (`info_student_discount`). They cap the score near 90%

## The loop

| Step | What happens | Where |
|---|---|---|
| Measure | Every case, 3 runs | `measure` in [agent.py](agent.py) |
| Pick a cluster | The cluster with the most failing cases, leaving out cases handed to a person | `pick_cluster` in [loop.py](loop.py) |
| Propose | `anthropic/claude-sonnet-5.5` reads the cluster's failing traces, the prompt, the tool schemas, and `resort.py`, and returns typed suggestions | [proposer.py](proposer.py) |
| Apply | `prompt` and `tool_edit` (new full text for the prompt, a tool, or a `tool.param`) are applied one at a time | `Config.with_text` in [agent.py](agent.py) |
| Keep or revert | Kept if more runs pass and no case regressed (passed every run before, passes none now) | `run_loop` in [loop.py](loop.py) |

- **Skipped:** `tool_code`, `database`, `policy`, `fix_eval` need a person. The loop logs them and stops showing their cases to the proposer
- **Rejected:** a change with no such target, no cited case, no change, or text copied from the eval (a case ID, or five words in a row from a guest's message)

## Commands

```bash
uv run python -m ink_2026_winter_ai_course.workshops_v2.auto_hillclimb.loop --offline   # replay, no key
uv run python -m ink_2026_winter_ai_course.workshops_v2.auto_hillclimb.loop --record    # maintainers: live, about $0.26
uv run python apps/lessons_v2/stamp.py                                                  # maintainers: after a --record
```

- `--record` rewrites [recordings/loop.json](recordings/loop.json) and [results/rounds.json](results/rounds.json). Runs vary, so a new recording can climb differently: check the page after
- `--offline --save-results` rewrites `rounds.json` from the replay, after a change to how results are written
- **Any edit to `resort.py`, the prompt, the tool descriptions, or the proposer's instructions needs a new `--record`.** The proposer reads `resort.py` whole, so even a comment there changes its request, and the offline replay stops at `NoRecording`
- **A keep is a filter, not a proof.** With 3 runs per case, a move of a run or two can be noise: in the recorded run some "fixed" cases sit outside the round's cluster, and round 1's kept change left `lift_adult_today` flaky

## Recorded run (2026-12-04)

| | Cases passing | Kept | Reverted | Skipped |
|---|---|---|---|---|
| Start | 10 of 22 (45%) | | | |
| Round 1, lift passes | 12 of 22 (55%) | 1 | 0 | 1 |
| Round 2, gear rental | 17 of 22 (77%) | 2 | 0 | 0 |
| Round 3, resort information | 19 of 22 (86%) | 2 | 0 | 1 |
| Round 4, bookings | 20 of 22 (91%) | 1 | 1 | 0 |

Cost: $0.26 for the whole run (agent and proposer).

## Status

Ships since 2026-12-04. The jump page links the page from an optional Saturday card, right after Eval Hillclimbing. It is not a lab: no `LAB.md`, no steps, nothing to write. Read the page, then run the replay and read `loop.py`.
