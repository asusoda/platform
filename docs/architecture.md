# Architecture

Platform is a Flask API with a Discord bot, a job worker and an MCP server. All four use the same code in `core/` and `modules/` and the same database.

## Processes

| Process | Entry point | Port | Use |
| --- | --- | --- | --- |
| API | `main.py` under gunicorn | 8000 | Every HTTP route |
| Discord bot | `bot_main.py` | | Slash commands and Jeopardy, with the cogs in `modules/bot` and its sub-modules `bot.games` and `bot.leetcode` |
| Job worker | `worker_main.py` | | Runs jobs from the Procrastinate queue |
| MCP server | `mcp_main.py` | 8001 | Module tools for agents, over MCP |
| Dashboard | `dashboard/` | 5001 (5173 in dev) | The officer pages for each org and the member store (Vite, React) |

The database is Postgres 16 with pgvector. Alembic makes the schema.

This diagram shows the processes, their clients and the outside services.

```mermaid
flowchart LR
  dashboard["dashboard/"] --> api["API: main.py, port 8000"]
  website["thesoda.io"] --> api
  agents["Apps and agents"] -->|"Bearer plat_..."| mcp["MCP server: mcp_main.py, port 8001"]
  agents -->|"/api/tools"| api
  api --> db[("Postgres + pgvector")]
  mcp --> db
  bot["Discord bot: bot_main.py"] --> db
  worker["Job worker: worker_main.py"] --> db
  api -->|"REST, BOT_TOKEN"| discord["Discord"]
  bot --> discord
  api --> outside["RunPod, Notion, Google, GitHub and other services"]
  worker --> outside
```

The API does not need the bot. It reads Discord servers, roles and members over Discord's REST API with `BOT_TOKEN` (`core/integrations/discord.py`). The Jeopardy routes under `/api/bot` are the exception: they call the bot's cogs, so they work only when the bot runs in the API process (`RUN_BOT_IN_API=true`).

## Layout

```
main.py, bot_main.py, worker_main.py, mcp_main.py   the four entry points
core/          shared code: config, database, jobs, tools, secrets, audit, logs, HTTP hooks, Discord and RunPod clients, hosting providers
modules/       one folder per module, with its sub-modules in modules/<module>/submodules/<name>/; registry.py mounts the blueprints, manifest.py lists categories, models, jobs and tools
hosting/       the Hosting layer: an org's own apps on a hosting provider
alembic/       migrations
tests/         pytest; tests/contract/ checks every route a client uses
dashboard/, site/   the dashboard and member store, the docs and landing site
deploy/        the AIS server start script, the This server runner, the host agent, the firewall playbook, the browser and SearXNG config, and the one-time SQLite to Postgres copy script
```

`core/` imports nothing from `modules/`. Only the route files (`api.py`, `member_api.py`), `registry.py`, `cli.py` and the route helpers in `modules/auth/` import Flask. `make ci` checks both with import-linter.

## How a request runs

1. Flask-CORS adds the CORS headers for an allowed origin. The list is in `main.py`, plus `CORS_EXTRA_ORIGINS` and `DASHBOARD_URL`.
2. If the path starts with a `DISABLED_ROUTES` prefix, the API returns 404.
3. `modules/registry.py` sends the request to the module blueprint. If the module is turned off for the org in the URL, it returns 404.
4. A decorator from `modules/auth` checks the caller. See [Authentication](./authentication.md).
5. The view reads the request, calls the module's `service.py` and returns JSON.
6. Before the response goes out, `core/http/request_log.py` logs one line, and `core/http/audit_hook.py` writes each successful change to `audit_log`.

The org comes from the URL (`org_prefix` or `org_id`), or from the machine token. The `X-Organization-*` headers that older clients send are used only in the request log.

Views get a database session from `officer_route`, `machine_route` or `member_view` in `modules/auth/routes.py`, or from `core.db.session()`. Older views call `next(db_connect.get_db())` and close the session in a `finally` block.

## Modules

