---
name: check
description: Run the repo's gate (make ci and bandit, plus the site build when docs or site/ changed) and fix what it reports. Use before every commit and after any code change.
---

Run from the repo root. `make ci` needs the local Postgres that `.agents/setup` starts, at `TEST_DATABASE_URL` (default `postgresql://platform@127.0.0.1:5432/platform_test`). pytest stops at once with a message when it cannot reach it.

```bash
make ci                                    # ruff lint, ruff format check, ty, import-linter, vulture, pytest with coverage, alembic drift check
uv run bandit -q -c pyproject.toml -r .    # CI runs bandit; make ci does not
cd dashboard && npm run coverage && npm run build   # only when dashboard/ changed
cd site && npm run check-diagrams && npm run build  # only when docs/ or site/ changed
```

Rules:

- Fix failures at the source. Do not add `# noqa`, `# type: ignore`, `# nosec` or a skipped test to get green. A `# nosec` is acceptable only for a false positive, on that line, with the reason (see `SECRET_PREFIX` in `hosting/service.py`).
- `ty` prints warnings for the whole repo. Only errors fail the gate. Do not add new ones: for SQLAlchemy columns use `typing.cast(int, row.id)`, not `int(row.id)`.
- Tests share one database per session. A test that writes rows deletes them in its fixture teardown, including org secrets, or other tests see them.
- `alembic check` fails when a model changed without a migration. See the `migration` skill.
- pytest fails when the total coverage is under `fail_under` in `pyproject.toml`. Add tests; do not lower the floor. See `docs/testing.md`.
- `tests/test_docs.py` fails on a broken link or anchor, a backticked repo path that does not exist, a `make` or `flask` command that does not exist, a docs page missing from `docs/README.md` or `site/scripts/sync-docs.ts`, and a retired name from the glossary in the `technical-writing` skill.

Report which step failed, what you changed, and the final status of each command.
