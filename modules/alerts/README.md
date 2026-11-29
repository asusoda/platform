# alerts

Sends the org's events, such as a failed job or a site that is down, to its destinations. A destination is a Discord webhook with a name and the events it gets: its routes. Feeds post to a destination too. Alerts is a Core module, so it is always on. Activity saves each event as a notification, also when no destination gets it.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Officer routes to list, add, change, delete and test destinations, and to read the deliveries log, at `/alerts` |
| `service.py` | Checks of the name, events and URL; the encrypted URL and its hint; the test message; a delete refused while a feed posts to the destination; the deliveries log |
| `delivery.py` | The one send path: `deliver()` posts a message and logs it, `log_post()` logs a bot post, `send_event()` sends an event to the org's destinations. The kinds (Discord) |
| `models.py` | `Destination` (table `webhooks`) and `Delivery` (table `deliveries`) |
| `jobs.py` | `alerts.prune`; importing it adds the `events.deliver` handler in the worker |
| `tools.py` | The `alerts.*` tools; declares `alerts:manage` |

`core/events.py` has the events that modules declare, `emit()` and the `events.deliver` job.

## Surface

- Routes: `/api/dashboard/<org>/alerts`, `/alerts/<id>`, `/alerts/<id>/test` and `/alerts/deliveries`. Officers of the org only.
- Jobs: `alerts.prune`, schedule `20 4 * * *`, deletes `deliveries` rows older than 30 days.
- Tools: `alerts.list`, `alerts.save`, `alerts.test`, `alerts.delete` (confirm) (scope `alerts:manage`), `alerts.history` (scope `activity:read`). URLs are never returned. Tools marked confirm run only with `confirm=true`.
- Tables: `webhooks` (one row for each destination), `deliveries` (each message sent or tried).
- Limits: `alerts.destinations` (default 20), `alerts.messages` (30 an hour for each event). See [docs/limits.md](../../docs/limits.md).
- Migration `c6e8a0b2d4f6` made it from the `event_webhook` module. An org that had that switch off got its destinations turned off. Migration `a99eddf1ca19` renamed the tools' scope `webhooks:manage` to `alerts:manage`.

## Flow

```mermaid
flowchart LR
  mod[a module] -->|"events.emit(org, event, message)"| job[events.deliver job]
  job --> note[notifications row]
  job --> send[delivery.send_event]
  send --> dest{destinations whose routes have the event}
  dest --> post["deliver(): Discord webhook POST"] --> log[deliveries row]
```

- A missing message: check `deliveries` for the destination. No row means no route has the event; a row with an error has the Discord status.
- The test route (`/alerts/<id>/test`) sends one message through the same `deliver()` path.
- `alerts.messages` caps each event at 30 an hour. Over the cap, the worker logs `event over the hourly limit org=... event=...` and posts nothing.

See [docs/alerts.md](../../docs/alerts.md).
