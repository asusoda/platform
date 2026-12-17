#!/bin/bash
# Mixed read/write load against several builds of the API on one node, interleaved so each repeat sees the
# same database and node state. Each variant is name=checkout[:ENV=value...]; the checkout is a folder under
# the bench folder with its own .venv. Records req/s, latency and cache misses per request.
#   VARIANTS="before=wt-old after=wt-new" sbatch benchmarks/slurm/cachediag.sbatch [repeats] [duration_s]
#SBATCH -p htc -t 3:00:00 -c 16 --mem=24G -J plat-cachediag -o %x.%j.out
set -euo pipefail
REPEATS=${1:-3}; DURATION=${2:-15}; WARMUP=5
LEVELS=${LEVELS:-"1 8 32"}; SCENARIO=${SCENARIO:-mixed_90_10}
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache; REPO=$BENCH/repo
export PG_EXTRA_OPTS="-c timezone=UTC"
source "$REPO/benchmarks/slurm/pg.sh"; pg_start
OUT=$BENCH/results/cachediag-$SLURM_JOB_ID; mkdir -p "$OUT"
export DATABASE_URL=$PG_URL_BASE/platform IS_PROD=true RUN_BOT_IN_API=false JOBS_PERIODIC=false
FIRST=${VARIANTS%% *}; FIRST=${FIRST#*=}; FIRST=${FIRST%%:*}
for v in $VARIANTS; do d=${v#*=}; d=${d%%:*}; rm -rf "$BENCH/$d/benchmarks"; cp -r "$REPO/benchmarks" "$BENCH/$d/";
  (cd "$BENCH/$d" && uv sync --frozen -q && echo "$v $(git rev-parse --short HEAD 2>/dev/null)") | tee -a "$OUT/env.txt"; done
echo "node $(hostname) cpus $SLURM_CPUS_PER_TASK $(lscpu | grep 'Model name') repeats=$REPEATS duration=$DURATION levels=$LEVELS" | tee -a "$OUT/env.txt"
(cd "$BENCH/$FIRST" && uv run alembic upgrade head > "$OUT/alembic.txt" 2>&1 &&
  PYTHONPATH=. uv run python benchmarks/load/seed_pg.py --orgs 5 --members 1000 --points-per-member 10 | tee "$OUT/seed.json")
PORT=$((PGPORT + 1)); BASE=http://127.0.0.1:$PORT; W=${TMPDIR:-/tmp}/api-$SLURM_JOB_ID; SERVER_PID=
stop_api() { pkill -f "gunicorn.*$PORT" || true; wait "$SERVER_PID" 2>/dev/null || true; }
trap 'stop_api; pg_stop' EXIT
for r in $(seq 1 "$REPEATS"); do for c in $LEVELS; do for v in $VARIANTS; do
  name=${v%%=*}; rest=${v#*=}; d=${rest%%:*}; envs=$(echo "${rest#"$d"}" | tr ':' ' '); CODE=$BENCH/$d
  rm -rf "$W"; mkdir -p "$W"
  (cd "$W" && env PYTHONPATH="$CODE" $envs "$CODE/.venv/bin/gunicorn" --workers 1 --threads 8 --timeout 120 \
     --bind 127.0.0.1:$PORT benchmarks.load.app:app > "$OUT/gunicorn-$name.log" 2>&1) &
  SERVER_PID=$!
  until curl -s -o /dev/null "$BASE/api/public/org0/leaderboard"; do sleep 1; done
  (cd "$W" && PYTHONPATH="$CODE" "$CODE/.venv/bin/python" "$CODE/benchmarks/load/mix.py" "$SCENARIO" "$BASE") > "$W/mix.json"
  "$CODE/.venv/bin/python" "$CODE/benchmarks/load/drive.py" --mix "$W/mix.json" --concurrency "$c" \
      --duration "$WARMUP" --warmup 0 --procs 4 --label warmup > /dev/null
  m0=$(curl -s "$BASE/__bench/misses" | python3 -c 'import json,sys; print(json.load(sys.stdin)["misses"])')
  line=$("$CODE/.venv/bin/python" "$CODE/benchmarks/load/drive.py" --mix "$W/mix.json" --concurrency "$c" \
      --duration "$DURATION" --warmup 0 --procs 4 --label "$name/$SCENARIO/r$r")
  m1=$(curl -s "$BASE/__bench/misses" | python3 -c 'import json,sys; print(json.load(sys.stdin)["misses"])')
  echo "$line" | python3 -c "import json,sys; d=json.load(sys.stdin); d['cache_misses']=$m1-$m0; print(json.dumps(d))" | tee -a "$OUT/results.jsonl"
  stop_api
done; done; done
rm -rf "$W"
