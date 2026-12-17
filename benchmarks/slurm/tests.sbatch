#!/bin/bash
# The Python test suite with coverage at one commit, on a Slurm compute node.
#   sbatch benchmarks/slurm/tests.sbatch <commit> [repeats]
#SBATCH -p htc -t 2:00:00 -c 8 --mem=16G -J plat-tests -o %x.%j.out
set -euo pipefail
COMMIT=${1:-HEAD}; REPEATS=${2:-1}
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache
export PG_EXTRA_OPTS="-c timezone=UTC"  # CI runs Postgres in UTC
source "$BENCH/repo/benchmarks/slurm/pg.sh"; pg_start; trap pg_stop EXIT
WT=$BENCH/wt-$(git -C "$BENCH/repo" rev-parse --short "$COMMIT")
[ -d "$WT" ] || git -C "$BENCH/repo" worktree add -f --detach "$WT" "$COMMIT"
cd "$WT"; uv sync --frozen -q
OUT=$BENCH/results/tests-$(git rev-parse --short HEAD); mkdir -p "$OUT"
echo "commit $(git rev-parse HEAD) node $(hostname) cpus $SLURM_CPUS_PER_TASK $(lscpu | grep 'Model name')" | tee "$OUT/env.txt"
export TEST_DATABASE_URL=$PG_URL_BASE/platform_test
uv run python -m tests.pg create "$TEST_DATABASE_URL" >/dev/null
uv run pytest --collect-only -q 2>&1 | tail -3 | tee "$OUT/collect.txt"
uv run pytest -q -p no:cacheprovider 2>&1 | tail -2 > "$OUT/warmup.txt" || true
# Before the coverage gate (08cb793) pytest-cov was not a dependency: add the same version as main, same settings
if grep -q '^name = "pytest-cov"' uv.lock; then PYTEST=(uv run pytest --cov)
else PYTEST=(uv run --with pytest-cov==7.1.0 pytest --cov=core --cov=hosting --cov=modules --cov-branch); fi
for i in $(seq 1 "$REPEATS"); do
  /usr/bin/time -f "wall_s %e" -o "$OUT/time-$i.txt" "${PYTEST[@]}" -q -p no:cacheprovider --cov-report=term:skip-covered > "$OUT/pytest-$i.txt" 2>&1 || true
  tail -2 "$OUT/pytest-$i.txt"; cat "$OUT/time-$i.txt"
done
