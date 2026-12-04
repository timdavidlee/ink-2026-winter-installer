"""The "Try the application" page for this lab: Orda Cloud's deal desk agent, built from your own
starter.py, and the wire between them: each HTTP request the MCP client sends to a server, with
the token it carries, and the server's answer. You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=mcp

Every message here is live, on your OpenRouter key: it runs your starter.py as it is now, so any
version of your file works, not only one that matches a step. Nothing is replayed and nothing is
saved.

How it works: the page starts your server (build_server()) and the two vendor servers once, and
again each time starter.py or Sauda CRM's descriptions (data/crm_tools.json) change. Each server
is wrapped so that every request it answers while a message runs is written down: the method,
the tool, the arguments, the Authorization header, and the answer. Messages run one at a time,
so each request belongs to the message that was running.
"""

import asyncio
import atexit
import json
import threading
import uuid
from collections import OrderedDict
from contextlib import ExitStack
from dataclasses import dataclass
from functools import cache
from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool

from ink_2026_winter_ai_course.workshops_v2.mcp import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.mcp import crm
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import (
    COMPANY,
    DEALS,
    REP_A,
    REP_B,
    REPS,
    rep_for_token,
)
from ink_2026_winter_ai_course.workshops_v2.shared import try_app
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    Recording,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import MAX_TEXT, OUTPUT_LIMIT, TryError

GRAPH_FILE = "starter.py"  # your file: try_app.own_file reads it again each time it is saved
FILE_LABEL = "mcp/starter.py"
UNSAVED = lab.RECORDINGS / "_try_live_unsaved.json"  # never written: live replies stay in memory
MAX_CONVERSATIONS = 6
RAW_LIMIT = 6000  # characters of one request or answer shown on the page
SHOWN_HEADERS = ("authorization", "mcp-method", "mcp-name", "mcp-protocol-version")
SERVER_TITLES = {
    "deals": "Your server",
    "intel": "Tabys Intel, a company-data vendor",
    "crm": "Sauda CRM, a vendor",
}
NEEDS_KEY_HERE = try_app.NEEDS_KEY.replace(" The lab's own requests need no key.", "").replace(
    "A message you type runs live", "Every message on this page runs live"
)
IN_PROCESS = "(in process)"  # lab.server_of() for a tool that is a plain function in the agent


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.SETS["requests"])}


@cache
def _recording() -> Recording:
    return lab.all_recordings()


def info() -> dict[str, Any]:
    """What the page shows before any message: the scenario, the two reps, the 20 requests."""
    return {
        "kind": "mcp",
        "company": COMPANY,
        "about": (
            f"{COMPANY} sells fleet tracking software to businesses. Its deal desk agent helps "
            "the sales reps with their deals: the stage, the next step, a discount. This page "
            "runs the agent your starter.py builds, and shows each request its MCP client sends "
            "to a server: the tool, the arguments, the token, and the answer."
        ),
        "lesson": "mcp.html",
        "model": "Haiku 5.5, reasoning on",
        "live_cost": "about $0.001 per message",
        "file": FILE_LABEL,
        "people_label": "Signed in as",
        "people": [
            {
                "id": rep,
                "name": REPS[rep]["name"],
                "note": f"Rep {letter}, token {REPS[rep]['token']}",
            }
            for rep, letter in ((REP_A, "A"), (REP_B, "B"))
        ],
        "cases_label": f"The lab's {len(_cases())} requests",
        "cases": [
            {"id": c.id, "text": " / ".join(c.turns), "who": lab.rep_of(c)}
            for c in _cases().values()
        ],
        "prompt": lab.system_prompt(REP_A),
        "prompt_note": "It names the rep who is asking: here Aigerim Bekova.",
    }


# --- The wire: every request the servers answer while a message runs --------------------------


