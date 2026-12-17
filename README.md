<div align="center">

# Platform

**Infrastructure for student organizations.**

One deploy runs many orgs. Each org is a Discord server and turns on only what it needs.

[![Check](https://github.com/asusoda/platform/actions/workflows/check.yml/badge.svg)](https://github.com/asusoda/platform/actions/workflows/check.yml)
[![Release](https://img.shields.io/github/v/release/asusoda/platform)](https://github.com/asusoda/platform/releases)
[![License](https://img.shields.io/badge/license-BSD--3--Clause-blue)](LICENSE)
[![Stars](https://img.shields.io/github/stars/asusoda/platform?style=social)](https://github.com/asusoda/platform/stargazers)

[Docs](docs/README.md) · [Getting started](docs/getting-started.md) · [Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Releases](https://github.com/asusoda/platform/releases)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="site/public/screenshots/overview-dark.webp">
  <img alt="The org overview in the Platform dashboard" src="site/public/screenshots/overview-light.webp">
</picture>

## Features

- **Members and points**: a member list, points from events, CSV check-ins, a leaderboard, and a merch store paid in points.
- **Knowledge search**: hybrid search (pgvector and full text) over org docs and crawled public pages, plus shared ASU pages.
- **Feeds and alerts**: job and hackathon posts, failed jobs, downed sites and new pods, all sent to the org's Discord channels with a delivery log.
- **Calendar and uptime**: Notion events synced to Google Calendar, and site checks on a schedule.
- **Discord bot**: one bot for every org, with the daily LeetCode post and Jeopardy.
- **Godfather**: GPU and CPU pods on the org's RunPod account. Members SSH in with 12-hour certificates.
- **Hosting**: deploy an org's apps to RunPod or the Platform server, with health checks and rollback.
- **MCP for agents**: every module's tools behind scoped tokens, with guardrails on writes and rate limits.
- **Secure by default**: access checks on every org route, an audit log of every change, and encrypted org secrets.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.png">
  <img alt="Members, officers, org sites and agents call Platform. Platform runs a Discord bot, an API, a worker and an MCP server on one Postgres database, and starts pods and apps on RunPod." src="docs/images/architecture-light.png">
</picture>

| Process | Entry point | Port |
| --- | --- | --- |
| API | `main.py` (gunicorn) | 8000 |
| Discord bot | `bot_main.py` | |
| Job worker | `worker_main.py` | |
| MCP server | `mcp_main.py` | 8001 |
| Dashboard and member store | `dashboard/` | 5001 (5173 in dev) |
| Docs and landing site | `site/` | 3010 |

Everything runs on Postgres 16 with pgvector. Modules live in `modules/`, each with its own README and Flow diagram. [Architecture](docs/architecture.md) has the details.

## Performance

Load test, synthetic data, 1 gunicorn worker with 8 threads, as in production. Medians of 3 runs; whiskers show min to max.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="site/public/benchmarks/capacity-dark.svg">
  <img alt="Peak requests per second on one server: member list 14.0 without the cache and 156.6 with it; a 90% read, 10% write mix 48.5 before #647 and 98.0 after" src="site/public/benchmarks/capacity-light.svg">
</picture>

Same hardware, 11.2 times the member-list traffic with the response cache, and 2.0 times the traffic of a 90% read, 10% write mix after #647.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="site/public/benchmarks/wait-time-dark.svg">
  <img alt="p95 time to load the member list: 7.0 ms with the cache and 245.9 ms without it for one user, up to 1.2 s and 9.6 s for 128 users" src="site/public/benchmarks/wait-time-light.svg">
</picture>

95% of member-list loads finish in 7.0 ms for one user with the cache, against 245.9 ms without it.

[Performance](docs/performance.md) also has migration downtime and agent token cost. [benchmarks/](benchmarks/RESULTS.md) has every number, its command and the raw output.

## Quick start

You need Podman with podman-compose (or Docker), make and uv.

```bash
git clone https://github.com/asusoda/platform.git
cd platform
uv sync
cp .env.template .env      # Discord app, bot token, secrets
make dev
```

The API runs at http://localhost:8000 and the dashboard at http://localhost:5001. Create your first org with `flask --app main org create`.

[Getting started](docs/getting-started.md) covers every setting and how to run Platform on one RunPod pod. [Operations](docs/operations.md) covers deploys, backups and upgrades.

## Development

```bash
make dev       # start with logs and the reloader
make check     # fix lint and format, then types, dead code, tests, migrations
make ci        # the same checks with no changes to files; CI runs this
make shell     # shell in the API container
```

## Contributing

Issues and PRs are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and see [Writing a module](docs/writing-a-module.md) to add a feature. Everyone follows the [code of conduct](CODE_OF_CONDUCT.md).

Found a security problem? Report it privately: see [SECURITY.md](SECURITY.md).

## Used by

- [Software Developers Association (SoDA)](https://thesoda.io) at ASU
- [AI Society](https://ais-asu.com) at ASU

Running Platform for your org? Open a PR to add it here.

## License

[BSD 3-Clause](LICENSE) (modified for web attribution). Copyright The Software Developers Association at ASU.
