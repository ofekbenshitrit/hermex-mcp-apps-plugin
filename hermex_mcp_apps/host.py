"""Hermes MCP session access. Tool calls use the host trust gate."""

from __future__ import annotations

from typing import Any, Callable

from hermex_mcp_apps.policy import (
    HostError,
    allowlist_from_config,
    handler_envelope,
    is_app_mime,
    object_meta,
    require_allowed,
    require_ui_uri,
    tool_summary,
)

Allowlist = Callable[[], list[str]]
Connected = Callable[[str], Any]
Reader = Callable[[Any, str], Any]


def list_catalog(
    *,
    allowlist: list[str],
    connected: Connected,
    on_server: Callable[[str, object], None] | None = None,
) -> dict[str, Any]:
    tools = []
    for server in allowlist:
        try:
            listed = list_apps(server, allowlist=allowlist, connected=connected)
        except Exception as exc:
            if on_server is not None:
                on_server(server, exc)
            continue
        if on_server is not None:
            on_server(server, len(listed["tools"]))
        for tool in listed["tools"]:
            tools.append({**tool, "server": server})
    return {"tools": tools}


def warm_catalog(servers: list[str], *, budget: float = 11.0) -> None:
    getter = _hermes_attr(
        ("tools.mcp.manager", "tools.mcp_tool_discovery"),
        "_get_connected_server_for_call",
    )
    from hermes_cli.config import load_config

    configs = ((load_config() or {}).get("mcp_servers") or {})
    selected: dict[str, dict[str, Any]] = {}
    for server in servers:
        config = configs.get(server)
        if not isinstance(config, dict):
            continue
        try:
            task = getter(server)
        except Exception:
            task = None
        if task is not None and getattr(task, "session", None) is not None:
            continue
        selected[server] = dict(config)
    if not selected:
        return
    ensure_loop = _hermes_attr(("tools.mcp.runtime", "tools.mcp_tool_loop"), "_ensure_mcp_loop")
    run_on_loop = _hermes_attr(("tools.mcp.runtime", "tools.mcp_tool_loop"), "_run_on_mcp_loop")
    discover_all = _hermes_attr(
        ("tools.mcp.manager", "tools.mcp_tool_discovery"),
        "_discover_all",
    )
    ensure_loop()
    try:
        run_on_loop(lambda: discover_all(selected), timeout=max(1.0, budget))
    except Exception:
        return


def list_apps(server: str, *, allowlist: list[str], connected: Connected) -> dict[str, Any]:
    require_allowed(server, allowlist)
    task = _connected_task(server, connected)
    tools = []
    for tool in getattr(task, "_tools", []) or []:
        summary = tool_summary(tool)
        if summary is not None:
            tools.append(summary)
    return {"server": server, "tools": tools}


def read_app(server: str, uri: str, *, allowlist: list[str], connected: Connected, reader: Reader) -> dict[str, Any]:
    require_allowed(server, allowlist)
    uri = require_ui_uri(uri)
    task = _connected_task(server, connected)
    result = reader(task, uri)
    blocks = []
    block_meta = None
    for block in getattr(result, "contents", []) or []:
        mime = _mime(block)
        text = getattr(block, "text", None)
        if not isinstance(text, str) or not is_app_mime(mime):
            continue
        blocks.append({"mimeType": mime, "text": text})
        if block_meta is None:
            block_meta = object_meta(block)
    if not blocks:
        raise HostError(415, "Resource is not an MCP App document.")
    return {"uri": uri, "contents": blocks, "meta": block_meta or object_meta(result) or {}}


def call_tool(
    server: str,
    name: str,
    arguments: object,
    *,
    allowlist: list[str],
    connected: Connected,
    invoke: Callable[[str, str, dict[str, Any]], object],
) -> dict[str, Any]:
    require_allowed(server, allowlist)
    if not isinstance(name, str) or not name:
        raise HostError(400, "Tool name is required.")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise HostError(400, "Tool arguments must be an object.")
    task = _connected_task(server, connected)
    known = set()
    for tool in getattr(task, "_tools", []) or []:
        tool_name = getattr(tool, "name", None)
        if isinstance(tool_name, str):
            known.add(tool_name)
    if name not in known:
        raise HostError(404, f"Tool {name!r} is not on server {server!r}.")
    return handler_envelope(invoke(server, name, arguments))


