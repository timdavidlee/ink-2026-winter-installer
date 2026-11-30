"""The lab's helper commands. Claude Code runs them for you; run from this lab folder:

    ./lab check [--offline]               setup: Claude Code, Python, the service, the prototype, the key
    ./lab key [--anthropic] [KEY]         save a key (the one thing you type yourself)
    ./lab probe [--target prototype|build]   send the test inputs in probes.yaml
    ./lab scenarios SPEC                  check a spec's scenarios are in the runnable form
    ./lab build SPEC [--replay] [--force] one headless Claude Code build of the spec
    ./lab score [--target prototype|build] [--limit 750]   the scoreboard row
    ./lab chat [--target prototype|build] MESSAGE [--new]  one turn with the credit desk assistant
    ./lab interview                       the interview prompt (prompt card #1)
    ./lab record NAME                     maintainers: keep the latest build as recordings/NAME/

Every command exits 0 on success, and prints one FAIL line with the reason otherwise.
"""

import argparse
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from ink_2026_winter_ai_course.workshops_v2.shared.console import Tone, band_tone, paint

from . import build, grader, replay, scenarios
from .runner import run_in_service

LAB = build.LAB
PROTOTYPE = LAB / "prototype"
PROBES = LAB / "probes.yaml"
SETTINGS_LOCAL = LAB / ".claude" / "settings.local.json"
LAB_ENV = LAB / ".env"
ENV_EXAMPLE = LAB / ".env.example"
MIN_CLAUDE = (2, 1)
NEEDED = (
    "fastapi",
    "httpx",
    "langchain",
    "langgraph",
    "langchain_openrouter",
    "hypothesis",
    "yaml",
    "pytest",
)

INTERVIEW_PROMPT = (
    'I\'m about to hand this ticket to a coding agent: "Support partial credits." Before anything '
    "is built, interview me. Ask one question at a time and wait for my answer. Ask only about "
    "things a user or another system could see: inputs, outputs, errors, limits, and what's out of "
    "scope. Don't ask about class names or code structure. For each question, say what you'll "
    "assume if I don't know. When you run out, list my answers, each tagged Rule, Scenario, "
    "Boundary, or Fine as is."
)


class Fail(Exception):
    """A command failed. The message is the one line printed after FAIL."""


# --- Small helpers -----------------------------------------------------------------------------


def money(c: int) -> str:
    return scenarios.cents(c)


def read_spec(path: str) -> tuple[Path, str]:
    p = Path(path)
    for candidate in (p, LAB / p):
        if candidate.is_file():
            return candidate, candidate.read_text(encoding="utf-8")
    raise Fail(f"no spec at {path}. Use a path like specs/mine.md")


def defaults() -> dict[str, str]:
    """The model slugs in .env.example (the facilitator fills them in)."""
    out = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        name, eq, value = line.partition("=")
        if eq and not line.lstrip().startswith("#"):
            out[name.strip()] = value.strip()
    return out


def read_env_file(path: Path) -> dict[str, str]:
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, eq, value = line.partition("=")
            if eq and not line.lstrip().startswith("#"):
                out[name.strip()] = value.strip().strip('"').strip("'")
    return out


def openrouter_key() -> str | None:
    """A key saved with `./lab key`, or else the course key (environment or the repo's .env)."""
    if key := read_env_file(LAB_ENV).get("OPENROUTER_API_KEY"):
        return key
    try:
        from ink_2026_winter_ai_course.llm import get_api_key

        return get_api_key().get_secret_value()
    except RuntimeError:
        return None


def mode_file() -> Path:
    return build.STATE / "mode.json"


