# Results

Measured on 2026-12-16 at main `e1094af`, with two exceptions. "Cache after a write (#647)" compares main `a144666`
with the same code minus the cache change of #647. "Concurrent users" and "Clients with no wait" were measured
on 2026-12-17 with the app code of main `0fbc026`. All data is synthetic. Nothing here ran against a live deployment.

Test machine: one compute node of a shared Slurm cluster, AMD EPYC 7713, with the cores and memory of each job
given below. Other users' jobs share the node, so timings carry that noise. Each job starts its own Postgres 16 with
pgvector, the image CI uses. The raw output of every number is in [`results/`](./results/).

## API latency and throughput

Command: `sbatch benchmarks/slurm/load.sbatch 3 15`. 16 cores, 24 GB. Raw output:
[`results/load-main/`](./results/load-main/).

- Server: the API as in production: gunicorn, 1 worker, 8 threads, `IS_PROD=true`. Postgres is on the same node.
- Data: 5 orgs x 1,000 members x 10 point entries, 20 products per org.
- Client: closed loop, aiohttp, 4 processes, on the same node. Each of N clients sends its next request as soon as
  the last one returns.
- Each cell: a 5 s warm-up that is not counted, then 15 s measured, 3 repeats. The table gives the median of the 3
  repeats and the spread from min to max.

| Scenario | Requests |
| --- | --- |
| `officer_users` | `GET /api/points/<org>/users` with an officer token, random org. Served from the response cache. |
| `public_leaderboard` | `GET /api/public/<org>/leaderboard`, no token, random org. Not cached. |
| `assign_points` | `POST /api/points/<org>/assign_points`, 1 point to one of 50 members |
| `mixed_90_10` | 90% the two reads, 10% `assign_points` |

Variants: `cache` is the app as shipped. `nocache` puts a response cache that never hits in place of the real one
(`BENCH_NO_RESPONSE_CACHE=1`), to show the cost of the work behind it. `workers4` runs 4 gunicorn workers. That is
not the production setting, because one-time sign-in codes live in the memory of one process. It is here only to
show where the ceiling is.

Selected rows. All rows, with p99, are in [`results/load-main/summary.md`](./results/load-main/summary.md).

| Variant | Scenario | Clients | req/s, median (min-max) | p50 ms | p95 ms | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| cache | officer_users | 1 | 156.6 (142.0-185.7) | 6.2 | 7.0 | 0 |
| cache | officer_users | 2 | 209.8 (174.8-211.3) | 8.1 | 13.3 | 0 |
| cache | officer_users | 32 | 147.3 (133.1-153.0) | 202.1 | 253.6 | 0 |
| cache | officer_users | 128 | 115.9 (93.3-118.8) | 1011.2 | 1249.4 | 0 |
| nocache | officer_users | 1 | 14.0 (13.7-14.1) | 37.8 | 245.9 | 0 |
| nocache | officer_users | 32 | 11.8 (10.7-11.9) | 2244.8 | 2674.0 | 0 |
| cache | public_leaderboard | 1 | 52.7 (51.3-53.5) | 18.5 | 20.8 | 0 |
| cache | public_leaderboard | 4 | 105.3 (91.9-105.8) | 33.1 | 49.6 | 0 |
| cache | public_leaderboard | 128 | 71.5 (70.4-71.6) | 1630.9 | 1829.7 | 0 |
| cache | assign_points | 1 | 97.8 (97.2-99.7) | 10.2 | 10.7 | 0 |
| cache | assign_points | 128 | 54.6 (52.5-55.0) | 2017.4 | 2195.4 | 0 |
| cache | mixed_90_10 | 1 | 30.5 (29.1-31.7) | 8.4 | 231.9 | 0 |
| cache | mixed_90_10 | 32 | 30.3 (29.9-32.1) | 1000.7 | 1465.7 | 0 |
| cache | mixed_90_10 | 128 | 28.1 (23.5-29.0) | 3650.2 | 4280.6 | 0 |
| workers4 | officer_users | 128 | 782.5 (756.9-784.1) | 153.4 | 327.6 | 0 |

