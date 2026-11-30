"""The build runner: one headless Claude Code build of a spec, in its own folder outside the repo.

Each build gets `~/spec-lab-runs/<pair>/build-<n>/`: a fresh copy of `service/` with the spec as
`SPEC.md`, committed to git so the scope check can diff against it. The build agent never sees
this lab's notes, grader, recordings, or other builds. It runs in Claude Code's safe mode (no
CLAUDE.md, skills, plugins, hooks or MCP servers) and restricted mode (file tools reach only the
build's own folder), with the permissions in `service/.claude/settings.json`: it may not edit
`checks/`, and the only command it may run that changes anything is `./checks/run` (Claude Code still
allows read-only ones, such as `ls` and `cat`, in acceptEdits mode).
"""

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
REPO = LAB.parents[3]
SERVICE = LAB / "service"
RUNS_HOME = Path(os.environ.get("PRODUCT_SPECS_RUNS") or Path.home() / "spec-lab-runs")
STATE = Path(os.environ.get("PRODUCT_SPECS_STATE") or LAB / "runs")
RECORDINGS = Path(os.environ.get("PRODUCT_SPECS_RECORDINGS") or LAB / "recordings")

PROMPT = "Read SPEC.md and implement it. Run ./checks/run and make it pass before you finish."
MODEL = "haiku"
MAX_OUTPUT = "CLAUDE_CODE_MAX_OUTPUT_TOKENS"  # the longest reply Claude Code may ask for
MAX_OUTPUT_DEFAULT = "16000"
TOOLS = "Read,Edit,Write,Glob,Grep,Bash"
ALLOWED = "Read,Edit,Write,Glob,Grep,Bash(./checks/run),Bash(./checks/run *)"
TIME_LIMIT_S = int(os.environ.get("PRODUCT_SPECS_TIME_LIMIT_S") or 240)
BUDGET_USD = 2.0
ESTIMATE_USD = 0.02  # the facilitator's estimate, until a recorded build gives a real number
# OpenRouter's dollars per million tokens: input, output, cache read, cache write. Claude Code
# doesn't know these slugs' prices ("costBasis": "unknown"), and its own figure for a Haiku build
# reads about 20 times what the key is charged, so a build's cost is its tokens at these prices.
PRICES = {
    "anthropic/claude-haiku-5.5": (0.10, 0.50, 0.01, 0.125),
    "anthropic/claude-sonnet-5.5": (2.00, 10.00, 0.10, 2.50),
}
IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".hypothesis", "*.pyc")


def claude_command(model: str = MODEL) -> list[str]:
    """The headless Claude Code command a build runs, from inside its run folder."""
    return [
        "claude",
        "-p",
        PROMPT,
        "--model",
        model,
        "--safe-mode",
        "--restricted",
        "--settings",
        ".claude/settings.json",
        "--permission-mode",
        "acceptEdits",
        "--tools",
        TOOLS,
        "--allowedTools",
        ALLOWED,
        "--permission-prompts",
        "none",
        "--no-session-persistence",
        "--max-budget-usd",
        str(BUDGET_USD),
        "--output-format",
        "stream-json",
        "--verbose",
    ]


def settings_env() -> dict[str, str]:
    """The ANTHROPIC_* variables from the first settings file that sets any.

    Restricted mode ignores settings files, and a build runs outside this repository, so the key
    that `./lab key` wrote (or the course's own Claude Code setup) is copied into the environment.
    """
    for path in (
        LAB / ".claude" / "settings.local.json",
        REPO / ".claude" / "settings.local.json",
        Path.home() / ".claude" / "settings.json",
    ):
        try:
            block = json.loads(path.read_text(encoding="utf-8")).get("env", {})
        except (OSError, ValueError, AttributeError):
            continue
        found = {k: str(v) for k, v in block.items() if k.startswith("ANTHROPIC_")}
        if found:
            return found
    return {}


def build_env() -> dict[str, str]:
    """The environment a build runs in: this lab's Python for ./checks/run, and the key.

    Shell variables win over settings files. With OpenRouter, a Claude Code session's own
    variables are dropped: a build started from the VS Code panel would otherwise pass on the
    panel's sign-in, and hang. The reply limit stays (16,000 tokens if none is set): OpenRouter
    refuses a call, with error 402, when the key can't cover the longest reply Claude Code asks for.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_SSE")}
    if not env.get("ANTHROPIC_BASE_URL"):
        env.update(settings_env())
    if env.get("ANTHROPIC_BASE_URL"):
        limit = env.get(MAX_OUTPUT, MAX_OUTPUT_DEFAULT)
        env = {k: v for k, v in env.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
        env[MAX_OUTPUT] = limit
    env["VIRTUAL_ENV"] = sys.prefix  # ./checks/run runs `uv run --no-project` in this environment
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def git(folder: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "-c",
            "user.name=lab",
            "-c",
            "user.email=lab@example.com",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def fresh_copy(folder: Path, spec_text: str) -> None:
    """A clean copy of service/ in `folder`, with the spec as SPEC.md, committed as the base."""
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(SERVICE, folder, ignore=IGNORE)
    (folder / "SPEC.md").write_text(spec_text, encoding="utf-8")
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "base")


def next_folder(pair: str) -> tuple[Path, int]:
    """The pair's next build folder and its number."""
    home = RUNS_HOME / safe_name(pair)
    taken = [
        int(p.name.split("-")[1]) for p in home.glob("build-*") if p.name.split("-")[1].isdigit()
    ]
    n = max(taken, default=0) + 1
    return home / f"build-{n}", n


