"""Solution, core Part 6 (step 7) and stretch Part 10: a proposer that reads failing traces and
writes typed suggestions.

It runs the agent starter.py describes on the cases you name (3 runs each), keeps the runs that
did not pass, and shows them to a stronger model (Sonnet 5.5) with the whole system: the system
prompt, the tool definitions, the database schema, the policies, and the rules in code. The
model returns typed suggestions, each for one change to one lever, citing the case IDs it is
meant to fix. You review them; the harness tests them.

    uv run lab eval_hillclimbing proposer.py --offline --case guest_balance --case reminder_letter ...
    uv run lab eval_hillclimbing proposer.py --offline --start ...              # Part 10: the shipped agent
    uv run lab eval_hillclimbing proposer.py --offline --without database ...   # Part 10: a smaller menu
    uv run lab eval_hillclimbing proposer.py --offline --no-layers ...          # Part 10: no layers, no questions
    uv run lab eval_hillclimbing proposer.py --offline --roadmap roadmap.md ... # Part 10: the instructor's note

Yours (Step 17, item 2): leaks_eval, a check that rejects a suggestion containing text from an
eval case.
"""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, create_model

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    RUNS,
    Agent,
    agent_of,
    lab_tools,
    live_model,
    load_set,
    parse,
    recording,
    scored,
    system_text,
    tools_for,
    with_fixes,
)
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import Store
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.traces import one_trace
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    Case,
    LabModel,
    NoRecording,
    Recording,
)

PROPOSER_ID = "anthropic/claude-sonnet-5.5"
PROPOSER_REASONING = "medium"
PROPOSER_MAX_TOKENS = 6000
LEVERS = (
    "prompt",
    "tool_edit",
    "tool_add",
    "tool_remove",
    "database",
    "policy",
    "rule",
    "flow",
    "fix_eval",
)
HUMAN = {"database", "policy", "fix_eval"}


class Suggestion(BaseModel):
    """One change to one lever, with the failing cases it is meant to fix."""

    lever: Literal[
        "prompt",
        "tool_edit",
        "tool_add",
        "tool_remove",
        "database",
        "policy",
        "rule",
        "flow",
        "fix_eval",
    ]
    target: str = Field(description="which prompt section, tool, table, or policy")
    change: str = Field(description="the edit itself, or the recommendation")
    rationale: str = Field(description="what in the traces points to this lever")
    evidence: list[str] = Field(description="case IDs it is meant to fix")
    risk: str = Field(description="what it could break")
    needs_human: bool = Field(description="true for database, policy, and fix_eval")


def suggestion_model(levers: tuple[str, ...]) -> type[BaseModel]:
    """The Suggestion schema with only these levers on the menu, and its list wrapper."""
    fields: dict[str, Any] = {"lever": (Literal[levers], ...)}
    for name, f in Suggestion.model_fields.items():
        if name != "lever":
            fields[name] = (f.annotation, Field(description=f.description))
    make: Any = create_model
    one = make("Suggestion", __doc__=Suggestion.__doc__, **fields)
    return make(
        "Suggestions",
        __doc__="One to three suggestions for this cluster.",
        suggestions=(list[one], ...),
    )


LAYERS = """\
How to diagnose. Draw the system as a stack. From the top: the prompt, the tools, the data, the
business decision, the eval's expected answer. A rule in code stands beside the tools. A failure
at one layer can't be fixed at a layer above it, so diagnose from the bottom up and stop at the
first "no":
1. Is the expected answer right? No: fix_eval.
2. Has someone decided what the right behavior is? No: a missing policy. It needs a person.
3. Was the information reachable? No: the data is missing, mislabeled, or too slow to fetch:
   database.
4. Could the model get it in one obvious call and read the result easily? No: tool_edit or
   tool_add (or tool_remove, for a near-duplicate).
5. Did the model know what was wanted? No: prompt.
One question outside the order: must this never happen, even once? Yes: a rule in code, whatever
else you also change. A whole group of requests with one fixed path, or a step that gets
skipped, is a flow change.
"""

