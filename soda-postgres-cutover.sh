#!/usr/bin/env bash
# Moves the SoDA VPS from SQLite (data/user.db) to Postgres and deploys the Postgres-only commit (#610).
# Follows docs/operations.md "Move a SQLite server to Postgres".
#
# Run as root on the VPS:
#   bash soda-postgres-cutover.sh --check   # preflight only, changes nothing
#   bash soda-postgres-cutover.sh           # the cutover
#
# Downtime starts at step 4 (writers stop) and ends when make deploy finishes. Expect 10 to 20 minutes,
# most of it the image build. If a step before the deploy fails, the script puts .env, the checkout and
# the old containers back. If the deploy itself fails, it prints the manual steps.
set -euo pipefail
# Names the failing line, so a failure is never silent
trap 'echo "[ERR] line $LINENO exited $?: $BASH_COMMAND" >&2' ERR
# systemd-run and the runner start without HOME; uv and git need it
export HOME="${HOME:-/root}"

APP_DIR=${APP_DIR:-/var/www/soda-internal-api}
TARGET_BRANCH=claude/project-thread-6y9tg9-postgres454
TARGET_SHA=f8ff3a884a10952a0269d39a6ebf633a5197cc22
EXPECTED_REVISION=a99eddf1ca19
WRITERS=(soda-internal-api soda-bot soda-worker soda-mcp)
# Data of features that #114 removed. No code reads it; it stays in data/user.db and the backups only.
LEAVE=(--leave marketing_config --leave marketing_events --leave marketing_logs --leave summarizer_config
  --leave summary_logs --leave ocp_officers --leave ocp_officer_points --leave organizations.ocp_sync_enabled)
STAMP=$(date -u +%Y%m%d-%H%M%S)
BACKUP_DIR=/root/soda-backups/$STAMP-pre-postgres
CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

