# calendar

Syncs an org's Notion events database to its Google Calendar, and serves the org's published events, past and upcoming. Each org can use its own Notion token and Google service account as org secrets.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Open events, officer sync and setup |
| `service.py` | `MultiOrgCalendarService`, `list_events`, `sync_organization`, `setup_calendar`, `sync_all`, the schedule (`sync_due`), the calendar settings; declares `calendar:read`, `calendar:manage` and the `calendar.sync_failed` event |
| `integrations.py` | The Notion and Google integrations, their keys and tests |
| `clients/` | `GoogleCalendarClient` (`google.py`) and `NotionCalendarClient` (`notion.py`) |
| `sync.py` | Makes a Google Calendar match the Notion events |
| `events.py`, `dates.py` | `CalendarEventDTO`, the Notion properties the sync reads (`PROPERTIES`) and their reads; `DateParser` |
| `models.py`, `tools.py`, `jobs.py` | The event link table; the `calendar.events` and `calendar.*` tools; the sync jobs |

## Surface

- Routes: `/api/calendar`, behind the `calendar` switch. `/<org_prefix>/events` is open. `/<org_prefix>/sync` and `/setup` need an officer of the org.
- Jobs: `calendar.sync_due`, every 15 minutes, syncs each org whose schedule fired since its last try: `calendar_sync_cron`, else `CALENDAR_SYNC_CRON`, else `0 6 * * *`, in `TIMEZONE`. `calendar.sync_all` syncs every org with sync on, only when run by hand.
- Events: `calendar.sync_failed`, with the missing Notion properties. See [docs/alerts.md](../../docs/alerts.md).
- Tools: `calendar.events`, `calendar.settings` (scope `calendar:read`); `calendar.update_settings`, `calendar.sync`, `calendar.setup` (scope `calendar:manage`).
- Tables: `calendar_event_links` (not used by the sync).

See [docs/modules/calendar.md](../../docs/modules/calendar.md).

## Debugging

```mermaid
flowchart LR
  job["calendar.sync_due (every 15 min)"] --> one[sync_organization_notion_to_google]
  route["POST /<org>/sync"] --> one
  one --> props[Notion: missing_properties]
  one --> fetch[Notion: fetch_events] --> parse[parse_notion_events] --> gsync[sync.update_google_calendar]
  gsync --> write[create / update each event] --> clean[delete duplicates and orphans]
  one --> finish["_finish: last_attempt_at, last_error, calendar.sync_failed"]
```

- Each Google and Notion call logs one line on failure with the calendar or data source id and the HTTP status, such as `google event not created calendar=... page=... HTTP 403: ...`, and returns None. The sync turns None into an error message.
- A sync result is saved on the org: `calendar_last_attempt_at`, `calendar_last_error` and `calendar_missing_properties`. `GET /api/organizations/<id>/calendar` shows them.
- Grep the logs for `calendar sync` and the org id.

## Known gaps

- `/sync` and `/setup` open their own session and keep the `{"status", "message"}` body of the website instead of `officer_route`.
