#!/bin/bash
# The static checks of make ci (ruff, ruff format, ty, import-linter, vulture) on this checkout.
#SBATCH -p htc -t 0:20:00 -c 4 --mem=8G -J plat-lint -o %x.%j.out
BENCH=${BENCH:-/scratch/$USER/bench-platform}; export UV_CACHE_DIR=$BENCH/.uvcache; cd "$BENCH/repo"
for c in "ruff check ." "ruff format --check ." "ty check ." "lint-imports --no-cache" "vulture"; do
  uv run $c > /tmp/lint-$SLURM_JOB_ID.txt 2>&1; rc=$?; echo "== $c -> exit $rc"; tail -25 /tmp/lint-$SLURM_JOB_ID.txt
done
