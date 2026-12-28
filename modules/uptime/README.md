# uptime

Checks public URLs and the health URLs of Hosting apps on a schedule. Keeps each result. Sends `monitor.down` and `monitor.up` when a monitor changes state. Each new Hosting app gets a monitor when the module is on, and a deleted app loses its monitors.

## Files

| File | Holds |
| --- | --- |
| `api.py` | Officer routes to list, add, change, delete and check monitors |
| `service.py` | Monitors with their uptime percents and last checks, the monitors of Hosting apps; declares `uptime:read` and `uptime:manage` |
| `checks.py` | Which monitors are due, one round of checks, state changes and events |
| `probe.py` | One HTTP check. Each URL and redirect must resolve to public addresses, and the connection goes to an address that passed the check (`core/net.py`) |
| `models.py` | Monitors and their checks |
| `jobs.py` | The scheduled checks and the removal of old checks |
| `tools.py` | The `uptime.*` tools |

## Surface

- Routes: `/api/uptime/<org>/monitors` and `/api/uptime/<org>/targets`, behind the `uptime` switch. Officers of the org only.
- Jobs: `uptime.check_due`, schedule `* * * * *`; `uptime.prune`, schedule `50 3 * * *`.
- Tools: `uptime.list`, `uptime.get`, `uptime.targets` (scope `uptime:read`); `uptime.save`, `uptime.check`, `uptime.delete` (confirm) (scope `uptime:manage`). Tools marked confirm run only with `confirm=true`.
- Events: `monitor.down`, `monitor.up`. See [docs/alerts.md](../../docs/alerts.md).
- Tables: `uptime_monitors`, `uptime_checks`.
- Limits: `uptime.monitors` (default 50). The monitor that Hosting adds for a new app is skipped when the org is at the limit. See [docs/limits.md](../../docs/limits.md).

## Flow

```mermaid
flowchart LR
  due["uptime.check_due (every minute)"] --> svc["checks.run_checks(monitors)"] --> probe[probe.py: one HTTP check, public addresses only]
  probe --> row[(uptime_checks)]
  svc --> change{state changed?}
  change -->|yes| ev[monitor.down / monitor.up event] --> alerts
```

- Each check writes a row with status and time. A monitor that never checks: is the module on, is the monitor due?
- A URL that resolves to a private address fails the probe on purpose.
- Old checks are removed by `uptime.prune` at 03:50.

See [docs/modules/uptime.md](../../docs/modules/uptime.md).
