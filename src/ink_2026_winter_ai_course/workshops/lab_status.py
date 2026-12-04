"""Serve the lesson pages, and work out which parts of your lab you have written so far.

    uv run lab-site                        # then open http://127.0.0.1:8602/
    uv run lab-site --port 8700
    uv run lab-site --show agent_flows_v2  # print one lab's status as JSON, then exit

/api/status/<lab> and `--show` give a lab's status; /lab-status reads it. Each answer comes from
reading your files with Python's `ast` module. Nothing is imported or run, so it needs no API
key and makes no model calls. A lab shows here once it is in `LABS` (lab_steps.py) and has a
`checkpoints/tracker.toml`.

A part of the lab is one of three kinds, by the key in its tracker.toml node: `functions` (not
started while each is a stub), `constant` (written once it differs from checkpoints/start.py),
and `edits` (names a step changes in code that already works, compared with the lab's
checkpoints: `edit_state` has the rule).

The site also serves the "Try the application" page (try.html): /api/try lists the labs that
have one, /api/try/<lab> describes a lab's application, /api/try/<lab>/graph draws each agent or
flow in the participant's own file, /api/try/<lab>/catalog lists the tools each MCP server offers
(the MCP lab), and a POST to /api/try/<lab> sends it a message. That part does import and run the
lab's code (workshops_v2/shared/try_app.py), on the first request for a lab. On a chat page one of
the lab's own requests replays a recording, with no key; a message you type, every run on a flow
page, and every message on the MCP page is a live model call on your key.

Instructors also have a tracker page that draws the status live. `tracker_line` is the last
line of each lab_steps command (status, forward, back, restore) where that page is in the pages
folder: the lab's tracker link while the site runs on port 8602, or how to start it.
"""

import argparse
import ast
import copy
import http.client
import json
import re
import sys
import tomllib
from functools import lru_cache, partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from ink_2026_winter_ai_course.workshops.lab_steps import LABS, Lab, load_lab

