# Data model

This page lists each table, the module that owns it, and the rules to change the schema. The models are SQLAlchemy classes that use `Base` from `core/db/base.py`. `modules/manifest.py` lists every model module.

## The core tables

- `organizations`: one row for each org, which is one Discord server. `prefix` is the URL name and `guild_id` is the server id. `officer_role_id` is the Discord role that makes a member an officer. If it is empty, the org has no officers. `config` is a JSON object with the module switches, branding and module settings.
- `users`: one row for each person, for all orgs. `discord_id`, `username`, `email`, `student_id` and `uuid` are each unique and can be empty. A lookup can thus try more than one of them.
- `user_organization_memberships`: the link between a member and an org, with `is_active` and the org's own `profile_fields`. A member must have an active membership to get points or to buy in the store.
- `points`: a ledger with one row for each change. The balance is `SUM(points)` for a member and an org. A purchase adds a negative row.

Rows that belong to an org have an `organization_id` column. Discord roles decide who is an officer, not a table. A role change in Discord thus changes access at the next request (the cache keeps the result for 60 seconds).

This diagram shows the core tables and some module tables, with their main columns.

```mermaid
erDiagram
  organizations ||--o{ user_organization_memberships : has
  users ||--o{ user_organization_memberships : has
  organizations ||--o{ points : has
  users ||--o{ points : gets
  organizations ||--o{ machine_tokens : has
  organizations ||--o{ org_secrets : has
  organizations ||--o{ webhooks : has
  webhooks ||--o{ deliveries : logs
  organizations ||--o{ notifications : has
  organizations ||--o{ products : sells
  users ||--o{ orders : places
  orders ||--o{ order_items : has
  products ||--o{ order_items : in
  organizations {
    int id PK
    string prefix UK
    string guild_id UK
    string officer_role_id
    json config
  }
  users {
    int id PK
    string discord_id UK
    string email UK
    string student_id UK
  }
  user_organization_memberships {
    int user_id FK
    int organization_id FK
    bool is_active
    json profile_fields
  }
  points {
    int user_id FK
    int organization_id FK
    float points
    string event
  }
  machine_tokens {
    int organization_id FK
    string token_hash UK
    json scopes
    json limits
  }
  org_secrets {
    int organization_id FK
    string name
    text ciphertext
  }
  webhooks {
    int organization_id FK
    text url_ciphertext
    json events
  }
  deliveries {
    int organization_id FK
    int destination_id FK
    string source
    string status
  }
  notifications {
    int organization_id FK
    string event
    string title
  }
  products {
    int organization_id FK
    float price
    int stock
  }
  orders {
    int organization_id FK
    int user_id FK
    float total_amount
    string status
  }
  order_items {
    int order_id FK
    int product_id FK
    float price_at_time
  }
```

## All tables

| Module | Tables |
| --- | --- |
| core | `audit_log` (successful changes and job runs), `error_groups` (errors of each process and the dashboard, grouped), `org_secrets` (org secrets, encrypted with `SECRETS_KEY`), `notifications` (each event of an org, shown in Notifications), `org_limits` (the superadmin's limit overrides for each org), `deployment_secrets` (secrets of the deployment, such as a shared app's admin token), `usage_counters` (what each org used of a rate limit in each window) |
| organizations | `organizations` |
| members | `users`, `user_organization_memberships` |
| points | `points`, `points_imports` (one row for each attendance CSV import, with its progress, counts and row errors; the newest 50 for each org) |
| points.store | `products` (price in points), `orders`, `order_items` (keeps the price at the time of the order) |
| auth | `refresh_tokens` (hash only), `revoked_tokens`, `app_tokens`, `machine_tokens` (hash only, scopes, and per-integration `limits`) |
| calendar | `calendar_event_links` (not used by the sync, which uses Google event properties) |
| bot.games | `jeopardy_game` (the stored games of each org, one for each name), `active_game` (the set-up game of each org: the game state and the Discord ids that `GameCog` reads after a restart) |
| bot.leetcode | `leetcode_link`, `leetcode_solve` (one solve for each member and day), `leetcode_daily` |
| knowledge | `knowledge_sources`, `knowledge_versions`, `knowledge_chunks`, `knowledge_runs` (one row for each crawl or upload). A source and its chunks belong to an org, or with no org to a shared sub-module (`submodule_id`) |
| `core/submodules.py` | `submodules` (one row for each shared sub-module, by its key, such as `knowledge.asu`), `submodule_subscriptions` (the orgs that have each one on) |
| godfather | `compute_pods` (with pod admin and the image digest and version), `compute_keys`, `compute_sessions`, `compute_connections` (one row for each pod certificate, kept 90 days), `compute_cli_codes` (one-time CLI sign-in codes, 2 minutes) |
| hosting | `runpod_apps` (with no org for a shared app), `runpod_deployments`, `shared_app_subscriptions` (the orgs that use a shared app, and whom Platform invited) |
| alerts | `webhooks` (the destinations of each org and their events), `deliveries` (each message sent or tried, kept 30 days) |
| feeds | `feeds`, `feed_posts`, `feed_runs` (one row for each feed run) |
| mcp | `oauth_clients` (MCP clients that registered themselves, secret encrypted with `SECRETS_KEY`, and cached Client ID Metadata Documents with `cache_until`), `oauth_requests` (open OAuth requests and codes, hash only, with the scopes and limits that the officer chose), `oauth_grants` (approved connections: the machine token of kind `oauth`, the refresh token hash, and the last officer check), `oauth_assertions` (the `jti` hash of each used client assertion, until it expires) |
| superadmin | `server_service_owners` (the owner of each container or host process that the host agent lists) |
| uptime | `uptime_monitors`, `uptime_checks` (one row for each check, kept `UPTIME_RETENTION_DAYS`, default 30) |
| jobs | `procrastinate_*` (Postgres only, from the Procrastinate SQL, not from models) |

