# calendar

Syncs an org's Notion events database to its Google Calendar, and serves the org's published events, past and upcoming. Each org can use its own Notion token and Google service account as org secrets.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Open events, officer sync and setup, sync of all orgs, and legacy routes that return errors |
| `service.py` | `MultiOrgCalendarService`, `list_events`, `sync_organization`, `setup_calendar`, `sync_all`, the schedule (`sync_due`), the calendar settings; declares `calendar:read`, `calendar:manage` and the `calendar.sync_failed` event |
| `integrations.py` | The Notion and Google integrations, their keys and tests |
| `clients/` | `GoogleCalendarClient` (`google.py`) and `NotionCalendarClient` (`notion.py`) |
| `sync.py` | Makes a Google Calendar match the Notion events |
| `events.py`, `dates.py` | `CalendarEventDTO`, the Notion properties the sync reads (`PROPERTIES`) and their reads; `DateParser` |
| `errors.py`, `tracing.py` | `APIErrorHandler` for Google and Notion errors; Sentry spans |
| `models.py`, `tools.py`, `jobs.py` | The event link table; the `calendar.events` and `calendar.*` tools; the sync jobs |

## Surface

- Routes: `/api/calendar`, behind the `calendar` switch. `/<org_prefix>/events` is open. `/<org_prefix>/sync` and `/setup` need an officer of the org. `/sync-all` needs a platform token. `/debug/organizations` needs an officer of any org.
- Jobs: `calendar.sync_due`, every 15 minutes, syncs each org whose schedule fired since its last try: `calendar_sync_cron`, else `CALENDAR_SYNC_CRON`, else `0 6 * * *`, in `TIMEZONE`. `calendar.sync_all` syncs every org with sync on, only when run by hand.
- Events: `calendar.sync_failed`, with the missing Notion properties. See [docs/alerts.md](../../docs/alerts.md).
- Tools: `calendar.events`, `calendar.settings` (scope `calendar:read`); `calendar.update_settings`, `calendar.sync`, `calendar.setup` (scope `calendar:manage`).
- Tables: `calendar_event_links` (not used by the sync).

See [docs/modules/calendar.md](../../docs/modules/calendar.md).

## Known gaps

- `/sync-all` queries the orgs in the view.
- Views use `error_handler` and open their own session. They do not use `officer_route`.
