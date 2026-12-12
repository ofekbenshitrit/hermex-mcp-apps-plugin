"""Dashboard routes mounted at /api/plugins/hermex-mcp-apps/."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from hermex_mcp_apps import PLUGIN_VERSION
from hermex_mcp_apps.host import (
    call_tool,
    default_allowlist,
    default_connected,
    default_invoke,
    default_reader,
    list_apps,
    list_catalog,
    read_app,
)
from hermex_mcp_apps.policy import HostError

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
    allowed = default_allowlist()
    if server is None:
        return _run(lambda: list_catalog(allowlist=allowed, connected=default_connected))
    return _run(lambda: list_apps(server, allowlist=allowed, connected=default_connected))


@router.post("/resources/read")
def resources_read(body: ReadBody) -> dict:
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
