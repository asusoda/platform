# hosting

Deploys an org's own apps to pods on a hosting provider: register an app's manifest, deploy a new image tag from the app's CI, and roll back. A deploy ends when the app's health path answers, or fails after 15 minutes. Uptime checks the apps after that. Each app keeps its `provider`, and calls go through `core/hosting/`: RunPod, where each org pays with its own key, or This server (`server`), capped containers on the deployment's server through the runner in `deploy/runner/`. `hosting/` is the apps layer: it sits next to `modules/`, not in it, because it runs the org's own apps, not Platform features. Its switch is `hosting`. The tables, the job name and the limit keys keep their `runpod` names.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Machine routes for apps, deployments, deploy and rollback |
| `officer_api.py` | Officer routes under `/api/dashboard/<org>`: apps, app templates, `/hosting/providers` and shared apps |
| `service.py` | Register, list, delete, start, stop and read the logs of apps; the app limits; declares `apps:read`, `apps:manage`, `apps:deploy` and the `app_*` secrets |
| `manifest.py` | The manifest schema that every provider shares, the provider checks, and `platform.app.yaml` from the app's repo (`github_token`) |
| `deploys.py` | Deploys, adopting a pod a failed create left, the deploy check and rollback; the `app.deployed` event |
| `base.py` | `AppError`, the provider and client of an app, and app lookup |
| `shared.py` | Shared apps: apps with no org that the deployment runs on This server, their deployment secrets, and org subscriptions, which invite people (Vaultwarden) |
| `templates.py` | App templates from `apps/<name>/platform.app.yaml`, and new apps made from them |
| `models.py` | Apps, with their `provider`, and deployments |
| `tools.py` | The `apps.*` tools and `hosting.providers` |
| `app_mcp.py` | The MCP client that lists and calls the tools of an app's own MCP server |
| `jobs.py` | The deploy check job |

## Surface

- Routes: `/api/apps`, and `/api/apps/templates` for app templates, for machine tokens with `apps:read`, `apps:manage` or `apps:deploy`. Officers: `/api/dashboard/<org>/apps...`, `/api/dashboard/<org>/hosting/providers` and `/api/dashboard/<org>/shared-apps...`. Shared apps for the superadmin: `/api/superadmin/shared-apps`.
- Jobs: `hosting.check_deployments`, schedule `* * * * *`, queues the heavy job `hosting.check_org_deployments` for each org with a deploying app (and once for the shared apps, lock `org:shared`).
- Tools: `hosting.list`, `hosting.get`, `hosting.pod`, `hosting.templates`, `hosting.mcp_tools`, `hosting.providers` (scope `apps:read`); `hosting.mcp_call` (scope `apps:manage`), which calls a tool on the app's own MCP server; `hosting.register`, `hosting.create_from_template`, `hosting.delete` (confirm), `hosting.rollback` (confirm) (scope `apps:manage`); `hosting.deploy` (confirm, scope `apps:deploy`); `hosting.action` (confirm, scope `apps:manage`) and `hosting.logs` (scope `apps:read`); `hosting.shared` (scope `submodules:read`) and `hosting.subscribe_shared` (confirm, scope `submodules:manage`), which work with the module off. Without `confirm=true`, deploy and rollback return their dry run. Tools marked confirm run only with `confirm=true`.
- Events: `app.deployed`, when a deploy becomes healthy or fails. See [docs/alerts.md](../docs/alerts.md).
- Tables: `runpod_apps`, `runpod_deployments`, `shared_app_subscriptions`.
- Limits: `runpod.apps`, checked before a new app is made; `runpod.server_apps` and `runpod.server_memory_mb`, checked when an app on This server is registered or deployed. See [docs/limits.md](../docs/limits.md).
- One deploy of an app at a time creates its pod. While the first deploy of an app creates the pod, another deploy of that app gets 409. The first deploy adopts a pod with the app's name, before the create and after a create that timed out or got a 5xx, so a retry makes no second pod.
- An app name has no two dashes in a row. On This server, each deploy saves the container name that the runner answers as the app's `pod_id`, because the runner moves a container with an old name to `app-<org>--<app>`.

## Flow

```mermaid
flowchart LR
  ci[app CI] -->|apps:deploy token| deploy["POST deploy"] --> d[deploys.py] --> prov[core/hosting provider]
  prov --> pod[pod or container]
  d --> check[deploy check job: health path] -->|answers| ok[app.deployed event]
  check -->|15 min, no answer| fail[deployment failed]
  ok --> up[uptime monitor]
```

- Each deploy is a `runpod_deployments` row with its status and error. Rollback deploys the newest healthy tag other than the current one.
- A deploy that never ends: check the app's health path from outside; the deploy check waits 15 minutes.
- Provider calls go through `core/hosting/`; the app row keeps its `provider`.

See [docs/modules/hosting.md](../docs/modules/hosting.md).
