#!/usr/bin/env bash
# Runs Platform on the AIS server, a RunPod pod: API on 8000, dashboard on 5000, MCP server on 8001, the job worker,
# and the bot when BOT_TOKEN is set. RUN_BOT=false skips the bot, for a BOT_TOKEN that another bot process already uses.
# RUN_BROWSER=true and RUN_SEARCH=true also run the shared browser and SearXNG on 127.0.0.1. Both are off by default.
# The pod clones PLATFORM_BRANCH into /workspace on each start, so a restart deploys the branch head.
# RunPod pods have no Docker, so Postgres 16 with pgvector runs as a process on 127.0.0.1:5432. Only /workspace
# survives a restart: the packages install again at each start, and the data is in /workspace/postgres/16.
# State (generated keys, the old SQLite file) is in /workspace/data, and pg_dump backups are in /workspace/backups.
# A stop (SIGTERM) stops the services, then Postgres, so Postgres does not start in crash recovery.
set -euo pipefail

REPO="${PLATFORM_REPO:-https://github.com/theaisocietyasu/bedrock.git}"
BRANCH="${PLATFORM_BRANCH:-main}"
ROOT=/workspace/platform
DATA=/workspace/data
BACKUPS=/workspace/backups

PG_BIN=/usr/lib/postgresql/16/bin
PG_ROOT=/workspace/postgres
PG_SOCKET=/var/run/postgresql
export PGDATA="$PG_ROOT/16"

# The commit of the searxng image in docker-compose.yml
SEARXNG_COMMIT=d4f00d15d

main() {
  mkdir -p "$DATA"
  update_code
  cd "$ROOT"
  load_keys

  install_postgres
  start_postgres
  export_settings
  install_packages
  copy_sqlite_once
  backup_postgres
  uv run alembic upgrade head
  # Logs the Discord app of BOT_TOKEN and any setting that is missing. A failure does not stop the start.
  uv run flask --app main config check || true
  create_first_org

  if [ "${RUN_BROWSER:-false}" = "true" ] && [ -z "${BROWSER_URL:-}" ]; then
    start_browser || echo "the browser did not start; pages are read without JavaScript" >&2
  fi
  if [ "${RUN_SEARCH:-false}" = "true" ] && [ -z "${SEARXNG_URL:-}" ]; then
    start_searxng || echo "SearXNG did not start; web search answers 503" >&2
  fi
  backup_on_schedule &

  trap on_stop_signal TERM INT
  start_services
  wait_for_api
}

# there is no deploy step for this one. restart the pod -> it pulls the newest main -> thats the deploy
update_code() {
  if [ -d "$ROOT/.git" ]; then
    git -C "$ROOT" fetch --depth 1 origin "$BRANCH"
    git -C "$ROOT" checkout -q -B "$BRANCH" FETCH_HEAD
  else
    git clone --depth 1 --branch "$BRANCH" "$REPO" "$ROOT"
  fi
}

# The keys are generated once and kept on the volume, so sessions and encrypted secrets survive restarts
load_keys() {
  if [ ! -f "$DATA/keys.env" ]; then
    python3 -c 'import base64, os, secrets; print(f"SECRET_KEY={secrets.token_urlsafe(48)}"); print("SECRETS_KEY=" + base64.urlsafe_b64encode(os.urandom(32)).decode())' > "$DATA/keys.env"
    chmod 600 "$DATA/keys.env"
  fi
  # The Postgres password: letters and digits only, so the URL needs no escaping
  if ! grep -q '^POSTGRES_PASSWORD=' "$DATA/keys.env"; then
    python3 -c 'import secrets; print(f"POSTGRES_PASSWORD={secrets.token_hex(24)}")' >> "$DATA/keys.env"
  fi
  set -a
  # shellcheck disable=SC1091
  . "$DATA/keys.env"
  set +a
}

install_postgres() {
  if [ -x "$PG_BIN/postgres" ] && [ -f /usr/share/postgresql/16/extension/vector.control ]; then
    return
  fi
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq ca-certificates curl gnupg lsb-release
  install -d /usr/share/postgresql-common/pgdg /etc/postgresql-common
  curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
  # The package must not create and start its own cluster on 5432; this script runs the one in $PGDATA
  echo "create_main_cluster = false" > /etc/postgresql-common/createcluster.conf
  apt-get update -qq
  apt-get install -y -qq postgresql-16 postgresql-16-pgvector
}