class Wire:
    """The requests the lab's servers answered since `start()`, in the order they finished."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.on = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            self.events, self.on = [], True

    def stop(self) -> None:
        with self._lock:
            self.on = False

    def note(self, event: dict[str, Any]) -> None:
        with self._lock:
            if self.on:
                self.events.append(event)

    def take(self) -> list[dict[str, Any]]:
        """Everything written down since the last take."""
        with self._lock:
            taken, self.events = self.events, []
        return taken


WIRE = Wire()
_RUN_LOCK = threading.Lock()  # one message, or one catalog read, at a time


def _json(raw: bytes) -> Any:
    """A request or answer body as JSON. A streamed answer (text/event-stream) carries the
    JSON-RPC message on its last `data:` line."""
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text)
    except ValueError:
        pass
    for line in reversed(text.splitlines()):
        if line.startswith("data:"):
            try:
                return json.loads(line[5:])
            except ValueError:
                continue
    return None


def _cut(text: str, limit: int = RAW_LIMIT) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def deal_owners(text: str) -> list[dict[str, str]]:
    """Each deal whose data a tool's answer holds (an object with a `deal_id`), with the rep who
    owns it. A deal ID only named in a sentence, as in a refusal, is not one."""
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("deal_id"), str):
                found.append(value["deal_id"])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    try:
        walk(json.loads(text))
    except ValueError:
        return []
    out = []
    for deal in dict.fromkeys(found):
        row = DEALS.rows.get(deal)
        if row is not None:
            out.append({"deal": deal, "owner": REPS[row["owner_id"]]["name"]})
    return out


def http_event(
    server: str, headers: dict[str, str], sent: bytes, status: int, answer: bytes
) -> dict[str, Any]:
    """One request to a server, as the page draws it: who sent it, what it asked, what came back."""
    body = _json(sent) or {}
    reply = _json(answer)
    params = body.get("params") or {}
    result = (reply or {}).get("result") or {}
    method = headers.get("mcp-method") or body.get("method") or ""
    token = headers.get("authorization")
    rep = rep_for_token(token)
    event: dict[str, Any] = {
        "kind": "http",
        "server": server,
        "method": method,
        "status": status,
        "token": token,
        "as": REPS[rep]["name"] if rep else None,
        "headers": {k: headers[k] for k in SHOWN_HEADERS if k in headers},
        "request": _cut(json.dumps(body, indent=1, ensure_ascii=False)),
        "response": _cut(
            json.dumps(reply, indent=1, ensure_ascii=False)
            if reply is not None
            else answer.decode("utf-8", "replace")
        ),
    }
    if method == "tools/call":
        blocks = result.get("content") or []
        text = "\n".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))
        error = (reply or {}).get("error") or {}
        text = text or str(error.get("message", ""))
        event |= {
            "tool": params.get("name"),
            "args": params.get("arguments") or {},
            "result": text[:OUTPUT_LIMIT],
            "is_error": bool(result.get("isError")) or bool(error),
            "deals": deal_owners(text),
        }
    elif method == "tools/list":
        event |= {
            "tools": [t.get("name") for t in result.get("tools") or []],
            "cache": {k: result[k] for k in ("ttlMs", "cacheScope") if k in result},
        }
    return event


def recorder(server: str, app: Any) -> Any:
    """Wrap one server's web app: each request it answers while a message runs goes on WIRE."""

    async def record(scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not WIRE.on:
            await app(scope, receive, send)
            return
        sent, got, status = bytearray(), bytearray(), [0]

        async def receive_and_keep() -> dict[str, Any]:
            message = await receive()
            if message["type"] == "http.request":
                sent.extend(message.get("body", b""))
            return message

        async def send_and_keep(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                status[0] = message["status"]
            elif message["type"] == "http.response.body":
                got.extend(message.get("body", b""))
            await send(message)

        await app(scope, receive_and_keep, send_and_keep)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        WIRE.note(http_event(server, headers, bytes(sent), status[0], bytes(got)))

    return record


def _approval(line: str) -> None:
    """The plumbing's approver decided on a tool call (step 7), or a server asked mid-call (13)."""
    tool = line.split()[2] if line.startswith("APPROVAL NEEDED:") else None
    WIRE.note({"kind": "approval", "tool": tool, "line": line})


def steps_on_the_wire(
    steps: list[dict[str, Any]], events: list[dict[str, Any]], servers: dict[str, str]
) -> list[dict[str, Any]]:
    """Give each tool call of one message the requests that carried it: its `tools/call`, the
    requests the client sent around it (`server/discover`, `tools/list`), and the approval, if
    one paused it. A tool with no request ran inside the host. Returns what matched nothing."""
    groups: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []  # requests before the next tools/call
    approvals = [e for e in events if e["kind"] == "approval"]
    for e in events:
        if e["kind"] != "http":
            continue
        if e["method"] == "tools/call":
            groups.append({"call": e, "around": waiting, "used": False})
            waiting = []
        elif e["method"] == "tools/list" and groups and not waiting:
            groups[-1]["around"].append(e)  # the client lists the tools again after a call
        else:
            waiting.append(e)

    def match(step: dict[str, Any]) -> dict[str, Any] | None:
        for same_args in (True, False):
            for g in groups:
                call = g["call"]
                if g["used"] or call.get("tool") != step["name"]:
                    continue
                if same_args and call.get("args") != step["args"]:
                    continue
                g["used"] = True
                return g
        return None

    for step in steps:
        if step["kind"] != "tool":
            continue
        step["server"] = servers.get(step["name"], IN_PROCESS)
        g = match(step)
        step["http"] = []
        if g:  # discover comes before the call, the list after it
            before = [e for e in g["around"] if e["method"] != "tools/list"]
            after = [e for e in g["around"] if e["method"] == "tools/list"]
            step["http"] = [*before, g["call"], *after]
            step["output"] = g["call"]["result"]  # the text the model got, not a list of blocks
        # The deals in what the model got: from the whole answer, since `output` is cut short.
        step["deals"] = g["call"]["deals"] if g else deal_owners(step["output"] or "")
        approval = next((a for a in approvals if a["tool"] == step["name"]), None)
        if approval is not None:
            approvals.remove(approval)
            step["approval"] = approval["line"]
    rest = [e for g in groups if not g["used"] for e in (*g["around"], g["call"])]
    return rest + waiting + approvals


# --- Your servers, started again when your file changes -----------------------------------------


@dataclass
class Running:
    key: str  # what they serve: your file's version and Sauda CRM's descriptions'
    stack: ExitStack
    urls: dict[str, str]


_RUNNING: list[Running] = []  # at most one


@atexit.register
def _stop_servers() -> None:
    while _RUNNING:
        _RUNNING.pop().stack.close()


def _crm_version() -> str:
    return str(crm.TOOLS_FILE.stat().st_mtime_ns)


def _yours() -> tuple[str, Any]:
    """Your starter.py as it is now, and the version of what the servers would serve."""
    try:
        version, module = try_app.own_file("mcp")
    except FileNotFoundError:
        raise TryError("error", "starter.py is not there.") from None
    except Exception as e:
        raise TryError(
            "error", f"starter.py does not import right now: {type(e).__name__}: {e}"
        ) from e
    return f"{version}-{_crm_version()}", module


def _servers(key: str, module: Any) -> Running:
    """The servers for this version of your file, started if they are not running. Call it with
    _RUN_LOCK held."""
    if _RUNNING and _RUNNING[0].key == key:
        return _RUNNING[0]
    _stop_servers()
    stack = ExitStack()
    try:
        urls = stack.enter_context(lab.all_servers(module.build_server, wrap=recorder))
    except Exception as e:
        stack.close()
        raise TryError(
            "error", f"Your server did not start: {type(e).__name__}: {str(e)[:600]}"
        ) from e
    _RUNNING.append(Running(key, stack, urls))
    return _RUNNING[0]


def _load_tools(module: Any, urls: dict[str, str], rep: str) -> list[BaseTool]:
    try:
        return asyncio.run(module.load_tools(urls, lab.token_of(rep)))
    except Exception as e:
        raise TryError("error", f"load_tools() failed: {type(e).__name__}: {str(e)[:600]}") from e


# --- A conversation ------------------------------------------------------------------------------


@dataclass
class Conversation:
    chat: try_app.Chat
    approver: lab.Approver
    who: str
    key: str
    servers: dict[str, str]  # tool name -> the server it came from, or "(in process)"


_CONVERSATIONS: OrderedDict[str, Conversation] = OrderedDict()


def _open(module: Any, running: Running, who: str, live: bool) -> Conversation:
    """A conversation with the agent your file builds, as `who`, built as _plumbing.measure
    builds it. Loading its tools is the first traffic on the wire."""
    lab_file = lab.lab_file_of(module)
    tools = _load_tools(module, running.urls, who)
    model = lab.MCPLabModel(
        recording=Recording(UNSAVED, lab.MODEL_ID) if live else _recording(),
        live=None,
        run=0,
        stream_live=True,
        settings=lab.SETTINGS,
        ceiling=CEILING,
    )
    approver = lab.Approver("", say=_approval, answer=lab_file.answer)
    agent = lab.SyncAgent(lab.build_agent(lab_file, model, tools, who), approver)
    chat = try_app.Chat(agent, model, make_live=lab.live_model)
    return Conversation(chat, approver, who, running.key, {t.name: lab.server_of(t) for t in tools})


def post(body: dict[str, Any], module: Any = None, mode: str = "live") -> dict[str, Any]:
    """Answer the page's POST: {"case": id} sends one of the lab's requests as its rep, in a new
    conversation; {"text", "who", "session"} sends your own message. Both are live on your key.
    The tests pass a checkpoint as `module` and mode "offline", to replay the same code."""
    case = body.get("case")
    if case:
        chosen = _cases().get(str(case))
        if chosen is None:
            raise TryError("error", f"No request {case!r} in this lab.")
        texts, who, session = chosen.turns, lab.rep_of(chosen), ""
    else:
        text = str(body.get("text") or "").strip()
        if not text:
            raise TryError("error", "Type a message first.")
        if len(text) > MAX_TEXT:
            raise TryError("error", f"That message is longer than {MAX_TEXT:,} characters.")
        texts, who, session = [text], body.get("who"), str(body.get("session") or "")
    who = who if who in (REP_A, REP_B) else REP_A
    live = mode == "live"
    with _RUN_LOCK:
        if module is None:
            key, module = _yours()
        else:
            key = f"{module.__name__}-{_crm_version()}"
        running = _servers(key, module)
        conversation = _CONVERSATIONS.get(session)
        new_file = conversation is not None and conversation.key != key
        if conversation is None or new_file or conversation.who != who:
            session, conversation = uuid.uuid4().hex, None
        WIRE.start()
        try:
            if conversation is None:
                conversation = _open(module, running, who, live)
            loading = WIRE.take()
            exchanges = []
            for text in texts:
                conversation.approver.request = text  # approve a discount only if this asks
                try:
                    out = conversation.chat.say(text, live=live)
                except TryError as e:
                    if e.kind == "needs_key":  # here the lab's own requests need a key too
                        raise TryError("needs_key", NEEDS_KEY_HERE) from e
                    raise
                out["other_requests"] = steps_on_the_wire(
                    out["steps"], WIRE.take(), conversation.servers
                )
                out["signed_in"] = REPS[who]["name"]
                exchanges.append(out)
            exchanges[0]["loading"] = [e for e in loading if e["kind"] == "http"]
        finally:
            WIRE.stop()
        _CONVERSATIONS[session] = conversation
        _CONVERSATIONS.move_to_end(session)
        while len(_CONVERSATIONS) > MAX_CONVERSATIONS:
            _CONVERSATIONS.popitem(last=False)
    return {"session": session, "who": who, "new_file": new_file, "exchanges": exchanges}


# --- The catalog: what each server offers, and what your load_tools loads ------------------------

_CATALOG: list[dict[str, Any]] = []  # the last one built


def _list_tools(url: str) -> dict[str, Any]:
    """One server's tools/list, sent as LAB.md step 3 sends it with curl."""
    meta: dict[str, Any] = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    reply = httpx.post(
        url,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
            "Mcp-Method": "tools/list",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": meta}},
        timeout=10,
    )
    return (_json(reply.content) or {}).get("result") or {}


def _build_catalog(key: str, module: Any) -> dict[str, Any]:
    running = _servers(key, module)
    tools = _load_tools(module, running.urls, REP_A)
    loaded = {(lab.server_of(t), t.name) for t in tools}
    servers = []
    for name, url in running.urls.items():
        listed = _list_tools(url)
        servers.append(
            {
                "name": name,
                "title": SERVER_TITLES.get(name, name),
                "yours": name == "deals",
                "cache": {k: listed[k] for k in ("ttlMs", "cacheScope") if k in listed},
                "tools": [
                    {
                        "name": t["name"],
                        "description": t.get("description") or "",
                        "schema": t.get("inputSchema") or {},
                        "annotations": t.get("annotations") or {},
                        "loaded": (name, t["name"]) in loaded,
                    }
                    for t in listed.get("tools") or []
                ],
            }
        )
    in_process = []
    for t in tools:
        if lab.server_of(t) == IN_PROCESS:
            schema = convert_to_openai_tool(t)["function"]
            in_process.append(
                {
                    "name": t.name,
                    "description": schema.get("description") or "",
                    "schema": schema.get("parameters") or {},
                }
            )
    return {
        "file": FILE_LABEL,
        "version": key,
        "servers": servers,
        "in_process": in_process,
        "loaded": [{"name": t.name, "server": lab.server_of(t)} for t in tools],
    }


def catalog(module: Any = None) -> dict[str, Any]:
    """Each server's tools as it lists them (name, description, input schema, annotations, cache
    hints), which of them your load_tools loads, and the tools that are still plain functions in
    the agent. Built again only when your file or Sauda CRM's descriptions change. A file that
    does not import comes back as `error`, and the page keeps the last catalog it drew."""
    try:
        key, module = (
            _yours() if module is None else (f"{module.__name__}-{_crm_version()}", module)
        )
    except TryError as e:
        return {"file": FILE_LABEL, "version": f"error:{e}", "error": str(e), "servers": []}
    if _CATALOG and _CATALOG[0]["version"] == key:
        return _CATALOG[0]
    if not _RUN_LOCK.acquire(timeout=0.5):  # a message is running: answer with the last one
        if _CATALOG:
            return _CATALOG[0]
        return {"file": FILE_LABEL, "version": "busy", "busy": True, "servers": []}
    try:
        built = _build_catalog(key, module)
    except Exception as e:
        built = {
            "file": FILE_LABEL,
            "version": key,
            "error": str(e) if isinstance(e, TryError) else f"{type(e).__name__}: {str(e)[:600]}",
            "servers": [],
        }
    finally:
        _RUN_LOCK.release()
    _CATALOG[:] = [built]
    return built