A module is a folder in `modules/` with only the files it needs: `service.py` for the logic, `api.py` for the routes, `models.py`, `jobs.py` and `tools.py`. The REST routes, jobs, tools and the bot call the same `service.py` functions. [Writing a module](./writing-a-module.md) gives the rules and the places to register a module.

Orgs turn the optional modules on and off. The list is `OPTIONAL_MODULES` in `modules/organizations/service.py`, and [modules/README.md](../modules/README.md) describes each one. The Core modules, `mcp` among them, are always on. When a module is off for an org, its routes return 404 for the org (`module=` on `officer_route`, `machine_route` or the `Mount`), its tools are not listed, and its jobs skip the org. With `integrations` off, the org has no tools of connected services. If `bot.games` is off for each org of an officer, the `/api/bot` routes return 404 for that officer. The switches are in `Organization.config["modules"]`. A module with no entry is on, so an org made before the switch existed keeps the module. A new org gets an entry for each optional module and sub-module: on for the modules in `NEW_ORG_MODULES` in `modules/manifest.py`, off for the others. `NEW_ORG_MODULES` is empty, so a new org starts with Core only. Officers add and remove modules on the dashboard Explore page, or with `flask --app main org modules <prefix> --on <key> --off <key>`.

### Modules, shared content, apps and integrations

Platform has four kinds of part. Each one lives in one place. The dashboard and the site use plain names; the code keeps its own:

| Kind (dashboard name) | Code name | Is | Where | Example | Who adds it |
| --- | --- | --- | --- | --- | --- |
| Feature | module | Something Platform does, with code. Its data belongs to each org | `modules/<name>/`; the Features tab of Explore | `knowledge`, `feeds`, `godfather` | A developer, by pull request |
| Shared content | shared sub-module | Content made once for every org, in a sub-module of the module that reads it | `modules/<module>/submodules/<name>/`; the module page and the Shared tab of Explore | `knowledge.asu` (campus pages, live queries), `feeds.jobs` and `feeds.hackathons` (feed presets) | A developer, by pull request |
| App | app | A program in its own container or pod | The Hosting page | Vaultwarden, an org's own Discord agent | The org, from a manifest or a template |
| Integration | integration | A connection to an outside service | The Integrations tab of Explore | RunPod, OpenRouter, Firecrawl, Embeddings | The org with its own keys, or the deployment as the default |

```mermaid
flowchart LR
  org["Org (a Discord server)"] -->|"turns on"| modules["Features (modules): knowledge, feeds, uptime..."]
  org -->|"turns on"| subs["Shared content (shared sub-modules): knowledge.asu, feeds.jobs, feeds.hackathons"]
  org -->|"deploys"| apps["Apps: Hosting page"]
  org -->|"connects"| integrations["Integrations: own keys or the deployment's"]
  subs -->|"pages"| knowledge["knowledge search"]
  subs -->|"presets"| feeds["feeds"]
  subs -->|"live queries"| agents["agents and tools"]
  apps -->|"token of its org, MCP"| mcp["Platform MCP"]
  modules --> mcp
```

An org turns modules and sub-modules on. A shared sub-module gives its module content that the deployment makes once for every org that has it on. An app never runs inside Platform: it is its own container or pod, and it calls Platform over MCP with a token of its org.

`CATALOG` in `modules/manifest.py` gives each module a title, a description, and what it needs (integration keys or settings). `CATEGORIES` puts each module in one category:

| Category | Modules |
| --- | --- |
| Core | `alerts`, `auth`, `bot`, `dashboard`, `mcp`, `members`, `organizations`, `public`, `superadmin`. Always on and not on Explore |
| Members | `points`, with its sub-modules `points.leaderboard`, `points.checkins` and `points.store` |
| AI | `knowledge`, with its sub-modules `knowledge.asu`, `knowledge.web` and `knowledge.asu_signin`; `integrations` |
| Automations | `feeds`, with its sub-modules `feeds.jobs` and `feeds.hackathons`; `calendar`, `uptime` |
| Discord | `bot.leetcode`, `bot.games` |
| Compute | `godfather` |