start_postgres() {
  install -d -o postgres -g postgres -m 700 "$PG_ROOT"
  install -d -o postgres -g postgres -m 2775 "$PG_SOCKET"
  if [ ! -f "$PGDATA/PG_VERSION" ]; then
    install -d -o postgres -g postgres -m 700 "$PGDATA"
    as_postgres "$PG_BIN/initdb" -D "$PGDATA" -U postgres --auth-local=peer --auth-host=scram-sha-256 --encoding=UTF8
  fi
  chown -R postgres:postgres "$PG_ROOT"
  chmod 700 "$PGDATA"
  # The container is new at each start, so a pid file is left from the last run and no server is running
  # postgres leaves this file to say "im running". the pod died, the file stayed on the volume, and now postgres
  # refuses to start because of itself
  rm -f "$PGDATA/postmaster.pid"
  as_postgres "$PG_BIN/pg_ctl" -D "$PGDATA" -l "$PG_ROOT/server.log" -w -t 120 \
    -o "-c listen_addresses=127.0.0.1 -p 5432 -k $PG_SOCKET" start
  if [ "$(psql_admin -c "SELECT 1 FROM pg_roles WHERE rolname = 'platform'")" != "1" ]; then
    psql_admin -c "CREATE ROLE platform LOGIN CREATEDB"
  fi
  # From stdin, so the password is not in the process list
  psql_admin -v password="$POSTGRES_PASSWORD" <<< "ALTER ROLE platform PASSWORD :'password'"
  if [ "$(psql_admin -c "SELECT 1 FROM pg_database WHERE datname = 'platform'")" != "1" ]; then
    as_postgres "$PG_BIN/createdb" -h "$PG_SOCKET" -O platform platform
  fi
  psql_admin -d platform -c "CREATE EXTENSION IF NOT EXISTS vector"
}

# One pg_dump -Fc file, then the oldest ones past PG_BACKUP_KEEP (default 14) go
# write to .tmp first and rename when its done. so a dump that died in the middle never looks like a real backup
backup_postgres() {
  local file
  mkdir -p "$BACKUPS" && chmod 700 "$BACKUPS"
  file="$BACKUPS/platform-$(date -u +%Y%m%d-%H%M%S).dump"
  if (umask 077 && as_postgres "$PG_BIN/pg_dump" -h "$PG_SOCKET" -Fc platform > "$file.tmp"); then
    mv "$file.tmp" "$file"
    echo "database backed up to $file"
  else
    rm -f "$file.tmp"
    echo "pg_dump failed" >&2
    return 1
  fi
  find "$BACKUPS" -maxdepth 1 -name 'platform-*.dump' -printf '%T@ %p\n' | sort -rn |
    tail -n +"$((${PG_BACKUP_KEEP:-14} + 1))" | cut -d' ' -f2- | xargs -r rm -f
}

# Every PG_BACKUP_HOURS (default 24)
backup_on_schedule() {
  while sleep "$((${PG_BACKUP_HOURS:-24} * 3600))"; do
    backup_postgres || true
  done
}

# The settings that follow from the address of the pod. A setting in the pod's environment wins
export_settings() {
  API_URL="${API_URL:-https://${RUNPOD_POD_ID}-8000.proxy.runpod.net}"
  WEB_URL="${WEB_URL:-https://${RUNPOD_POD_ID}-5000.proxy.runpod.net}"
  export DATABASE_URL="${DATABASE_URL:-postgresql://platform:$POSTGRES_PASSWORD@127.0.0.1:5432/platform}"
  export REDIRECT_URI="${REDIRECT_URI:-$API_URL/api/auth/callback}"
  export ACCOUNTS_BASE_URL="${ACCOUNTS_BASE_URL:-$API_URL}"
  # The MCP server has its own proxy host on the pod, so OAuth cannot use <API_URL>/mcp
  export MCP_PUBLIC_URL="${MCP_PUBLIC_URL:-https://${RUNPOD_POD_ID}-8001.proxy.runpod.net/mcp}"
  export CLIENT_URL="${CLIENT_URL:-$WEB_URL}"
  export DASHBOARD_URL="${DASHBOARD_URL:-$WEB_URL}"
  export CORS_EXTRA_ORIGINS="${CORS_EXTRA_ORIGINS:-$WEB_URL}"
  export IS_PROD=true FLASK_ENV=production FLASK_DEBUG=0 RUN_BOT_IN_API=false LOG_FORMAT=json
}

install_packages() {
  python3 -m pip install -q uv
  if [ "${RUN_BROWSER:-false}" = "true" ]; then
    uv sync --frozen --no-dev --extra browser
  else
    uv sync --frozen --no-dev
  fi
  (cd dashboard && npm ci --no-audit --no-fund && VITE_API_URL="$API_URL" npm run build)
}

