# Benchmarks

Measurements of Platform: API latency and throughput, the SQLite to Postgres copy, and the size of the agent
surface. The numbers, and how each one was made, are in [RESULTS.md](./RESULTS.md). The raw output is in
[`results/`](./results/), and [Performance](../docs/performance.md) shows the charts.

These are benchmarks, not project tests: `make ci` and CI do not run them. Everything timed runs on a Slurm compute
node with synthetic data, never against a live deployment. Each job starts its own throwaway Postgres 16 with
pgvector (the CI image) in Apptainer, with no root.

## Layout

| Path | Does |
| --- | --- |
| `slurm/pg.sh` | Starts and stops the throwaway Postgres in a Slurm job. `PG_EXTRA_OPTS` adds server settings. |
| `slurm/load.sbatch` | Seeds 5 orgs, runs the API under gunicorn (1 worker, 8 threads, as in production) and drives it |
| `slurm/cachediag.sbatch` | Drives two or more checkouts in turn on one node and counts response-cache misses per request |
| `load/seed_pg.py` | 5 orgs x 1000 members x 10 point entries, 20 products each |
| `load/app.py` | The real app with a stand-in for Discord's officer lookup. `BENCH_NO_RESPONSE_CACHE=1` turns off the response cache. `GET /__bench/misses` gives the cache misses so far. |
| `load/mix.py`, `load/drive.py` | The request mix of a scenario, and a closed-loop client (aiohttp, 4 processes) that reports p50, p95 and p99. `--think MIN MAX` makes each client wait like a person browsing. |
| `load/summarize.py` | Median and spread of the repeats of a load run, as a table |
| `slurm/migration.sbatch` | Seeds SQLite at the last SQLite commit, copies it with `deploy/copy_sqlite_to_postgres.py`, times it, checksums it |
| `migration/seed_sqlite.py` | Fills all 51 tables with rows that Postgres accepts. Foreign keys point at real rows. |
| `migration/checksum.py` | A SHA-256 of every row of every table on both sides, independent of the copy script |
| `agents/test_tool_listing.py` | Size of the tool list an agent sees first, against every tool listed flat |
| `surface.py` | Counts modules, routes, tools and scopes, and which officer write actions a tool can also do |
| `slurm/checks.sbatch` | Runs `surface.py` and `agents/test_tool_listing.py` |
| `slurm/tests.sbatch` | The Python test suite with coverage at one commit, with Postgres in UTC as in CI |
| `slurm/lint.sbatch` | The static checks of `make ci`: ruff, ruff format, ty, import-linter, vulture |
| `charts.py` | Draws the charts in `site/public/benchmarks/` from `results/`, light and dark |
| `results/` | The raw output that RESULTS.md and the charts use |

## Run

Set `BENCH` to a work folder on the cluster (default `/scratch/$USER/bench-platform`). Put this repo at
`$BENCH/repo` and pull the Postgres image once:

```bash
cd "$BENCH"
apptainer pull pgvector16.sif docker://mirror.gcr.io/pgvector/pgvector:pg16
(cd repo && uv sync --frozen)
mkdir -p logs && cd logs
sbatch ../repo/benchmarks/slurm/load.sbatch 3 15                         # repeats, seconds per run
sbatch ../repo/benchmarks/slurm/migration.sbatch x10 10 1000 10 2000 3   # name orgs members points/member rows repeats
NEGATIVE_CONTROL=1 sbatch --export=ALL ../repo/benchmarks/slurm/migration.sbatch negative 2 1000 3 200 0
sbatch ../repo/benchmarks/slurm/checks.sbatch                            # tool-list size and surface count
sbatch ../repo/benchmarks/slurm/tests.sbatch HEAD 3                      # commit, repeats
VARIANTS="before=wt-old after=wt-new" SCENARIO=mixed_90_10 LEVELS="1 8 32" \
  sbatch --export=ALL ../repo/benchmarks/slurm/cachediag.sbatch 3 15     # checkouts under $BENCH; repeats, seconds
```

Results go to `$BENCH/results/`. `python3 repo/benchmarks/load/summarize.py results/load-<job>/results.jsonl` makes
the load table. To update the charts, copy the new raw output into `benchmarks/results/` and run
`python3 benchmarks/charts.py`.
