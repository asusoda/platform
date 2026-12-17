# Performance

What officers, the club and its agents get from Platform, measured. All data is synthetic, and no test ran against a
live deployment. [`benchmarks/RESULTS.md`](../benchmarks/RESULTS.md) has every number, the command that made it and
the raw output. [`benchmarks/README.md`](../benchmarks/README.md) says how to run them again.

Each point or bar is the median of 3 runs after a warm-up, and each whisker goes from the min to the max.

## Load

![p95 latency vs. concurrent users, log scales: 35 ms at 50 users, 487 ms at 700, 9.6 s at 1,600](../site/public/benchmarks/scaling-light.svg)

Single server (gunicorn, 1 worker × 8 threads), 90% reads / 10% writes, 10 s mean think time, median of 3 runs. Synthetic data, 5 orgs and 5,000 users.

p95 stays under 500 ms up to 700 concurrent users; throughput saturates near 70 req/s.

## Migration downtime

![SQLite to Postgres copy time: 2.05 s for 18,611 rows, 15.58 s for 210,606 rows, 132.58 s for 1,554,629 rows](../site/public/benchmarks/migration-light.svg)

`deploy/copy_sqlite_to_postgres.py` on synthetic data in all 51 tables, 8 cores. No row was lost: an independent SHA-256 of every row matched on both sides in every run.

## Agent cost

![Agent tool-list size per request: 7,725 tokens layered, 13,983 flat, both estimated](../site/public/benchmarks/agent-cost-light.svg)

One token with every scope. The layered list is 44.8% smaller than a flat list of all 140 tools.

## Run them again

The benchmarks are not part of `make ci`. Run them on a Slurm node with the scripts in `benchmarks/slurm/`, copy the
raw output into `benchmarks/results/`, and run `python3 benchmarks/charts.py` to draw the charts again.
