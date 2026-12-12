# hermex-mcp-apps

Hermes host plugin for MCP Apps (`io.modelcontextprotocol/ui`, spec `2026-01-26`). It is not part of the Hermex iOS fork and not a fork of Hermes Agent.

- GitHub owner: `ofekbenshitrit`. The iOS fork already uses `hermex-mcp-apps`, so this repo is `hermex-mcp-apps-plugin`. Install: `hermes plugins install ofekbenshitrit/hermex-mcp-apps-plugin --enable`.
- Layout on this computer: `/Users/ofek/Documents/ClaudeCode/hermex/plugins/hermex-mcp-apps`. The iOS fork stays at `/Users/ofek/Documents/ClaudeCode/hermex-fork`.
- Routes mount at `/api/plugins/hermex-mcp-apps/` from `dashboard/manifest.json`. Verified against Hermes Agent `2e0157dd` (`1.0.0`).
- `tools/call` goes through `tools.mcp.handlers._make_tool_handler`, the same trust gate as `ctx.call_mcp`. Do not call `session.call_tool`.
- `tools/list` metadata and `resources/read` use the already connected MCP session. Hermes strips `io.modelcontextprotocol` keys before the model sees them, so those two reads are the only way to keep `_meta.ui`. Both still require `plugins.entries.hermex-mcp-apps.mcp_allowlist`.
- Resource reads accept only `ui://` URIs whose MIME type is `text/html;profile=mcp-app`.
- A plugin HTTP route has no agent turn. A write-capable tool on an untrusted server is denied by Hermes when no terminal is attached. Do not bypass that denial.
