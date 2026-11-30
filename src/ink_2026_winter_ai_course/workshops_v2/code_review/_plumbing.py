"""Plumbing for starter.py and stretch.py: the model (live, or replayed from a recording), the
review schemas, the baseline reviewer, the scoring harness, the recorded pools, and the command
line. You don't need to edit this file.

The harness, in two lines: every PR has an answer key with its planted problems, each a file, a
line range, and the words a finding must use. The harness marks a finding that matches one as a
keyed hit; you label every other finding valid (a real problem nobody planted) or noise.

A recording holds the model's replies from live runs, keyed on the exact request and a run
number. Offline, the same request gets the same reply back, so your own code runs for real and
makes no network call. A request that was never recorded (you changed a prompt or a schema)
stops with a message: run it live to try your own change.
"""

import hashlib
import json
import random
import re
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import BaseModel, PrivateAttr

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.code_review import prs
from ink_2026_winter_ai_course.workshops_v2.shared.console import Tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    CeilingReached,
    LabModel,
    NoRecording,
    Outcome,
    Recording,
    usage_of,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.cases import run_check
from ink_2026_winter_ai_course.workshops_v2.shared.harness.recorder import (
    RecordingModel,
    request_key,
)

MODEL_ID = "anthropic/claude-haiku-5.5"  # the reviewer, in every part
REASONING = {"effort": "none"}  # reasoning off: the cheapest reviewer, and the one the lab tunes
POOL_RUNS = 30  # recorded baseline reviews per PR
RUNS = 10  # reviews per command, for every technique after the baseline
SAMPLES = 1000  # Part 5: groups of five drawn from the pool
SEED = 7  # Part 5: the random draw, fixed so the printed numbers repeat
HERE = Path(__file__).parent
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
POOLS = HERE / "pools"
KEYS = HERE / "answer_keys"
Mode = Literal["live", "record", "offline"]

ONE_LINE_PROMPT = "Review this PR."  # slide 1: the one-line prompt

# Slide 3: the baseline. One call, typed findings, and an empty list is a valid answer.
BASELINE_PROMPT = (
    "You review pull requests for payments-service, the payments API of Tulpar Pay. "
    "Report each problem you find as a finding: the file, the line (the number at the left of "
    "the diff), a severity, what is wrong, and a concrete input or state that makes it go wrong. "
    "Only blocking stops the merge; should_fix and nit do not. If nothing is wrong, return an "
    "empty list of findings: that is a valid answer. The verdict is request_changes if any "
    "finding is blocking, otherwise approve."
)


class Finding(BaseModel):
    file: str
    line: int
    severity: Literal["blocking", "should_fix", "nit"]
    claim: str  # what is wrong
    failure_scenario: str  # concrete input or state that goes wrong


class Review(BaseModel):
    findings: list[Finding]  # may be empty
    verdict: Literal["approve", "request_changes"]


ContextField = Literal[
    "who_uses_it", "traffic", "data", "if_it_fails", "rollout", "urgency", "none"
]


class ContextFinding(Finding):
    context_field: ContextField  # the context field that justifies the severity


class ContextReview(BaseModel):
    findings: list[ContextFinding]
    verdict: Literal["approve", "request_changes"]


class Verdict(BaseModel):
    """The verifier's answer on one finding (Part 5)."""

    real: bool  # True: the finding holds up against the code
    reason: str


# The model: replayed from a recording, or live.


class ReviewModel(LabModel):
    """The lab's model. Identical requests get run numbers 0, 1, 2, ... in the order they arrive,
    so `reviewer.batch([messages] * 5)` records and replays five different reviews. It also
    counts model calls and tokens, and stops at the ceiling."""

    _usage: Counter = PrivateAttr(default_factory=Counter)
    _seen: dict[str, int] = PrivateAttr(default_factory=dict)
    _lock: threading.Lock = PrivateAttr(default_factory=threading.Lock)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        settings = {**self.settings, **kwargs, "stop": stop}
        base = request_key(messages, settings, 0)
        with self._lock:
            self.calls += 1
            if self.calls > self.ceiling:
                raise CeilingReached(
                    f"model call {self.calls} is over the ceiling of {self.ceiling}"
                )
            run = self._seen.get(base, 0)
            self._seen[base] = run + 1
        key = request_key(messages, settings, run)
        if self.reuse_recorded and key in self.recording.replies:
            message = self.recording.get(key)
            result = ChatResult(generations=[ChatGeneration(message=message)])
        else:
            one = RecordingModel(
                recording=self.recording, live=self.live, run=run, settings=self.settings
            )
            result = RecordingModel._generate(one, messages, stop, run_manager, **kwargs)
        used = usage_of(result.generations[0].message)  # type: ignore[arg-type]
        with self._lock:
            self._usage["calls"] += 1
            for k in ("input_tokens", "output_tokens", "cost"):
                self._usage[k] += used[k] or 0
        return result

    @property
    def usage(self) -> dict[str, float]:
        """Model calls, input and output tokens, and cost so far."""
        return dict(self._usage)


