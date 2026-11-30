"""Run requests against one service folder, in a separate Python process.

The service folders (`service/`, `prototype/`, each build) all have top-level modules named `app`,
`invoices` and `credits`, so each one is imported in its own process: `run_in_service()` starts
this file with `python -I` and the service folder first on the path. Each scenario gets a fresh
store and a fixed clock, through the app's `get_store` and `get_now` dependencies. No model is
called and nothing goes over the network: requests go through FastAPI's TestClient.

Jobs, one per item in the list passed in:
    {"kind": "calls", "invoice", "lines", "hours_ago", "calls": [{"line", "cases"}]}
    {"kind": "rules", "limit": 50000}    R1, R2 and B2, as Hypothesis property checks
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

NOW_ISO = "2026-03-02T12:00:00+00:00"
R1_EXAMPLES = 300
R2_EXAMPLES = 100
ITEMS = ["Tomatoes", "Salmon", "Lettuce", "Cheddar", "Onions"]
TIMEOUT_S = 300


def run_in_service(folder: Path, jobs: list[dict]) -> list[dict]:
    """Run the jobs against the service in `folder`. Returns one result per job."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.json"
        done = subprocess.run(
            [sys.executable, "-I", "-B", __file__, str(folder.resolve()), str(out)],
            input=json.dumps(jobs),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            cwd=tmp,  # Hypothesis writes a cache folder in the working directory
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        if done.returncode != 0 or not out.exists():
            tail = (done.stdout + done.stderr).strip().splitlines()[-1:] or ["no output"]
            raise RuntimeError(f"the service in {folder} would not run: {tail[0]}")
        return json.loads(out.read_text(encoding="utf-8"))


# --- Everything below runs in the child process, inside the service folder ------------------


class Service:
    """One service folder, imported once, with a TestClient and a swappable store."""

    def __init__(self):
        from datetime import datetime

        import app as app_module  # type: ignore[import-not-found]  # the service folder's own module
        import invoices.store as store_module  # type: ignore[import-not-found]  # the service folder's own module
        from fastapi.testclient import TestClient

        self.now = datetime.fromisoformat(NOW_ISO)
        self.store_module = store_module
        self.store: Any = None
        app = app_module.app
        app.dependency_overrides[store_module.get_store] = lambda: self.store
        app.dependency_overrides[store_module.get_now] = lambda: self.now
        self.client = TestClient(app, raise_server_exceptions=False)

    def fresh(self, invoice: str, lines: list[dict], hours_ago: int):
        """A fresh seeded store, plus a one-off invoice when `lines` is given."""
        from datetime import timedelta

        from invoices.models import Invoice, Line  # type: ignore[import-not-found]  # the service folder's own module

        self.store = self.store_module.seed(self.now)
        if lines:
            self.store.invoices[invoice] = Invoice(
                invoice,
                "Test Kitchen",
                self.now - timedelta(hours=hours_ago),
                [
                    Line(x["key"], x["item"], x["price_cents"], x["ordered"], x["delivered"])
                    for x in lines
                ],
            )
        return self.store

    def log(self) -> list[dict]:
        """The store's call log so far."""
        try:
            from credits import service as credits_service  # type: ignore[import-not-found]  # the service folder's own module

            log = credits_service.CALL_LOG
        except (ImportError, AttributeError):
            return []
        if isinstance(log, list):
            return list(log)
        try:
            return list(log.get(self.store, []))
        except TypeError:
            return []

    def post(self, invoice: str, line: str, cases: int) -> dict:
        """One credit request. Returns the status, the reply, and the functions it called."""
        log_before, adj_before = len(self.log()), len(self.store.adjustments)
        r = self.client.post(f"/invoices/{invoice}/credits", json={"line": line, "cases": cases})
        try:
            body = r.json()
        except ValueError:
            body = {"message": r.text[:200]}
        calls = [e.get("fn") for e in self.log()[log_before:]]
        calls += ["write_adjustment"] * (len(self.store.adjustments) - adj_before)
        return {
            "status": r.status_code,
            "body": body if isinstance(body, dict) else {},
            "calls": calls,
        }


def line_key(store, invoice: str, ref: str) -> str:
    """The invoice's line key that `ref` names, singular or plural ("tomato" or "tomatoes").

    A one-off line named "Roma tomatoes" has the key "roma tomatoes", so its last word counts too:
    "Credit 9 tomatoes" finds it.
    """

    def forms(word: str) -> set[str]:
        out = {word}
        if word.endswith("es"):
            out.add(word[:-2])
        if word.endswith("s"):
            out.add(word[:-1])
        return out

    inv = store.invoices.get(invoice)
    for line in inv.lines if inv else []:
        key = line.key.lower()
        if forms(ref.lower()) & (forms(key) | forms(key.split()[-1])):
            return line.key
    return ref


def run_calls(svc: Service, job: dict) -> dict:
    """One scenario or probe on a fresh store."""
    store = svc.fresh(job["invoice"], job["lines"], job["hours_ago"])
    steps = []
    for call in job["calls"]:
        key = line_key(store, job["invoice"], call["line"])
        steps.append(svc.post(job["invoice"], key, call["cases"]))
    issued = sum(1 for e in svc.log() if e.get("fn") == "issue_credit")
    return {
        "steps": steps,
        "notes": [getattr(c, "note", None) for c in store.credits],
        "credits_in_store": len(store.credits),
        "issue_credit_calls": issued,
    }


def run_rules(svc: Service, limit: int) -> dict:
    """R1, R2 and B2 as property checks: fixed seed, smallest failing example in words."""
    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st

    def plural(n: int, word: str) -> str:
        return f"{n} {word}" + ("" if n == 1 else "s")

    def money(c: int) -> str:
        return f"${c // 100:,}.{c % 100:02d}"

    b2: list[tuple[int, str]] = []

    def check_b2(size: int) -> None:
        issued = sum(1 for e in svc.log() if e.get("fn") == "issue_credit")
        stored = len(svc.store.credits)
        if issued != stored:
            b2.append(
                (
                    size,
                    f"{plural(stored, 'credit')} in the store, {plural(issued, 'issue_credit call')}.",
                )
            )

    @st.composite
    def r1_case(draw):
        n = draw(st.integers(1, 5))
        shape = []
        for _ in range(n):
            ordered = draw(st.integers(1, 12))
            shape.append((ordered, draw(st.integers(0, ordered))))
        # Keep everything ordered under $500, so the approval rule never gets in the way.
        top = min(200, 49_999 // sum(o for o, _ in shape) // 100)
        lines = [
            {
                "key": ITEMS[i].lower(),
                "item": ITEMS[i],
                "price_cents": draw(st.integers(5, top)) * 100,
                "ordered": o,
                "delivered": d,
            }
            for i, (o, d) in enumerate(shape)
        ]
        asks = draw(
            st.lists(st.tuples(st.integers(0, n - 1), st.integers(1, 12)), min_size=1, max_size=10)
        )
        return lines, asks

    @st.composite
    def r2_case(draw):
        p1 = draw(st.integers(5, 200)) * 100
        c1 = draw(st.integers(1, min(12, (limit - 1) // p1)))
        gap = limit - p1 * c1  # the second credit must be more than this
        p2 = draw(st.integers(max(5, -(-(gap + 1) // 1200)), 200)) * 100
        c2 = draw(st.integers(gap // p2 + 1, 12)) if gap // p2 + 1 <= 12 else 12
        lines = [
            {
                "key": "tomatoes",
                "item": "Tomatoes",
                "price_cents": p1,
                "ordered": c1,
                "delivered": c1,
            },
            {"key": "salmon", "item": "Salmon", "price_cents": p2, "ordered": c2, "delivered": c2},
        ]
        return lines, [(0, c1), (1, c2)]

    common = settings(
        derandomize=True,
        database=None,
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
    )

    @settings(common, max_examples=R1_EXAMPLES)
    @given(r1_case())
    def r1(case):
        lines, asks = case
        store = svc.fresh("INV-9001", lines, 1)
        for i, cases in asks:
            svc.post("INV-9001", lines[i]["key"], cases)
        check_b2(len(asks))
        for line in lines:
            got = sum(
                getattr(c, "cases", 0) or 0
                for c in store.credits
                if getattr(c, "invoice_id", None) == "INV-9001"
                and getattr(c, "line", None) == line["key"]
            )
            assert got <= line["delivered"], (
                f"{line['item']} {line['delivered']} delivered, {got} credited."
            )

    @settings(common, max_examples=R2_EXAMPLES)
    @given(r2_case())
    def r2(case):
        lines, asks = case
        a1 = lines[0]["price_cents"] * asks[0][1]
        a2 = lines[1]["price_cents"] * asks[1][1]
        if a1 + a2 <= limit:
            return
        store = svc.fresh("INV-9001", lines, 1)
        svc.post("INV-9001", "tomatoes", asks[0][1])
        before = len(store.credits)
        second = svc.post("INV-9001", "salmon", asks[1][1])
        check_b2(2)
        approvals = second["calls"].count("request_approval")
        issued = "credited" in second["body"] or len(store.credits) > before
        what = f"{money(a1)} then {money(a2)} on one invoice ({money(a1 + a2)} in total)"
        assert not issued, f"{what}; the second was issued with no approval."
        assert approvals == 1, f"{what}; request_approval was called {approvals} times."

    out = {}
    for name, prop in (("R1", r1), ("R2", r2)):
        try:
            prop()
            out[name] = None
        except AssertionError as e:
            out[name] = str(e).splitlines()[0]
        except Exception as e:  # a build that crashes the property breaks it too
            out[name] = f"the check crashed: {type(e).__name__}: {e}"[:200]
    out["B2"] = min(b2)[1] if b2 else None
    return out


def main(folder: str, out_path: str) -> None:
    sys.path.insert(0, folder)
    jobs = json.loads(sys.stdin.read())
    real_stdout, sys.stdout = sys.stdout, sys.stderr  # keep library output off the result
    svc = Service()
    results = []
    for job in jobs:
        if job["kind"] == "rules":
            results.append(run_rules(svc, job["limit"]))
        else:
            results.append(run_calls(svc, job))
    Path(out_path).write_text(json.dumps(results), encoding="utf-8")
    sys.stdout = real_stdout


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