log() { printf '\n[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { printf '\n[FAIL] %s\n' "$*" >&2; exit 1; }

cd "$APP_DIR"

# --- 0. Preflight -----------------------------------------------------------------------------------
log "0. Preflight"
for tool in git podman podman-compose uv openssl; do command -v "$tool" >/dev/null || die "$tool is not on PATH"; done
[ -f data/user.db ] || die "data/user.db not found in $APP_DIR"
[ -f .env ] || die ".env not found in $APP_DIR"
if grep -qE '^DATABASE_URL=postgres' .env; then die ".env already has a Postgres DATABASE_URL. Was the cutover already done?"; fi

OLD_SHA=$(git rev-parse HEAD)
echo "Current checkout: $OLD_SHA"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "The checkout has local changes to tracked files. Look at git status first."

SQLITE_REVISION=$(uv run --no-project python -c 'import sqlite3; print(sqlite3.connect("file:data/user.db?mode=ro", uri=True).execute("select version_num from alembic_version").fetchone()[0])')
echo "data/user.db revision: $SQLITE_REVISION"
[ "$SQLITE_REVISION" = "$EXPECTED_REVISION" ] || die "data/user.db is at $SQLITE_REVISION, expected $EXPECTED_REVISION. Deploy current main first."

git fetch -q origin "$TARGET_BRANCH"
git cat-file -e "$TARGET_SHA^{commit}" || die "Commit $TARGET_SHA not found after fetching $TARGET_BRANCH"
echo "Target commit: $TARGET_SHA"
echo "$(uv --version)"

# Dry run of the migrations at the target commit in a separate worktree, against a closed port. A good run
# imports everything, reads .env and stops at "Connection refused". Any other failure is the real error.
CHECK_TREE="$APP_DIR/.deploy/cutover-check"
mkdir -p "$APP_DIR/.deploy"
git worktree remove --force "$CHECK_TREE" >/dev/null 2>&1 || rm -rf "$CHECK_TREE"
git worktree prune
git worktree add -q --detach "$CHECK_TREE" "$TARGET_SHA"
DRY_LOG=$(cd "$CHECK_TREE" && DATABASE_URL=postgresql://check:check@127.0.0.1:1/check uv run --frozen alembic upgrade head 2>&1) || true
git worktree remove --force "$CHECK_TREE"
if ! grep -q 'Connection refused' <<<"$DRY_LOG"; then
  echo "$DRY_LOG" | tail -60 >&2
  die "The migration dry run at $TARGET_SHA failed before it tried to connect. Output above."
fi
echo "Migration dry run at the target commit: OK (imports, .env and env.py load)"

if podman volume ls --format '{{.Name}}' | grep -q 'postgres-data$'; then
  echo "NOTE: a postgres-data volume already exists. Step 2 dumps and empties any tables in it."
fi
if [ "$(podman inspect -f '{{.State.Running}}' soda-postgres 2>/dev/null)" = "true" ]; then
  PG_TABLES=$(podman exec soda-postgres psql -tA -U platform -d platform -c "select count(*) from pg_tables where schemaname = 'public'" 2>/dev/null | tr -d '[:space:]') || true
  PG_REV=$(podman exec soda-postgres psql -tA -U platform -d platform -c "select version_num from alembic_version" 2>/dev/null | tr -d '[:space:]') || true
  echo "Postgres now: ${PG_TABLES:-?} tables, revision ${PG_REV:-none}"
fi
for c in "${WRITERS[@]}"; do
  podman inspect "$c" >/dev/null 2>&1 && echo "Writer present: $c ($(podman inspect -f '{{.State.Status}}' "$c"))"
done
df -h "$APP_DIR" | tail -1

if [ "$CHECK_ONLY" = 1 ]; then log "Preflight passed. Nothing was changed."; exit 0; fi

# --- Rollback for steps 1-6 -------------------------------------------------------------------------
STOPPED=()
ENV_CHANGED=0
CHECKED_OUT=0
ARMED=1
restore() {
  local code=$?
  [ "$ARMED" = 1 ] && [ "$code" -ne 0 ] || exit "$code"
  ARMED=0
  printf '\n[ROLLBACK] Step failed (exit %s). Putting the SQLite setup back.\n' "$code" >&2
  if [ "$ENV_CHANGED" = 1 ]; then cat "$BACKUP_DIR/.env" > .env && echo "[ROLLBACK] .env restored"; fi
  if [ "$CHECKED_OUT" = 1 ]; then git checkout -q --detach --force "$OLD_SHA" && echo "[ROLLBACK] checkout back at $OLD_SHA"; fi
  # podman start fails on a container stuck in a bad state; then recreate the services from the old checkout
  local failed=0
  for c in "${STOPPED[@]}"; do
    if podman start "$c" >/dev/null 2>&1; then echo "[ROLLBACK] started $c"; else failed=1; fi
  done
  if [ "$failed" = 1 ]; then
    echo "[ROLLBACK] podman start failed; recreating api, bot, dashboard and mcp with compose"
    podman rm -f --depend soda-internal-api >/dev/null 2>&1 || true
    podman-compose -f docker-compose.yml up -d api bot dashboard mcp >/dev/null 2>&1 || echo "[ROLLBACK] compose up failed. Run: cd $APP_DIR && podman-compose -f docker-compose.yml up -d api bot dashboard mcp" >&2
    podman ps --format '{{.Names}} {{.Status}}' | grep -E 'soda-(internal-api|bot|mcp|dashboard) ' || true
  fi
  echo "[ROLLBACK] Done. data/user.db was not changed. The postgres container may still run; it is harmless." >&2
  exit "$code"
}
trap restore EXIT
trap 'exit 130' INT TERM

# --- 1. Back up -------------------------------------------------------------------------------------
log "1. Back up .env, the JWT keys and the deploy records to $BACKUP_DIR"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
cp -a .env "$BACKUP_DIR/.env"
cp -a data/jwt_*.pem "$BACKUP_DIR/" 2>/dev/null || echo "No data/jwt_*.pem files"
[ -d .deploy ] && cp -a .deploy "$BACKUP_DIR/deploy-records"

# --- 2. Check out the target commit and start Postgres ---------------------------------------------
log "2. Check out $TARGET_SHA and start Postgres"
git checkout -q --detach --force "$TARGET_SHA"
CHECKED_OUT=1

if grep -qE '^POSTGRES_PASSWORD=[A-Za-z0-9]+$' .env; then
  PG_PASSWORD=$(grep -E '^POSTGRES_PASSWORD=' .env | tail -1 | cut -d= -f2-)
  echo "Using the POSTGRES_PASSWORD already in .env"
else
  PG_PASSWORD=$(openssl rand -hex 24)
fi
export POSTGRES_PASSWORD="$PG_PASSWORD"
DB_URL="postgresql://platform:$PG_PASSWORD@127.0.0.1:5432/platform"

# A soda-postgres container left by an earlier try can be stuck or hold another password. Its data is in
# the postgres-data volume, which stays, so remove the container and let compose make a new one.
if podman container exists soda-postgres; then
  echo "Removing the soda-postgres container of an earlier try (the volume stays)"
  podman rm -f -t 10 soda-postgres >/dev/null 2>&1 || { podman container cleanup soda-postgres >/dev/null 2>&1 || true; podman rm -f -t 0 soda-postgres >/dev/null; }
  ! podman container exists soda-postgres || die "Could not remove the old soda-postgres container. Run: podman rm -f soda-postgres"
fi
podman-compose -f docker-compose.yml up -d --no-deps postgres
for _ in $(seq 1 45); do podman exec soda-postgres pg_isready -q -U platform -d platform && break; sleep 2; done
podman exec soda-postgres pg_isready -q -U platform -d platform || die "Postgres is not ready after 90 seconds"
echo "Postgres is ready"
# A volume from an earlier run keeps its first password; set the one this run uses over the local socket
podman exec soda-postgres psql -q -U platform -d platform -c "ALTER USER platform PASSWORD '$PG_PASSWORD'"
echo "Postgres password set"
# Tables left by an earlier test make the copy refuse to run (exit 2). Keep a dump, then empty the schema.
PG_TABLES=$(podman exec soda-postgres psql -tA -U platform -d platform -c "select count(*) from pg_tables where schemaname = 'public'" | tr -d '[:space:]')
if [ "$PG_TABLES" != 0 ]; then
  echo "Postgres holds $PG_TABLES tables from an earlier test. Dumping them to $BACKUP_DIR/postgres-before.sql.gz"
  podman exec soda-postgres pg_dump -U platform -d platform | gzip > "$BACKUP_DIR/postgres-before.sql.gz"
  ls -l "$BACKUP_DIR/postgres-before.sql.gz"
  podman exec soda-postgres psql -q -U platform -d platform -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION IF NOT EXISTS vector'
  echo "Postgres schema emptied"
fi

# --- 3. Stop the writers ----------------------------------------------------------------------------
log "3. Stop the writers (downtime starts)"
for c in "${WRITERS[@]}"; do
  if [ "$(podman inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = "true" ]; then
    podman stop "$c" >/dev/null
    STOPPED+=("$c")
    echo "stopped $c"
  fi
done

# --- 4. Consistent SQLite copy ----------------------------------------------------------------------
log "4. Copy data/user.db with the SQLite backup API"
uv run --no-project python -c 'import sqlite3, sys; s = sqlite3.connect("data/user.db"); d = sqlite3.connect(sys.argv[1]); s.backup(d); d.close(); s.close()' "$BACKUP_DIR/user.db"
cp -a "$BACKUP_DIR/user.db" "data/backups/user-$STAMP-pre-postgres.db" 2>/dev/null || true
ls -l "$BACKUP_DIR/user.db"

# --- 5. Write .env and make the schema --------------------------------------------------------------
log "5. Write POSTGRES_PASSWORD and DATABASE_URL to .env, then alembic upgrade head"
ENV_CHANGED=1
# Rewrite in place (cat >) so the owner and mode of .env stay as they are.
grep -vE '^(POSTGRES_PASSWORD|DATABASE_URL)=' "$BACKUP_DIR/.env" > "$BACKUP_DIR/.env.new" || true
printf 'POSTGRES_PASSWORD=%s\nDATABASE_URL=%s\n' "$PG_PASSWORD" "$DB_URL" >> "$BACKUP_DIR/.env.new"
cat "$BACKUP_DIR/.env.new" > .env
rm -f "$BACKUP_DIR/.env.new"

export DATABASE_URL="$DB_URL"
echo "Running alembic upgrade head"
if uv run --frozen alembic upgrade head > "$BACKUP_DIR/alembic.log" 2>&1; then ALEMBIC_EXIT=0; else ALEMBIC_EXIT=$?; fi
tail -40 "$BACKUP_DIR/alembic.log"
if [ "$ALEMBIC_EXIT" -ne 0 ]; then
  [ -s "$BACKUP_DIR/alembic.log" ] || echo "alembic wrote no output" >&2
  die "alembic upgrade head exited $ALEMBIC_EXIT. Full output: $BACKUP_DIR/alembic.log"
fi
PG_REVISION=$(podman exec soda-postgres psql -tA -U platform -d platform -c "select version_num from alembic_version" | tr -d '[:space:]')
echo "Postgres revision: $PG_REVISION"
[ "$PG_REVISION" = "$SQLITE_REVISION" ] || die "Postgres is at '$PG_REVISION', SQLite at $SQLITE_REVISION"

# --- 6. Copy the data -------------------------------------------------------------------------------
log "6. Copy SQLite into Postgres and verify"
if uv run --frozen python deploy/copy_sqlite_to_postgres.py "${LEAVE[@]}" sqlite:///./data/user.db "$DB_URL" > "$BACKUP_DIR/copy.log" 2>&1; then COPY_EXIT=0; else COPY_EXIT=$?; fi
grep -v '^ok ' "$BACKUP_DIR/copy.log" | tail -60 || true
if [ "$COPY_EXIT" -ne 0 ]; then
  echo "Full output: $BACKUP_DIR/copy.log" >&2
  [ "$COPY_EXIT" = 3 ] && echo "Exit 3: orphan rows. The DELETE statements are above. Run them on data/user.db, empty the Postgres schema (docs/operations.md step 7) and run this script again." >&2
  die "copy_sqlite_to_postgres.py exited $COPY_EXIT"
fi

# --- 7. Deploy --------------------------------------------------------------------------------------
ARMED=0
log "7. make deploy DEPLOY_SHA=$TARGET_SHA (builds or pulls images, migrates, recreates the services)"
if ! make deploy DEPLOY_SHA="$TARGET_SHA"; then
  cat >&2 <<EOF

[FAIL] make deploy failed. The data is in Postgres and data/user.db is unchanged.
To go back to SQLite by hand:
  cd $APP_DIR
  cat $BACKUP_DIR/.env > .env
  git checkout --detach --force $OLD_SHA
  make deploy DEPLOY_SHA=$OLD_SHA
Writes made on Postgres since step 6 would be lost. Backups: $BACKUP_DIR
EOF
  exit 1
fi

# --- 8. Check ---------------------------------------------------------------------------------------
log "8. config check and make health"
podman exec soda-internal-api flask --app main config check
make health
uv run --frozen python deploy/copy_sqlite_to_postgres.py --verify-only "${LEAVE[@]}" sqlite:///./data/user.db "$DB_URL" > "$BACKUP_DIR/verify.log" 2>&1 || echo "WARNING: verify-only reports a difference. Writes since the deploy can cause this."
grep -v '^ok ' "$BACKUP_DIR/verify.log" | tail -20 || true

log "Done. Platform runs on Postgres at $TARGET_SHA."
echo "Backups: $BACKUP_DIR (user.db, .env, JWT keys). Keep data/user.db for one week."
echo "Next: tell the thread it is done, so #610 can merge."
