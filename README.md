# hermex-mcp-apps

Optional Hermes host plugin that lets Hermex read MCP App documents and call their tools. It installs into a stock Hermes Agent. It does not modify Hermes Agent.

The plugin is disabled until its name is in `plugins.enabled`. MCP access is default-deny until the server name is listed:

```yaml
plugins:
  enabled:
    - hermex-mcp-apps
  entries:
    hermex-mcp-apps:
      mcp_allowlist:
        - your-mcp-server
```

Install from GitHub once this repo is published:

```bash
hermes plugins install ofekbenshitrit/hermex-mcp-apps-plugin --enable
```

A local checkout uses the same command with the directory path Hermes accepts for a git source, after the first commit.

Routes are mounted at `/api/plugins/hermex-mcp-apps/` when the dashboard loads the plugin. `dashboard/dist/index.js` is present so the dashboard registers the plugin. The tab is hidden.

| Method | Path | Body |
| --- | --- | --- |
| GET | `/capabilities` | `{plugin_version, routes}` |
| GET | `/apps` | Tools on every allowlisted server that declare a `ui://` resource. `?server=` limits the list to one server. A server that is not connected is skipped when the query is omitted. |
| POST | `/resources/read` | `{server, uri}` for a `ui://` document of type `text/html;profile=mcp-app` |
| POST | `/tools/call` | `{server, name, arguments}` |

`POST /tools/call` uses Hermes's MCP tool handler, including the server trust gate. A write on an untrusted server from this route is denied when no agent turn is attached. The plugin does not open its own MCP session and does not call tools around that gate.

`GET /apps` and `POST /resources/read` use the server Hermes is already connected to, because Hermes removes `io.modelcontextprotocol` metadata before tool results reach the model. Both still require the allowlist. Resource reads reject any URI that is not `ui://`.

Checked against Hermes Agent `2e0157dd` (1.0.0).