The `godfather` tables keep the `compute_` names of the module's old name. The `hosting` tables keep the `runpod_` names, and the `members` tables keep the `users` names.

`compute_pods` and `runpod_apps` have a `provider` column: the name of the hosting provider in `core/hosting/`. Migration `dde330bf1668` added it with the default `runpod`, so existing rows stay on RunPod.

`compute_pods.request_id` is the UUID that a create request sent, unique for each org (`uq_compute_pod_request`). The row is saved with `pod_id` `pending-<request_id>` before the provider call, so a second request with the same id finds it. Migration `3f7ab9fccd70` added it; rows from before have none.

`audit_log` has one row for each successful POST, PUT, PATCH or DELETE under `/api`, and one row for each job run. It keeps the route, org, caller, status and path. It never keeps request bodies or file contents. The `audit.prune` job removes rows older than `AUDIT_RETENTION_DAYS` (default 365).

`error_groups` has one row for each distinct error. Errors with the same source, org, exception type and first frame in this repo add to one row: `count` goes up and `last_seen`, `message` and `stack` change. A resolved row opens again when its error happens again. The `error_log.prune` job removes rows not seen for `ERROR_RETENTION_DAYS` (default 90).

`webhooks` has one row for each alert destination of an org: a name, a kind (`discord`), the URL encrypted with `SECRETS_KEY` in `url_ciphertext`, a `url_hint` with no token in it, and the list of event keys it sends. `last_sent_at` and `last_error` keep the result of the last message. Migration `a1358e0da9ef` moved each org secret `error_webhook_url` to a webhook named Errors.

`deliveries` has one row for each message that Platform sent or tried to send for an org: the `source` (`event`, `feed`, `leetcode` or `test`), the `ref` (the event key, feed key or LeetCode scope), the title, the `status` (`sent` or `failed`) and the error. `destination_id` is null for a bot post or a feed's older webhook secret, and becomes null when the destination is deleted. A LeetCode row has the `channel_id` and `message_id` of the post. The `alerts.prune` job removes rows older than 30 days.

Migration `a99eddf1ca19` renamed `alert_feeds`, `alert_posts` and `alert_runs` to `feeds`, `feed_posts` and `feed_runs`. It also added the calendar sync columns of `organizations`: `calendar_sync_cron` (null is the server default), `calendar_last_attempt_at`, `calendar_last_error` and `calendar_missing_properties`.

`notifications` has one row for each event of an org, whether or not a destination takes it: the event key, title, text and color. Saving a new row removes the org's rows older than 30 days and keeps at most the newest 200.

## Migrations

Alembic owns the schema. Platform runs only on Postgres 16 with pgvector. Nothing creates tables when the app starts. The API container runs `alembic upgrade head` before gunicorn. The tests make their schema with `create_all` and the Procrastinate schema on the database at `TEST_DATABASE_URL`.

```bash
uv run alembic upgrade head                            # apply migrations (make migrate)
uv run alembic revision --autogenerate -m "Add x"      # make a migration after a model change
uv run alembic check                                   # fail if the models and migrations do not agree
uv run alembic downgrade -1                            # go back one migration
```

- `make ci` runs `alembic upgrade head` and `alembic check` on a new database on the test server (`make alembic-check`). If you change a model and do not add a migration, CI fails.
- `alembic/env.py` reads the URL from `DATABASE_URL` and refuses a URL that is not `postgresql://`. The older migrations keep their SQLite branches. A new migration needs none.
- `alembic/env.py` ignores the `procrastinate_*` tables and the indexes that migrations make with raw SQL (pgvector HNSW and full text GIN).

The `migration` skill in `.agents/skills/` has the full procedure.
