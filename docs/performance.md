# Performance

What officers, the club and its agents get from Platform, measured. All data is synthetic, and no test ran against a
live deployment. [`benchmarks/RESULTS.md`](../benchmarks/RESULTS.md) has every number, the command that made it and
the raw output. [`benchmarks/README.md`](../benchmarks/README.md) says how to run them again.

Each point or bar is the median of 3 runs after a warm-up, and each whisker goes from the min to the max.

## Load

![p95 response time against people browsing at once, log scales: 35 ms for 50 people, under 100 ms up to 200, 487 ms for 700, then 5.3 s for 800 and 9.6 s for 1,600](../site/public/benchmarks/scaling-light.svg)

How long people wait as more of them use one server at once. Each simulated person waits a random 5 to 15 s between
requests, so each makes about one request every 10 s, as someone clicking through the dashboard would. 90% of requests
are reads (the user list and the public leaderboard) and 10% are writes (assigning points). Synthetic data, 5 orgs and
5,000 users. The server runs as in production: 1 gunicorn worker with 8 threads. The p95 is the time that 95% of
requests stay under.

- Up to 200 people at once, 95% of requests finish in under 100 ms.
- Up to 700 people, they finish in under 500 ms.
- One server handles about 70 requests a second. Past 700 people it is full, and requests wait in line: 5.3 s at 800
  people, 9.6 s at 1,600.
- No request failed at any load.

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
