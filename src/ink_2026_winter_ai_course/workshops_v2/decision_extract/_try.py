"""The "Try the application" page for this lab: one of Steppe Freight's exception emails, run
through both pipelines the lab compares. You can edit the email and run it again, to see what
changes a fact, an action, or a probability. You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=decision_extract

The LLM-only pipeline is the one recorded for you (Haiku 5.5, thinking off). The mixed pipeline
is the one you build in Part 2: the extraction model with the five fields, and the decision
model with the action and severity questions (checkpoints/step_3.py), with no cascade and no
company rules.

An email exactly as the lab ships it replays its recorded run: no key, no cost. An edited email
runs live on your key (about $0.0005).
"""

from concurrent.futures import ThreadPoolExecutor
from functools import cache
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.decision_extract import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.decision_extract.checkpoints import step_3
from ink_2026_winter_ai_course.workshops_v2.decision_extract.freight import (
    COMPANY,
    FACTS,
    SEVERITIES,
    Email,
    load_emails,
)
from ink_2026_winter_ai_course.workshops_v2.decision_extract.prompts import (
    ACTION_OPTIONS,
    SEVERITY_LEVELS,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness import NoRecording
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import NEEDS_KEY, TryError

FACT_NOTES = {
    "shipment_id": "The shipment number",
    "weight_kg": "Total weight in kilograms",
    "days_late": "Days late (0: on time; empty: never arrived)",
    "claim_usd": "Quote to replace damaged goods, in US dollars",
    "po_number": "The receiver's purchase order number",
}


@cache
def _emails() -> dict[str, Email]:
    return {e.id: e for e in load_emails()}


@cache
def _models(live: bool) -> tuple[lab.ForwardPass, lab.LLMSteps]:
    """The two model clients. Not live: recordings only. Live: a recorded request still replays,
    and nothing is saved."""
    return lab.ForwardPass("live" if live else "offline"), lab.LLMSteps(record=live)


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    return {
        "kind": "record",
        "company": COMPANY,
        "about": (
            f"{COMPANY} is a road carrier between Almaty, Astana, and Shymkent. Every exception "
            "email (late, damaged, short, or lost goods) needs five facts pulled from it, then "
            "one action under the policy. The lab compares two ways to do that. Pick an email "
            "and run it, then change a number and run it again."
        ),
        "lesson": "decision_extract.html",
        "live_cost": "about $0.0005 per run",
        "record_label": "Exception email",
        "cases_label": "The lab's 24 emails",
        "cases": [{"id": e.id, "text": e.text, "who": None} for e in _emails().values()],
        "facts": [{"id": f, "note": FACT_NOTES[f]} for f in FACTS],
        "options": {
            "action": [{"id": k, "note": v} for k, v in ACTION_OPTIONS.items()],
            "severity": [
                {"id": level.split(":")[0].strip(), "note": level.split(":", 1)[1].strip()}
                for level in SEVERITY_LEVELS
            ],
        },
        "hint": (
            "Edits to try on FX-40817: change the quote from 1,850 USD to 480 USD (the policy's "
            "limit is 500 USD), or delete the sentence about the crushed pallets."
        ),
    }


def _probabilities(answer: dict[str, Any], question: str) -> dict[str, float]:
    """One decision answer's probability per option, keyed by the option's short name."""
    out: dict[str, float] = {}
    for key, p in (answer.get("probabilities") or {}).items():
        level = SEVERITIES[int(key)] if key.isdigit() else key.split(":")[0].strip()
        out[level if question == "severity" else key] = round(float(p), 4)
    return out


def run(text: str, case: str | None) -> dict[str, Any]:
    """Run one email through the LLM-only pipeline and the mixed pipeline."""
    shipped = _emails().get(str(case)) if case else None
    live = shipped is None or shipped.text.strip() != text
    email = Email(shipped.id if shipped else "edited", text, {}, False, "")
    if live:
        try:
            lab.get_api_key()
        except RuntimeError as e:  # no key in the environment or .env
            raise TryError(
                "needs_key", NEEDS_KEY.replace("A message you type", "An edited email")
            ) from e
    try:
        forward, llm = _models(live)
        steps = lab.Lab(forward, llm, [], 1)  # what a checkpoint's extract() and decide() take
        with ThreadPoolExecutor(3) as pool:  # the three calls wait side by side
            llm_call = pool.submit(llm.facts_and_decision, email, 0, thinking="off", rules=False)
            extraction = pool.submit(step_3.extract, steps, email, 0)
            decided = pool.submit(step_3.decide, steps, email, 0)
            both, facts, decision = llm_call.result(), extraction.result(), decided.result()
        raw = forward._call(  # the same request again (kept from the call above): every probability
            "decisions",
            {"model": step_3.DECIDE_MODEL, "state": text, "questions": step_3.DECIDE_QUESTIONS},
            0,
        )["response"]["answers"]
    except NoRecording as e:
        raise TryError("no_recording", str(e)) from e
    except lab.ForwardError as e:
        raise TryError("error", str(e)) from e
    except Exception as e:
        raise TryError("error", f"{type(e).__name__}: {str(e)[:600]}") from e
    return {
        "live": live,
        "pipelines": [
            {
                "name": "LLM only",
                "how": "One chat model reads the email, pulls the facts, and decides, in one call.",
                "models": ["Haiku 5.5, thinking off"],
                "facts": {f: both.answers.get(f) for f in FACTS},
                "action": both.answers.get("action"),
                "severity": both.answers.get("severity"),
                "seconds": round(both.latency_s, 2),
                "cost": both.cost,
            },
            {
                "name": "Mixed",
                "how": (
                    "An extraction model pulls the facts. A decision model gives a probability "
                    "for each option. Both read the email once, side by side."
                ),
                "models": [
                    f"extraction: {step_3.EXTRACT_MODEL}",
                    f"decision: {step_3.DECIDE_MODEL}",
                ],
                "facts": {f: facts.answers.get(f) for f in FACTS},
                "action": decision.answers.get("action"),
                "severity": decision.answers.get("severity"),
                "probabilities": {q: _probabilities(a, q) for q, a in raw.items()},
                "seconds": round(max(facts.latency_s, decision.latency_s), 2),
                "cost": round(facts.cost + decision.cost, 8),
            },
        ],
    }