def live_model():
    """The live reviewer: ChatOpenRouter(model=MODEL_ID), reasoning off."""
    return get_chat_model(MODEL_ID, reasoning=REASONING)


def make_model(recording: str, mode: Mode, reviews: int = 1) -> ReviewModel:
    """The model for one command that makes `reviews` reviews: replays
    recordings/<recording>.json offline, calls live otherwise. The ceiling is CEILING model calls
    per review. In record mode, a request already recorded replays, and save() writes the file."""
    ceiling = CEILING * reviews
    rec = Recording(RECORDINGS / f"{recording}.json", MODEL_ID)
    return ReviewModel(
        recording=rec,
        live=None if mode == "offline" else live_model(),
        settings={"model": MODEL_ID, "reasoning": REASONING},
        ceiling=ceiling,
        reuse_recorded=mode == "record",  # record on top of the replies kept so far
    )


def save(model: ReviewModel, mode: Mode) -> None:
    """Record mode only: write the replies the model saw to its recording file."""
    if mode == "record":
        RECORDINGS.mkdir(exist_ok=True)
        model.recording.save()


def structured(model: ReviewModel, schema: type[BaseModel]):
    """The model with typed output. method="json_schema" works on Haiku and Sonnet alike."""
    return model.with_structured_output(schema, method="json_schema")


def baseline_messages(pr: int) -> list[BaseMessage]:
    """Slide 3's baseline request: the prompt, then PR n's diff."""
    return [SystemMessage(BASELINE_PROMPT), HumanMessage(prs.diff(pr))]


def _canon(reply: Any) -> str:
    return reply.model_dump_json() if isinstance(reply, BaseModel) else repr(reply)


def batch(runnable: Any, requests: list[Any], concurrency: int = 5) -> list[Any]:
    """runnable.batch(requests), with the replies to identical requests in a fixed order.

    Identical requests get their run numbers in the order the threads reach the model, which
    changes from run to run. Sorting each group of identical requests' replies makes the result
    the same every time, so code that pairs or votes them sends the same requests offline as it
    did when it was recorded. A run that fails comes back as None."""
    out = runnable.batch(requests, config={"max_concurrency": concurrency}, return_exceptions=True)
    for r in out:
        if isinstance(r, (NoRecording, CeilingReached)):
            raise r
    out = [None if isinstance(r, Exception) else r for r in out]
    groups: dict[str, list[int]] = {}
    for i, request in enumerate(requests):
        groups.setdefault(request_key(request, {}, 0), []).append(i)
    for slots in groups.values():
        for i, reply in zip(slots, sorted((out[i] for i in slots), key=_canon), strict=True):
            out[i] = reply
    return out


def review_batch(model: ReviewModel, schema, messages: list[BaseMessage], n: int) -> list[Any]:
    """Run the same request n times in parallel. A run that fails comes back as None."""
    return batch(structured(model, schema), [messages] * n)


# Answer keys and scoring.


@dataclass(frozen=True)
class Seed:
    id: str
    title: str
    check: dict[str, Any]
    words: tuple[str, ...]


def load_key(pr: int) -> list[Seed]:
    """PR n's planted problems, from answer_keys/pr-<n>.json."""
    data = json.loads((KEYS / f"pr-{pr}.json").read_text(encoding="utf-8"))
    return [Seed(s["id"], s["title"], s["check"], tuple(s["words"])) for s in data["seeded"]]


def matches(finding: Finding, seed: Seed) -> bool:
    """A keyed hit: the harness's keyed_finding check (file and line range) passes, and the
    claim or the failure scenario uses one of the seed's words."""
    outcome = Outcome(reply="", tool_calls=[], structured={"findings": [finding]})
    if run_check(seed.check, outcome) is not None:
        return False
    text = f"{finding.claim} {finding.failure_scenario}".lower()
    return any(w in text for w in seed.words)


