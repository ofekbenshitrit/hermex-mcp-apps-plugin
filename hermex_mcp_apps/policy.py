"""Allowlist and MCP App resource rules. No Hermes imports."""

from __future__ import annotations

from typing import Any, Mapping

from hermex_mcp_apps import APP_MIME, APP_PROFILE, PLUGIN_ID


class HostError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def allowlist_from_config(config: object, plugin_id: str = PLUGIN_ID) -> list[str]:
    if not isinstance(config, Mapping):
        return []
    plugins = config.get("plugins")
    if not isinstance(plugins, Mapping):
        return []
    entries = plugins.get("entries")
    if not isinstance(entries, Mapping):
        return []
    entry = entries.get(plugin_id)
    if not isinstance(entry, Mapping):
        return []
    raw = entry.get("mcp_allowlist")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def require_allowed(server: str, allowlist: list[str]) -> None:
    if not server or server not in allowlist:
        raise HostError(
            403,
            f"Server {server!r} is not in plugins.entries.{PLUGIN_ID}.mcp_allowlist.",
        )


def is_app_mime(value: object) -> bool:
    if not isinstance(value, str):
        return False
    base, _, params = value.partition(";")
    if base.strip().lower() != APP_MIME:
        return False
    expected = f"profile={APP_PROFILE}"
    return any(part.strip().lower() == expected for part in params.split(";"))


def require_ui_uri(uri: object) -> str:
    if not isinstance(uri, str) or not uri.startswith("ui://"):
        raise HostError(400, "Resource URI must be a ui:// app.")
    host = uri[len("ui://"):].split("/", 1)[0]
    if not host or host in (".", ".."):
        raise HostError(400, "Resource URI must be a ui:// app.")
    return uri


def object_meta(obj: object) -> dict[str, Any] | None:
    dumped = _dump(obj)
    if isinstance(dumped, dict):
        meta = dumped.get("_meta", dumped.get("meta"))
        if isinstance(meta, dict):
            return meta
    meta = getattr(obj, "meta", None)
    mapped = _dump(meta) if not isinstance(meta, dict) else meta
    return mapped if isinstance(mapped, dict) else None


def resource_uri(meta: object) -> str | None:
    if not isinstance(meta, Mapping):
        return None
    ui = meta.get("ui")
    if isinstance(ui, Mapping):
        uri = ui.get("resourceUri")
        if isinstance(uri, str) and uri.startswith("ui://"):
            return uri
    for key in ("ui/resourceUri", "io.modelcontextprotocol/ui"):
        value = meta.get(key)
        if isinstance(value, str) and value.startswith("ui://"):
            return value
        if isinstance(value, Mapping):
            nested = value.get("resourceUri")
            if isinstance(nested, str) and nested.startswith("ui://"):
                return nested
    return None


def read_only_hint(tool: object) -> bool | None:
    annotations = getattr(tool, "annotations", None)
    dumped = _dump(annotations) if not isinstance(annotations, dict) else annotations
    if not isinstance(dumped, dict):
        dumped = _dump(tool)
        if isinstance(dumped, dict):
            annotations = dumped.get("annotations")
            dumped = annotations if isinstance(annotations, dict) else None
    if not isinstance(dumped, dict):
        return None
    hint = dumped.get("readOnlyHint", dumped.get("read_only_hint"))
    if isinstance(hint, bool):
        return hint
    return None


def tool_summary(tool: object) -> dict[str, Any] | None:
    name = getattr(tool, "name", None)
    if not isinstance(name, str) or not name:
        dumped = _dump(tool)
        if isinstance(dumped, dict):
            name = dumped.get("name")
    if not isinstance(name, str) or not name:
        return None
    meta = object_meta(tool)
    uri = resource_uri(meta)
    if uri is None:
        return None
    description = getattr(tool, "description", None)
    if not isinstance(description, str):
        description = ""
    return {
        "name": name,
        "description": description,
        "readOnly": read_only_hint(tool),
        "resourceUri": uri,
    }


def handler_envelope(raw: object) -> dict[str, Any]:
    if not isinstance(raw, str):
        raw = "" if raw is None else str(raw)
    parsed: Any
    try:
        import json

        parsed = json.loads(raw)
    except (ValueError, TypeError):
        parsed = None
    if isinstance(parsed, dict) and "error" in parsed:
        return {"ok": False, "error": parsed["error"]}
    if isinstance(parsed, dict) and "result" in parsed:
        envelope: dict[str, Any] = {"ok": True, "result": parsed["result"]}
        if "structuredContent" in parsed:
            envelope["structuredContent"] = parsed["structuredContent"]
        return envelope
    return {"ok": True, "result": parsed if parsed is not None else raw}


def _dump(value: object) -> Any:
    if isinstance(value, dict):
        return value
    dump = getattr(value, "model_dump", None)
    if not callable(dump):
        return None
    try:
        return dump(mode="json", by_alias=True)
    except TypeError:
        return dump()
