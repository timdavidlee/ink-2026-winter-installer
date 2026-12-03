"""Every prompt and schema the models read. Read them; changing one changes the request, so
`--offline` has no recorded reply for it and stops. Run live to try your own wording.
"""

from typing import Literal

from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.flow_patterns.insurer import COMPANY, TODAY

# --- The agent loop (the baseline, the router's unknown branch, and the cascade) -------------

SYSTEM_PROMPT = (
    f"You are the back-office assistant at {COMPANY}. Staff ask you about claims, policies, "
    f"and payments to providers. Today is {TODAY}. Use the tools; never guess an id, a date, "
    "or an amount. Answer in at most three sentences, and name the ids you used."
)

# --- Part 1: the fallback's extraction call ------------------------------------------------

EXTRACT_PROMPT = (
    "Read a staff member's request about an insurance claim. Copy out only what the request "
    "says that could identify the claim. Leave a field null, or the list empty, if the request "
    "does not say it."
)


class ClaimRef(BaseModel):
    """What a request says about which claim it means."""

    claim_id: str | None = Field(description="A claim id such as C-1042, or null.")
    holder: str | None = Field(description="The policyholder's name as written, or null.")
    policy_id: str | None = Field(description="A policy id such as P-77, or null.")
    words: list[str] = Field(
        description="At most two words from the request that describe the damage or "
        "treatment, such as 'water' or 'knee', lower case."
    )


# --- Part 2: the router ---------------------------------------------------------------------

ROUTER_PROMPT = (
    f"You route requests for the back-office assistant at {COMPANY}. Today is {TODAY}. Pick "
    "the request's intent, copy out the fields it needs, and say how sure you are."
)


class Route(BaseModel):
    """Where one back-office request goes."""

    intent: Literal["claim_status", "provider_total", "unknown"] = Field(
        description="claim_status: the request only asks for the status of one claim. "
        "provider_total: the request only asks how much was paid to one provider in a "
        "period. unknown: anything else, including requests with more than one question."
    )
    claim_id: str | None = Field(description="claim_status: the claim id, such as C-1042.")
    provider: str | None = Field(description="provider_total: the provider's name.")
    start: str | None = Field(description="provider_total: the first day, YYYY-MM-DD.")
    end: str | None = Field(description="provider_total: the last day, YYYY-MM-DD.")
    confidence: float = Field(
        description="How sure you are of the intent and the fields, from 0.0 to 1.0."
    )


# --- Part 3: the rank and answer calls ------------------------------------------------------

RANK_PROMPT = (
    "You rank search results for a staff member's question at an insurer. Pick the results "
    "that help answer the question, best first, at most 3. Use only ids from the list."
)


class Ranked(BaseModel):
    """The best results, best first."""

    ids: list[str] = Field(description="At most 3 result ids, best first.")


ANSWER_PROMPT = (
    f"You answer staff questions at {COMPANY} from search results. Use only the results "
    "given. Answer in at most two sentences and name the ids you used. If the results do "
    "not answer the question, say so."
)
