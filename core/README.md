# core

Shared code that modules use: config, database, logs, HTTP hooks, the Discord client, integrations, hosting providers, jobs, tools, audit, the error log, org secrets, events, sub-modules, per-org limits and the server's health. `core/` imports nothing from `modules/`; the import-linter contract `core imports no module` in `pyproject.toml` checks it.

## Files

| File | Holds |
| --- | --- |
| `config.py` | `Config` and the `config` instance: settings from `.env` and the environment |
| `db/` | `Base` (`base.py`), `DBConnect`, the `db_connect` instance and `session()` (`session.py`) |
| `env.py` | `env_int()`: a whole number from the environment, or the default when it is missing or out of range |
| `errors.py`, `time.py` | `ServiceError`, the error a service raises with an HTTP status; `utcnow()` and `iso()` for naive UTC times |
| `jobs.py` | `@job` and `defer()` on the Procrastinate queue in Postgres. A job with `once` is queued once at a time for the same arguments; a second `defer()` raises `JobBusy`. A heavy job runs on the heavy queue with the lock `org:<id>`. A periodic job of a module that no org has on is skipped. A failed job with an org argument emits the `job.failed` event |
| `tools.py` | The `@tool` registry (`TOOLS`, `ToolSpec`, `ToolError`) and `GUARDRAILS`, one row for each tool: writes, confirm and rate class, with the `tools.<class>_per_minute` limits |
| `audit.py` | The `audit_log` table, `record()` and the `audit.prune` job |
| `error_log.py` | The `error_groups` table, `ErrorLogHandler` that records log lines at ERROR and above, `capture()`, and the `error_log.prune` job |
| `events.py` | The event registry (`declare()`), `emit()` that queues the `events.deliver` job, the job that saves the `notifications` row and calls the senders (`modules/alerts/delivery.py`). See [docs/alerts.md](../docs/alerts.md) |
| `limits.py` | The `org_limits` and `usage_counters` tables, `declare()`, `check()` for count limits, `consume()` for rate limits, `report()`, `set_values()` and the `limits.prune` job. See [docs/limits.md](../docs/limits.md) |
| `host.py` | `stats()`: the load, memory, disk, database size and container limits that the Superadmin page shows |
| `secrets.py` | The `org_secrets` and `deployment_secrets` tables, `declare()`, `set_secret` and `get_secret`, encrypted with `SECRETS_KEY` |
| `submodules.py` | `Submodule`, the sub-module registry (`load()`, `get()`, `of()`, `shared()`), the `submodules` and `submodule_subscriptions` tables, and the subscriptions of an org to shared sub-modules |
| `log.py` | `get_logger`, JSON log lines and `init_sentry` |
| `cache.py` | `TTLCache` and the shared `cache`: values by tuple key, each with a time to live, in one process. Concurrent misses on a key compute once. `publish(*prefix)` drops a prefix here and in every process that runs `start_listener()` (LISTEN/NOTIFY on `platform_cache`) |
| `http/` | `responses.py` (`json_body`, `error_response`, `error_handler`), `request_log.py` (one line for each request, `bearer_token()`), `audit_hook.py` (writes successful changes to the audit log), `cached.py` (`cached_json`: an org read kept in `cache` with an ETag, and the hook that publishes a drop of the cached org reads after a successful write) |
| `integrations/` | `registry.py` (the integrations an org connects, their keys as org secrets, and the modules that use them), `discord.py` (`DiscordDirectory`, messages and reactions over Discord's REST API), `github.py` (the GitHub token, linked repos and the reads of the `github.*` write rule) and `openrouter.py` (the OpenRouter key) |
| `sign_in.py` | `base_url()` (`ACCOUNTS_BASE_URL`, the public URL of the API), `google_app()` (the Google OAuth app) and the Discord identify sign-in that MCP OAuth and the Godfather CLI use |
| `net.py` | `check_public()` and `public_addresses()`, which refuse a URL whose host resolves to a non-public address, also one inside an IPv6 address. `request()`, `get()` and `post()` connect only to an address that passed the check, with a new session (no cookies) for each call |
| `browser.py` | `open_browser()`: the shared Playwright server at `BROWSER_URL` (it must have a secret path), else a local Chromium. `guard()` answers every request of a browser context through `net.py` and closes WebSockets |
| `hosting/` | Hosting providers: the `HostingProvider` and `HostingClient` protocols, the registry (`register()`, `get()`, `listing()`) and `HostingError` in `__init__.py`; the RunPod REST client and provider (`runpod.py`); This server, capped containers through the runner (`server.py`). See [docs/modules/godfather.md](../docs/modules/godfather.md#adding-a-hosting-provider) |

## Surface

- Jobs: `audit.prune`, schedule `30 3 * * *`, keeps `AUDIT_RETENTION_DAYS` (default 365). `error_log.prune`, schedule `40 3 * * *`, keeps groups seen in the last `ERROR_RETENTION_DAYS` (default 90). `limits.prune`, schedule `10 4 * * *`, deletes usage counters older than 8 days.
- Jobs: `events.deliver`, queued by `emit()`, no schedule.
- Tables: `audit_log`, `error_groups`, `org_secrets`, `deployment_secrets`, `notifications`, `org_limits`, `usage_counters`, `submodules`, `submodule_subscriptions`.

See [docs/architecture.md](../docs/architecture.md).
