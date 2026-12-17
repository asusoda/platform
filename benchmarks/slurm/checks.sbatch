#!/bin/bash
# The agent tool-list size and the surface count, on a Slurm compute node with a throwaway Postgres.
#   sbatch benchmarks/slurm/checks.sbatch
#SBATCH -p htc -t 1:00:00 -c 4 --mem=8G -J plat-checks -o %x.%j.out
set -uo pipefail
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache; REPO=$BENCH/repo
source "$REPO/benchmarks/slurm/pg.sh"; pg_start; trap pg_stop EXIT
cd "$REPO"; uv sync --frozen -q
OUT=$BENCH/results/checks-$SLURM_JOB_ID; mkdir -p "$OUT"
echo "commit $(git rev-parse HEAD) node $(hostname)" | tee "$OUT/env.txt"
export TEST_DATABASE_URL=$PG_URL_BASE/platform_test
uv run python -m tests.pg create "$TEST_DATABASE_URL" >/dev/null
PYTHONPATH=$REPO LISTING_OUT=$OUT/tool_listing.json uv run pytest -p tests.conftest -p tests.contract.conftest \
  benchmarks/agents/test_tool_listing.py -q -s -p no:cacheprovider 2>&1 | grep -E "LISTING|passed|failed" | tee "$OUT/listing-pytest.txt"
uv run python -m tests.pg create "$PG_URL_BASE/surface" >/dev/null
DATABASE_URL=$PG_URL_BASE/surface uv run alembic upgrade head >/dev/null 2>&1
(mkdir -p /tmp/surf-$SLURM_JOB_ID && cd /tmp/surf-$SLURM_JOB_ID && DATABASE_URL=$PG_URL_BASE/surface RUN_BOT_IN_API=false \
  PYTHONPATH=$REPO uv run --project "$REPO" python "$REPO/benchmarks/surface.py") > "$OUT/surface.json" 2> "$OUT/surface.err"
python3 -c "import json; d=json.load(open('$OUT/surface.json')); print({k:v for k,v in d.items() if k not in ('detail','tools_by_group')})"