def finding_id(pr: int, f: Finding) -> str:
    """A short stable id for one finding's text, the key of its valid or noise label."""
    raw = f"{pr}|{f.file}|{f.line}|{f.claim}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


_LABELS: dict[str, str] = {}


def labels() -> dict[str, str]:
    """Recorded findings' labels (valid or noise), from a Sonnet judge run by the maintainers."""
    path = RESULTS / "labels.json"
    if not _LABELS and path.exists():
        _LABELS.update(json.loads(path.read_text(encoding="utf-8")))
    return _LABELS


@dataclass
class Scored:
    """One review against its PR's key."""

    hits: dict[str, Finding] = field(default_factory=dict)  # seed id -> first matching finding
    repeats: int = 0  # more findings on a seed already hit
    others: list[Finding] = field(default_factory=list)

    def label_counts(self, pr: int) -> Counter:
        if pr == 0:  # the clean control: everything it reports is noise
            return Counter(noise=len(self.others))
        got = labels()
        return Counter(got.get(finding_id(pr, f), "unlabeled") for f in self.others)


def score(pr: int, review: Any) -> Scored:
    out = Scored()
    seeds = load_key(pr)
    for f in review.findings if review else []:
        seed = next((s for s in seeds if matches(f, s)), None)
        if seed is None:
            out.others.append(f)
        elif seed.id in out.hits:
            out.repeats += 1
        else:
            out.hits[seed.id] = f
    return out


def summarize(pr: int, reviews: Sequence[Any], usage: dict[str, float] | None = None) -> dict:
    """The numbers one set of reviews of one PR gives: per seed, the runs that caught it; per
    run, findings, keyed hits, valid, noise; verdicts; and calls and tokens per review."""
    ok = [r for r in reviews if r is not None]
    scored = [score(pr, r) for r in ok]
    n = len(ok) or 1
    labels_total: Counter = Counter()
    for s in scored:
        labels_total += s.label_counts(pr)
    caught = {seed.id: sum(seed.id in s.hits for s in scored) for seed in load_key(pr)}
    severity = {
        seed.id: dict(Counter(s.hits[seed.id].severity for s in scored if seed.id in s.hits))
        for seed in load_key(pr)
    }
    out = {
        "pr": pr,
        "runs": len(ok),
        "failed": len(reviews) - len(ok),
        "caught": caught,
        "caught_text": {k: f"{v} of {len(ok)}" for k, v in caught.items()},
        "severity": severity,
        "findings_per_run": round(sum(len(r.findings) for r in ok) / n, 1),
        "others_per_run": round(sum(len(s.others) for s in scored) / n, 1),
        "valid_per_run": round(labels_total["valid"] / n, 1),
        "noise_per_run": round(labels_total["noise"] / n, 1),
        "unlabeled_per_run": round(labels_total["unlabeled"] / n, 1),
        "runs_with_comments": sum(bool(r.findings) for r in ok),
        "verdicts": dict(Counter(r.verdict for r in ok)),
    }
    if usage:
        calls = usage.get("calls", 0) or 1
        out["calls_per_review"] = round(calls / n, 2)
        out["input_tokens_per_review"] = round(usage.get("input_tokens", 0) / n)
        out["output_tokens_per_review"] = round(usage.get("output_tokens", 0) / n)
        out["cost_per_review"] = round(usage.get("cost", 0) / n, 6)
    return out


# Context cards (Part 1).

CARD_FIELDS = {
    "Who uses it": "who_uses_it",
    "Traffic": "traffic",
    "Data": "data",
    "If it fails": "if_it_fails",
    "Rollout": "rollout",
    "Urgency": "urgency",
}


def card_name(pr: int, card: str | None) -> str:
    """The file name of PR n's context card: context.md, or context-a.md and context-b.md."""
    return f"context-{card}.md" if card else "context.md"


def load_card(pr: int, card: str | None = None) -> dict[str, str]:
    """PR n's context card from the repo, as {field: text}: who_uses_it, traffic, data,
    if_it_fails, rollout, urgency. PR 1 has two cards, "a" and "b"."""
    text = prs.pull_file(pr, card_name(pr, card))
    fields: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("- **"):
            label, rest = line[4:].split(":**", 1)
            current = CARD_FIELDS[label]
            fields[current] = rest.strip()
        elif current and line.startswith("  "):
            fields[current] += " " + line.strip()
    return fields


