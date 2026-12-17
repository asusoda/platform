#!/bin/bash
# SQLite to Postgres copy benchmark: seed a SQLite file at the last SQLite release, copy it with
# deploy/copy_sqlite_to_postgres.py into a fresh Postgres at the same revision, time it, and checksum every table.
#   sbatch benchmarks/slurm/migration.sbatch <name> <orgs> <members> <points-per-member> <rows> [repeats]
#SBATCH -p htc -t 2:00:00 -c 8 --mem=16G -J plat-migration -o %x.%j.out
set -euo pipefail
NAME=$1; ORGS=$2; MEMBERS=$3; PPM=$4; ROWS=$5; REPEATS=${6:-3}
OLD=a44347d^   # the parent of "Run Platform on Postgres only": the last commit that runs on SQLite
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache
source "$BENCH/repo/benchmarks/slurm/pg.sh"; pg_start; trap pg_stop EXIT
NEW=$BENCH/repo; OLDWT=$BENCH/wt-sqlite
[ -d "$OLDWT" ] || git -C "$NEW" worktree add -f --detach "$OLDWT" "$OLD"
(cd "$OLDWT" && uv sync --frozen -q); (cd "$NEW" && uv sync --frozen -q)
OUT=$BENCH/results/migration-$NAME; mkdir -p "$OUT"; W=${TMPDIR:-/tmp}/mig-$SLURM_JOB_ID; mkdir -p "$W"
{ echo "new $(git -C "$NEW" rev-parse HEAD) old $(git -C "$OLDWT" rev-parse HEAD)"; echo "node $(hostname) cpus $SLURM_CPUS_PER_TASK $(lscpu | grep 'Model name')"; echo "args orgs=$ORGS members=$MEMBERS ppm=$PPM rows=$ROWS repeats=$REPEATS"; } | tee "$OUT/env.txt"

# 1. The SQLite file at the last SQLite release, and a Postgres schema at head to read column types from
(cd "$OLDWT" && DATABASE_URL=sqlite:///$W/src.db uv run alembic upgrade head) > "$OUT/alembic-sqlite.txt" 2>&1
cd "$NEW"
uv run python -m tests.pg create "$PG_URL_BASE/types" >/dev/null
DATABASE_URL=$PG_URL_BASE/types uv run alembic upgrade head > "$OUT/alembic-pg.txt" 2>&1
uv run python benchmarks/migration/seed_sqlite.py "sqlite:///$W/src.db" "$PG_URL_BASE/types" \
  --orgs "$ORGS" --members "$MEMBERS" --points-per-member "$PPM" --rows "$ROWS" | tee "$OUT/seed.json"
ls -l "$W/src.db" | tee -a "$OUT/env.txt"

# 2. Copy into an empty Postgres at head: warm-up run first, then the timed repeats
for i in $(seq 0 "$REPEATS"); do
  T=$PG_URL_BASE/copy$i
  uv run python -m tests.pg create "$T" >/dev/null
  DATABASE_URL=$T uv run alembic upgrade head >/dev/null 2>&1
  /usr/bin/time -f "wall_s %e maxrss_kb %M" -o "$OUT/time-$i.txt" \
    uv run python deploy/copy_sqlite_to_postgres.py "sqlite:///$W/src.db" "$T" > "$OUT/copy-$i.txt" 2>&1
  echo "copy exit $? run $i: $(cat "$OUT/time-$i.txt")"
  uv run python benchmarks/migration/checksum.py "sqlite:///$W/src.db" "$T" > "$OUT/checksum-$i.json" || true
  python3 -c "import json,sys; d=json.load(open('$OUT/checksum-$i.json')); print('checksum', d['tables'], 'tables', d['rows_compared'], 'rows, all_match', d['all_match'], d['tables_differ'][:5])"
  uv run python -m tests.pg drop "$T" >/dev/null
done
# 3. Negative control: change one value in the copy; the checksum must name that table
if [ "${NEGATIVE_CONTROL:-0}" = 1 ]; then
  T=$PG_URL_BASE/neg
  for sql in "UPDATE points SET points = points + 1 WHERE id = (SELECT min(id) FROM points)" \
             "UPDATE users SET created_at = created_at + interval '1 microsecond' WHERE id = (SELECT min(id) FROM users)" \
             "UPDATE organizations SET name = name || 'x' WHERE id = (SELECT min(id) FROM organizations)" \
             "DELETE FROM order_items WHERE id = (SELECT max(id) FROM order_items)"; do
    # each change on a fresh copy, so each result shows what that one change alone is caught by
    uv run python -m tests.pg create "$T" >/dev/null
    DATABASE_URL=$T uv run alembic upgrade head >/dev/null 2>&1
    uv run python deploy/copy_sqlite_to_postgres.py "sqlite:///$W/src.db" "$T" > /dev/null
    pg psql -h 127.0.0.1 -p "$PGPORT" -U platform -d neg -qc "$sql"
    uv run python benchmarks/migration/checksum.py "sqlite:///$W/src.db" "$T" > "$OUT/negative.json" || true
    echo "after: $sql -> $(python3 -c "import json; d=json.load(open('$OUT/negative.json')); print('all_match', d['all_match'], [t['table'] for t in d['tables_differ']])")" | tee -a "$OUT/negative.txt"
    uv run python deploy/copy_sqlite_to_postgres.py --verify-only "sqlite:///$W/src.db" "$T" > "$OUT/negative-verify.txt" 2>&1 && rc=0 || rc=$?; echo "   copy script --verify-only exit $rc" | tee -a "$OUT/negative.txt"
  done
fi
rm -rf "$W"