REPO = Path(__file__).resolve().parents[3]
PAGES = REPO / "apps" / "lessons_v2"
TRACKER = Path("checkpoints") / "tracker.toml"
PORT = 8602  # the lesson site's port unless --port says otherwise
TRACKER_PAGE = "lab.html"  # instructors only: it does not ship to participants
MAX_POST = 64_000  # bytes: the longest message the "Try the application" page may send
ICON_HREF = re.compile(r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml,([^"]+)"')


def tracked_labs() -> dict[str, Path]:
    """Return the labs that have a tracker.toml, by name."""
    return {name: folder for name, folder in LABS.items() if (folder / TRACKER).exists()}


DEFS = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def is_stub(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """True while a function's body has no code: only its docstring, `pass`, `...`, or
    `raise NotImplementedError(...)`. A docstring with a `# TODO` comment under it is a stub."""
    for stmt in fn.body:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue  # the docstring, or `...`
        if not isinstance(stmt, ast.Raise) or stmt.exc is None:
            return False
        exc = stmt.exc.func if isinstance(stmt.exc, ast.Call) else stmt.exc
        if not (isinstance(exc, ast.Name) and exc.id == "NotImplementedError"):
            return False
    return True


def top_level(tree: ast.Module) -> tuple[dict[str, ast.AST], dict[str, str]]:
    """Return a module's top-level functions by name, and each top-level constant's value as a
    normalized AST dump (so comments and spacing do not count as edits)."""
    functions: dict[str, ast.AST] = {}
    constants: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            functions[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    constants[target.id] = ast.dump(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            constants[node.target.id] = ast.dump(node.value)
    return functions, constants


Symbols = dict[str, list[ast.stmt]]  # each top-level name, with the statements that define it


def symbols(tree: ast.Module) -> Symbols:
    """Return a module's top-level names: each function, class, and assigned name, with every
    top-level statement that defines or assigns it (`PROMPT = ...`, then `PROMPT += ...`)."""
    found: Symbols = {}
    for node in tree.body:
        targets: list[ast.expr] = []
        if isinstance(node, DEFS):
            found.setdefault(node.name, []).append(node)
        elif isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign | ast.AugAssign):
            targets = [node.target]
        while targets:
            target = targets.pop()
            if isinstance(target, ast.Tuple | ast.List):
                targets.extend(target.elts)  # `A, B = ...` assigns both names
            elif isinstance(target, ast.Name):
                found.setdefault(target.id, []).append(node)
    return found


def form(stmts: list[ast.stmt] | None) -> str | None:
    """A name's statements as a normalized AST dump, so comments and spacing do not count as
    edits. A docstring does count: a tool's docstring is the description the model reads.
    None for a name that is not in the file."""
    return None if stmts is None else "\n".join(ast.dump(s) for s in stmts)


def mentions(stmts: list[ast.stmt], words: list[str]) -> bool:
    """True when the statements' code has every word, as a whole word. Comments and docstrings
    do not count, so a `# TODO` that names the word is not a mention."""
    module = ast.Module(body=copy.deepcopy(stmts), type_ignores=[])
    for node in ast.walk(module):
        if isinstance(node, DEFS) and ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:] or [ast.Expr(ast.Constant(...))]
    strings = [
        n.value
        for n in ast.walk(module)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]
    text = "\n".join([ast.unparse(module), *strings])  # the strings again, without their escapes
    return all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words)


def edit_state(
    name: str, mine: Symbols, before: list[Symbols], after: list[Symbols], words: list[str]
) -> str:
    """Return "todo", "written", or "missing" for one name that a step edits.

    `before` is the top-level names of each checkpoint from start.py to the step's own start,
    and `after` of each later checkpoint. A name that is not in a file has a form too (None),
    so a name the step adds is "todo" until it is there.

    1. The same as a `before` form: todo. The step has not been done.
    2. The same as an `after` form: written. This is the file after /lab-forward.
    3. Anything else is the student's own code. With `words`, it is written once the code
       mentions each word. With none, it is written: it matches no earlier checkpoint.

    A file with no checkpoints has no forms to compare, so only rule 3 applies to it.
    """
    stmts = mine.get(name)
    earlier = {form(c.get(name)) for c in before}
    if form(stmts) in earlier:
        return "todo"
    if form(stmts) in {form(c.get(name)) for c in after}:
        return "written"
    if stmts is None:
        # Gone from a file that always had it. In a file with no checkpoints: not written yet.
        return "missing" if earlier else "todo"
    if words:
        return "written" if mentions(stmts, words) else "todo"
    return "written"


def parse(path: Path) -> tuple[ast.Module | None, dict[str, Any] | None]:
    """Parse one file. Return its tree, or None and an error to show the student."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=path.name), None
    except FileNotFoundError:
        return None, {"file": path.name, "line": None, "message": "file not found"}
    except SyntaxError as e:
        return None, {"file": path.name, "line": e.lineno, "message": e.msg}


@lru_cache(maxsize=256)
def _checkpoint_symbols(path: Path, mtime_ns: int) -> Symbols | None:
    """Return one checkpoint's top-level names, or None if it does not parse. `mtime_ns` is only
    the cache key: a checkpoint is read again after it changes on disk."""
    tree, _ = parse(path)
    return None if tree is None else symbols(tree)


def checkpoint_history(lab: Lab) -> list[tuple[str, Symbols]]:
    """Return each checkpoint's name and top-level names, in step order, each checkpoint once.

    The order comes from steps.toml, not from the folder: a folder listing would put step_10.py
    before step_2.py and would include files that are not checkpoints. A checkpoint is parsed
    once and read again only after it changes on disk.
    """
    history = []
    for start in dict.fromkeys(s.start for s in lab.steps):
        path = lab.folder / "checkpoints" / start
        found = _checkpoint_symbols(path, path.stat().st_mtime_ns) if path.exists() else None
        if found is not None:
            history.append((start, found))
    return history


def split_history(
    history: list[tuple[str, Symbols]], start: str | None
) -> tuple[list[Symbols], list[Symbols]]:
    """Split the checkpoints into those up to and including `start`, and those after it."""
    names = [name for name, _ in history]
    cut = names.index(start) + 1 if start in names else len(names)
    return [c for _, c in history[:cut]], [c for _, c in history[cut:]]


def node_state(
    spec: dict,
    trees: dict,
    baseline: dict[str, str],
    before: list[Symbols] | None = None,
    after: list[Symbols] | None = None,
) -> tuple[str, str]:
    """Return a node's state and a short line saying why. The line holds names only, never code
    and never a node's `mentions` words.

    given: provided code, nothing to write. todo: still the stub, the starting value, or (for
    `edits`) the code as it was before the node's step. written: changed. partial: some of the
    node's names are changed. missing: a name the lab expects is gone. error: its file does not
    parse. `before` and `after` are the checkpoints an `edits` node is compared with: see
    `edit_state`.
    """
    if not {"functions", "constant", "edits"} & spec.keys():
        return "given", "Given to you"
    tree = trees.get(spec["file"])
    if tree is None:
        return "error", f"{spec['file']} does not parse"
    if "edits" in spec:
        names = spec["edits"]
        mine = symbols(tree)
        words = spec.get("mentions", [])
        got = {n: edit_state(n, mine, before or [], after or [], words) for n in names}
        gone = [n for n in names if got[n] == "missing"]
        if gone:
            return "missing", f"{', '.join(gone)} not found in {spec['file']}"
        left = [n for n in names if got[n] == "todo"]
        if len(left) == len(names):
            return "todo", f"{', '.join(names)}: not changed yet"
        if left:
            return (
                "partial",
                f"{len(names) - len(left)} of {len(names)} changed; left: {', '.join(left)}",
            )
        return "written", f"{', '.join(names)}: changed"
    functions, constants = top_level(tree)
    if "constant" in spec:
        name = spec["constant"]
        if name not in constants:
            return "missing", f"{name} is not in {spec['file']}"
        if constants[name] == baseline.get(name):
            return "todo", f"{name} is the starting text"
        return "written", f"{name} changed"
    names = spec["functions"]
    gone = [n for n in names if n not in functions]
    if gone:
        return "missing", f"{', '.join(gone)} not found in {spec['file']}"
    stubs = [n for n in names if is_stub(functions[n])]  # type: ignore[arg-type]
    if len(stubs) == len(names):
        return "todo", f"{', '.join(names)}: not started"
    if stubs:
        return (
            "partial",
            f"{len(names) - len(stubs)} of {len(names)} written; left: {', '.join(stubs)}",
        )
    return "written", f"{', '.join(names)}: written"


def status(name: str) -> dict[str, Any]:
    """Read one lab's files and return what the tracker page draws. Holds no code from any file."""
    folder = tracked_labs().get(name)
    if folder is None:
        raise KeyError(name)
    lab: Lab = load_lab(folder)
    spec = tomllib.loads((folder / TRACKER).read_text(encoding="utf-8"))
    spec.setdefault("node", [])
    files = sorted({n["file"] for n in spec["node"] if "file" in n})
    trees, errors = {}, []
    for f in files:
        tree, error = parse(folder / f)
        if tree is not None:
            trees[f] = tree
        if error:
            errors.append(error)
    start, _ = parse(lab.checkpoint(lab.steps[0]))
    baseline = top_level(start)[1] if start else {}
    # Checkpoints exist for the lab's own file only, so an `edits` node in another file gets none.
    history = checkpoint_history(lab) if any("edits" in n for n in spec["node"]) else []
    starts = {s.n: s.start for s in lab.steps}

    nodes = []
    for n in spec["node"]:
        before, after = [], []
        if "edits" in n and n["file"] == lab.file:
            before, after = split_history(history, starts.get(n.get("step")))
        state, detail = node_state(n, trees, baseline, before, after)
        nodes.append(
            {k: n.get(k) for k in ("id", "label", "step", "file", "col", "row")}
            | {
                "state": state,
                "detail": detail,
            }
        )
    by_id = {n["id"]: n for n in nodes}

    steps = []
    for s in lab.steps:
        mine = [n for n in nodes if n["step"] == s.n]
        done = sum(n["state"] == "written" for n in mine)
        if not mine:
            state = "none"
        elif done == len(mine):
            state = "written"
        elif done or any(n["state"] == "partial" for n in mine):
            state = "partial"
        else:
            state = "todo"
        steps.append(
            {
                "n": s.n,
                "title": s.title,
                "run": s.run,
                "expect": s.expect,
                "state": state,
                "written": done,
                "parts": len(mine),
            }
        )
    # No next step while a file does not parse: its parts cannot be read, so fixing it comes first.
    current = (
        None
        if errors
        else next((s["n"] for s in steps if s["state"] not in ("written", "none")), None)
    )

    flows = []
    for f in spec.get("flow", []):
        left = [by_id[i]["label"] for i in f["needs"] if by_id[i]["state"] != "written"]
        flows.append({"name": f["name"], "run": f["run"], "ready": not left, "left": left})

    return {
        "lab": name,
        "title": spec.get("title", name),
        "lesson": spec.get("lesson"),
        "folder": str(folder.relative_to(REPO) if folder.is_relative_to(REPO) else folder),
        "file": lab.file,
        "current": current,
        "steps": steps,
        "nodes": nodes,
        "edges": spec.get("edges", []),
        "lanes": spec.get("lane", []),
        "flows": flows,
        "errors": errors,
    }


class Handler(SimpleHTTPRequestHandler):
    """The lesson pages as static files, /api/labs and /api/status/<lab> (read only), and
    /api/try for the "Try the application" page."""

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/labs":
            labs = [
                {"lab": n, "title": tomllib.loads((f / TRACKER).read_text())["title"]}
                for n, f in tracked_labs().items()
            ]
            return self.send_json(labs)
        if path.startswith("/api/status/"):
            try:
                return self.send_json(status(path.removeprefix("/api/status/")))
            except KeyError:
                return self.send_json({"error": "no such lab"}, HTTPStatus.NOT_FOUND)
        if path == "/api/try" or path.startswith("/api/try/"):
            return self.try_get(path.removeprefix("/api/try").strip("/"))
        if path == "/favicon.ico" and (icon := self.lesson_icon()):
            return self.send_bytes(icon, "image/svg+xml")
        return super().do_GET()

    def do_POST(self) -> None:
        """One message (or one record) for a lab's application: POST /api/try/<lab>, JSON only.

        A page on another website can't send JSON here without this site's permission, which it
        never gives, so only the lesson site's own pages can spend your key.
        """
        path = self.path.split("?", 1)[0]
        if not path.startswith("/api/try/"):
            return self.send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if kind != "application/json":
            return self.send_json(
                {"error": "send JSON (Content-Type: application/json)"},
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            )
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.send_json({"error": "bad Content-Length"}, HTTPStatus.BAD_REQUEST)
        if size > MAX_POST:
            return self.send_json({"error": "too long"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.send_json(
                {"error": "the body is not a JSON object"}, HTTPStatus.BAD_REQUEST
            )
        from ink_2026_winter_ai_course.workshops_v2.shared import try_app

        lab = path.removeprefix("/api/try/").strip("/")
        if lab not in try_app.LABS and lab not in try_app.FLOW_LABS:
            return self.send_json({"error": "no page for this lab"}, HTTPStatus.NOT_FOUND)
        try:
            return self.send_json(try_app.post(lab, body))
        except try_app.TryError as e:
            return self.send_json({"error": str(e), "kind": e.kind}, HTTPStatus.BAD_REQUEST)
        except Exception as e:  # the page shows it; without an answer it would say "no site"
            return self.send_json(self.try_failed(e), HTTPStatus.INTERNAL_SERVER_ERROR)

    def try_get(self, lab: str) -> None:
        """/api/try: the labs with a page. /api/try/<lab>: what that lab's page shows.
        /api/try/<lab>/graph: the diagram of your own file, for a lab that has one.
        /api/try/<lab>/catalog: the tools each MCP server offers, for the MCP lab."""
        from ink_2026_winter_ai_course.workshops_v2.shared import try_app  # slow: on first use

        if not lab:
            return self.send_json(try_app.labs())
        lab, _, part = lab.partition("/")
        known = lab in try_app.LABS or lab in try_app.FLOW_LABS
        if not known or part not in ("", "graph", "catalog"):
            return self.send_json({"error": "no page for this lab"}, HTTPStatus.NOT_FOUND)
        try:
            if part == "graph":
                if not hasattr(try_app.adapter(lab), "graphs"):
                    return self.send_json(
                        {"error": "no diagram for this lab"}, HTTPStatus.NOT_FOUND
                    )
                return self.send_json(try_app.graph(lab))
            if part == "catalog":
                if not hasattr(try_app.adapter(lab), "catalog"):
                    return self.send_json(
                        {"error": "no catalog for this lab"}, HTTPStatus.NOT_FOUND
                    )
                return self.send_json(try_app.adapter(lab).catalog())
            return self.send_json(try_app.info(lab))
        except Exception as e:  # the page shows it; without an answer it would say "no site"
            return self.send_json(self.try_failed(e), HTTPStatus.INTERNAL_SERVER_ERROR)

    @staticmethod
    def try_failed(error: Exception) -> dict[str, str]:
        """What the page is told when a lab's code fails in a way it did not expect."""
        return {"error": f"{type(error).__name__}: {str(error)[:600]}", "kind": "error"}

    def lesson_icon(self) -> bytes | None:
        """The lessons' tab icon, taken from index.html's favicon line.

        Each page has its icon inline, but some browsers still ask for /favicon.ico (for example
        after a page changes its #hash), and a 404 for every page load clutters the log.
        """
        found = ICON_HREF.search((Path(self.directory) / "index.html").read_text(encoding="utf-8"))
        return unquote(found.group(1)).encode() if found else None

    def list_directory(self, path):  # type: ignore[override]
        """No folder listings: serve the pages by name only."""
        self.send_error(HTTPStatus.NOT_FOUND)
        return None

    def send_json(self, body: Any, code: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_bytes(json.dumps(body).encode(), "application/json", code)

    def send_bytes(self, data: bytes, kind: str, code: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        if "/api/status/" not in self.path:  # the page asks every few seconds: keep the log quiet
            super().log_message(format, *args)


def site_has_lab(name: str, port: int = PORT) -> bool:
    """True when the lesson site answers on this computer's `port` and tracks lab `name`.

    It asks the site's /api/labs, so another program on the port does not count. It waits at
    most a fraction of a second and never leaves this computer.
    """
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        conn.request("GET", "/api/labs")
        reply = conn.getresponse()
        labs = json.loads(reply.read()) if reply.status == HTTPStatus.OK else []
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()
    return isinstance(labs, list) and any(
        isinstance(lab, dict) and lab.get("lab") == name for lab in labs
    )


def has_tracker_page(pages: Path | None = None) -> bool:
    """True when the pages folder (PAGES unless given) holds the instructors' tracker page."""
    return ((pages or PAGES) / TRACKER_PAGE).is_file()


def tracker_line(name: str, port: int = PORT) -> str | None:
    """Return one line to end a lab command's output with: the link to this lab's tracker while
    the lesson site runs, or how to start the site. None for a lab with no tracker, or with no
    tracker page here."""
    if name not in tracked_labs() or not has_tracker_page():
        return None
    if site_has_lab(name, port):
        return f"See it on the tracker: http://127.0.0.1:{port}/lab.html?lab={name}"
    return (
        "To see it on the tracker, start the lesson site: uv run lab-site (or /start-lesson-site)"
    )


def main(argv: list[str] | None = None) -> None:
    """Start the lesson site on this computer only."""
    p = argparse.ArgumentParser(description="Serve the lesson pages on this computer.")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--pages", type=Path, default=PAGES, help="folder of lesson pages to serve")
    p.add_argument("--show", metavar="LAB", help="print one lab's status as JSON and exit")
    args = p.parse_args(argv)
    if args.show:
        try:
            print(json.dumps(status(args.show), indent=2))
        except KeyError:
            raise SystemExit(
                f"No tracker for {args.show}. Labs: {', '.join(tracked_labs())}."
            ) from None
        return
    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port), partial(Handler, directory=str(args.pages))
    )
    print(f"Lesson site: http://127.0.0.1:{args.port}/")
    for name in tracked_labs() if has_tracker_page(args.pages) else []:
        print(f"Lab tracker: http://127.0.0.1:{args.port}/lab.html?lab={name}")
    print(f"Try a lab's application: http://127.0.0.1:{args.port}/try.html")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


if __name__ == "__main__":
    main(sys.argv[1:])
