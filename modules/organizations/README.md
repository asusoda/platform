# organizations

Keeps the org record (Discord server, URL prefix, officer role, config) and the officer routes that set it up: module switches, calendar and LeetCode settings, org secrets, machine tokens and the org's audit log. It also shows the org its resource limits (`core/limits.py`), which only the superadmin changes.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Officer routes under `/<org_id>` |
| `service.py` | `OPTIONAL_MODULES`, `module_enabled`, `set_modules`, `new_org_switches`, `limits` (the org's limits and use, with whether each limit's module is on), `branding`, `set_branding`, `find_by_prefix`, `create_organization`; the description and points settings; declares `org:read` and `settings:write` |
| `credentials.py` | Org secrets and machine tokens: lists, saves, deletes, new tokens and child tokens; declares `secrets:manage` and `tokens:manage` |
| `config.py` | `OrganizationSettings`, the default config of a new org |
| `models.py` | Orgs, and the unused org config and officer tables |
| `tools.py` | The `org.*`, `secrets.*` and `tokens.*` tools |

## Surface

- Routes: `/api/organizations`. Each route needs an officer of the org in the URL. The list shows only the caller's orgs. `GET /<org_id>/limits` returns the limits of the modules that are on.
- Jobs: none.
- Tools: `org.info`, `org.branding`, `org.settings`, `org.limits` (scope `org:read`); `modules.set` (confirm), `org.set_branding`, `org.update_settings` (scope `settings:write`); `access.secrets`, `access.set_secret` (confirm), `access.delete_secret` (confirm) (scope `secrets:manage`; values are never returned); `access.tokens`, `access.create_token` (confirm), `access.revoke_token` (confirm) (scope `tokens:manage`). `access.create_token` gives only scopes and limits that the calling token has, and an expiry no later than the expiry of the calling token. It returns the new value once. Tools marked confirm run only with `confirm=true`.
- Tables: `organizations`.

Config keys:

| Key | Holds |
| --- | --- |
| `modules` | module and sub-module switches. New orgs start all off (`NEW_ORG_MODULES` is empty) |
| `branding` | `logo_url`, `accent_color`, `website_url` |
| `leetcode` | daily post settings |
| `dashboard` | resolved notification ids |
| `godfather` | pod settings |

Old switch names were renamed by migrations `c4d6e8f0a2b4`, `d7f9b1c3e5a7` (`compute` to `godfather`, scopes `compute:*` to `godfather:*`) and `a3c5e7f9b1d3` (job and hackathon webhooks into `feeds`).

## Flow

```mermaid
flowchart LR
  ui[dashboard settings] --> route["/api/organizations/<id>/..." org_id_route] --> svc[service.py]
  svc --> org[(organizations row and config)]
  route --> cred[credentials.py]
  cred --> sec[(org secrets)]
  cred --> tok[(machine_tokens)]
  svc --> audit[audit log]
```

- Every route here runs through `org_id_route`: auth, the active org, then the view. A `ServiceError` keeps its message and status.
- Module switches, calendar, LeetCode and branding settings all live in the org config.
- Secret values are never returned; the routes show only which names are set.

## Known gaps

- `update_org` checks a new prefix with its own messages, not with `PREFIX_PATTERN`. Both refuse two dashes in a row (`--`), which separate the org and the app in a container name on This server, and the prefixes in `RESERVED_PREFIXES` (`admin`, `auth`, `login`, `store`, `godfather`), which are dashboard paths.
- `PUT /<id>/settings` changes `officer_role_id` and `prefix` only for the superadmin. Its `config` keeps the stored values of the keys that have their own routes. The description goes through `set_settings`.
