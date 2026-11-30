"""The two MCP servers the helpdesk agent connects to: IT operations (itops, 20 tools) and the HR
vendor's PeopleHub (peoplehub, 26 tools, every tool it offers).

    uv run lab tool_management servers.py     # itops on port 8101, peoplehub on port 8102; Ctrl+C stops

You don't need this to run the lab: before each measurement the plumbing starts its own copies
on free ports and connects to them as an MCP client. In a real company each server would run
at its own team's or vendor's address. The helpdesk team's own 14 functions are not on a server:
they are the agent's own code.

Each server answers every call from a fresh copy of the helpdesk database, so a write (an
access request, a leave booking) returns the ID it would create and changes nothing: every run
starts from the same data.
"""

import inspect
import json
import logging
import socket
import threading
import time
import warnings
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from ink_2026_winter_ai_course.workshops_v2.tool_management.helpdesk import Store
from ink_2026_winter_ai_course.workshops_v2.tool_management.lab_tools import CATALOG, ToolSpec

with warnings.catch_warnings():
    warnings.simplefilter("ignore")  # langchain.mcp is in beta and warns on import
    from langchain.mcp import MCPAdapter

# The MCP client and the servers log every HTTP request; keep the lab's output readable.
for _name in ("httpx", "httpx2", "mcp", "fastmcp", "uvicorn", "uvicorn.error", "uvicorn.access"):
    logging.getLogger(_name).setLevel(logging.WARNING)

SERVERS = ("itops", "peoplehub")  # the systems that are MCP servers; "helpdesk" is local code
PORTS = {"itops": 8101, "peoplehub": 8102}  # for `uv run lab tool_management servers.py` only


def as_function(spec: ToolSpec) -> Callable[..., str]:
    """One catalog tool as a plain function with typed, described arguments, which is what an
    MCP server reads to publish the tool's schema."""
    fields = spec.args.model_fields
    hints = {
        n: Annotated[f.annotation, Field(description=f.description)] for n, f in fields.items()
    }
    params = [
        inspect.Parameter(
            n,
            inspect.Parameter.KEYWORD_ONLY,
            annotation=hints[n],
            default=inspect.Parameter.empty if f.is_required() else f.default,
        )
        for n, f in fields.items()
    ]

    def run(**kwargs: Any) -> str:
        out = spec.body(Store(), **kwargs)
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)

    run.__signature__ = inspect.Signature(params, return_annotation=str)  # type: ignore[attr-defined]
    run.__annotations__ = hints | {"return": str}
    run.__name__ = spec.name
    return run


def build_server(system: str) -> MCPServer:
    """The MCP server for one system: every catalog tool of that system, in catalog order."""
    server = MCPServer(system)
    for spec in CATALOG:
        if spec.server == system:
            server.add_tool(as_function(spec), name=spec.name, description=spec.description)
    return server


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def serving(server: MCPServer, port: int | None = None) -> Iterator[str]:
    """Run an MCP server over HTTP on 127.0.0.1 in a background thread; yield its URL."""
    import uvicorn

    port = port or free_port()
    app = server.streamable_http_app(host="127.0.0.1")
    web = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=web.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not web.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError(f"the {server.name} server did not start on port {port}")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        web.should_exit = True
        thread.join(timeout=5)


@contextmanager
def all_servers(ports: dict[str, int] | None = None) -> Iterator[dict[str, str]]:
    """Start both servers; yield each one's URL by system name."""
    with ExitStack() as stack:
        yield {
            name: stack.enter_context(serving(build_server(name), (ports or {}).get(name)))
            for name in SERVERS
        }


async def load_tools(urls: dict[str, str]) -> dict[str, Any]:
    """Connect to each server as an MCP client and load every tool it offers, by name. One
    connection per server, so the names stay as each server publishes them (a client that
    joins several servers in one connection prefixes each name with its server)."""
    tools: dict[str, Any] = {}
    for name, url in urls.items():
        config = {"mcpServers": {name: {"url": url, "transport": "http"}}}
        async with MCPAdapter(config) as adapter:  # type: ignore[arg-type]
            tools |= {t.name: t for t in await adapter.list_tools()}
    return tools


if __name__ == "__main__":
    with all_servers(PORTS) as urls:
        for name, url in urls.items():
            n = sum(s.server == name for s in CATALOG)
            print(f"{name}: {url} ({n} tools)", flush=True)
        print("Ctrl+C to stop.", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