Hosting is a layer, not a module: the `hosting/` package next to `modules/`, in no category. `LAYERS` in `modules/manifest.py` gives its title and needs. It has a switch, `hosting`, and its own Apps section in the sidebar and on Explore.

The dashboard sidebar has one section for each category except Core. The subscription routes and tools of shared sub-modules need no module switch; live queries need `knowledge`. `GET /api/dashboard/<org>/modules` returns the catalog with the org's switches, whether each need is connected, and the limits that each module's use counts against.

### Sub-modules

A sub-module is a part of a module with its own switch, in `modules/<module>/submodules/<name>/`. Its switch key is `<module>.<name>`, such as `points.store`. A sub-module is on only while its module is on, and a sub-module with no entry in `config["modules"]` is off. For one release, `knowledge.web` is also on while `knowledge` is off and `integrations` is on (`LEGACY_PARENTS` in `modules/organizations/service.py`), because the web search tool was part of `integrations`.

A shared sub-module (`shared=True`) has content that the deployment makes once, in the `submodules` table, and a row in `submodule_subscriptions` for each org that has it on. `set_modules` in `modules/organizations/service.py` adds or deletes that row in the same commit as the switch, checks the `submodules.subscriptions` limit, and then runs the sub-module's `on_enable`. See [Shared sub-modules](./modules/knowledge.md#shared-sub-modules).

```mermaid
flowchart LR
  points["points"] --> leaderboard["points.leaderboard"]
  points --> checkins["points.checkins"]
  points --> store["points.store"]
  bot["bot (Core)"] --> leetcode["bot.leetcode"]
  bot --> games["bot.games"]
  knowledge["knowledge"] --> asu["knowledge.asu (shared)"]
  knowledge --> web["knowledge.web"]
  knowledge --> signin["knowledge.asu_signin"]
  feeds["feeds"] --> jobs["feeds.jobs (shared)"]
  feeds --> hack["feeds.hackathons (shared)"]
```

`core/submodules.py` has the `Submodule` declaration, its loader, and the shared content and subscription tables. `SUBMODULES` in `modules/manifest.py` lists the folders. For one release, a write of an old switch key (`runpod`, `storefront`, `leetcode`, `games`) sets the new key. Responses use the new keys only.

### Sharing and isolation

A thing is either isolated or shared:

| | Isolated | Shared |
| --- | --- | --- |
| Owner | One org | The deployment |
| Examples | An org's points, documents, pods, apps, monitors | Shared content, the bot, the MCP server, the embedder |
| Counts against the org's limits | Yes, as counts | Only the org's use of it, as rates; shared content does not count |

Every org shares the same processes, containers and database. Three layers keep one org from using up the server for the others:

```mermaid
flowchart TB
  subgraph server["One server: api, bot, mcp, worker, dashboard, site"]
    caps["Container caps: memory and CPU for each service"]
    subgraph process["Each process"]
      limits["Per-org limits: counts and rates for each module"]
      fair["Fair jobs: one heavy job per org at a time, crawl batches by org"]
    end
  end
  db[("One database: each row has its organization_id; shared sub-module pages have none")]
  process --> db
```

