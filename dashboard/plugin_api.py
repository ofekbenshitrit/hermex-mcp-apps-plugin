"""Dashboard routes mounted at /api/plugins/hermex-mcp-apps/."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

_plugin_root = Path(__file__).resolve().parents[1]
if str(_plugin_root) not in sys.path:
    sys.path.insert(0, str(_plugin_root))

from hermex_mcp_apps import PLUGIN_VERSION
from hermex_mcp_apps.host import (
    call_tool,
    already_connected,
    default_allowlist,
    default_connected,
    default_invoke,
    default_reader,
    list_apps,
    list_catalog,
    read_app,
    warm_catalog,
)
from hermex_mcp_apps.policy import HostError

_log = logging.getLogger("hermes_cli.web_server")

router = APIRouter()

ROUTES = (
    {"method": "GET", "path": "/capabilities"},
    {"method": "GET", "path": "/apps"},
    {"method": "POST", "path": "/resources/read"},
    {"method": "POST", "path": "/tools/call"},
)


class ReadBody(BaseModel):
    server: str
    uri: str


class CallBody(BaseModel):
    server: str
    name: str
    arguments: dict = Field(default_factory=dict)


@router.get("/capabilities")
def capabilities() -> dict:
    return {"plugin_version": PLUGIN_VERSION, "routes": list(ROUTES)}


@router.get("/apps")
def apps(server: str | None = None) -> dict:
    _log.info("hermex-mcp-apps apps server=%s", server or "*")
    allowed = default_allowlist()
    if server is None:
        warm_catalog(allowed)
        result = _run(lambda: list_catalog(
            allowlist=allowed,
            connected=already_connected,
            on_server=_log_server,
        ))
        _log.info("hermex-mcp-apps catalog %s", _catalog_summary(result))
        return result
    result = _run(lambda: list_apps(server, allowlist=allowed, connected=default_connected))
    _log.info("hermex-mcp-apps catalog %s", _catalog_summary(result))
    return result


def _log_server(server: str, outcome: object) -> None:
    if isinstance(outcome, Exception):
        _log.warning(
            "hermex-mcp-apps catalog server=%s error=%s",
            server,
            f"{type(outcome).__name__}: {outcome}"[:160],
        )
        return
    _log.info("hermex-mcp-apps catalog server=%s tools=%s", server, outcome)


def _catalog_summary(result: dict) -> str:
    tools = result.get("tools") or []
    listed = ",".join(
        f"{tool.get('server')}:{tool.get('name')}={tool.get('resourceUri')}" for tool in tools
    )
    return f"tools={len(tools)} {listed}".strip()


@router.post("/resources/read")
def resources_read(body: ReadBody) -> dict:
    _log.info("hermex-mcp-apps read server=%s uri=%s", body.server, body.uri)
    return _run(lambda: read_app(
        body.server,
        body.uri,
        allowlist=default_allowlist(),
        connected=default_connected,
        reader=default_reader,
    ))


@router.post("/tools/call")
def tools_call(body: CallBody) -> dict:
    return _run(lambda: call_tool(
        body.server,
        body.name,
        body.arguments,
        allowlist=default_allowlist(),
        connected=default_connected,
        invoke=default_invoke,
    ))


def _run(action):
    try:
        return action()
    except HostError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
