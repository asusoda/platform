# Hosting apps

Deploys an org's own apps (a Discord bot, an agent, a site) to a hosting provider. Hosting is a layer in `hosting/`, next to `modules/`, with the switch `hosting`. Its limit keys keep the `runpod.` prefix. An officer registers the app's manifest one time. Then the app's CI deploys each new image tag with a token that can do nothing else. There are two providers:

| Provider | Runs an app as | Who pays | Limits |
| --- | --- | --- | --- |
| `runpod` (RunPod) | A pod on the org's own RunPod account | The org, with its own RunPod key | `runpod.apps` |
| `server` (This server) | A capped container on the deployment's server, through the runner | The deployment | `runpod.apps`, `runpod.server_apps`, `runpod.server_memory_mb`, and the runner's policy |

## Setup

Officers can do steps 1, 2 and 4 on the dashboard (Settings > Secrets, and the Services tab of the Hosting page). The Services tab also deploys, rolls back and deletes.

1. Connect RunPod on the Integrations tab of the dashboard Explore page. This saves the org secret `runpod_api_key`.
2. Save each secret env value of the app as an org secret with a name that starts with `app_`.
3. Make a machine token with only `apps:deploy` for the app's CI. A script that manages apps needs `apps:read` and `apps:manage`.
4. Register the app in one of two ways:
   - From its repo: `PUT /api/apps/<name>` with `{"repo": "owner/name"}`, and `manifest_path` if the file is not `platform.app.yaml` at the root. Platform reads the file from the default branch now, and again at the `ref` of each deploy. A private repo needs the org secret `github_token` with read access to the repo contents.
   - Inline: `PUT /api/apps/<name>` with `{"manifest": {...}}`.
   - Both forms take an optional `provider`: `runpod` (the default) or `server`. An app that has a pod or container keeps its provider; a change answers 409.