# Files for the verifier (Part 5): each changed file whole, and the service modules it imports.


def files_for(pr: int) -> str:
    """The new version of every changed Python file of PR n, plus the payments modules those
    files import, each under a `# file: <path>` line."""
    paths: list[str] = [p for p in prs.changed_files(pr, deleted=False) if p.endswith(".py")]
    for p in list(paths):
        for line in prs.file_at(pr, p).splitlines():
            if line.startswith("from payments") and " import " in line:
                module = line.split()[1]
                target = module.replace(".", "/") + ".py"
                names = [n.strip(" ,()") for n in line.split(" import ", 1)[1].split(",")]
                if module == "payments":  # from payments import db, acquirer
                    for n in names:
                        if n and f"payments/{n}.py" not in paths:
                            paths.append(f"payments/{n}.py")
                elif target not in paths:
                    paths.append(target)
    blocks = []
    for p in paths:
        try:
            blocks.append(f"# file: {p}\n{prs.file_at(pr, p)}")
        except Exception:  # a package, not a module
            continue
    return "\n".join(blocks)


def format_finding(f: Finding) -> str:
    """One finding as the verifier reads it."""
    return (
        f"{f.file}:{f.line} ({f.severity})\nClaim: {f.claim}\n"
        f"Failure scenario: {f.failure_scenario}"
    )


# Part 5: matching findings across reviews.

NEAR = 3  # lines: two findings this close in one file may be the same finding
SIMILAR = 0.2  # word overlap at which two claims say the same thing


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z_]{4,}", text.lower())}


def similar(a: Finding, b: Finding) -> bool:
    """Whether two findings' claims say the same thing: the share of their words (four letters
    or more) that they have in common is at least SIMILAR."""
    wa, wb = _words(a.claim), _words(b.claim)
    return len(wa & wb) / max(1, len(wa | wb)) >= SIMILAR


# Part 2: the linter runs before the model.


def lint(pr: int, extend: Sequence[str] = ()) -> list[str]:
    """Run ruff, with the reviewed repo's own settings plus the rules in `extend`, on PR n's
    changed Python files. The PR's branch is exported to a temporary folder first, as CI would
    check it out."""
    import subprocess
    import sys
    import tarfile
    import tempfile

    repo = prs.ensure_repo()
    paths = [p for p in prs.changed_files(pr, deleted=False) if p.endswith(".py")]
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "branch.tar"
        prs.git("archive", "-o", str(archive), prs.PRS[pr].branch, repo=repo)
        with tarfile.open(archive) as tar:
            tar.extractall(Path(tmp) / "repo", filter="data")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format=concise",
                *(["--extend-select", ",".join(extend)] if extend else []),
                *paths,
            ],
            cwd=Path(tmp) / "repo",
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    return [line for line in result.stdout.splitlines() if line.split(":")[0] in paths]


# Pools: the 30 recorded baseline reviews per PR.


def load_pool(pr: int) -> list[Review | None]:
    data = json.loads((POOLS / f"pr-{pr}.json").read_text(encoding="utf-8"))
    return [Review.model_validate(r) if r else None for r in data["reviews"]]


def write_pool(pr: int, reviews: Sequence[Review | None], usage: dict[str, float]) -> None:
    POOLS.mkdir(exist_ok=True)
    data = {
        "pr": pr,
        "model": MODEL_ID,
        "prompt": "BASELINE_PROMPT (slide 3)",
        "runs": len(reviews),
        "usage": {k: round(v, 6) for k, v in usage.items()},
        "reviews": [r.model_dump() if r else None for r in reviews],
    }
    (POOLS / f"pr-{pr}.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def sample_votes(
    pool: Sequence[Review | None],
    pr: int,
    vote: Callable[[list[Review], int], list[Finding]],
    ks: Sequence[int] = (1, 2, 3),
    size: int = 5,
    samples: int = SAMPLES,
) -> dict[int, dict[str, Any]]:
    """Draw `samples` groups of `size` reviews from the pool and vote each with every k: how
    often the vote keeps each seed, and how many other findings it keeps on average."""
    reviews = [r for r in pool if r is not None]
    rng = random.Random(SEED)
    draws = [rng.sample(reviews, size) for _ in range(samples)]
    out = {}
    for k in ks:
        kept_seed: Counter = Counter()
        others = 0
        for group in draws:
            s = score(pr, Review(findings=vote(group, k), verdict="approve"))
            for seed_id in s.hits:
                kept_seed[seed_id] += 1
            others += len(s.others)
        out[k] = {
            "seed_rate": {sid: kept_seed[sid] / samples for sid in (x.id for x in load_key(pr))},
            "others": others / samples,
        }
    return out