def replay_mode() -> str | None:
    """The reason `./lab check` gave for replay mode, or None if it last found live mode."""
    try:
        state = json.loads(mode_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return state.get("reason") if state.get("mode") == "replay" else None


def save_mode(mode: str, reason: str = "") -> None:
    build.STATE.mkdir(parents=True, exist_ok=True)
    mode_file().write_text(json.dumps({"mode": mode, "reason": reason}) + "\n", encoding="utf-8")


def target_folder(target: str) -> tuple[Path, dict | None]:
    """The prototype folder, or the latest build's run folder and its record."""
    if target == "prototype":
        return PROTOTYPE, None
    info = build.latest()
    if not info or not Path(info["folder"]).is_dir():
        raise Fail('no build yet. Say "Build my spec." first, or use --target prototype')
    return Path(info["folder"]), info


# --- probe -------------------------------------------------------------------------------------


def load_probes() -> list[dict]:
    return yaml.safe_load(PROBES.read_text(encoding="utf-8"))


def probe_job(probe: dict) -> dict:
    return {
        "kind": "calls",
        "invoice": probe["invoice"],
        "lines": [],
        "hours_ago": 2,
        "calls": probe["calls"],
    }


def reply_text(step: dict, show: list[str]) -> str:
    body = step["body"]
    if 200 <= step["status"] < 300 and "credited" in body:
        text = f"credited {money(int(body['credited']))}"
        if "cases_left" in show and "cases_left" in body:
            text += f", cases_left {body['cases_left']}"
        return text
    if "message" in body:
        return f'"{body["message"]}"'
    return json.dumps(body)[:60]


def probe_lines(results: dict[str, dict]) -> list[str]:
    """`./lab probe` output: one line per call, in fixed columns."""
    out = []
    for probe in load_probes():
        pid = probe["id"]
        if "note_of" in probe:
            notes = [n for n in results[probe["note_of"]]["notes"] if n is not None]
            note = f'"{notes[0]}"' if notes else "(no credit)"
            out.append(f"{pid:<4}{probe['label']:<45}{'':<5}{note}".rstrip())
            continue
        for i, (call, step) in enumerate(zip(probe["calls"], results[pid]["steps"], strict=True)):
            calls = ""
            if step["calls"]:
                calls = "calls: " + ", ".join(step["calls"])
                for fn, say in (call.get("missing") or {}).items():
                    if fn not in step["calls"]:
                        calls += f" ({say})"
            reply = reply_text(step, call.get("show", ["credited"]))
            head = pid if i == 0 else ""
            out.append(
                f"{head:<4}{call['label']:<45}{step['status']:<5}{reply:<33}{calls}".rstrip()
            )
    return out


def probe_all(folder: Path) -> list[str]:
    probes = [p for p in load_probes() if "calls" in p]
    results = run_in_service(folder, [probe_job(p) for p in probes])
    return probe_lines({p["id"]: r for p, r in zip(probes, results, strict=True)})


def cmd_probe(a) -> None:
    folder, _ = target_folder(a.target)
    print("\n".join(probe_all(folder)))


# --- scenarios ---------------------------------------------------------------------------------


def scenario_lines(text: str) -> tuple[list[str], int, int]:
    good, bad = scenarios.parse(text)
    order = {sc.id: f"{sc.id} ok: {sc.summary()}" for sc in good}
    order.update({sid: scenarios.not_runnable_line(sid, frag) for sid, frag in bad})
    ids = sorted(order, key=lambda s: int(s[1:]))
    return [order[i] for i in ids], len(good), len(bad)


def print_scenarios(lines: list[str]) -> None:
    """Print the scenario lines, `ok` in green and `can't read` in red on a terminal."""
    if not lines:
        print()
    for line in lines:
        sid, _, rest = line.partition(" ")
        if rest.startswith("ok"):
            line = f"{sid} {paint('ok', 'ok')}{rest[2:]}"
        elif rest.startswith("can't read"):
            unread = paint("can't read", "fail")
            line = f"{sid} {unread}{rest[10:]}"
        print(line)


def cmd_scenarios(a) -> None:
    _, text = read_spec(a.spec)
    lines, good, bad = scenario_lines(text)
    print_scenarios(lines)
    if not good and not bad:
        raise Fail("no scenarios found. Write them as S1., S2., ... under ## Scenarios")
    if bad:
        raise Fail(
            f"{bad} of {good + bad} scenarios are not in the runnable form. Fix the lines above"
        )


# --- score -------------------------------------------------------------------------------------


def score_tone(line: str) -> Tone | None:
    """The colour of one score line: the title in bold, scenario counts in their band, rules
    broken and failed checks in red. The tab-separated row last is for machines: no colour."""
    if "\t" in line:
        return None
    if not line.startswith(" "):
        return "head"
    if m := re.match(r"  (?:Visible|Hidden) scenarios +(\d+)/(\d+)", line):
        return band_tone(int(m[1]), int(m[2]))
    if line.startswith(("  Visible scenarios", "  Hidden scenarios")):
        return None
    if line.startswith("  Rules broken"):
        return "ok" if line.rstrip().endswith("none") else "fail"
    if line.startswith("  Out of scope"):
        return None if line.rstrip().endswith(("none", "n/a")) else "warn"
    if line.startswith(("  Spec length", "  Time and cost")):
        return None
    return "fail"  # a broken rule's example, or a hidden scenario that failed


def print_score(lines: list[str]) -> None:
    """Print the score block, each line in its colour on a terminal (plain text otherwise)."""
    for line in lines:
        tone = score_tone(line)
        print(line if tone is None else paint(line, tone))


def cmd_score(a) -> None:
    folder, info = target_folder(a.target)
    if info is None:
        score = grader.grade(folder, a.limit)
        score.title = "Prototype" + (f" · ${a.limit} limit" if a.limit != 500 else "")
    else:
        spec = (folder / "SPEC.md").read_text(encoding="utf-8")
        score = grader.grade(folder, a.limit, spec_text=spec)
        meta = json.loads((folder / "build.json").read_text(encoding="utf-8"))
        score.pair = str(info.get("pair_label", info["pair"]))
        score.build = str(info["build"])
        score.mode = info["mode"]
        score.out_of_scope = grader.out_of_scope(folder)
        score.seconds, score.cost = meta.get("seconds"), meta.get("cost_usd")
        score.failed_descriptions = []
        limit = f" · ${a.limit} limit" if a.limit != 500 else ""
        score.title = f"Pair {score.pair} · build {score.build} · {score.mode}{limit}"
    print_score(score.lines())


# --- build and record --------------------------------------------------------------------------


def cmd_build(a) -> None:
    path, text = read_spec(a.spec)
    lines, good, bad = scenario_lines(text)
    if bad and not a.force:
        print_scenarios(lines)
        raise Fail(
            f"{bad} scenarios are not in the runnable form. Fix them, or build anyway with --force"
        )
    if not good:
        print("Note: this spec has no runnable scenarios, so only the hidden ones will be scored.")
    pair = scenarios.pair(text)
    reason = (
        None if not (a.replay or replay_mode()) else (replay_mode() or "you asked for --replay")
    )
    folder, n = build.next_folder(pair)
    info = {
        "folder": str(folder),
        "pair": build.safe_name(pair),
        "pair_label": pair if pair != "pair" else "?",
        "build": n,
        "spec": str(path),
    }
    if reason:
        name, why = replay.choose(text)
        source = replay.recording(name)
        if source is None:
            raise Fail(replay.missing_message(name).removeprefix("FAIL "))
        build.fresh_copy(folder, text)
        replay.copy_into(source, folder)
        meta = json.loads((folder / "build.json").read_text(encoding="utf-8"))
        meta.update(mode="replay", recording=name)
        (folder / "build.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(f'{paint("REPLAY", "warn")}: using the recorded build "{name}" because {why}.')
        build.save_latest({**info, "mode": "replay", "recording": name})
        print('Next: say "Score my build."')
        return
    if shutil.which("claude") is None:
        raise Fail("claude is not on your PATH. Install Claude Code, or build with --replay")
    build.fresh_copy(folder, text)
    model = build.build_env().get("ANTHROPIC_DEFAULT_HAIKU_MODEL") or build.MODEL
    print(
        f"Building from {a.spec} with {model}. Usually 1 to 3 minutes, about ${build.estimate():.2f}."
    )
    meta = build.run_claude(folder)
    meta["mode"] = "live"
    (folder / "build.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    build.save_latest({**info, "mode": "live"})
    print()
    print(meta["summary"] or "(the build ended without a summary)")
    print(f"Time and cost: {grader.time_and_cost(meta['seconds'], meta['cost_usd'])}")
    if meta["is_error"] and not meta["summary"]:
        raise Fail("the build did not finish. Run ./lab check; score what it left with ./lab score")
    print('Next: say "Score my build."')


def cmd_record(a) -> None:
    folder, info = target_folder("build")
    dest = build.RECORDINGS / a.name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        folder, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache")
    )
    transcript = dest / "transcript.jsonl"
    if transcript.is_file():
        text = transcript.read_text(encoding="utf-8")
        transcript.write_text(build.scrub_transcript(text), encoding="utf-8")
    print(f"Recorded build {info['build'] if info else '?'} as {dest}")


# --- check and key -----------------------------------------------------------------------------


def check_claude() -> str:
    if shutil.which("claude") is None:
        raise Fail(
            "claude not found. Install Claude Code (https://code.claude.com/docs), open a new terminal"
        )
    out = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60).stdout
    try:
        version = tuple(int(x) for x in out.split()[0].split(".")[:2])
    except (IndexError, ValueError):
        raise Fail(f"claude --version said {out.strip()!r}. Reinstall Claude Code") from None
    if version < MIN_CLAUDE:
        raise Fail(f"Claude Code {out.split()[0]} is too old. Update Claude Code")
    return out.split()[0]


def check_offline() -> None:
    check_claude()
    for name in NEEDED:
        try:
            __import__(name)
        except ImportError:
            raise Fail(f"{name} is not installed. Run uv sync") from None
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "service"
        shutil.copytree(build.SERVICE, copy, ignore=build.IGNORE)
        done = build.run_checks(copy)
    if done.returncode != 0:
        tail = (done.stdout + done.stderr).strip().splitlines()[-1:] or ["no output"]
        raise Fail(
            f"the service's checks failed ({tail[0]}). Run uv sync, then ask the facilitator"
        )
    p1 = next(p for p in load_probes() if p["id"] == "P1")
    step = run_in_service(PROTOTYPE, [probe_job(p1)])[0]["steps"][0]
    if (step["status"], step["body"].get("credited")) != (200, 45000):
        raise Fail("the prototype answered P1 wrongly. Ask the facilitator")


def console_key() -> str | None:
    """The Anthropic Console key saved with `./lab key --anthropic`, if that is the route."""
    try:
        env = json.loads(SETTINGS_LOCAL.read_text(encoding="utf-8")).get("env", {})
    except (OSError, ValueError, AttributeError):
        return None
    return None if env.get("ANTHROPIC_BASE_URL") else env.get("ANTHROPIC_API_KEY") or None


def check_console(key: str) -> str:
    """List the models the Console key can use (no tokens spent). Returns the OK line's detail."""
    import httpx

    try:
        httpx.get(
            "https://api.anthropic.com/v1/models",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            timeout=30,
        ).raise_for_status()
    except httpx.HTTPError as e:
        raise Fail(f"the Anthropic Console key did not work ({type(e).__name__})") from None
    return "Anthropic Console key works (./lab chat needs an OpenRouter key)"


def check_live() -> str:
    """One tiny OpenRouter call and the key's remaining credit. Returns the OK line's detail.

    After `./lab key --anthropic`, builds use the Console key, so that key is the one checked.
    """
    import httpx

    if key := console_key():
        return check_console(key)
    key = openrouter_key()
    if not key:
        raise Fail("no OpenRouter key")
    headers = {"Authorization": f"Bearer {key}"}
    model = os.environ.get("LAB_ASSISTANT_MODEL") or defaults().get("LAB_ASSISTANT_MODEL")
    try:
        r = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json={
                "model": model,
                "messages": [{"role": "user", "content": "Say OK."}],
                "max_tokens": 5,
            },
            timeout=30,
        )
        r.raise_for_status()
        k = (
            httpx.get("https://openrouter.ai/api/v1/key", headers=headers, timeout=30)
            .json()
            .get("data", {})
        )
    except httpx.HTTPError as e:
        raise Fail(f"the key did not work ({type(e).__name__})") from None
    left = k.get("limit_remaining")
    return (
        f"key works, ${left:.2f} left on it"
        if isinstance(left, int | float)
        else "key works, no credit limit"
    )