def safe_name(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in text.strip()) or "pair"


def run_checks(folder: Path) -> subprocess.CompletedProcess[str]:
    """Run a service folder's ./checks/run, on this lab's Python."""
    return subprocess.run(
        [str(folder / "checks" / "run")],
        cwd=folder,
        env=build_env(),
        capture_output=True,
        text=True,
    )


def step_line(event: dict, folder: Path) -> str | None:
    """One short line for a tool use in the stream (`Read credits/handlers.py`), or None."""
    if event.get("type") != "assistant":
        return None
    out = []
    for part in (event.get("message") or {}).get("content") or []:
        if not isinstance(part, dict) or part.get("type") != "tool_use":
            continue
        name, args = part.get("name", "?"), part.get("input") or {}
        what = (
            args.get("file_path")
            or args.get("command")
            or args.get("pattern")
            or args.get("path")
            or ""
        )
        what = str(what)
        if what.startswith(str(folder)):
            what = what[len(str(folder)) :].lstrip("/")
        out.append(f"{name} {what}".strip())
    return "\n".join(out) or None


def run_claude(folder: Path, model: str = MODEL) -> dict:
    """Run the build, printing one line per tool use. Returns what the final message said."""
    proc = subprocess.Popen(
        claude_command(model),
        cwd=folder,
        env=build_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,  # so the time limit stops the build's own commands too
    )
    stopped = threading.Event()

    def stop() -> None:
        stopped.set()
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)

    timer = threading.Timer(TIME_LIMIT_S, stop)
    timer.start()
    start, result = time.time(), {}
    assert proc.stdout is not None
    with open(folder / "transcript.jsonl", "w", encoding="utf-8") as transcript:
        for raw in proc.stdout:
            transcript.write(raw)
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if line := step_line(event, folder):
                print(line, flush=True)
            if event.get("type") == "result":
                result = event
    proc.wait()
    timer.cancel()
    if stopped.is_set():
        limit = (
            f"{TIME_LIMIT_S // 60}-minute" if TIME_LIMIT_S % 60 == 0 else f"{TIME_LIMIT_S}-second"
        )
        print(f"Stopped at the {limit} limit.")
    seconds = (result.get("duration_ms") or 0) / 1000 or round(time.time() - start, 1)
    return {
        "summary": (result.get("result") or "").strip(),
        "seconds": round(seconds, 1),
        "cost_usd": priced_cost(result),
        "claude_code_cost_usd": result.get("total_cost_usd"),
        "is_error": bool(result.get("is_error")) or not result,
        "stopped": stopped.is_set(),
        "model": model,
    }


def priced_cost(result: dict) -> float | None:
    """A build's dollars: its tokens at OpenRouter's prices, or Claude Code's own figure when a
    model has no price here (an Anthropic Console key, say)."""
    usage = result.get("modelUsage") or {}
    total = 0.0
    for model, u in usage.items():
        price = PRICES.get(model.removesuffix("[1m]"))
        if price is None or not isinstance(u, dict):
            return result.get("total_cost_usd")
        fresh, out, read, write = price
        total += (
            u.get("inputTokens", 0) * fresh
            + u.get("outputTokens", 0) * out
            + u.get("cacheReadInputTokens", 0) * read
            + u.get("cacheCreationInputTokens", 0) * write
        ) / 1_000_000
    return round(total, 4) if usage else result.get("total_cost_usd")


# What a recorded transcript keeps of the init event: the facilitator's own skills, plugins,
# agents and sockets are left out.
INIT_KEEP = ("type", "subtype", "cwd", "tools", "model", "permissionMode", "apiKeySource",
             "claude_code_version")  # fmt: skip


def scrub_transcript(text: str, home: str = str(Path.home())) -> str:
    """A transcript fit to ship: the home folder as ~, the login name (as `ls -l` prints it) as
    `user`, and the session ids and the init event's extras left out."""
    login = re.compile(rf"\b{re.escape(Path(home).name)}\b")
    out = []
    for raw in text.splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue  # Claude Code's own stderr lines
        if not isinstance(event, dict):
            continue
        event.pop("session_id", None)
        event.pop("uuid", None)
        if event.get("subtype") == "init":
            event = {k: event[k] for k in INIT_KEEP if k in event}
        out.append(login.sub("user", json.dumps(event, ensure_ascii=False).replace(home, "~")))
    return "\n".join(out) + "\n"


def estimate() -> float:
    """Dollars for one build: the recorded checkpoint build's cost, or the facilitator's estimate."""
    try:
        cost = json.loads((RECORDINGS / "checkpoint" / "build.json").read_text(encoding="utf-8"))[
            "cost_usd"
        ]
        return float(cost)
    except (OSError, ValueError, KeyError, TypeError):
        return ESTIMATE_USD


def save_latest(info: dict) -> None:
    """Record a run folder as the latest build, for `./lab score` and `./lab probe --target build`."""
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "latest.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


def latest() -> dict | None:
    try:
        return json.loads((STATE / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