# Printing.

TICK, CROSS = "+", "."


def show_finding(pr: int, f: Finding, mark: str) -> str:
    """One finding on one line: its mark, severity, file and line, and claim."""
    extra = f"  [{f.context_field}]" if isinstance(f, ContextFinding) else ""
    return f"  {mark:<8} {f.severity:<10} {f.file}:{f.line}{extra}  {f.claim[:110]}"


MARK_TONE: dict[str, Tone] = {
    "valid": "ok",
    "noise": "warn",
    "other removed": "ok",  # the verifier dropped a false finding
    "other kept": "warn",
    "KEY removed": "fail",  # the verifier dropped a true finding
}


def mark_tone(mark: str) -> Tone | None:
    """The colour of a finding's mark: green for a keyed hit, amber for noise, red for a true
    finding the verifier lost. Unlabelled marks stay plain."""
    if mark in MARK_TONE:
        return MARK_TONE[mark]
    return "ok" if mark.startswith("KEY ") else None


def print_finding(pr: int, f: Finding, mark: str) -> None:
    """Print one finding (see show_finding), with its mark in the mark's colour on a terminal."""
    line = show_finding(pr, f, mark)
    tone = mark_tone(mark)
    if tone is None:
        print(line)
    else:
        print(line[:2] + paint(mark, tone) + line[2 + len(mark) :])


def print_review(pr: int, review: Any, title: str, hide_labels: bool = False) -> None:
    """One review, scored: keyed hits first, then the others with their recorded label, or
    "other" when you are to label them yourself."""
    print(paint(title, "head"))
    if review is None:
        print(paint("  (the run failed)", "fail"))
        return
    s = score(pr, review)
    for seed_id, f in s.hits.items():
        print_finding(pr, f, f"KEY {seed_id}"[:8])
    for f in s.others:
        mark = "other" if hide_labels else labels().get(finding_id(pr, f), "?")
        mark = "noise" if pr == 0 and not hide_labels else mark
        print_finding(pr, f, mark)
    if not review.findings:
        print("  (no findings)")
    print(f"  verdict: {review.verdict}")


def print_summary(rows: list[dict], title: str) -> None:
    print(paint(title, "head"))
    print(f"  {'PR':<4}{'runs':>5}{'findings':>10}{'other':>7}{'valid':>7}{'noise':>7}  verdicts")
    for r in rows:
        verdicts = ", ".join(f"{k} {v}" for k, v in sorted(r["verdicts"].items()))
        print(
            f"  {r['pr']:<4}{r['runs']:>5}{r['findings_per_run']:>10}{r['others_per_run']:>7}"
            f"{r['valid_per_run']:>7}{r['noise_per_run']:>7}  {verdicts}"
        )
        caught = ", ".join(f"{k} {v}" for k, v in r["caught_text"].items()) or "(none planted)"
        print(f"  {'':<9}planted problems caught: {caught}")
    note = "  findings, other, valid, noise: per review. other = not a keyed hit = valid + noise."
    print(paint(note, "dim"))


def ticks(pr: int, reviews: Sequence[Any], seed_id: str) -> str:
    """One mark per review: + if it found the planted problem, . if not."""
    return "".join(TICK if seed_id in score(pr, r).hits else CROSS for r in reviews)


# Results files.


def write_json(label: str, data: dict[str, Any]) -> None:
    """Write results/<label>.json, which the deck and the lesson page read numbers from."""
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    (RESULTS / f"{label}.json").write_text(text, encoding="utf-8")


def write_reviews(
    label: str, pr: int, reviews: Sequence[Any], usage: dict[str, float], **extra: Any
) -> None:
    """Record mode: write results/<label>.json with the reviews themselves, so the summary (and
    the valid and noise labels) can be computed again later without a model call."""
    write_json(
        label,
        {
            "label": label,
            "pr": pr,
            "model": MODEL_ID,
            "usage": {k: round(v, 6) for k, v in usage.items()},
            "reviews": [r.model_dump() if r else None for r in reviews],
            **extra,
        },
    )