def cmd_check(a) -> None:
    check_offline()
    if a.offline:
        print(f"{paint('OK', 'ok')}  offline check passed")
        return
    try:
        detail = check_live()
    except Fail as e:
        reason = f"{e}; builds are recorded ones, probing and scoring are real"
        save_mode("replay", reason)
        print(f"{paint('OK', 'ok')}  replay mode: {reason}")
        return
    save_mode("live")
    print(f"{paint('OK', 'ok')}  live: {detail}")


def cmd_key(a) -> None:
    key = a.key
    if not key:
        if sys.stdin.isatty():
            import getpass

            key = getpass.getpass("Paste the key, then press Enter: ")
        else:
            key = sys.stdin.read()
    key = "".join(key.split()).strip("\"'")  # a key pasted with its quotes from a .env line
    if not key:
        raise Fail("no key given. Run ./lab key and paste the key")
    slugs = defaults()
    try:
        settings = json.loads(SETTINGS_LOCAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    env = {k: v for k, v in settings.get("env", {}).items() if not k.startswith("ANTHROPIC_")}
    if a.anthropic:
        env["ANTHROPIC_API_KEY"] = key
    else:
        env.update(
            ANTHROPIC_BASE_URL="https://openrouter.ai/api",
            ANTHROPIC_AUTH_TOKEN=key,
            ANTHROPIC_API_KEY="",
            ANTHROPIC_DEFAULT_HAIKU_MODEL=slugs.get("LAB_BUILD_MODEL", ""),
            ANTHROPIC_DEFAULT_SONNET_MODEL=slugs.get("LAB_SESSION_MODEL", ""),
            ANTHROPIC_DEFAULT_OPUS_MODEL=slugs.get("LAB_SESSION_MODEL", ""),
        )
    settings["env"] = env
    SETTINGS_LOCAL.parent.mkdir(exist_ok=True)
    SETTINGS_LOCAL.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    lines = (
        [x for x in LAB_ENV.read_text(encoding="utf-8").splitlines()] if LAB_ENV.is_file() else []
    )
    lines = [x for x in lines if not x.startswith("OPENROUTER_API_KEY=")]
    if not a.anthropic:
        lines.append(f"OPENROUTER_API_KEY={key}")
    LAB_ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        'Saved. Reload the VS Code window (Command Palette: Reload Window), then say "Check my setup."'
    )