What the numbers show:

- For one client, the response cache serves the officer member list at 156.6 req/s. Without it, the rate is 14.0
  req/s, about 11 times lower.
- With 1 worker, read throughput stops growing at 2 clients. More clients only wait longer.
- With 10% writes in the mix, throughput fell to about 30 req/s and the p95 for one client was 231.9 ms. At this
  commit every write dropped the cached reads of every org. See "Cache after a write (#647)" below.
- No request failed in any run.

## Concurrent users

The app as shipped at main `0fbc026`, with the response cache and with #647's org-scoped cache drops. The run used
branch commit `20bcb05`, which changes only `benchmarks/`: it adds `--think` to `drive.py`. Scenario `mixed_90_10`.
Same server and data as above. Command:
`LEVELS="50 100 200 400 500 600 700 800 1000 1200 1400 1600" SCENARIOS=mixed_90_10 NOCACHE_LEVELS="" THINK="5 15" WARMUP=20 sbatch --export=ALL benchmarks/slurm/load.sbatch 3 60`.
16 cores, 24 GB, one node for all levels. Raw output: [`results/load-people/`](./results/load-people/).

Each client is a person: after each answer it waits a random 5 to 15 s, so it sends about one request every 10 s. It
sends its first request at a random time in the first 15 s, and it opens a new connection for each request, because
gunicorn closes an idle connection after 2 s. Each cell: a 20 s warm-up, then 60 s measured, 3 repeats.

| People | req/s, median (min-max) | p50 ms | p95 ms | p99 ms | Errors |
| --- | --- | --- | --- | --- | --- |
| 50 | 4.9 (4.9-4.9) | 6.0 | 34.7 | 122.5 | 0 |
| 100 | 9.9 (9.9-9.9) | 5.6 | 33.2 | 121.2 | 0 |
| 200 | 19.9 (19.9-19.9) | 8.8 | 90.8 | 162.7 | 0 |
| 400 | 39.9 (39.8-39.9) | 9.0 | 128.3 | 264.4 | 0 |
| 500 | 49.4 (49.3-49.8) | 45.1 | 355.2 | 468.2 | 0 |
| 600 | 59.9 (59.0-60.1) | 11.3 | 147.4 | 210.6 | 0 |
| 700 | 69.4 (66.3-69.8) | 57.6 | 486.9 | 607.3 | 0 |
| 800 | 59.0 (58.3-66.7) | 3028.1 | 5280.8 | 5660.9 | 0 |
| 1000 | 63.5 (61.9-68.5) | 4638.8 | 6197.3 | 6433.6 | 0 |
| 1200 | 82.4 (74.8-97.3) | 4145.1 | 7787.7 | 8603.9 | 0 |
| 1400 | 64.5 (64.5-103.5) | 9272.5 | 10892.7 | 11210.9 | 0 |
| 1600 | 79.4 (53.6-92.2) | 7571.3 | 9604.5 | 10010.4 | 0 |

What the numbers show:

- Up to 200 people, the p95 is under 100 ms. Up to 700 people, it is under 500 ms.
- Up to 700 people, the server answers every request as it comes, about 0.1 req/s per person. From 800 people, it
  serves 59 to 82 req/s and the rest wait in line. The p95 jumps from 0.5 s to 5.3 s.
- The p95 at 500 people is higher than at 600. The spread of the repeats near the knee is wide, and other users' jobs
  share the node.
- With a new connection for each request, one worker serves about 70 req/s. That is less than the 120 req/s of the
  clients below, which keep their connection open.
- No request failed in any run.

## Clients with no wait

The same build and scenario with closed-loop clients: each sends its next request as soon as the last one returns,
from 1 to 256 clients, 15 s per cell. This shows the most the server can do. A client here is not a person. Command:
`LEVELS="1 2 4 8 16 32 64 128 256" SCENARIOS=mixed_90_10 sbatch --export=ALL benchmarks/slurm/load.sbatch 3 15`.
That job also starts the `nocache` and `workers4` runs. They were cancelled after the `cache` rows finished and are
not kept. Raw output: [`results/load-scaling/`](./results/load-scaling/).