| Layer | Does | See |
| --- | --- | --- |
| Data | Each query filters on `organization_id`. The pages of a shared sub-module have no org, and only orgs with the sub-module on search them | [Data model](./data-model.md) |
| Per-org limits | Each module declares count and rate limits; the superadmin sets them for each org; each says who pays | [Limits](./limits.md) |
| Container caps | A memory and CPU cap on each service | [Operations](./operations.md#container-limits) |
| Apps | Each app is its own container or pod, never a Platform process | [Hosting apps](./modules/hosting.md) |

The superadmins (`SYS_ADMIN`) see the server's health and each org's use in the superadmin space at `/admin`, and set each org's limits. Superadmin routes refuse every other caller.

## Jobs

A module declares a job in its `jobs.py` with `@job(name, cron=..., retry=...)` from `core/jobs.py`. Code starts a job with `jobs.defer(name, **kwargs)`, which adds a row to the Procrastinate queue in Postgres. The worker (`worker_main.py`) runs the job, tries it again if it fails, and runs the periodic jobs. The API, the bot and the MCP server only queue jobs. Each module README lists its jobs. `flask --app main jobs list` lists all of them.

```mermaid
flowchart LR
  D["defer()"] --> H{"heavy?"}
  H -->|no| DQ["queue default<br/>WORKER_CONCURRENCY=4"]
  H -->|yes| HQ["queue heavy<br/>WORKER_HEAVY_CONCURRENCY=2"]
  HQ --> L1["lock org:1<br/>crawl, then reindex"]
  HQ --> L2["lock org:2<br/>runs at the same time"]
  HQ --> L3["lock org:shared"]
  G{"periodic job:<br/>any org has the module on?"} -->|no| S[skipped]
  G -->|yes| DQ
```

- Two queues. One worker process runs two loops: `default` with `WORKER_CONCURRENCY` jobs at a time (default 4) and `heavy` with `WORKER_HEAVY_CONCURRENCY` (default 2), so long crawls cannot take every slot from `uptime.check_due` and the other light jobs.
- Heavy jobs (`heavy=True`): the crawls, reindex, re-embed and the deploy check. Each takes the lock `org:<org_id>`, or `org:shared` with no org. The worker runs one job of a lock at a time and takes other jobs past it, so one org's heavy jobs wait for each other and the other orgs go on. A periodic dispatcher (`knowledge.crawl_due`, `hosting.check_deployments`) queues one heavy job for each org.
- `once=("org_id",)` names the arguments that make a run unique. While a run with the same values is queued, `defer` raises `JobBusy` (409).
- The module gate. A job belongs to the module before the first dot of its name, or the one `@job(module=...)` names. A periodic job of a module (or sub-module) that no active org has on does not run; the worker logs `job skipped`. Core jobs always run, and `always=True` runs a job also when every org has its module off, such as `uptime.prune`, which deletes old data.

Each run of a job with `audit=True` (the default) is written to `audit_log`. The tests set `JOBS_PERIODIC=false`, so no periodic job changes rows during a test, and run the queued jobs with the `run_jobs` fixture.

## Tools and the MCP server

Apps and agents read and change Platform data through tools. A module declares a tool in its `tools.py` with `@tool` from `core/tools.py`. Platform serves each tool two ways:

- Over MCP (streamable HTTP) from `mcp_main.py`, at `<ACCOUNTS_BASE_URL>/mcp`, such as `https://api.thesoda.io/mcp`. The reverse proxy forwards it to port 8001, which binds only `127.0.0.1` on the server.
- Over HTTP from the API: `GET /api/tools` lists the tools, and `POST /api/tools/<name>` calls one with the arguments as the JSON body.

Both need a machine token: `Authorization: Bearer plat_...`. An MCP client can also get a token with OAuth at `<ACCOUNTS_BASE_URL>/mcp` ([authentication](./authentication.md#oauth-for-mcp-clients)). The `mcp` module is Core, so it is always on. A caller sees only the tools that its token scopes allow and whose module its org has turned on. An OAuth token also sees the module tools that need another scope, and asks for it with step-up ([authentication](./authentication.md#step-up)). The MCP card on the Connections page of the dashboard shows the server, the header and whether OAuth is on. For other tokens, an unknown tool and a refused tool both return 404, so a token cannot find tools it may not use. A tool always acts on the caller's org. It has no org argument.

### Layers

The tool list is the same shape in every org. It holds the base tools, `search`, `batch`, `guide`, the tools of each service the org connected, and the modules gateway. Module tools sit behind the gateway, so a new module adds no names to the list.

```mermaid
flowchart TD
  A[agent] --> L[tool list]
  L --> B["base: org, activity, members, discord, access, connections, hosting, modules, server"]
  L --> S[search, batch, guide]
  L --> C["service tools, once connected: github, runpod, notion, google, gmail, drive"]
  L --> M["modules.list / skill / tools / call"]
  M --> MT["module tools: calendar, points, knowledge, feeds, godfather, uptime, store, leetcode"]
```

- `modules.list` gives the modules the token can use, with how many tools each has and whether it has a skill. `modules.skill` gives the module's `SKILL.md`: what it is for and which tool to call when. `modules.tools` gives its tools with their arguments, and `modules.call` runs one.
- `guide` gives the skills in [skills/](../skills/README.md): how to use Platform MCP for a task, such as triage, a deploy or a search. With no name it lists them. The MCP server's instructions tell a client to call it first.
- A service's tools are in the list under the service's name, such as `github.create_pull_request`, once the org connects it. Not connected means not listed.
- The gateway needs no scope of its own. It lists and runs only the tools the token can use, and each call it runs has its own scope check, confirm step and audit entry. `modules.call` runs only module tools; it refuses a tool from the list.
- Every tool also runs by its own name, over MCP, `/api/tools/<name>` and `batch`. `GET /api/tools` gives the same list as MCP.
- `layers.py` in `modules/mcp/` sorts the tools. A tool is base when its name starts with a base domain, a service tool when it calls a connected service under that service's name, and a module tool otherwise.

| Tools | Scope | Module |
| --- | --- | --- |
| `batch`: 1 to 25 calls of other tools, each checked as a single call | the scope of each call | mcp |
| `modules.list`, `modules.skill`, `modules.tools`, `modules.call` | none; the scope of each tool they list or run | mcp |
| `guide`: the skills in `skills/` | none | mcp |
| `org.info`, `org.branding`, `org.settings`, `org.limits`, `leetcode.settings` | `org:read` | organizations, leetcode |
| `modules.set` (confirm), `org.set_branding`, `org.update_settings`, `leetcode.update_settings`, `activity.set_ci_repos` | `settings:write` | organizations, leetcode, dashboard |
| `access.secrets`, `access.set_secret` (confirm), `access.delete_secret` (confirm) | `secrets:manage` | organizations |
| `access.tokens`, `access.create_token` (confirm), `access.revoke_token` (confirm) | `tokens:manage` | organizations |
| `org.overview`, `org.trends`, `activity.notifications`, `activity.errors`, `activity.log`, `activity.ci_runs` | `activity:read` | dashboard |
| `activity.resolve_notification`, `activity.reopen_notification`, `activity.delete_notification` (confirm), `activity.resolve_error`, `activity.reopen_error`, `activity.delete_error` (confirm) | `settings:write` | dashboard |
| `connections.list`, `connections.save` (confirm), `connections.test`, `connections.disconnect` (confirm) | `integrations:manage` | dashboard |
| `alerts.list`, `alerts.save`, `alerts.test`, `alerts.delete` (confirm) | `alerts:manage` | alerts |
| `alerts.history` | `activity:read` | alerts |
| `calendar.events`, `calendar.settings` | `calendar:read` | calendar |
| `calendar.update_settings`, `calendar.sync`, `calendar.setup` | `calendar:manage` | calendar |
| `points.leaderboard` | `points:read` | points |
| `points.entries`, `points.history`, `members.list`, `members.discord_roles` | `members:read` | points, members |
| `discord.server`, `discord.channels`, `discord.messages`, `discord.search`, `discord.pins`, `discord.members`: read the org's Discord server with the bot token, only channels of that server | `discord:read` | bot |
| `points.award`, `points.import_csv`, `points.delete` (confirm) | `points:write` | points |
| `members.add`, `members.update`, `members.discord_sync` (confirm) | `members:write` | members |
| `store.products`, `store.orders` | `store:read` | points.store |
| `store.save_product`, `store.update_orders`, `store.delete_products` (confirm), `store.delete_orders` (confirm) | `store:write` | points.store |
| `knowledge.search`, `knowledge.sources`, `knowledge.read_source`, `knowledge.submodules`, `knowledge.settings`, `knowledge.runs` | `knowledge:read` | knowledge |
| `knowledge.add_document`, `knowledge.delete_source` (confirm), `knowledge.set_crawl`, `knowledge.crawl_now`, `knowledge.sync_submodule`, `knowledge.update_settings`, `knowledge.reindex` (confirm) | `knowledge:write` | knowledge |
| `modules.submodules` | `submodules:read` | knowledge (works with it off) |
| `modules.subscribe` (confirm), `modules.unsubscribe` (confirm) | `submodules:manage` | knowledge (works with it off) |
| `knowledge.query`, `search` | `knowledge:read` | knowledge |
| `hosting.shared` | `submodules:read` | hosting (works with it off) |
| `hosting.subscribe_shared` (confirm) | `submodules:manage` | hosting (works with it off) |
| `hosting.list`, `hosting.get`, `hosting.pod`, `hosting.templates`, `hosting.providers` | `apps:read` | hosting |
| `hosting.register`, `hosting.create_from_template`, `hosting.delete` (confirm), `hosting.rollback` (confirm) | `apps:manage` | hosting |
| `hosting.deploy` (confirm) | `apps:deploy` | hosting |
| `hosting.action` (confirm) | `apps:manage` | hosting |
| `hosting.logs` | `apps:read` | hosting |
| `feeds.list`, `feeds.presets`, `feeds.history`, `feeds.save`, `feeds.run`, `feeds.delete` (confirm) | `feeds:manage` | feeds |
| `godfather.pods`, `godfather.pod_members`, `godfather.connected`, `godfather.settings`, `godfather.sessions`, `godfather.list_files`, `godfather.read_file`, `godfather.update_pod`, `godfather.update_settings`, `godfather.delete_session`, `godfather.make_folder`, `godfather.move_file` | `godfather:manage` | godfather |
| `godfather.pod_action`, `godfather.create_pod`, `godfather.add_session`, `godfather.write_file`, `godfather.delete_file` (each confirm) | `godfather:manage` | godfather |
| `uptime.list`, `uptime.get`, `uptime.targets` | `uptime:read` | uptime |
| `uptime.save`, `uptime.check`, `uptime.delete` (confirm) | `uptime:manage` | uptime |
| `github.*`: the read-only tools of GitHub's MCP server | `github:read` | integrations |
| `github.*`: the other tools of GitHub's MCP server (confirm) | `github:write` | integrations |
| `runpod.*`: the read-only tools of RunPod's MCP server | `runpod:read` | integrations |
| `runpod.*`: the other tools of RunPod's MCP server (confirm) | `runpod:write` | integrations |
| `notion.*`: the tools of Notion's MCP server, after an officer signs in | `notion:read`, `notion:write` | integrations |
| `gmail.*`: the tools of Google's Gmail MCP server, after an officer signs in | `gmail:read`, `gmail:send` | integrations |
| `drive.*`, `calendar.*`: the tools of Google's Drive and Calendar MCP servers, after an officer signs in | `google:read`, `google:write` | integrations |
| `google.calendar_list`, `google.calendar_events`, `google.drive_search`, `google.drive_read`, `google.sheets_read` | `google:read` | integrations |
| `google.calendar_create_event` (confirm), `google.sheets_append` (confirm) | `google:write` | integrations |
| `google.gmail_search`, `google.gmail_read` | `gmail:read` | integrations |
| `google.gmail_send` (confirm) | `gmail:send` | integrations |
| `notion.search`, `notion.read_page`, `notion.query_database` | `notion:read` | integrations |
| `notion.create_page` (confirm) | `notion:write` | integrations |
| `knowledge.web_search` | `web:read` | knowledge.web |

A tool marked confirm changes or deletes something that is hard to undo. It runs only when the call has `confirm=true`. Without it, nothing changes and the result has `confirm_required`, the arguments, and for `hosting.deploy` and `hosting.rollback` the dry run. An agent shows that to a person, then calls again with `confirm=true`. Over MCP, read tools have `readOnlyHint` and confirm tools have `destructiveHint`.

### Guardrails and tool groups

`GUARDRAILS` in `core/tools.py` has one row for each tool: whether it writes, whether it needs confirm, and its rate class. `@tool` refuses a name with no row. A pass-through tool of a connected service takes the server's `readOnlyHint`: a read is a plain read, and a write needs confirm and is `costly`. `readOnlyHint`, `destructiveHint` and `read_only` in `GET /api/tools` come from the row, not from the scope name.

| Rate class | Limit | For |
| --- | --- | --- |
| `normal` | only `mcp.calls_per_minute` | most tools |
| `live` | `tools.live_per_minute` | calls to outside sources: `search`, `knowledge.web_search`, `connections.test` |
| `costly` | `tools.costly_per_minute` | jobs, deploys and pods, and writes of a connected service |
| `send` | `tools.send_per_minute` | messages that leave Platform: `google.gmail_send`, `alerts.test` |

An org can let its tokens reach only some tool groups. A group is the part of a tool name before the first dot, such as `points` or `github`. Officers set the list with `PUT /api/dashboard/<org>/tool-groups` (`{"groups": [...]}`, or `null` for every group); `GET` gives it with each group's layer. No list means every group. A list is closed: a group that a new module adds is off until an officer adds it. `batch`, `guide` and the modules gateway are always allowed, and each tool they run is checked. A token reaches a tool only when its scopes allow it and its org allows the group.

```mermaid
flowchart TD
  C[tool call] --> R1["mcp.calls_per_minute"]
  R1 --> F{"tool exists, scope, module on, group allowed?"}
  F -->|no| N404[404, like an unknown tool]
  F -->|yes| V[validate arguments]
  V --> CF{"confirm row and no confirm=true?"}
  CF -->|yes| PV[preview, nothing changes]
  CF -->|no| RC{"rate class limit left?"}
  RC -->|no| T429[429]
  RC -->|yes| RUN[run the tool]
  RUN --> AU[audit row]
```

No tool returns a secret value or a webhook URL. `access.create_token` returns the new token once. It gives only the scopes and limits of the calling token, and the new token expires no later than the calling token. A write tool that takes `ids` changes up to 100 rows in one commit; if one id is missing, nothing changes. To send many calls in one request, use `batch` with `{"calls": [{"tool", "arguments"}], "stop_on_error"}`. Its result has one entry for each call: `tool`, `ok`, `result` or `error`, and `status`.

The flows that need a browser have no tool: the OAuth sign-in to an integration, the ASU sign-in, file upload and download on a pod, and the Godfather CLI sign-in. Superadmin routes and member routes have no tool.

Each call, allowed or refused, is a row in `audit_log` with `action=tool <name>`, `source=mcp` or `api`, and the token as the actor. A call that waits for confirm has `details.confirm=pending`. The MCP server keeps no session state, and OAuth keeps its state in the database, so you can run more than one. Start it with `docker compose --profile mcp up -d mcp`.

## Outside services

| Service | Use | Code |
| --- | --- | --- |
| Discord | Sign-in, role and member checks, the bot | `core/integrations/discord.py`, `modules/auth`, `modules/bot` |
| Clerk | Member sign-in on the public website storefront | `modules/auth/clerk.py` |
| Notion, Google Calendar | Calendar sync | `modules/calendar/clients/` |
| RunPod | Godfather pods and app deploys, through the hosting provider registry in `core/hosting/` | `core/hosting/runpod.py` |
| LeetCode GraphQL | The daily question and solve checks | `modules/bot/submodules/leetcode/client.py` |
| Error log | Errors of each process and the dashboard, grouped in `error_groups`, shown on Activity, Errors | `core/error_log.py`, `modules/dashboard/errors.py` |
| Alerts | Org events (errors, failed jobs, pods, deploys, orders, new members, failed crawls) posted to the org's alert destinations | `core/events.py`, `modules/alerts/` |
| Sentry | Optional: errors, logs and sampled traces if `SENTRY_DSN` is set | `core/log.py` |
