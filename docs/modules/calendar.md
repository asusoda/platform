# Calendar

Syncs an org's Notion events database to a Google Calendar, and serves the org's upcoming events. Each org can use its own Notion token and Google service account.

```mermaid
flowchart LR
  notion["Notion events database"] --> sync["Sync: the schedule (calendar.sync_due), or POST sync"]
  sync -->|fails| failed["calendar.sync_failed: Activity and Alerts"]
  sync --> gcal["Google Calendar"]
  notion --> events["GET /api/calendar/org/events"]
  events --> cache["Cache, 5 minutes"]
  cache --> site["Public site"]
  cache --> tool["calendar.events tool"]
```

## Setup

1. Set the org's calendar settings on the Calendar page, or with `PUT /api/organizations/<org_id>/calendar`: `notion_database_id`, `calendar_sync_enabled`, and, optional, `google_calendar_id` and `sync_cron`. The first Notion database of an org turns sync on, unless the request sets `calendar_sync_enabled`.
2. Connect Notion and Google on the Integrations tab of the dashboard Explore page (see [Integrations](../integrations.md)). If an org has no keys, Platform uses the deployment's `NOTION_API_KEY` and `google-secret.json`.

3. Share the Notion database with the Notion integration.
4. Wait for the schedule, or start a sync now: `POST /api/calendar/<org_prefix>/sync`.

If the org has no `google_calendar_id`, the first sync makes a calendar named "<org name> Events" in `TIMEZONE`.

If the saved Google key is not a JSON object, the sync fails. It does not use the deployment's account.

A calendar belongs to the service account that made it. If an org changes to a different account, share the calendar with the `client_email` of the new account ("Make changes to events"). Or clear `google_calendar_id`, and the next sync makes a new calendar.

## Notion properties

Each sync first reads the properties of the Notion database.

| Property | Type | Without it |
| --- | --- | --- |
| `Name` | title | The sync fails |
| `Date` | date | The sync fails |
| `Published` | checkbox | The sync fails: the sync reads only published pages |
| `Location` | select | The events have no location |
| `Description` | rich text | The events have no description |
| `gcal_id` | rich text | Nothing; the sync does not need it |

A property with another type counts as missing. A failed sync sends `calendar.sync_failed` with the missing properties, shows on Activity, and shows on the Calendar page with the last error. A page with no `Name` or no valid date is skipped with a log line.

## Sync

The sync gets all pages of the Notion database and all events of the Google Calendar. It finds the Google event of each page through the `notionPageId` in the event's extended properties. Then it:

1. Creates an event for each new page, and updates the events whose content changed.
2. Deletes Google events that point to the same page as a different event.
3. Deletes Google events whose Notion page is gone, is not published, or has no valid date.
4. Sets `last_sync_at` on the org. Each sync, failed or not, sets `calendar_last_attempt_at`, `calendar_last_error` and `calendar_missing_properties`.

A time with no offset is in the time zone of the Notion date, else in `TIMEZONE`. The last day of an all-day range is part of the Google event.

## Schedule

```mermaid
flowchart LR
  J["calendar.sync_due<br/>every 15 min"] --> Q{"module on, sync enabled,<br/>Notion db, keys, cron due?"}
  Q -->|yes| S["Notion to Google"]
```

Cron: org `sync_cron`, else `CALENDAR_SYNC_CRON`, else `0 6 * * *` in `TIMEZONE`. Sync now: `POST /api/calendar/<org_prefix>/sync` or `/sync-all`.

## Events

`GET /api/calendar/<org_prefix>/events` is public, cached 5 minutes. Synced events carry a Google `jump_url` when Google is readable. Tools: `calendar.events`, `calendar.settings` (`calendar:read`), `calendar.update_settings`, `calendar.sync`, `calendar.setup` (`calendar:manage`).