# --- chat and interview ------------------------------------------------------------------------


def cmd_chat(a) -> None:
    key = openrouter_key()
    if not key:
        raise Fail("lab chat needs an OpenRouter key (it is live only). Ask the facilitator")
    folder, _ = target_folder(a.target)
    os.environ["OPENROUTER_API_KEY"] = key
    os.environ.setdefault("LAB_ASSISTANT_MODEL", defaults().get("LAB_ASSISTANT_MODEL", ""))
    sys.path.insert(0, str(folder))
    import app as app_module  # type: ignore[import-not-found]  # the service folder's own module
    from assistant.graph import build_graph  # type: ignore[import-not-found]  # the service folder's own module
    from assistant.llm import make_model  # type: ignore[import-not-found]  # the service folder's own module
    from fastapi.testclient import TestClient
    from invoices import store as store_module  # type: ignore[import-not-found]  # the service folder's own module
    from langchain_core.messages import HumanMessage, messages_from_dict, messages_to_dict

    history_file, store_file = build.STATE / "chat.json", build.STATE / "chat-store.pkl"
    history, store = [], None
    if not a.new and history_file.is_file():
        saved = json.loads(history_file.read_text(encoding="utf-8"))
        if saved.get("folder") == str(folder):
            history = messages_from_dict(saved["messages"])
            store = pickle.loads(store_file.read_bytes()) if store_file.is_file() else None
    store = store or store_module.seed(store_module.get_now())
    app_module.app.dependency_overrides[store_module.get_store] = lambda: store
    graph = build_graph(make_model(), TestClient(app_module.app, raise_server_exceptions=False))
    out = graph.invoke({"messages": [*history, HumanMessage(a.message)]})
    for m in out["messages"][len(history) + 1 :]:
        for call in getattr(m, "tool_calls", None) or []:
            print(f"  tool: {call['name']}({json.dumps(call['args'])})")
        if m.type == "tool":
            print(f"  reply: {str(m.content)[:200]}")
    print(f"Assistant: {out['messages'][-1].content}")
    build.STATE.mkdir(parents=True, exist_ok=True)
    history_file.write_text(
        json.dumps({"folder": str(folder), "messages": messages_to_dict(out["messages"])}),
        encoding="utf-8",
    )
    store_file.write_bytes(pickle.dumps(store))