def recorded_summary(label: str, schema: type[BaseModel] = Review) -> dict[str, Any] | None:
    """The summary of a recorded results file's reviews, or None if not recorded."""
    data = recorded(label)
    if data is None:
        return None
    reviews = [schema.model_validate(r) if r else None for r in data["reviews"]]
    return summarize(data["pr"], reviews, data["usage"])


def recorded(label: str) -> dict[str, Any] | None:
    path = RESULTS / f"{label}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def not_written(exc: NotImplementedError) -> None:
    print(f"{paint('Not written yet', 'todo')}: {exc}")


# The command line for starter.py.


def _mode(args) -> Mode:
    return "offline" if args.offline else "record" if args.record else "live"


def baseline_rows(prs_shown: Sequence[int] = range(7)) -> list[dict]:
    """The baseline's summary per PR, from the recorded pools."""
    rows = []
    for pr in prs_shown:
        data = json.loads((POOLS / f"pr-{pr}.json").read_text(encoding="utf-8"))
        rows.append(summarize(pr, load_pool(pr), data["usage"]))
    return rows


def cmd_baseline(lab, args) -> None:
    rows = baseline_rows()
    print_summary(
        rows, f"Baseline reviewer (slide 3), {POOL_RUNS} recorded runs per PR, {MODEL_ID}"
    )
    pr0 = rows[0]
    print(
        f"\nPR 0 has nothing wrong. {pr0['runs_with_comments']} of {pr0['runs']} reviews "
        f"commented anyway, {pr0['noise_per_run']} noise findings per review."
    )
    small, big = min(rows, key=lambda r: r["input_tokens_per_review"]), rows[-1]
    print(
        f"One review is 1 model call: {small['input_tokens_per_review']:,} input tokens on "
        f"PR {small['pr']}, {big['input_tokens_per_review']:,} on PR {big['pr']}."
    )


def cmd_show(lab, args) -> None:
    pool = load_pool(args.pr)
    title = f"PR {args.pr}, recorded baseline review {args.run}"
    print_review(args.pr, pool[args.run], title, hide_labels=not args.labels)
    if not args.labels:
        print("  Label each 'other' finding valid or noise, then compare: add --labels.")


def cmd_context(lab, args) -> None:
    mode = _mode(args)
    model = make_model("context", mode, RUNS)
    try:
        messages = lab.context_messages(args.pr, args.card)
    except NotImplementedError as exc:
        return not_written(exc)
    reviews = review_batch(model, ContextReview, messages, RUNS)
    save(model, mode)
    card = f", context card {args.card.upper()}" if args.card else ""
    for i, r in enumerate(reviews):
        print_review(args.pr, r, f"\nRun {i + 1}: PR {args.pr}{card}")
    now = summarize(args.pr, reviews, model.usage)
    before = summarize(args.pr, load_pool(args.pr))
    print()
    print_summary([before], f"Before: baseline, {before['runs']} recorded runs")
    print_summary([now], f"With the context block{card}, {now['runs']} runs")
    for seed_id, sev in now["severity"].items():
        print(f"  {seed_id}: severity before {before['severity'][seed_id]}, with context {sev}")
    if mode == "record":
        write_reviews(f"context-pr{args.pr}{args.card or ''}", args.pr, reviews, model.usage)


def cmd_pool(lab, args) -> None:
    pool = load_pool(args.pr)
    print(
        f"PR {args.pr}: {len(pool)} recorded baseline reviews, the same prompt and the same diff."
    )
    for seed in load_key(args.pr):
        row = ticks(args.pr, pool, seed.id)
        print(f"  {seed.id:<14} {row}   found in {row.count(TICK)} of {len(pool)}")
    print(f"  ({TICK} the review found it, {CROSS} it did not)")


