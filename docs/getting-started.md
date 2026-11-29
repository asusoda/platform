# Getting started

This page tells you how to run Platform on your machine, and on one RunPod pod without Docker.

## Tools

| Tool | Use |
| --- | --- |
| uv | Python 3.12, dependencies and the virtual environment |
| Podman and podman-compose, or Docker | The containers. The Makefile finds the one you have |
| make | Every command |
| Postgres 16 with pgvector | The database. `make dev` starts it in a container. To run the API or the tests with no container, run it on `127.0.0.1:5432`. `.agents/setup` installs it on a cloud agent |
| Node 26 (`.nvmrc`) | Only to run `dashboard/` or `site/` outside a container |

## Run it on your machine

1. Clone the repo and install the Python dependencies:

   ```bash
   git clone https://github.com/asusoda/platform.git
   cd platform
   uv sync
   uv run pre-commit install
   ```

2. Copy `.env.template` to `.env`. Set the values in the table below. Set `POSTGRES_PASSWORD` (letters and digits) and `DATABASE_URL=postgresql://platform:<POSTGRES_PASSWORD>@127.0.0.1:5432/platform`, for `alembic` and `flask` on the host.
3. Start the containers with `make dev`. The API is at http://localhost:8000, and the dashboard at http://localhost:5001.
4. Create an org:

   ```bash
   flask --app main org create --name "Robotics Club" --prefix robotics --guild-id <server id> --officer-role-id <role id>
   ```

   The optional modules of a new org start off. Add them on the dashboard Explore page, or with `--on points,points.store`.

`make dev` adds `docker-compose.dev.yml`. It runs `python3 main.py` with the Flask reloader and mounts the source, so a Python change does not need a rebuild. The bot runs in the `bot` container.

To run the API with no container, start Postgres, run `uv run alembic upgrade head`, then `uv run python main.py`. In this mode the API also starts the bot in a thread. Set `RUN_BOT_IN_API=false` to stop that. The API only queues jobs. Run `uv run python worker_main.py` to run them.

## Settings

`core/config.py` reads `.env`. `.env.template` lists every setting with a comment. A module page lists the settings of its module.