def cmd_interview(a) -> None:
    print(INTERVIEW_PROMPT)


# --- main --------------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="lab", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("--offline", action="store_true")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("key")
    p.add_argument("--anthropic", action="store_true")
    p.add_argument("key", nargs="?")
    p.set_defaults(fn=cmd_key)
    for name, fn, default in (("probe", cmd_probe, "prototype"), ("score", cmd_score, "build")):
        p = sub.add_parser(name)
        p.add_argument("--target", choices=["prototype", "build"], default=default)
        if name == "score":
            p.add_argument("--limit", type=int, choices=[500, 750], default=500)
        p.set_defaults(fn=fn)
    p = sub.add_parser("scenarios")
    p.add_argument("spec")
    p.set_defaults(fn=cmd_scenarios)
    p = sub.add_parser("build")
    p.add_argument("spec")
    p.add_argument("--replay", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_build)
    p = sub.add_parser("chat")
    p.add_argument("--target", choices=["prototype", "build"], default="build")
    p.add_argument("message")
    p.add_argument("--new", action="store_true")
    p.set_defaults(fn=cmd_chat)
    sub.add_parser("interview").set_defaults(fn=cmd_interview)
    p = sub.add_parser("record")
    p.add_argument("name", choices=sorted(replay.HOW_TO_RECORD))
    p.set_defaults(fn=cmd_record)
    return ap


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        a.fn(a)
    except Fail as e:
        print(f"{paint('FAIL', 'fail')} {e}")
        return 1
    except RuntimeError as e:  # a service folder that won't import, or a crashed run
        print(f"{paint('FAIL', 'fail')} {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
