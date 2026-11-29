# Roadmap

This page lists what is left to build and the known faults. The other pages describe what Platform does now.

## Before wider use

- [ ] Turn on access enforcement (`ACCESS_ENFORCE=true`) on each deployment when its `access decision=would_deny` lines show no real callers.
- [ ] Move SoDA and the AIS server to Postgres, as [Move a SQLite server to Postgres](./operations.md#move-a-sqlite-server-to-postgres) tells. Keep the SQLite file for one week of clean operation.
- [ ] Make `Check` a required status check on `main`.
- [ ] Check the RunPod request and response field names against the live RunPod API. Godfather and the RunPod provider (`core/hosting/runpod.py`) are tested against a fake only.

## Shared sub-modules and hosting

The design is in the doc on shared sub-modules and This server hosting. Done: per-org limits and container caps (#334), shared sub-modules (#336), who pays (#339), one Feeds module (#340), the read-only host agent and the Services card, Alerts as a Core module, the ASU sign-in, and the shared content as sub-modules of knowledge and feeds (`knowledge.asu`, `feeds.jobs`, `feeds.hackathons`; #455).

```mermaid
flowchart LR
  a["Org-made shared content"] --> b["Provider-neutral Hosting"]
  b --> d["This server: the runner and capped app containers"]
  d --> e["Shared apps: the vault, the embedding server"]
  e --> f["Templates: apps of several parts"]
```

- [ ] Org-made shared content: a manifest of pages and feeds made on the dashboard, approved by the superadmin before other orgs see it (`submodules.owned`).
- [x] Provider-neutral Hosting: a `memory` field and an optional `cpu` in the app manifest (`hosting/manifest.py`).
- [x] This server: a hosting provider that runs each app as a capped container on the deployment's server, through the runner (`deploy/runner/`), with per-org app limits.
- [ ] An address for each This server app at `<app>-<org>.apps.thesoda.io`: a wildcard DNS record and certificate. Until then an app keeps a domain that Nginx Proxy Manager sends to its published port.
- [x] Move SoDA's services into This server apps: wiki, wtc, the website, Wayfinder and its database, the CRM (four parts), and the vault as a shared app.
- [x] Shared apps: apps the deployment owns on This server, which every org subscribes to. A vault subscription invites the org's people; each org keeps its items in its own Vaultwarden organization.
- [x] Move the vault (vault.thesoda.io) into a shared app.
- [x] Add the embedding server (Qwen3-Embedding-0.6B, llama.cpp) as a shared app. It is off by default: the deployment and the orgs keep their embedder until someone points theirs at it, which needs a re-embed.
- [ ] Templates that make several apps and link them.
- [ ] Deployment-wide limits on shared sub-module passages and embeddings.

## Core

- [ ] Terms and role assignments for each term. Officer access stops when the term stops.
- [ ] Handover: a list of the org's outside accounts and the role that owns each. Show an alert when that role is empty.
- [ ] Visibility levels on shared tables (public, member, officer, restricted), applied in queries.
- [ ] Sync cursors, so that a sync continues from where the last run stopped. `knowledge_runs` and `feed_runs` already log each run and its error.
- [ ] Webhooks that start jobs, at `/api/webhooks/<module>/<name>`.
- [ ] Dashboard pages for job history and retry.
- [ ] Shared tracing for agents on Platform (OpenTelemetry, with a self-hosted viewer).

## Modules

| Module | Does |
| --- | --- |
| `events` | Native events, registration, QR check-in and attendance. Check-ins give points |
| `announcements` | One message to Discord, Slack and email after an officer approves it |
| `github` | An org's repos and issues, and app manifests from them |
| `notion`, `google_drive` | Pages and documents as knowledge sources |
| `forms`, `csv`, `sheets` | Imports. The points CSV upload becomes one use of `csv` |
| `analytics` | Discord activity counts with hashed ids and an opt-out command. It never keeps message text |
| `slack` | Slack as a second chat platform |
| `sponsors`, `hackathon` | Sponsor records and hackathon logistics |

Campus content is a shared sub-module of knowledge, such as `modules/knowledge/submodules/asu/`. Another campus adds its own sub-module the same way.

## Known faults

- `GET /api/organizations/<id>/stats` and `/activity` return fixed sample data.
- The calendar sync needs the Notion properties `Name`, `Date`, `Location`, `Description` and `gcal_id`. If one has a different name, the sync skips the event and logs a warning.

## Not planned

- An agent that runs inside Platform. Agents are separate apps that call Platform with scoped tokens.
- Answer generation. Platform keeps and searches data; agents generate answers.
- Container orchestration for more than one pod for each app.
- Storage of Discord channel messages.

## Open questions

- [ ] Maintainers and CODEOWNERS for each module when more than one org contributes.
- [ ] Keep Flask, or move to FastAPI one blueprint at a time.
