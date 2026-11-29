# public

Open routes for an org's public pages: leaderboard, member list and stats, and a leaderboard for all orgs.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Public leaderboard, users, stats, the leaderboard for all orgs, and the favicon |
| `service.py` | The org summary, member list and counts that the open pages show |
| `static/` | `favicon.ico` |

## Surface

- Routes: `/api/public`, with no sign-in. The `points` switch turns off `/<org_prefix>/leaderboard`. Member emails and student ids show only to officers of the org and the superadmin.
- Jobs: none.
- Tools: none.
- Tables: none of its own. It reads `users`, `user_organization_memberships`, `points`, `products` and `orders`.

## Flow

```mermaid
flowchart LR
  site[public site] --> route["/api/public/<org>/... public_route"] --> svc[service.py] --> data[(points, users)]
```

- These routes need no token. An org that is not active still answers, as before.
- The data comes from points and members; a wrong count is a bug in their tables.
