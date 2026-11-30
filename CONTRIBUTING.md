# Contributing

Thanks for helping out. Platform is built and kept running by student officers, so small PRs that are easy to review get merged fastest.

## Set up

[Getting started](docs/getting-started.md) has the details. The short version:

```bash
uv sync
uv run pre-commit install
cp .env.template .env
make dev
```

## Before you open a PR

- `make ci` passes. CI runs the same checks: ruff, ty, import-linter, vulture, pytest and `alembic check`.
- A model change comes with an Alembic migration.
- A route change updates `tests/contract/routes.txt`. A change to a route that thesoda.io or the dashboard calls follows [API contract](docs/api-contract.md).
- Docs change in the same PR as the code they describe.
- No secrets in code, docs or commits. A new setting goes in `.env.template`.

[AGENTS.md](AGENTS.md) has the full rules, and they apply to people too. To add a module, follow [Writing a module](docs/writing-a-module.md).

## PRs

- One change per PR. PRs are squash merged, so the title becomes the commit: imperative, 72 characters or fewer.
- Fill in the template: what changed, how you checked it, and what a deployer has to do.
- A merge to `main` deploys the SoDA server, so `main` stays green.

## Issues

Use the bug or feature form. For a security problem, don't open an issue: see [SECURITY.md](SECURITY.md).

## Be decent

Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md).