This server needs no org key. It shows on the Hosting page when the runner is installed on the server (see [Operations](../operations.md#this-server-runner)).

With a repo, a change to the pod's env, ports or disk is a pull request to the app, with the same review as its code. A person who can merge to the app's repo can already change what runs on the pod. Thus the deploy token gets no more access.

## Templates

`apps/` holds ready-made apps: [Hermes](../../apps/hermes/README.md) and [Vaultwarden](../../apps/vaultwarden/README.md). See [apps/README.md](../../apps/README.md) for the template format.

1. On the Services tab of the Hosting page, select **Templates** and pick a template.
2. Fill in the name and the inputs, then select **Create app**. Secret inputs become org secrets named `app_<name>_<input>`. The app gets an inline manifest.
3. Deploy a tag. The deploy form shows the template's tag, if it has one.

## Manifest

`platform.app.yaml` has the same fields as the inline JSON:

```json
{
  "kind": "bot",
  "description": "The club Discord bot",
  "image": "ghcr.io/example-club/club-bot",
  "gpu": {"id": "NVIDIA RTX A5000", "count": 1},
  "cloud": "SECURE",
  "disk": 50,
  "ports": ["8080/http"],
  "env": {"MODE": "prod"},
  "secret_env": {"DISCORD_TOKEN": "app_club_bot_discord_token"},
  "mounts": {"network": [{"volumeId": "vol_xyz", "path": "/runpod-volume"}]},
  "health": {"port": 8080, "path": "/health"}
}
```

- `kind` is `bot`, `agent`, `site` or `service` (the default). `description` (200 characters or fewer) and `url` (https, the app's public address) are optional. The dashboard groups apps by `kind` and shows the other two. Deploys do not send these three fields to RunPod. App responses include `kind`, `description`, `url`, `provider` and `host`. `host` is the same as `provider` and stays for older clients.
- `image` has no tag. The deploy gives the tag.
- `memory` (MB) and `cpus` size the app on every provider. On This server they are the caps. On RunPod, a manifest with no `gpu` and no `cpu` gets the cheapest CPU flavor from `GET /v2/catalog/cpus?product=POD` with at least that memory and that many vCPUs (rounded up to a power of two, at least 2).
- RunPod only: `gpu`, or `cpu` (`{"id": "cpu5c", "vcpuCount": 4}`), not both. With either one set, RunPod ignores `memory` and `cpus`. `mounts.persistent` is for GPU pods only and is at least 10 GB.
- `gpu`, `cpu`, `cloud`, `dataCenterIds` and `mounts` apply when the pod is created. To change them, terminate the pod in RunPod, then `DELETE` and `PUT` the app again.
- `env`, `disk`, `ports`, `args` and `registry` go with each deploy.
- `secret_env` maps an env var to an org secret. The deploy reads the values. The API never returns them, and a dry run shows `(secret)`. RunPod shows pod env in its console, so a person with access to the org's RunPod account can read them.
- Platform checks `health` at `https://<pod>-<port>.proxy.runpod.net<path>`. The port must be in `ports` as `/http`.
- `mcp` names the app's own MCP server: `{"port": 6006, "path": "/mcp"}` on its pod, or `{"url": "https://..."}`. `token_secret` names the org secret sent as the bearer token. Then an agent that is connected to Platform reaches the app through two tools: `hosting.mcp_tools` lists the app's tools and `hosting.mcp_call` calls one. Platform reaches only public https addresses.

### An app that already runs

`PUT /<name>` with `"pod_id"` adopts a RunPod pod that already runs the app. The org's RunPod key must find the pod. The next deploy changes that pod's image instead of creating a new pod.

The first deploy also adopts a pod on its own, so a retry never makes a second pod. It looks for a pod named `<org>-<app>` (on This server, the app's container) that is not terminated and that no other app or Godfather pod has. It looks before it creates the pod, and again when the create call times out or the provider answers 5xx. It changes the pod it finds to the new image and keeps its id.

```mermaid
flowchart LR
  D[first deploy] --> F{pod with the app's name?}
  F -->|yes| U[update it, keep its id]
  F -->|no| C[create]
  C -->|201| S[save the id]
  C -->|timeout or 5xx| F2{pod with the name now?}
  F2 -->|yes| U
  F2 -->|no| E[deploy failed]
```

```mermaid
flowchart LR
  A[agent] -->|one MCP connection| P[Platform MCP]
  P -->|hosting.mcp_tools / hosting.mcp_call| S[app MCP: Phoenix, Sparky, ...]
  P --> T[Platform tools]
```

### This server fields

An app with `provider: server` uses these fields in place of `gpu`, `cpu`, `cloud`, `dataCenterIds`, `mounts`, `disk`, `registry` and `args`, which RunPod alone reads. `memory` and `cpus` apply to both:

```json
{
  "kind": "service",
  "image": "docker.io/vaultwarden/server",
  "memory": 256,
  "cpus": 0.5,
  "ports": ["80/http"],
  "publish": {"80": 8081},
  "volumes": [{"host": "/var/www/vaultwarden/data", "path": "/data"}, {"name": "cache", "path": "/cache"}],
  "health": {"port": 80, "path": "/alive"}
}
```

- `memory` (MB) is required here. It is the container's memory cap and counts against `runpod.server_memory_mb`. `cpus` is optional, default 0.5.
- `command` (a list) replaces the image's command, and `workdir` sets the working folder.
- `group` and `alias` join the parts of one app: the apps of one group share the network `app-<org>--<group>`, and each part answers there to its alias, such as `db` or `redis`. A group name has no two dashes in a row.
- `publish` maps a container port to a host port, so that Nginx Proxy Manager can send a domain to it. The runner publishes it on localhost and the podman gateway only, never on a public address. The host port must be one the runner's policy gives the org, or in its port range. The runner refuses a host port that a container of another org publishes, also when that container is stopped.
- `volumes`: `name` is a folder of the app under the runner's `data_root`. `host` is a host path that the runner's policy allows for that org. `read_only` is optional.
- The container is named `app-<org>--<app>`, on the network `app-<org>`, with `--restart always`. An app name and an org prefix have no two dashes in a row, so each name belongs to one org and one app. Platform checks `health` from the server on the container's own address, so the health port does not have to be published. For a part that does not speak HTTP, such as a database, use `"health": {"port": 5432, "tcp": true}`: the check passes when the port accepts a connection. For a part with no port, such as a worker, use `"health": {"running": true}`: healthy while the container runs. An app on RunPod needs a `path`.
- Deleting the app stops and removes its container. Its data folders stay on the server.
- Godfather does not use This server: its pods need SSH.

An app of several parts is one app for each part, with the same `group`. SoDA's CRM is four:

| App | Image | Group, alias | Health |
| --- | --- | --- | --- |
| `crm-db` | `postgres:16` | `crm`, `db` | `{"port": 5432, "tcp": true}` |
| `crm-redis` | `redis` | `crm`, `redis` | `{"port": 6379, "tcp": true}` |
| `crm-server` | `twentycrm/twenty`, publishes 2020 | `crm`, `server` | `{"port": 2020, "path": "/healthz"}` |
| `crm-worker` | `twentycrm/twenty`, `command: ["yarn", "worker:prod"]` | `crm`, `worker` | `{"running": true}` |

The server reaches the database as `db:5432` and Redis as `redis:6379`. Deploy the database first. A database also needs the steps in [Operations](../operations.md#move-a-service-that-already-runs-on-the-server).

## Shared apps

A shared app is an app that the deployment owns on This server and every org uses, such as the vault. It is an app with no org: the superadmin registers, deploys, rolls back and sets its secrets on the Shared apps page of the superadmin space (`/admin/shared-apps`, `/api/superadmin/shared-apps`). Its container is `shared-<name>`, on the network `shared-apps`, and the runner checks it against the `shared` section of its policy. Its secrets are deployment secrets named `shared_<app>_<key>`. A dash in the app name is written as two underscores, so one app's secret cannot match another's. Name the secret in `secret_env`.

A shared app with no `access`, such as the embedding server, is the deployment's own: orgs do not see it or subscribe to it. An org subscribes on the Shared tab of Explore (`PUT /api/dashboard/<org>/shared-apps/<name>/subscription` with `{"emails": [...]}`). The manifest's `access` field says what a subscription does:

| `access.kind` | A subscription |
| --- | --- |
| `vaultwarden` | Signs in to the vault's admin page with its `ADMIN_TOKEN` and invites each email. Each person sets their own master password, so Platform never holds the keys of an org's items. The first officer creates the org's Vaultwarden organization; the org's items stay in it, and other orgs never see them |

Ending a subscription keeps the accounts in the app; the app's admin removes them. A shared app that is not deployed is not offered to orgs. An org app cannot use `access`.

## Routes

All routes are under `/api/apps`. They need a machine token, and the org is the org of the token.

| Route | Scope | Does |
| --- | --- | --- |
| `GET /` | `apps:read` | Apps with pod id, current tag and latest deployment |
| `GET /templates` | `apps:read` | App templates from `apps/`, with their inputs and manifests |
| `POST /templates/<template>` | `apps:manage` | `{"name": "vault", "values": {...}, "secrets": {...}, "provider": "runpod"}`. Saves the secrets, then registers the app inline. 201. 409 if the app exists. A secret the org already saved can be left out |
| `GET /<name>` | `apps:read` | One app and its manifest |
| `PUT /<name>` | `apps:manage` | Creates or replaces the manifest. `pod_id` adopts a pod that already runs the app. The name `templates` is not available |
| `DELETE /<name>` | `apps:manage` | Removes the app record. The pod continues to run |
| `GET /<name>/deployments` | `apps:read` | The latest 20 deployments |
| `GET /<name>/pod` | `apps:read` | The pod as its provider shows it |
| `POST /<name>/action` | `apps:manage` | `{"action": "start" \| "stop" \| "restart"}`. 409 when the app is not deployed |
| `GET /<name>/logs` | `apps:read` | `?lines=1..1000`, default 200. This server apps; a RunPod app answers 409 |
| `POST /<name>/deploy` | `apps:deploy` | `{"tag": "v1.2.0" or "sha256:...", "ref": "<git sha>", "dry_run": false}`. `ref` is only for apps with a repo; without it, Platform reads the default branch. A dry run returns the manifest and the RunPod request. 202 when the deploy starts |
| `POST /<name>/rollback` | `apps:manage` | Deploys the newest healthy tag that is not the current tag, with the manifest of that deploy |

The `hosting.list` tool returns the same list as `GET /`.

The first deploy creates the pod, named `<org>-<app>`. A later deploy changes its image, which restarts it: the container disk is erased and volumes stay. A new deploy replaces one that is still in progress. The `hosting.check_deployments` job runs each minute and queues `hosting.check_org_deployments` for each org with a deployment in progress, on the heavy queue. It marks a deployment healthy when its health path returns a status below 400, or failed after 15 minutes. There is no automatic rollback. The Uptime module checks the app: a new app gets a monitor when it is registered and Uptime is on, and a deleted app loses its monitors.

```mermaid
sequenceDiagram
  participant CI as App CI
  participant API as Platform
  participant RP as RunPod
  participant Job as hosting.check_org_deployments
  CI->>API: POST /api/apps/name/deploy
  API->>API: Read manifest at ref, if the app has a repo
  API->>RP: Create pod (first deploy) or update its image
  API-->>CI: 202, deployment status deploying
  loop Each minute
    Job->>RP: GET the health URL of the pod
  end
  Job->>Job: healthy if status below 400, failed after 15 minutes
  Job->>API: Send the app.deployed event
```

## Deploy from GitHub Actions

Add this step after the image push. For an app with an inline manifest, remove `ref`.

```yaml
- name: Deploy to RunPod
  run: |
    curl -fsS -X POST "$PLATFORM_URL/api/apps/club-bot/deploy" \
      -H "Authorization: Bearer $DEPLOY_TOKEN" -H "Content-Type: application/json" \
      -d "{\"tag\": \"${GITHUB_SHA}\", \"ref\": \"${GITHUB_SHA}\"}"
  env:
    PLATFORM_URL: ${{ vars.PLATFORM_URL }}
    DEPLOY_TOKEN: ${{ secrets.PLATFORM_DEPLOY_TOKEN }}
```
