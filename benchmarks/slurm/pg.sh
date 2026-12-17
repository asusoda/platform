# Source this file in a Slurm job: it starts a throwaway Postgres 16 + pgvector (the CI image) in Apptainer.
#   BENCH=${BENCH:-/scratch/$USER/bench-platform}; source benchmarks/slurm/pg.sh; pg_start; ...; pg_stop
# Postgres listens on 127.0.0.1:$PGPORT only, with trust auth, and keeps its data under $SLURM_TMPDIR or $BENCH/pg.
: "${BENCH:?set BENCH to the bench folder that holds pgvector16.sif}"
PG_SIF="$BENCH/pgvector16.sif"
PG_ROOT="${PG_ROOT:-${TMPDIR:-/tmp}/pg-$SLURM_JOB_ID}"
PGPORT="${PGPORT:-$((20000 + SLURM_JOB_ID % 20000))}"
export PGPORT
PG_URL_BASE="postgresql://platform@127.0.0.1:$PGPORT"

pg() { apptainer exec -B "$PG_ROOT" "$PG_SIF" "$@"; }

pg_start() {
  rm -rf "$PG_ROOT" && mkdir -p "$PG_ROOT/sock"
  pg initdb -D "$PG_ROOT/data" -U platform --auth=trust >/dev/null
  # postgres runs in the foreground of its own apptainer exec: pg_ctl's daemon would lose the image mount
  pg postgres -D "$PG_ROOT/data" -p "$PGPORT" -k "$PG_ROOT/sock" -c listen_addresses=127.0.0.1 \
    -c max_connections=200 ${PG_EXTRA_OPTS:-} > "$PG_ROOT/log" 2>&1 &
  PG_PID=$!
  until pg pg_isready -q -h 127.0.0.1 -p "$PGPORT"; do sleep 1; done
  pg createdb -h 127.0.0.1 -p "$PGPORT" -U platform platform
  pg psql -h 127.0.0.1 -p "$PGPORT" -U platform -d platform -Atc "select version()"
}

pg_stop() {
  pg pg_ctl -D "$PG_ROOT/data" -m fast -w -t 30 stop >/dev/null 2>&1 || kill -INT "$PG_PID" 2>/dev/null || true
  timeout 30 tail --pid="$PG_PID" -f /dev/null 2>/dev/null || kill -KILL "$PG_PID" 2>/dev/null || true
  rm -rf "$PG_ROOT"
}