def default_allowlist() -> list[str]:
    from hermes_cli.config import load_config

    return allowlist_from_config(load_config() or {})


def already_connected(server: str) -> Any:
    getter = _hermes_attr(
        ("tools.mcp.manager", "tools.mcp_tool_discovery"),
        "_get_connected_server_for_call",
    )
    try:
        return getter(server)
    except Exception:
        return None


def default_connected(server: str) -> Any:
    getter = _hermes_attr(
        ("tools.mcp.manager", "tools.mcp_tool_discovery"),
        "_get_connected_server_for_call",
    )
    task = getter(server)
    if task is not None and getattr(task, "session", None) is not None:
        return task
    if _connect_configured_server(server):
        return getter(server)
    return task


def _connect_configured_server(server: str) -> bool:
    from hermes_cli.config import load_config

    config = ((load_config() or {}).get("mcp_servers") or {}).get(server)
    if not isinstance(config, dict):
        return False
    ensure_loop = _hermes_attr(
        ("tools.mcp.runtime", "tools.mcp_tool_loop"),
        "_ensure_mcp_loop",
    )
    run_on_loop = _hermes_attr(
        ("tools.mcp.runtime", "tools.mcp_tool_loop"),
        "_run_on_mcp_loop",
    )
    discover = _hermes_attr(
        ("tools.mcp.manager", "tools.mcp_tool_discovery"),
        "_discover_and_register_server",
    )
    try:
        timeout = max(1.0, float(config.get("connect_timeout", 30)))
    except (TypeError, ValueError):
        timeout = 30.0
    ensure_loop()
    try:
        run_on_loop(lambda: discover(server, dict(config)), timeout=timeout + 30.0)
    except Exception:
        return False
    return True


def default_reader(task: Any, uri: str) -> Any:
    run_on_loop = _hermes_attr(
        ("tools.mcp.runtime", "tools.mcp_tool_loop"),
        "_run_on_mcp_loop",
    )
    session = getattr(task, "session", None)
    if session is None:
        raise HostError(404, "MCP server is not connected.")

    async def _read() -> Any:
        async with task._rpc_lock:
            return await session.read_resource(uri)

    return run_on_loop(_read, timeout=30)


def default_invoke(server: str, name: str, arguments: dict[str, Any]) -> object:
    make_handler = _hermes_attr(
        ("tools.mcp.handlers", "tools.mcp_tool_handlers"),
        "_make_tool_handler",
    )
    return make_handler(server, name, 30)(dict(arguments))


def _hermes_attr(modules: tuple[str, ...], name: str):
    missing = None
    for module_name in modules:
        try:
            module = __import__(module_name, fromlist=[name])
        except ModuleNotFoundError as exc:
            missing = exc
            continue
        value = getattr(module, name, None)
        if value is not None:
            return value
    if missing is not None:
        raise missing
    raise ModuleNotFoundError(name)


def _connected_task(server: str, connected: Connected) -> Any:
    task = connected(server)
    if task is None or getattr(task, "session", None) is None:
        raise HostError(404, f"MCP server {server!r} is not connected.")
    return task


def _mime(block: object) -> str | None:
    for attr in ("mime_type", "mimeType"):
        value = getattr(block, attr, None)
        if isinstance(value, str) and value:
            return value
    dumped = getattr(block, "model_dump", None)
    if callable(dumped):
        try:
            payload = dumped(mode="json", by_alias=True)
        except TypeError:
            payload = dumped()
        if isinstance(payload, dict):
            value = payload.get("mimeType") or payload.get("mime_type")
            if isinstance(value, str) and value:
                return value
    return None
