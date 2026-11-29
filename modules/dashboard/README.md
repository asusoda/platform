# dashboard

Routes for the officer dashboard in `dashboard/`: one overview of all that the org runs, the org's branding, the latest GitHub Actions runs for the repos the org lists, the org's errors, and officer control of apps and knowledge sources.

## Files

| File | Holds |
| --- | --- |
| `service.py` | The overview: problems, module switches, activity, job runs and a section for each module. The module catalog for the Explore page, from `CATALOG` in `modules/manifest.py` |
| `trends.py` | Daily counts for the Overview charts: actions, job runs, points, store orders, knowledge runs and feed posts |
| `notices.py` | Notifications: the org's current problems and saved webhook events, and which ones officers marked resolved |
| `errors.py` | The org's errors from `core/error_log.py`: list, resolve, reopen, reports from the dashboard, the `errors` event (also to `ERROR_WEBHOOK_URL`), and `setup()` that each process calls at start |
| `ci.py` | The org's repo list and its GitHub Actions runs, in a cache for 120 seconds |
| `api.py` | Officer routes for the overview, branding, CI runs and the repo list; officer routes that call the `runpod` and `knowledge` services and the ASU sign-in in `modules/knowledge/submodules/asu_signin` |
| `tools.py` | Tools for the overview, trends, notifications, errors, audit log, integrations and CI runs |

## Surface

- Routes: `/api/dashboard/<org>/overview`, `/modules`, `/trends?days=7..90`, `/notifications`, `/notifications/resolve`, `/notifications/reopen`, `/errors?status=open|resolved|all`, `/errors/resolve`, `/errors/reopen`, `/errors/report`, `/submodules/asu/signin` (orgs with `knowledge.asu` and `knowledge.asu_signin` on), `/ci`, `/ci/repos`, `/branding`, `/tool-groups` (the tool groups the org's tokens can reach, `modules/mcp/service.py`), `/apps/...` and `/knowledge/...`. Officers of the org only. The apps and knowledge routes are the same operations as the machine routes in those modules, without a token scope.
- Jobs: none.
- Tools: `org.overview`, `org.trends`, `activity.notifications`, `activity.errors`, `activity.log`, `activity.ci_runs` (scope `activity:read`); `activity.resolve_notification`, `activity.reopen_notification`, `activity.delete_notification` (confirm), `activity.resolve_error`, `activity.reopen_error`, `activity.delete_error` (confirm), `activity.set_ci_repos` (scope `settings:write`); `connections.list`, `connections.save` (confirm), `connections.test`, `connections.disconnect` (confirm) (scope `integrations:manage`). Secret values are never returned. Tools marked confirm run only with `confirm=true`.
- Tables: none here. Errors are in `error_groups` (`core/error_log.py`) and saved events in `notifications` (`core/events.py`). The repo list is `dashboard.repos`; it is also the org's linked repos, the only repos that `github.*` writes may change, the resolved notifications are `dashboard.resolved`, and the branding is `branding` in the org config. The optional org secret `github_token` reads private repos.

## Flow

```mermaid
flowchart LR
  ui[dashboard/ page] --> api["/api/dashboard/<org>/..."] --> svc[service.py, trends.py, notices.py, errors.py, ci.py]
  svc --> mods[other modules' services]
  svc --> tables[(error_groups, notifications, org config)]
```

- The overview reads each module through its service. A wrong number on the page is a bug in that module's service, not here.
- Errors come from `core/error_log.py`. A JSON 500 anywhere gives an `error_id` that matches a row there.
- CI runs are cached for 120 seconds (`ci.py`).

See [docs/frontends.md](../../docs/frontends.md).
