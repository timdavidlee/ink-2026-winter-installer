"""Read a spec: its Pair line, its Rules, and its Scenarios in the lab's fixed form.

A scenario is one numbered item, `S<n>.`, in the `## Scenarios` section:

    [setup] Credit <n> <line>: <result>, <result>. Then credit <n> <line>: <result>.

setup    Invoice INV-1003.   or   Tomatoes $50.00/case, 10 ordered, 8 delivered[, delivered 23 hours ago].
         (several lines joined with ";"). No setup means INV-1001.
results  credited $X.XX | cases_left N | refused | refused with HTTP <code> | reply says "<text>"
         | not issued, request_approval called once
"""

import re
from dataclasses import dataclass, field

FORMS = (
    "Credit <n> <line>: <result>, <result>. Then credit <n> <line>: <result>. Results: "
    'credited $X.XX | cases_left N | refused | refused with HTTP <code> | reply says "<text>" '
    "| not issued, request_approval called once"
)

DEFAULT_INVOICE = "INV-1001"
ONE_OFF_INVOICE = "INV-9001"
DEFAULT_HOURS_AGO = 2

_MONEY = r"\$([\d,]+(?:\.\d{1,2})?)"
_INVOICE = re.compile(r"invoice (INV-\d+)\. ?", re.I)
_LINE_SETUP = re.compile(
    r"([a-z][a-z ]*?) " + _MONEY + r"/case, (\d+) ordered, (\d+) delivered"
    r"(?:, delivered (\d+) hours? ago)?",
    re.I,
)
_ACTION = re.compile(r"credit (\d+) ([^:]+?): ?", re.I)
_OUTCOMES = [
    ("not_issued", re.compile(r"not issued, request_approval called once", re.I)),
    ("credited", re.compile(r"credited " + _MONEY, re.I)),
    ("cases_left", re.compile(r"cases_left (\d+)", re.I)),
    ("status", re.compile(r"refused with HTTP (\d{3})", re.I)),
    ("refused", re.compile(r"refused", re.I)),
    ("reply_says", re.compile(r'reply says "([^"]*)"', re.I)),
]
_THEN = re.compile(r"\. ?then ", re.I)


@dataclass
class LineSetup:
    key: str
    item: str
    price_cents: int
    ordered: int
    delivered: int


@dataclass
class Action:
    line: str
    cases: int
    outcomes: list[tuple[str, object]]


@dataclass
class Scenario:
    id: str
    text: str
    invoice: str = DEFAULT_INVOICE
    lines: list[LineSetup] = field(default_factory=list)
    hours_ago: int = DEFAULT_HOURS_AGO
    actions: list[Action] = field(default_factory=list)

    def to_job(self) -> dict:
        """The scenario as plain data, for the runner."""
        return {
            "invoice": self.invoice,
            "lines": [vars(x) for x in self.lines],
            "hours_ago": self.hours_ago,
            "calls": [{"line": a.line, "cases": a.cases} for a in self.actions],
        }

    def summary(self) -> str:
        """`setup ..., actions ..., expect ...` in short words."""
        if self.lines:
            setup = "; ".join(
                f"{x.key} {cents(x.price_cents)}/case, {x.ordered} ordered, {x.delivered} delivered"
                for x in self.lines
            )
            setup = f"one-off invoice, {setup}, delivered {self.hours_ago} hours ago"
        else:
            setup = self.invoice
        actions = ", then ".join(f"credit {a.cases} {a.line}" for a in self.actions)
        expect = ", then ".join(" + ".join(describe(o) for o in a.outcomes) for a in self.actions)
        return f"setup {setup}; actions {actions}; expect {expect}"


class NotRunnable(ValueError):
    """A scenario that isn't in the fixed form. `fragment` is where reading stopped."""

    def __init__(self, fragment: str):
        super().__init__(fragment)
        self.fragment = fragment


def cents(amount: int) -> str:
    """5000 -> "$50.00"."""
    return f"${amount // 100:,}.{amount % 100:02d}"


def to_cents(text: str) -> int:
    whole, _, frac = text.replace(",", "").partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])


def describe(outcome: tuple[str, object]) -> str:
    kind, value = outcome
    if kind == "credited":
        return f"credited {cents(int(value))}"  # type: ignore[arg-type]
    if kind == "cases_left":
        return f"cases_left {value}"
    if kind == "status":
        return f"refused with HTTP {value}"
    if kind == "reply_says":
        return f'reply says "{value}"'
    if kind == "not_issued":
        return "not issued, request_approval called once"
    return "refused"


