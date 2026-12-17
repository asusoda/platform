# Performance

What officers, the club and its agents get from Platform, measured. All data is synthetic, and no test ran against a
live deployment. [`benchmarks/RESULTS.md`](../benchmarks/RESULTS.md) has every number, the command that made it and
the raw output. [`benchmarks/README.md`](../benchmarks/README.md) says how to run them again.

Each point or bar is the median of 3 runs after a warm-up, and each whisker goes from the min to the max.

## Wait time

![p95 time to load the member list with the response cache on and off, for 1, 8, 32 and 128 concurrent users](../site/public/benchmarks/wait-time-light.svg)

The time 95% of member-list loads stay under. Load test, synthetic data (5 orgs x 1,000 members), 1 gunicorn worker
with 8 threads. With one user: 7.0 ms with the response cache, 245.9 ms without it. With 32 users: 253.6 ms against
2,674.0 ms.

## Capacity

![Peak requests per second on one server: member list 14.0 without the cache and 156.6 with it; 90% reads and 10% writes 48.5 before #647 and 98.0 after](../site/public/benchmarks/capacity-light.svg)

Same hardware, 11.2 times the member-list traffic with the cache, and 2.0 times the traffic of a 90% read, 10% write
mix after #647. Load test, synthetic data, 1 gunicorn worker with 8 threads, as in production. Each bar is the best
median over 1, 8, 32 (and 128 for the member list) concurrent users. Before #647, each points write dropped the cached
reads of every org. Now it drops only its own org's.

## Migration downtime

![Time to copy the database from SQLite to Postgres: 2.05 s for 18,611 rows, 15.58 s for 210,606 rows, 132.58 s for 1,554,629 rows](../site/public/benchmarks/migration-light.svg)

The copy step of [Move a SQLite server to Postgres](./operations.md#move-a-sqlite-server-to-postgres), which runs
while the writers are stopped. The schema step and the deploy add to the downtime and are not timed here.
`deploy/copy_sqlite_to_postgres.py` on synthetic data in all 51 tables, 8 cores. 0 rows lost: an independent SHA-256
of every row matched on both sides in every run. Peak memory stayed under 90 MB.

## Agent cost

![Tokens an agent reads to list its tools: 7,725 layered against 13,983 flat, both estimated](../site/public/benchmarks/agent-cost-light.svg)

What an agent with every scope reads before it can call a tool. The layered list (base tools and the module gateway)
is 44.8% smaller than a flat list of all 140 tools. Tokens are an estimate, bytes / 4, because the repo has no
tokenizer.

## Run them again

The benchmarks are not part of `make ci`. Run them on a Slurm node with the scripts in `benchmarks/slurm/`, copy the
raw output into `benchmarks/results/`, and run `python3 benchmarks/charts.py` to draw the charts again.
