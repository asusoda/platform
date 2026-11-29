# Archive

Code taken out of Platform because nothing calls it. It is kept here to read. Nothing imports it, and ruff, ty, vulture and the tests skip it.

| File | Was | Archived |
| --- | --- | --- |
| `members_routes.py` | The legacy `/api/users/<org>` member routes (`viewUser`, `createUser`, `user`, `users`) | 2026-11-29 |
| `auth_routes.py` | `/api/auth/validToken`, `validateToken`, `revoke`, `name`, `success` | 2026-11-29 |
| `alerts_webhooks_aliases.py` | The `/webhooks` aliases of the `/alerts` routes | 2026-11-29 |
| `calendar_routes.py` | `/api/calendar/debug/organizations` and `/api/calendar/sync-all` | 2026-11-29 |
| `organizations_routes.py` | `/api/organizations/<id>/stats` and `/activity`, which returned fixed sample data | 2026-11-29 |

To bring a route back, move it into its module's `api.py`, add it to `tests/contract/routes.txt`, and add a test.