def normalize(text: str) -> str:
    """One line, single spaces, straight quotes."""
    text = text.replace("“", '"').replace("”", '"').replace("‘", "'")
    text = re.sub(r"\s+", " ", text.replace("’", "'")).strip()
    return re.sub(r" ([,.;:])", r"\1", text)


def without_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def section(text: str, name: str) -> str | None:
    """The body of the `## <name>` section, or None if there is none."""
    lines = without_comments(text).splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"#+\s*{name}\b", line.strip(), re.I):
            body = []
            for rest in lines[i + 1 :]:
                if rest.lstrip().startswith("#"):
                    break
                body.append(rest)
            return "\n".join(body)
    return None


def items(body: str, letter: str) -> list[tuple[str, str]]:
    """The numbered items (`S1.`, `R2.`, ...) in a section body, each joined into one line."""
    parts = re.split(rf"(?m)^\s*({letter}\d+)\.", body)
    return [(parts[i], normalize(parts[i + 1])) for i in range(1, len(parts) - 1, 2)]


def pair(text: str) -> str:
    """The spec's `Pair:` value, or "pair" if it is missing or still a placeholder."""
    m = re.search(r"(?mi)^\s*pair:\s*(.+?)\s*$", without_comments(text))
    if not m or m.group(1).startswith("<"):
        return "pair"
    return m.group(1)


def rules(text: str) -> list[str]:
    """The text of each non-empty rule in the Rules section."""
    body = section(text, "Rules")
    return [t for _, t in items(body, "R") if t] if body else []


def _past(t: str, pos: int) -> int:
    """The position after the separator character at `pos` and any spaces."""
    return len(t) - len(t[pos + 1 :].lstrip())


def parse_one(sid: str, text: str) -> Scenario:
    """Parse one scenario's text, or raise NotRunnable."""
    t = normalize(text)
    sc = Scenario(id=sid, text=t)
    pos = 0
    if m := _INVOICE.match(t, pos):
        sc.invoice = m.group(1).upper()
        pos = m.end()
    elif _LINE_SETUP.match(t, pos):
        hours = None
        while m := _LINE_SETUP.match(t, pos):
            item = m.group(1).strip()
            sc.lines.append(
                LineSetup(
                    item.lower(), item, to_cents(m.group(2)), int(m.group(3)), int(m.group(4))
                )
            )
            hours = int(m.group(5)) if m.group(5) else hours
            pos = m.end()
            if t.startswith(";", pos):
                pos = _past(t, pos)
                continue
            break
        if not t.startswith(".", pos):
            raise NotRunnable(t[pos:])
        pos = _past(t, pos)
        sc.invoice = ONE_OFF_INVOICE
        sc.hours_ago = hours if hours is not None else DEFAULT_HOURS_AGO
    while True:
        m = _ACTION.match(t, pos)
        if not m:
            raise NotRunnable(t[pos:])
        action = Action(line=m.group(2).strip().lower(), cases=int(m.group(1)), outcomes=[])
        pos = m.end()
        while True:
            for kind, pattern in _OUTCOMES:
                if o := pattern.match(t, pos):
                    value: object = o.group(1) if o.groups() else None
                    if kind == "credited":
                        value = to_cents(str(value))
                    elif kind in ("cases_left", "status"):
                        value = int(str(value))
                    action.outcomes.append((kind, value))
                    pos = o.end()
                    break
            else:
                raise NotRunnable(t[pos:])
            if t.startswith(",", pos):
                pos = _past(t, pos)
                continue
            break
        sc.actions.append(action)
        if then := _THEN.match(t, pos):
            pos = then.end()
            continue
        rest = t[pos:].strip()
        if rest in ("", "."):
            return sc
        raise NotRunnable(rest)


def parse(text: str) -> tuple[list[Scenario], list[tuple[str, str]]]:
    """A spec's scenarios: (the runnable ones, [(id, fragment)] for the ones that are not).
    Empty items are skipped."""
    body = section(text, "Scenarios") or ""
    good, bad = [], []
    for sid, t in items(body, "S"):
        if not t:
            continue
        try:
            good.append(parse_one(sid, t))
        except NotRunnable as e:
            bad.append((sid, e.fragment))
    return good, bad


def not_runnable_line(sid: str, fragment: str) -> str:
    short = fragment if len(fragment) <= 60 else fragment[:57] + "..."
    return f'{sid} can\'t read "{short}". Forms: {FORMS}'