# One time: copy the SQLite database of the releases before Postgres. The SQLite file stays; the marker stops a
# second copy. A failed copy stops the start, and Postgres keeps no rows of it.
copy_sqlite_once() {
  if [ ! -f "$DATA/user.db" ] || [ -f "$DATA/user.db.copied" ]; then
    return
  fi
  uv run alembic upgrade head
  if ! uv run python deploy/copy_sqlite_to_postgres.py "sqlite:///$DATA/user.db" "$DATABASE_URL"; then
    echo "The copy of $DATA/user.db to Postgres failed; see the lines above. The start stops here." >&2
    stop_postgres
    exit 1
  fi
  date -u +%FT%TZ > "$DATA/user.db.copied"
}

# First boot: create the org named by ORG_PREFIX, ORG_NAME and ORG_GUILD_ID if it does not exist yet
create_first_org() {
  if [ -z "${ORG_PREFIX:-}" ] || [ -z "${ORG_GUILD_ID:-}" ]; then
    return
  fi
  if uv run flask --app main org list | cut -f2 | grep -qx "$ORG_PREFIX"; then
    return
  fi
  uv run flask --app main org create --name "${ORG_NAME:-$ORG_PREFIX}" --prefix "$ORG_PREFIX" \
    --guild-id "$ORG_GUILD_ID" ${ORG_OFFICER_ROLE_ID:+--officer-role-id "$ORG_OFFICER_ROLE_ID"} \
    ${ORG_MODULES_OFF:+--off "$ORG_MODULES_OFF"}
}

# The shared browser, a Playwright server for pages that need JavaScript and the ASU sign-in.
# Chromium is kept on the volume. A failure does not stop the start; pages are then read without it.
start_browser() {
  export PLAYWRIGHT_BROWSERS_PATH="$DATA/ms-playwright"
  uv run playwright install --with-deps chromium || return 1
  # A new secret path on each start, so a page in the browser cannot open its own browser on the server
  local secret
  secret=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
  uv run playwright run-server --port 3000 --host 127.0.0.1 --path "/$secret" \
    --max-clients "${BROWSER_MAX_CLIENTS:-2}" &
  export BROWSER_URL="ws://127.0.0.1:3000/$secret"
}

# SearXNG, the deployment default for web search.
# The code and its virtualenv are kept on the volume. A failure does not stop the start; web search then answers 503.
start_searxng() {
  local dir="$DATA/searxng"
  if [ ! -f "$dir/.ready-$SEARXNG_COMMIT" ]; then
    rm -rf "$dir"
    git clone -q --filter=blob:none --no-checkout https://github.com/searxng/searxng.git "$dir" || return 1
    git -C "$dir" checkout -q "$SEARXNG_COMMIT" || return 1
    python3 -m venv "$dir/venv" || return 1
    "$dir/venv/bin/pip" install -q -r "$dir/requirements.txt" || return 1
    touch "$dir/.ready-$SEARXNG_COMMIT"
  fi
  if [ ! -f "$DATA/searxng.env" ]; then
    python3 -c 'import secrets; print(f"SEARXNG_SECRET={secrets.token_hex(32)}")' > "$DATA/searxng.env"
    chmod 600 "$DATA/searxng.env"
  fi
  (
    set -a
    # shellcheck disable=SC1091
    . "$DATA/searxng.env"
    set +a
    cd "$dir"
    SEARXNG_SETTINGS_PATH="$ROOT/deploy/searxng/settings.yml" SEARXNG_BIND_ADDRESS=127.0.0.1 SEARXNG_PORT=8888 \
      exec "$dir/venv/bin/python" -m searx.webapp
  ) &
  export SEARXNG_URL="http://127.0.0.1:8888"
}

start_services() {
  npx --yes serve@14 -s dashboard/dist -l 5000 &
  uv run python mcp_main.py &
  uv run python worker_main.py &
  if [ -n "${BOT_TOKEN:-}" ] && [ "${RUN_BOT:-true}" != "false" ]; then
    uv run python bot_main.py &
  fi
  uv run gunicorn --workers 1 --threads 8 --timeout 120 --bind 0.0.0.0:8000 main:app &
  API_PID=$!
}

# The pod stops when the API stops. A stop signal runs on_stop_signal first
wait_for_api() {
  local status=0
  wait "$API_PID" || status=$?
  echo "the API stopped with status $status" >&2
  stop_everything
  exit "$status"
}

on_stop_signal() {
  echo "stopping the services and Postgres"
  stop_everything
  exit 0
}

# Postgres goes last, because the services still write to it while they stop
stop_everything() {
  trap - TERM INT
  # shellcheck disable=SC2046
  kill $(jobs -p) 2>/dev/null || true
  wait || true
  stop_postgres
}

stop_postgres() {
  as_postgres "$PG_BIN/pg_ctl" -D "$PGDATA" -m fast -w stop || true
}

as_postgres() {
  runuser -u postgres -- "$@"
}

psql_admin() {
  as_postgres "$PG_BIN/psql" -h "$PG_SOCKET" -v ON_ERROR_STOP=1 -qAt "$@"
}

main