INSTRUCTIONS = """\
You read failing traces from a clinic's patient-services agent, one cluster of failures at a
time, and propose changes to the system. Each suggestion is one change to one lever.

{layers}
Rules for your suggestions:
- Cite the case IDs each suggestion is meant to fix, in `evidence`. A suggestion with no evidence
  is discarded.
- Set needs_human to true for database, policy, and fix_eval: those go to a person who owns
  them.
- Give one to three suggestions, the most likely fix first.
"""


def tool_lines(tools: list[Any]) -> list[str]:
    lines = []
    for t in tools:
        args = t.args_schema.model_json_schema().get("properties", {}) if t.args_schema else {}
        sig = ", ".join(f"{k}: {v.get('type', v.get('anyOf', 'any'))}" for k, v in args.items())
        lines.append(f"- {t.name}({sig}): {' '.join((t.description or '').split())}")
    return lines


def rule_doc(middleware: Any) -> str:
    """A rule's own docstring: what it enforces, as its author wrote it. A @wrap_tool_call rule
    keeps the function it wraps in a closure; read that function's docstring, not the class's."""
    hook = getattr(type(middleware), "wrap_tool_call", None)
    for cell in getattr(hook, "__closure__", None) or ():
        if callable(cell.cell_contents) and cell.cell_contents.__doc__:
            return " ".join(cell.cell_contents.__doc__.split())
    return " ".join((type(middleware).__doc__ or "").split())


def system_description(agent: Agent) -> str:
    """The current system as the proposer sees it: prompt, tools, schema, policies, rules."""
    store = Store()
    if agent.owner_changes:
        lab_tools.ship_owner_changes(store, index=agent.owner_index, policy=agent.owner_policy)
    schema = [
        r["sql"]
        for r in store.rows(
            "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type DESC, name"
        )
    ]
    policies = store.rows("SELECT * FROM policies")
    rules = [f"- {getattr(m, 'name', type(m).__name__)}: {rule_doc(m)}" for m in agent.middleware]
    return "\n".join(
        [
            "## The system prompt",
            system_text(agent.prompt),
            "",
            "## The tools",
            *tool_lines(tools_for(agent, store)),
            "",
            "## The database schema",
            *schema,
            "",
            "## Policies",
            *(
                [json.dumps(p, ensure_ascii=False) for p in policies]
                or ["(the policies table is empty)"]
            ),
            "",
            "## Rules in code (middleware that runs before every tool call)",
            *(rules or ["(none)"]),
        ]
    )


def failing_traces(agent: Agent, cases: list[Case], rec: Recording, live: Any) -> list[str]:
    """Each run that did not pass, as a trace with its case ID; for a case with no expected
    answer, every run, with what it decided."""
    out = []
    for case in cases:
        for run in range(RUNS):
            lines, ok, writes = one_trace(agent, case, run, rec, live)
            if scored(case) and ok:
                continue
            what = "no expected answer" if not scored(case) else "failed"
            wrote = "; ".join(json.dumps(w) for w in writes) or "nothing"
            out += [f"### case {case.id}, run {run + 1} ({what}; wrote {wrote})", *lines, ""]
    return out


def leaks_eval(suggestion: Any, cases: list[Case]) -> bool:
    """Step 17, item 2: True if the suggestion's change contains text from an eval case (a case
    ID, an expected value, or a run of five words from a patient's message)."""
    change = " ".join(suggestion.change.lower().split())
    for case in cases:
        if case.id.lower() in change:
            return True
        for check in case.check:
            values = [check.get("value"), *[v for g in check.get("groups", []) for v in g]]
            if any(v and len(str(v)) >= 4 and str(v).lower() in change for v in values):
                return True
        words = str(case.input).split("\n\n", 1)[-1].lower().split()
        if any(" ".join(words[k : k + 5]) in change for k in range(len(words) - 4)):
            return True
    return False