| Variable | Use |
| --- | --- |
| `BOT_TOKEN` | The Discord bot token. The API also uses it to read servers, roles and members. If it is not set, sign-in returns 503 |
| `CLIENT_ID`, `CLIENT_SECRET` | The Discord OAuth app for officer sign-in. It must be the app of `BOT_TOKEN` |
| `REDIRECT_URI` | `<API URL>/api/auth/callback`. It must be a redirect of the Discord app |
| `CLIENT_URL` | Sign-in from a client other than the dashboard sends the browser back to it |
| `SYS_ADMIN` | The Discord user id of the superadmin. For more than one superadmin, a comma-separated list of ids |
| `SECRET_KEY` or `FLASK_SECRET_KEY` | Signs session cookies. If neither is set, a random key is used and sessions end at each restart |
| `SECRETS_KEY` | A Fernet key that encrypts org secrets. If it is not set, orgs cannot save secrets |
| `DATABASE_URL` | Required. A `postgresql://` URL of Postgres 16 with the `vector` extension. Each process refuses to start with another URL. `docker-compose.yml` sets it for the containers |
| `WORKER_CONCURRENCY`, `WORKER_HEAVY_CONCURRENCY` | The jobs that the worker runs at one time on the default queue (default 4) and on the heavy queue (default 2). See [Jobs](./architecture.md#jobs) |
| `MCP_PUBLIC_URL` | Only when the MCP server has its own host: its public URL, such as `https://<pod id>-8001.proxy.runpod.net/mcp`. The default is `<ACCOUNTS_BASE_URL>/mcp`. MCP clients can connect with OAuth at this URL. See [Authentication](./authentication.md#oauth-for-mcp-clients) |
| `FORWARDED_ALLOW_IPS` | Only when the reverse proxy in front of the MCP server connects from an address other than this computer or the default gateway. The MCP server reads the client IP from `X-Forwarded-For` of these addresses, for the OAuth rate limits. Never `*` |
| `ACCESS_ENFORCE` | `false` logs refused requests and lets them through. `true` refuses them. See [Authentication](./authentication.md) |

### Discord apps

Platform uses one Discord app: `BOT_TOKEN`, `CLIENT_ID` and `CLIENT_SECRET` all come from it. An agent bot that runs as a RunPod app (see [Hosting apps](./modules/hosting.md)) gets its own token from an org secret, such as `app_<app>_discord_token`, not from these settings.

Platform can share the app of an agent bot. Then set `RUN_BOT=false`, so that only one process connects to Discord with the token.

`flask --app main config check` shows the bot name and app of `BOT_TOKEN`. It fails if `CLIENT_ID` is from a different app. `deploy/runpod/start.sh` runs it at each start, so the pod log shows the app.

## Commands

```bash
make dev       # start with logs and the reloader
make up        # start in the background
make down      # stop
make logs      # last 50 log lines
make status    # container status
make health    # container health
make shell     # shell in the API container
make check     # fix lint and format, then type check, tests, migrations
make ci        # the same checks with no changes to files; CI runs this
```

To run one test file: `uv run pytest tests/contract/test_godfather.py -v`. The tests use an in-process app and the Postgres database at `TEST_DATABASE_URL` (default `postgresql://platform@127.0.0.1:5432/platform_test`). They empty it at the start. A migration test gets its own new database on the same server. pytest stops with a message when it cannot reach the database.

## Run it on one RunPod pod

`deploy/runpod/start.sh` runs Platform on one CPU pod with no Docker. It starts the API on port 8000, the dashboard on 5000 and the MCP server on 8001. With `RUN_BROWSER=true` and `RUN_SEARCH=true` it also runs the shared browser (a Playwright server, for pages that need JavaScript and the ASU sign-in) and SearXNG (web search) on `127.0.0.1`, so live queries work as on a Docker server. Both are off by default. If `BOT_TOKEN` is set, it also starts the bot. Set `RUN_BOT=false` to use the token of a bot that runs elsewhere, such as an agent bot: the API then uses the token only for Discord's REST API, and the bot commands, LeetCode posts and games do not run. Do not run two bot processes with one token. The script also runs the job worker and Postgres 16 with pgvector, as a process on `127.0.0.1:5432` with its data in `/workspace/postgres/16`.

At each start the script gets the head of `PLATFORM_BRANCH`. A pod restart thus deploys the branch.

This diagram shows what the script does at each start.

```mermaid
flowchart TD
  start["deploy/runpod/start.sh"] --> fetch["Get the head of PLATFORM_BRANCH"]
  fetch --> keys["Read /workspace/data/keys.env, or make it"]
  keys --> pg["Install and start Postgres 16 with pgvector"]
  pg --> build["uv sync and the dashboard build"]
  build --> copy["Copy /workspace/data/user.db, once"]
  copy --> dump["pg_dump to /workspace/backups"]
  dump --> migrate["alembic upgrade head"]
  migrate --> org["Create the org on the first start"]
  org --> browser["Browser on 127.0.0.1:3000, if RUN_BROWSER is true"]
  org --> search["SearXNG on 127.0.0.1:8888, if RUN_SEARCH is true"]
  org --> dash["Dashboard on port 5000"]
  org --> mcp["MCP server on port 8001"]
  org --> bot["bot_main.py, if BOT_TOKEN is set and RUN_BOT is not false"]
  org --> worker["Job worker"]
  org --> api["API on port 8000"]
```

Caution: keep `/workspace/data/keys.env`. It holds `SECRET_KEY`, `SECRETS_KEY` and `POSTGRES_PASSWORD`. If you lose it, the stored org secrets cannot be read.

At each start the script writes a `pg_dump` to `/workspace/backups` before the migrations, and one more every `PG_BACKUP_HOURS` (default 24). It keeps the last `PG_BACKUP_KEEP` (default 14). A SIGTERM stops the services, then Postgres.

A pod that ran on SQLite has `/workspace/data/user.db`. At the first start on Postgres, the script copies it with `deploy/copy_sqlite_to_postgres.py` and writes the marker `/workspace/data/user.db.copied`, so it copies only once. The copy needs the SQLite file at the same Alembic revision as the new code. If the copy fails, the start stops and the log shows why. See [Move a SQLite server to Postgres](./operations.md#move-a-sqlite-server-to-postgres).

1. Create a network volume and mount it at `/workspace`.
2. Create a pod from the image `nikolaik/python-nodejs:python3.12-nodejs26` with the ports `8000/http`, `5000/http` and `8001/http`.
3. Set the start command:

   ```
   bash -c "curl -fsSL https://raw.githubusercontent.com/theaisocietyasu/bedrock/$PLATFORM_BRANCH/deploy/runpod/start.sh | bash"
   ```

4. Set the pod environment from the table below.
5. Add `<API_URL>/api/auth/callback` as a redirect in the Discord app. For Godfather CLI sign-in, also add `<API_URL>/api/compute/cli/callback`.

| Variable | Value |
| --- | --- |
| `PLATFORM_REPO` | The repo to clone. The default is `https://github.com/theaisocietyasu/bedrock.git`, which the start command above also reads |
| `PLATFORM_BRANCH` | The branch to run |
| `DATABASE_URL` | Leave it unset. The script uses the local Postgres. A `sqlite:` URL stops the API |
| `PG_BACKUP_HOURS`, `PG_BACKUP_KEEP` | How often to dump the database (default 24 hours) and how many dumps to keep (default 14) |
| `ORG_PREFIX`, `ORG_NAME`, `ORG_GUILD_ID`, `ORG_OFFICER_ROLE_ID`, `ORG_MODULES_OFF` | The org that the script creates on the first start |
| `CLIENT_ID`, `CLIENT_SECRET`, `BOT_TOKEN`, `SYS_ADMIN` | As in the settings above |
| `RUN_BOT` | `false` to not start the bot process. The API still uses `BOT_TOKEN` |
| `RUN_BROWSER`, `RUN_SEARCH` | `true` to run the browser or SearXNG. Off by default. Chromium, the SearXNG code and `searxng.env` (its secret) are kept in `/workspace/data`. A failed start of either one is logged and does not stop the pod |
| `API_URL`, `WEB_URL` | Only for a custom domain. The defaults are the pod proxy URLs, `https://<pod id>-8000.proxy.runpod.net` and `-5000` |

Agents connect to the MCP server at `https://<pod id>-8001.proxy.runpod.net/mcp` with a machine token. `start.sh` sets `MCP_PUBLIC_URL` to that URL, so OAuth works there too. Add `<that URL>/oauth/callback` to the redirects of the Discord app.
