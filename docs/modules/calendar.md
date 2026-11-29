# Calendar

Syncs an org's Notion events database to a Google Calendar, and serves the org's upcoming events. Each org can use its own Notion token and Google service account.

```mermaid
flowchart LR
  notion["Notion events database"] --> sync["Sync: the schedule (calendar.sync_due), POST sync or sync-all"]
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

The `calendar.sync_due` job runs every 15 minutes. It syncs each active org with the `calendar` module on, `calendar_sync_enabled`, a `notion_database_id`, and Notion and Google keys (the org's or the deployment's), whose schedule fired after its last try. The schedule is the org's `sync_cron`, else `CALENDAR_SYNC_CRON`, else `0 6 * * *` (daily at 06:00), in `TIMEZONE`. The Calendar page sets it: daily, every 6 hours, a cron of the officer's own, or off. `POST /api/calendar/<org_prefix>/sync` and `POST /api/calendar/sync-all` sync at once.

## Events

`GET /api/calendar/<org_prefix>/events` is open. It returns the org's events from Notion and keeps them in a cache for 5 minutes. If the org has a `google_calendar_id`, each event that a sync copied to Google has `jump_url`, the event's Google Calendar link. The lookup reads Google only from one day before the earliest event. If Google cannot be read, the events have no `jump_url`. The `calendar.events` tool returns the same events to agents with `calendar:read`. `calendar.settings` (scope `calendar:read`) and `calendar.update_settings`, `calendar.sync` and `calendar.setup` (scope `calendar:manage`) do what the Calendar page does.