def propose(
    agent: Agent,
    cases: list[Case],
    *,
    levers: tuple[str, ...] = LEVERS,
    layers: bool = True,
    roadmap: str = "",
    rec: Recording | None = None,
    live: Any = None,
    proposer_live: Any = None,
    reuse: bool = False,
) -> list[Any]:
    """Ask the proposer for suggestions on one cluster of cases."""
    rec = rec or recording()
    traces = failing_traces(agent, cases, rec, live)
    instructions = INSTRUCTIONS.format(layers=LAYERS if layers else "")
    parts = [system_description(agent), "", "## Failing traces", *traces]
    if roadmap:
        parts += ["", "## What is coming (the team's roadmap)", roadmap.strip()]
    model = LabModel(
        recording=rec,
        live=proposer_live,
        settings={
            "proposer": PROPOSER_ID,
            "max_tokens": PROPOSER_MAX_TOKENS,
            "reasoning": PROPOSER_REASONING,
        },
        reuse_recorded=reuse,
    )
    schema = suggestion_model(levers)
    asked = model.with_structured_output(schema, method="json_schema")
    out = asked.invoke([("system", instructions), ("human", "\n".join(parts))])
    return list(out.suggestions)  # type: ignore[attr-defined]


def proposer_model() -> Any:
    return get_chat_model(
        PROPOSER_ID, reasoning={"effort": PROPOSER_REASONING}, max_tokens=PROPOSER_MAX_TOKENS
    )


def card_lines(suggestions: list[Any], cases: list[Case]) -> list[str]:
    lines = []
    for n, s in enumerate(suggestions, 1):
        flags = []
        if not s.evidence:
            flags.append("NO EVIDENCE: discard")
        if leaks_eval(s, cases):
            flags.append("CONTAINS EVAL TEXT: reject")
        lines += [
            f"--- suggestion {n}: {s.lever} -> {s.target}"
            + (" (needs a person)" if s.needs_human else "")
            + (f"   [{'; '.join(flags)}]" if flags else ""),
            f"  change:    {' '.join(s.change.split())}",
            f"  rationale: {' '.join(s.rationale.split())}",
            f"  evidence:  {', '.join(s.evidence) or '(none)'}",
            f"  risk:      {' '.join(s.risk.split())}",
            "",
        ]
    return lines


def main() -> None:
    def extra(p):
        p.add_argument("--without", action="append", default=[], help="take a lever off the menu")
        p.add_argument(
            "--no-layers", action="store_true", help="leave out the layers and questions"
        )
        p.add_argument("--roadmap", type=Path, help="a roadmap note to add to the proposer's input")
        p.add_argument(
            "--start", action="store_true", help="use the shipped agent, checkpoints/start.py"
        )

    args = parse("Ask the proposer for suggestions on one cluster of dev cases.", extra)
    if not args.case:
        raise SystemExit("Name the cluster's cases: --case <id> --case <id> ...")
    if args.start:
        from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.checkpoints import start

        agent = agent_of(start)
    else:
        agent = agent_of(starter)
    cases = [with_fixes(c, agent) for c in load_set("dev", args.case)]
    levers = tuple(lv for lv in LEVERS if lv not in args.without)
    live = None if args.offline else live_model(agent.reasoning)
    roadmap = args.roadmap.read_text(encoding="utf-8") if args.roadmap else ""
    try:
        suggestions = propose(
            agent,
            cases,
            levers=levers,
            layers=not args.no_layers,
            roadmap=roadmap,
            live=live,
            proposer_live=None if args.offline else proposer_model(),
        )
    except NoRecording:
        raise SystemExit(
            "NO RECORDING: offline replays only the proposer runs the lab recorded. Your agent, "
            "cases, options, or roadmap note differ from the step's: compare with LAB.md, or "
            "drop --offline to run your version live."
        ) from None
    print(f"{len(suggestions)} suggestions for {', '.join(c.id for c in cases)}")
    print(f"levers on the menu: {', '.join(levers)}\n")
    print("\n".join(card_lines(suggestions, cases)))


if __name__ == "__main__":
    main()
