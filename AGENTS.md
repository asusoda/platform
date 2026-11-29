# AGENTS.md

Instructions for AI agents in this repo. `CLAUDE.md` is a link to this file, and `.claude/` is a link to `.agents/`.

Platform is shared infrastructure for student orgs: a Flask API, a Discord bot, a job worker and an MCP server on one Postgres database. Each org is a Discord server and turns modules on or off. Agent memory is not on Platform; each agent keeps its own. In prose, call the project "Platform" and use the terms in the `technical-writing` skill.

## Skills

The procedures are in `.agents/skills/` and listed in `.agents/README.md`. The Claude Code settings are in `.agents/settings.json`.

- `check`: before each commit.
- `new-module`: to add a module.
- `migration`: after a model change.
- `api-contract`: to change a route that thesoda.io or `dashboard/` calls.
- `technical-writing`: for all prose, comments and messages.
- `pr-ready`: before you open a PR.

## Commands

```bash
uv sync                          # install dependencies
make dev                         # start the containers with logs and the reloader
make up | down | logs | status | shell | build
make check                       # fix lint and format, then ty, vulture, pytest, alembic check
make ci                          # the same checks with no changes to files; CI runs this
uv run bandit -q -c pyproject.toml -r .
uv run pytest tests/contract/test_godfather.py -v
uv run alembic upgrade head      # make migrate
make backup                      # pg_dump of the database into data/backups/
make deploy | health | rollback  # on the server
flask --app main org|jobs|config ...
```

## Layout

| Path | Holds |
| --- | --- |
| `main.py`, `bot_main.py`, `worker_main.py`, `mcp_main.py` | API, Discord bot, job worker, MCP server on port 8001 |
| `core/` | Config, database (`core/db/`), jobs, events and notifications (`core/events.py`), the sub-module registry and shared content tables (`core/submodules.py`), the integrations an org connects (`core/integrations/`), tools, secrets, audit, logs, the in-process cache, HTTP hooks, the Discord client, the public URL and OAuth sign-in helpers (`core/sign_in.py`), hosting providers (`core/hosting/`: the RunPod client and provider in `runpod.py`, This server in `server.py`), per-org limits (`core/limits.py`), server health and the host agent's file (`core/host.py`), the browser and its request guard (`core/browser.py`) |
| `modules/<name>/` | One module: `README.md`, `service.py`, `api.py`, `models.py`, `jobs.py`, `tools.py`, `SKILL.md` (for agents, when it has tools), only the files it needs |
| `modules/<module>/submodules/<name>/` | One sub-module, such as `points.store`, with the same files as a module |
| `hosting/` | The Hosting layer: an org's apps on a hosting provider, shared apps, deploys and rollback. Next to `modules/`, in no category |
| `modules/registry.py`, `modules/manifest.py` | Blueprint mounts and module switches; categories, the module catalog, the modules of a new org, and model, job and tool modules |
| `apps/` | App templates that officers create apps from on the Hosting page, such as Hermes and Vaultwarden. No Platform code |
| `skills/` | Skills for agents that use Platform MCP, served by the `guide` tool and installable as a Hermes tap |
| `deploy/` | The SQLite to Postgres copy script (one time, for a server that ran on SQLite), the AIS server start script (`deploy/runpod/start.sh`), the `config.js` writer and the `serve` config of the dashboard image (`deploy/frontend-config.mjs`, `deploy/dashboard-serve.json`), the read-only host agent (`deploy/host-agent/`), the This server runner (`deploy/runner/`), the shared browser image (`deploy/browser/`), the SearXNG settings (`deploy/searxng/`), and the firewall playbook that `cd.yml` runs (`deploy/ansible/`) |
| `alembic/` | Migrations. Nothing creates tables at startup |
| `archive/` | Code taken out because nothing calls it, kept to read. Nothing imports it; lint, types and tests skip it |
| `tests/contract/` | Route tests, `snapshots.json`, and `routes.txt`, the list of every route |
| `tests/test_module_layout.py` | Checks that each module is registered and documented in every place |
| `tests/test_docs.py` | Checks the docs: links and anchors, repo paths, `make` and `flask` commands, page lists, redirects and retired names |
| `dashboard/`, `site/` | Dashboard and member store (Vite), docs and landing site. SoDA serves the dashboard at admin.thesoda.io |
| `docs/` | Guides, indexed in `docs/README.md` |

