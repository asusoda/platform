# Testing

`make ci` runs the Python tests with coverage, and CI runs it on each push. The dashboard tests run in the `dashboard` job of `.github/workflows/check.yml`.

## Python tests

```bash
make check                                       # fix lint and format, then ty, pytest with coverage, alembic check
make ci                                          # the same with no changes to files; CI runs this
uv run pytest tests/contract/test_godfather.py -v
uv run pytest --cov --cov-report=term-missing    # coverage of a smaller run
```

The tests use the Postgres database at `TEST_DATABASE_URL`. They empty it at the start. See [Getting started](./getting-started.md).

| Path | Holds |
| --- | --- |
| `tests/contract/` | Route, tool and job tests on an in-process app. `snapshots.json` holds the response shapes that clients use. `routes.txt` lists every route |
| `tests/contract/test_job_rules.py` | Rules over every job: each periodic job runs on the seed, each once job refuses a second queued run, and each job body passes its arguments on |
| `tests/fakes/` | Shared fakes: `http.FakeResponse` for a `requests` response, and `jobs.run_job`, which queues one job and runs the worker in-process |
| `tests/live/` | Tests against live services with real keys. pytest does not collect them; run one by its path |
| `tests/*.py` | Tests of single files, such as the module layout, the guardrails of each tool and the runner |

A `DeprecationWarning` from `core`, `hosting` or `modules` fails the test that causes it (`filterwarnings` in `pyproject.toml`). Fix the call; do not filter the warning.

## Coverage floor

`fail_under` in `[tool.coverage.report]` of `pyproject.toml` is the lowest total line and branch coverage of `core`, `hosting` and `modules` that `make ci` accepts. CI writes the coverage table to the job summary and keeps `coverage.xml` as an artifact for 14 days.

When the tests cover more, raise the floor to the new total, rounded down. Do not lower it. A change that adds code also adds the tests that keep the total above the floor.

## Dashboard tests

```bash
cd dashboard
npm test                # vitest
npm run coverage        # vitest with coverage; fails under the floors in vite.config.ts
```

A page test renders the whole dashboard at one path with `openApp` from `src/test/app.tsx`, and answers the API from a table with `serve`. Each page in `src/pages/registry.tsx` has a test file, and `src/pages/registry.test.ts` checks this: a new page adds its test file to `PAGE_TESTS` there.

The floors in `test.coverage.thresholds` of `vite.config.ts` follow the same rule as the Python floor: raise them, do not lower them.
