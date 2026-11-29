# integrations

Gives agents the tools of the services an org connects on the Integrations tab of Explore, through the same token and MCP server as the Platform tools. Platform passes a call to the service's own MCP server, with an API key (GitHub, RunPod) or as an officer who signed in (Notion, Google). It also calls some APIs itself with the org's keys (Google, Notion). The agent never gets the keys.

## Files

| File | Holds |
| --- | --- |
| `servers.py` | The MCP server of each service: URL, sign-in with the org's keys, scopes, and the repo a call acts on; declares the `github:*` and `runpod:*` scopes and the GitHub token limits |
| `service.py` | The pass-through tools a token may see and the call to the remote server: scope, confirm, tool name and repo limits, the write guard, secret masking |
| `github_guard.py` | The write rule of the `github.*` tools: linked repos only, no push to the default branch, merge only on green checks |
| `oauth.py` | The sign-in with a service for its MCP server: start, callback, token refresh; Notion and Google |
| `mcp_client.py` | A small MCP client over streamable HTTP |
| `google.py` | Calendar, Drive, Sheets and Gmail tools with the org's service account; declares `google:*` and `gmail:*` |
| `notion.py` | Notion search, read, query and create tools with the org's integration token; declares `notion:*` |
| `tools.py` | Imports the tool files so that their tools register |

## Surface

- Routes: none here. The sign-in routes are in the dashboard module. The tools are served by the mcp module at `/mcp` and `/api/tools`.
- Jobs: none.
- Tools: `github.*`, `runpod.*`, and with a sign-in `notion.*`, `gmail.*`, `drive.*` and `calendar.*`, the tools that those MCP servers list. The read scope gives the read-only tools; the write scope gives the others, which run only with `confirm=true`. GitHub writes also pass `github_guard.py`. Org secret values in results are replaced by `[secret]`. `google.*` and `notion.*`, shown only when the org connected the service. Web search is the `knowledge.web` sub-module. Tools that change something run only with `confirm=true`.
- Tables: none. Token limits are the `limits` column of `machine_tokens`.

## Flow

```mermaid
flowchart LR
  agent[agent tool call] --> mcp[mcp runtime] --> svc[integrations service.py]
  svc --> check[scope, confirm, repo limits, github_guard]
  check --> remote[service MCP server with the org's key or sign-in]
  svc --> direct[google.py / notion.py with the org's key]
  remote --> mask[mask secrets] --> agent
```

- A refused call names the check that refused it: scope, confirm, repo limit or the GitHub write rule.
- An expired sign-in (Notion, Google) fails at the remote server; `oauth.py` refreshes the token first.
- The agent never sees the keys; secret values in results are `[secret]`.

See [docs/integrations.md](../../docs/integrations.md#tools-for-agents).
