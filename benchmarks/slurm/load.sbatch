#!/bin/bash
# API load test on a Slurm compute node: Postgres 16 + pgvector, the API under gunicorn with the production settings
# (1 worker, 8 threads), seeded orgs, and a closed-loop client at several concurrency levels.
#   sbatch benchmarks/slurm/load.sbatch [repeats] [duration_s]
#SBATCH -p htc -t 3:30:00 -c 16 --mem=24G -J plat-load -o %x.%j.out
set -euo pipefail
REPEATS=${1:-3}; DURATION=${2:-15}; WARMUP=${WARMUP:-5}
THINK=${THINK:-}  # "MIN MAX": each client waits MIN to MAX seconds between requests, like a person browsing
LEVELS=${LEVELS:-"1 2 4 8 16 32 64 128"}
SCENARIOS=${SCENARIOS:-"public_leaderboard officer_users assign_points mixed_90_10"}
NOCACHE_LEVELS=${NOCACHE_LEVELS-"1 8 32 128"}  # set it empty to skip the nocache and workers4 runs
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache; REPO=$BENCH/repo
source "$REPO/benchmarks/slurm/pg.sh"; pg_start
cd "$REPO"; uv sync --frozen -q
OUT=$BENCH/results/load-$SLURM_JOB_ID; mkdir -p "$OUT"; W=${TMPDIR:-/tmp}/api-$SLURM_JOB_ID; mkdir -p "$W"
export DATABASE_URL=$PG_URL_BASE/platform IS_PROD=true RUN_BOT_IN_API=false JOBS_PERIODIC=false PYTHONPATH=$REPO
{ echo "commit $(git rev-parse HEAD) node $(hostname) cpus $SLURM_CPUS_PER_TASK $(lscpu | grep 'Model name')";
  echo "repeats=$REPEATS duration=$DURATION warmup=$WARMUP levels=$LEVELS think=${THINK:-none}"; } | tee "$OUT/env.txt"
uv run alembic upgrade head > "$OUT/alembic.txt" 2>&1
uv run python benchmarks/load/seed_pg.py --orgs 5 --members 1000 --points-per-member 10 | tee "$OUT/seed.json"
PORT=$((PGPORT + 1)); BASE=http://127.0.0.1:$PORT
SERVER_PID=
start_api() {  # workers env...
  local workers=$1; shift
  (cd "$W" && env "$@" "$REPO/.venv/bin/gunicorn" --workers "$workers" --threads 8 --timeout 120 \
     --bind 127.0.0.1:$PORT benchmarks.load.app:app > "$OUT/gunicorn.log" 2>&1) &
  SERVER_PID=$!
  until curl -s -o /dev/null "$BASE/api/public/org0/leaderboard"; do sleep 1; done
}
stop_api() { pkill -f "gunicorn.*$PORT" || true; wait "$SERVER_PID" 2>/dev/null || true; }
trap 'stop_api; pg_stop' EXIT
run() {  # variant scenario levels
  local variant=$1 scenario=$2 levels=$3
  for c in $levels; do for r in $(seq 1 "$REPEATS"); do
    (cd "$W" && "$REPO/.venv/bin/python" "$REPO/benchmarks/load/mix.py" "$scenario" "$BASE") > "$W/mix.json"
    "$REPO/.venv/bin/python" "$REPO/benchmarks/load/drive.py" --mix "$W/mix.json" --concurrency "$c" \
      --duration "$DURATION" --warmup "$WARMUP" --procs 4 ${THINK:+--think $THINK} --label "$variant/$scenario/r$r" | tee -a "$OUT/results.jsonl"
  done; done
}
start_api 1 BENCH_NO_RESPONSE_CACHE=0
for s in $SCENARIOS; do run cache "$s" "$LEVELS"; done
stop_api
start_api 1 BENCH_NO_RESPONSE_CACHE=1
for s in public_leaderboard officer_users mixed_90_10; do run nocache "$s" "$NOCACHE_LEVELS"; done
stop_api
# Not the production setting: 4 workers. Production runs 1 because the one-time sign-in codes live in memory.
start_api 4 BENCH_NO_RESPONSE_CACHE=0
for s in officer_users mixed_90_10; do run workers4 "$s" "$NOCACHE_LEVELS"; done
stop_api
uv run python - <<PY | tee "$OUT/rows-after.json"
import sqlalchemy as sa, json
e = sa.create_engine("$DATABASE_URL")
with e.connect() as c:
    print(json.dumps({t: c.execute(sa.text(f"select count(*) from {t}")).scalar() for t in ["points", "audit_log", "users"]}))
PY
rm -rf "$W"