Modules: alerts, auth, bot, calendar, dashboard, feeds, godfather, integrations, knowledge, mcp, members, organizations, points, public, superadmin, uptime. Sub-modules: bot.leetcode, bot.games, points.leaderboard, points.checkins, points.store, knowledge.asu, knowledge.web, knowledge.asu_signin, feeds.jobs, feeds.hackathons. Layer: hosting.

## Rules

- `core/` imports nothing from `modules/`. Only the route files (`api.py`, `member_api.py`), `registry.py`, `cli.py` and the route helpers in `modules/auth/` import Flask. `make ci` checks both with import-linter.
- A new module is registered in each place that `docs/writing-a-module.md` lists. `tests/test_module_layout.py` checks them.
- A new tool gets a row in `GUARDRAILS` in `core/tools.py`: whether it writes, needs confirm, and its rate class.
- A service takes a database session and plain values and raises a `core.errors.ServiceError` subclass.
- Use the route helpers in `modules/auth/routes.py` (`officer_route`, `machine_route`, `member_view`, `org_id_route`, `public_route`) for new routes. Do not catch `Exception` in a view: the app answers it with a JSON 500 and an `error_id`.
- A module that stores data or calls a paid service declares its limits with `limits.declare(...)` and checks them. See `docs/limits.md`.
- A model change needs an Alembic migration. `make ci` runs `alembic check`.
- A route change updates `tests/contract/routes.txt` (`UPDATE_ROUTES=1`). A change to a route that a client uses follows the `api-contract` skill.
- Use `get_logger(__name__)` from `core/log.py`. Do not use `print()`.
- `make ci` runs vulture for dead code. Delete what it finds. Add to `ignore_names` in `pyproject.toml` only for a name that a library or a string calls.
- Do not add `# noqa`, `# type: ignore` or `# nosec` to get a green run. `# nosec` is only for a false positive, with the reason.
- Settings come from `.env` through `core/config.py`. A new setting goes in `.env.template`. Never write a secret in code, docs or commits.
- ruff (line length 120) and ty check the code. Comments are plain ASCII and say what the code does.
- Commit subjects are imperative and 72 characters or fewer. The body says why.

## Cloud Agent

Cloud Agents do not use Docker. `uv` and Node 26 are on `PATH`. `uv sync --frozen` installs the Python dependencies. `npm ci` in `dashboard/` and in `site/` installs those apps.

Amp orbs run `.agents/setup` once and keep the result in a snapshot. It installs the Node version in `.nvmrc`, Python 3.12, the uv environment, and the npm dependencies of `dashboard/` and `site/`. It also starts Postgres 16 with pgvector on 127.0.0.1:5432, creates the `platform` and `platform_test` databases, and writes `DATABASE_URL` and `TEST_DATABASE_URL` to `.env`. Login shells in the repo put that Node first on `PATH`. A second run takes less than a second. Change it when you add a toolchain or a dependency manager.

On boot, the API listens on port 8000 and the dashboard listens on port 5173. The database is Postgres: `platform` on 127.0.0.1:5432, which `.agents/setup` starts. The tests and `make ci` use `platform_test` (`TEST_DATABASE_URL`). `RUN_BOT_IN_API` is `false`. The boot script creates an org with prefix `robotics` when that prefix is missing.

Discord sign-in needs `BOT_TOKEN`, `CLIENT_ID` and `CLIENT_SECRET` in `.env`. `make ci` does not need them.

## Docs

When you change what a doc describes, change the doc in the same commit: the module `README.md`, the page in `docs/`, and this file. `site/scripts/sync-docs.ts` copies `docs/` to the site; a new or renamed page goes there too, and a renamed page gets a redirect in `site/next.config.ts`. `tests/test_docs.py` checks links, paths, commands and page lists, and `npm run check-diagrams` in `site/` checks each mermaid diagram.