| Clients | req/s, median (min-max) | p50 ms | p95 ms | p99 ms | Errors |
| --- | --- | --- | --- | --- | --- |
| 1 | 107.5 (107.3-108.3) | 4.5 | 30.2 | 120.6 | 0 |
| 2 | 120.3 (117.3-121.1) | 9.0 | 38.5 | 137.1 | 0 |
| 4 | 111.9 (111.5-120.9) | 19.5 | 144.0 | 176.0 | 0 |
| 8 | 108.9 (107.5-109.9) | 55.1 | 199.0 | 229.8 | 0 |
| 16 | 117.7 (110.1-119.2) | 109.5 | 264.8 | 296.9 | 0 |
| 32 | 108.3 (104.5-111.4) | 298.7 | 427.3 | 488.1 | 0 |
| 64 | 102.4 (101.3-103.0) | 590.4 | 815.3 | 857.0 | 0 |
| 128 | 102.7 (99.5-103.4) | 1144.0 | 1390.3 | 1426.0 | 0 |
| 256 | 93.5 (86.7-94.5) | 2344.9 | 2554.4 | 2607.8 | 0 |

Throughput is highest at 2 clients, 120.3 req/s. More clients wait in line, and no request failed.

## SQLite to Postgres copy

The script under test is `deploy/copy_sqlite_to_postgres.py`. Command:
`sbatch benchmarks/slurm/migration.sbatch <name> <orgs> <members> <points/member> <rows> 3`. 8 cores. Raw output:
`results/migration-<name>/`.

- Source: a SQLite file built at `ca1735e`, the last commit before Postgres only, with `alembic upgrade head`. Then
  `migration/seed_sqlite.py` fills all 51 tables. Foreign keys point at real rows, and every column type has values.
- Target: an empty Postgres at `e1094af` after `alembic upgrade head`. Both commits have the same 59 migrations.
- Run 0 is a warm-up and is not in the median. The wall time is `/usr/bin/time` of the whole script, including the
  script's own count check.

| Data set | Rows | SQLite file | Wall time, median (min-max) of 3 | Peak RSS | Every value identical |
| --- | --- | --- | --- | --- | --- |
| prodlike: 2 orgs x 1,000 members, 3 points each, 200 rows in other tables | 18,611 | 13 MB | 2.05 s (2.02-2.22) | 67.5 MB | yes, 51/51 tables, 4/4 runs |
| x10: 10 x 1,000, 10 points each, 2,000 rows | 210,606 | 119 MB | 15.58 s (15.45-15.73) | 84.7 MB | yes, 51/51 tables, 4/4 runs |
| x100: 20 x 2,500, 20 points each, 10,000 rows | 1,554,629 | 814 MB | 132.58 s (115.31-167.69) | 85.3 MB | yes, 51/51 tables, 4/4 runs |

"Identical" comes from `migration/checksum.py`, which does not use the copy script's code. It reads every column of
every row on both sides, puts each value in one text form by its Postgres type, sorts the rows, and hashes them with
SHA-256.

The x100 spread is wide, 115 to 168 s, because the node was shared. The warm-up run took 120.63 s. Peak memory stays
under 90 MB at every size.

Negative control (`NEGATIVE_CONTROL=1`, prodlike size). After a correct copy, the job makes one change in Postgres,
each on a fresh copy, and runs both checks. Raw output: [`results/migration-negative/`](./results/migration-negative/).

| Change in Postgres after the copy | `checksum.py` | copy script `--verify-only` |
| --- | --- | --- |
| one points entry +1 | caught (`points`) | caught (exit 1) |
| one user's `created_at` +1 microsecond | caught (`users`) | missed (exit 0) |
| one org name + "x" | caught (`organizations`) | missed (exit 0) |
| one `order_items` row deleted | caught (`order_items`) | caught (exit 1) |

The copy keeps every value. The script's own verification checks only row counts and point totals per org, so it
misses a changed value.