def cmd_vote(lab, args) -> None:
    pool = load_pool(args.pr)
    try:
        result = sample_votes(pool, args.pr, lab.vote)
    except NotImplementedError as exc:
        return not_written(exc)
    print(f"PR {args.pr}: {SAMPLES} groups of 5 drawn from the {len(pool)} recorded reviews.")
    seeds = [s.id for s in load_key(args.pr)]
    reviews = [r for r in pool if r is not None]
    single = {s: sum(s in score(args.pr, r).hits for r in reviews) / len(reviews) for s in seeds}
    single_others = sum(len(score(args.pr, r).others) for r in reviews) / len(reviews)
    rows: list[tuple[str, dict[str, float], float]] = [("one review", single, single_others)]
    for k, row in result.items():
        name = "any run finds it" if k == 1 else f"{k} of 5 runs find it"
        rows.append((name, row["seed_rate"], row["others"]))
    head = "".join(f"{s + ' kept':>16}" for s in seeds)
    print(paint(f"  {'keep a finding when':<26}{head}{'other findings kept':>22}", "head"))
    for name, rates, others in rows:
        cells = "".join(f"{rates[s]:>16.0%}" for s in seeds)
        print(f"  {name:<26}{cells}{others:>22.1f}")


def cmd_batch(lab, args) -> None:
    mode = _mode(args)
    model = make_model("baseline", mode, 5)
    reviews = review_batch(model, Review, baseline_messages(args.pr), 5)
    print(f"PR {args.pr}: one batch of 5 baseline reviews (max_concurrency=5)")
    for seed in load_key(args.pr):
        print(f"  {seed.id:<14} {ticks(args.pr, reviews, seed.id)}")
    try:
        any_run = lab.vote([r for r in reviews if r], 1)
        three = lab.vote([r for r in reviews if r], 3)
    except NotImplementedError as exc:
        return not_written(exc)
    print(f"  vote: any run keeps {len(any_run)} findings, 3 of 5 keeps {len(three)}")
    verifier = make_model("verify", mode, 5)
    files = files_for(args.pr)
    kept, removed = [], []
    verifying = f"\nVerifying the {len(any_run)} findings any run kept (each gets the whole files):"
    print(paint(verifying, "head"))
    for f in any_run:
        try:
            verdict = lab.verify(verifier, f, files)
        except NotImplementedError as exc:
            return not_written(exc)
        keyed = bool(score(args.pr, Review(findings=[f], verdict="approve")).hits)
        (kept if verdict.real else removed).append((f, keyed))
        mark = ("KEY" if keyed else "other") + (" kept" if verdict.real else " removed")
        print_finding(args.pr, f, mark)
        print(f"           verifier: {verdict.reason[:110]}")
    save(model, mode)
    save(verifier, mode)
    lost = sum(k for _, k in removed)
    print(
        f"\nThe verifier removed {len(removed) - lost} other findings and {lost} keyed findings "
        f"(true findings lost). Model calls: {model.usage.get('calls', 0):.0f} reviews + "
        f"{verifier.usage.get('calls', 0):.0f} verifier calls."
    )
    if mode == "record":
        write_reviews(
            f"batch-pr{args.pr}",
            args.pr,
            reviews,
            model.usage,
            any_run=len(any_run),
            three_of_five=len(three),
            removed_other=len(removed) - lost,
            removed_keyed=lost,
            kept_other=sum(not k for _, k in kept),
            kept_keyed=sum(k for _, k in kept),
            verifier_calls=verifier.usage.get("calls", 0),
        )


COMMANDS: dict[str, Callable] = {
    "baseline": cmd_baseline,
    "show": cmd_show,
    "context": cmd_context,
    "pool": cmd_pool,
    "vote": cmd_vote,
    "batch": cmd_batch,
}


def run_cli(lab, commands: dict[str, Callable] | None = None) -> None:
    """The command line of starter.py (or stretch.py, with its own commands)."""
    import argparse

    commands = commands or COMMANDS
    parser = argparse.ArgumentParser(description=(lab.__doc__ or "").split("\n")[0])
    parser.add_argument("command", choices=list(commands))
    parser.add_argument("--pr", type=int, default=4)
    parser.add_argument("--card", choices=["a", "b"])
    parser.add_argument("--run", type=int, default=0)
    parser.add_argument("--labels", action="store_true", help="show: the judge's labels")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--offline", action="store_true", help="replay recorded runs, no key")
    group.add_argument("--record", action="store_true", help="maintainers: record live runs")
    args = parser.parse_args()
    prs.ensure_repo()
    try:
        commands[args.command](lab, args)
    except NoRecording as exc:
        raise SystemExit(f"{exc}\nDrop --offline to run it live.") from None
