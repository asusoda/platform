# members

Members and their org memberships. The points routes and the `members.*` tools list, add and update an org's members and their profile fields. The routes here add the members of the org's Discord server.

## Files

| File | Holds |
| --- | --- |
| `api.py` | The Discord roles and Discord sync routes |
| `service.py` | Member lookup, create-or-update and field update for points, the store and tools; the Discord member sync and role list; declares `members:read` and `members:write`; maps the deprecated `asu_id` and `academic_standing` keys to `student_id` and `class_standing`; merges the org's `profile_fields` |
| `models.py` | Users and org memberships |
| `tools.py` | The `members.*` tools |

## Surface

- Routes: `/api/users/<org_prefix>/discord/*`, for officers of the org. The member list and edits are under `/api/points/<org_prefix>/users`.
- Discord: `GET /<org_prefix>/discord/roles` lists the server roles. `POST /<org_prefix>/discord/sync` with `roles` (role ids; a member needs one of them; empty for everyone) and `dry_run` adds the server members to the org's members and returns `matched`, `new_users`, `joined` and `already`. A new user gets the Discord id, name and username; the username stays empty when another user has it. Bots are left out. The member list needs the Server Members intent on the bot.
- Jobs: none.
- Tools: `members.list`, `members.discord_roles` (scope `members:read`); `members.add`, `members.update`, `members.discord_sync` (confirm; the preview is the dry run) (scope `members:write`).
- Officer adds and updates: an officer changes a user's own fields and Discord id only when the user is a member of that org and of no other. A user of another org only gets the membership and profile fields.
- Events: `member.joined`, when `manage_user_in_organization()` adds a membership. See [docs/alerts.md](../../docs/alerts.md).
- Tables: `users`, `user_organization_memberships`.

## Flow

```mermaid
flowchart LR
  pts[points routes and members tools] --> svc[service.py]
  sync["POST discord/sync"] --> svc --> dir[Discord directory] --> users[(users, org memberships)]
  svc --> users
```

- Members are users joined to an org. A missing member: check the membership row, not only `users`.
- The sync reads the org's Discord server through the bot, so it needs the bot up and the `members` intent on.
- Old keys `asu_id` and `academic_standing` map to `student_id` and `class_standing`.