## Agent surface

Commands: `uv run python benchmarks/surface.py` and `uv run pytest benchmarks/agents/test_tool_listing.py`, both in
`sbatch benchmarks/slurm/checks.sbatch`. Raw output: [`results/surface-main/`](./results/surface-main/).

| Measure | Value |
| --- | --- |
| Modules in the catalog / layers / sub-modules | 16 / 1 (hosting) / 10 |
| Route rules / route methods | 265 / 266 |
| Tools registered | 153: 79 read, 74 write, 38 need `confirm` |
| Tool groups / scopes / admin scopes / tools that need an admin scope | 21 / 42 / 5 / 17 |
| Officer write actions (org-scoped POST, PUT, PATCH, DELETE) | 93 |
| Of those, actions that a write tool also does (static match on the service function called) | 29. A lower bound: the matcher read only `service*.py` for this run and saw no service call in 30 more. Now it reads every file of a module that is not an edge such as `api.py`. |

The layered tool list (#546) against a flat one, for one token with every scope, on the test data:

| What the agent is sent first | Tools | JSON bytes of name, description and input schema | Tokens |
| --- | --- | --- | --- |
| Layered: base tools and the module gateway (`GET /api/tools`) | 79 | 30,902 | 7,725 est. |
| Flat: every tool the token may call | 140 | 55,933 | 13,983 est. |

The layered list has 43.6% fewer tools and 44.8% fewer bytes. 65 module tools sit behind `modules.*`. The repo has no
tokenizer in its dependencies, so the token counts are estimates: bytes divided by 4.

## Bugs found

1. The copy script's `--verify-only` misses changed values. See the negative control above. Not fixed here.

## Cache after a write (#647)

Before #647, every successful API write called `publish("org")` and dropped the cached reads of every org. #647
drops only the writer's org after a write that changes only that org's point entries. A write to rows that several
orgs share, such as a user's name, still drops every org.

Before: `5b7d553`, the #647 branch without its cache commit. After: `d9be01e`, the #647 branch, whose tree is the same as
main `a144666`. Command: `VARIANTS="before=<5b7d553> after=<d9be01e>" sbatch benchmarks/slurm/cachediag.sbatch 3 15`. 16 cores,
24 GB, same data and server as above. The two builds take turns on one node for each repeat and client count, so
both see the same database and node state. Scenario `mixed_90_10`. Raw output:
[`results/cache-fix/`](./results/cache-fix/).

| Clients | req/s before, median (min-max) | req/s after | p95 ms before | p95 ms after | Cache misses per request, before / after | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 41.9 (41.4-44.1) | 98.0 (92.7-99.0) | 138.0 | 33.3 | 0.340 / 0.097 | 0 |
| 8 | 45.7 (41.7-46.3) | 87.3 (81.8-92.5) | 355.3 | 259.4 | 0.290 / 0.086 | 0 |
| 32 | 48.5 (45.0-48.7) | 86.5 (73.9-88.7) | 982.1 | 548.5 | 0.276 / 0.091 | 0 |

Misses per request are all misses over all requests of the 3 repeats. This run and the `load-main` run used
different nodes, so compare the before column here with the after column here, not with the table above.
`assign_points` alone did not change. The same job with `SCENARIO=assign_points`, on another node, gave 78.3 (72.0-79.9)
and 80.1 (80.1-84.9) req/s for one client, before and after. Raw output:
[`results/cache-fix-assign/`](./results/cache-fix-assign/).

## Charts

`python3 benchmarks/charts.py` draws three charts from `results/` into `site/public/benchmarks/`, light and dark.
[Performance](../docs/performance.md) shows them.

| Chart | What it plots | From |
| --- | --- | --- |
| `scaling` | p95 ms of `mixed_90_10` by concurrent users, both on log scales, with lines at 100 ms and 1 s | `load-people` |
| `migration` | Copy wall time by rows; the chart stops if a checksum run did not match | `migration-*` |
| `agent-cost` | Estimated tokens (bytes / 4) of the layered and the flat tool list | `surface-main` |
