"""The uptime checks: which monitors are due, one check of each, its result and state, and the event on a change.

A check is up when the response status matches expected_status. The first check that is down, and each change between
up and down after it, saves a notification and sends monitor.down or monitor.up to the org's alert destinations. A
first check that is up sends nothing. probe.fetch reads only public addresses. No Flask here.
"""

# the idea is small: every minute, look which monitors are due -> knock on the address -> write down if it was up.
# what makes it useful is WHEN we tell you: only when it changes. nobody wants a message every minute that the site
# is still down.

import datetime
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol

from core import events, hosting
from core.env import env_int
from core.log import get_logger
from core.time import utcnow
from hosting.models import App
from modules.organizations import service as organizations
from modules.organizations.models import Organization

from . import probe, service
from .models import UptimeCheck, UptimeMonitor

logger = get_logger(__name__)

WORKERS = 8  # checks that run at the same time
MAX_ERROR = 500  # characters of an error that a check keeps
# A check is due this much before its interval ends, so that a monitor with a 1 minute interval runs on each tick
DUE_EARLY = datetime.timedelta(seconds=15)
RETENTION_DAYS = env_int("UPTIME_RETENTION_DAYS", 30)


# The checks on a schedule, and one on request


def check_due(db, now: datetime.datetime | None = None) -> dict:
    """Check every due monitor. Commits."""
    monitors = find_due(db, now)
    if not monitors:
        return {"checked": 0, "down": 0}
    results = run_checks(db, monitors, now)
    down = [result for result in results if not result["up"]]
    counts = {"checked": len(results), "down": len(down)}
    logger.info("uptime checks %s", counts)
    return counts


def find_due(db, now: datetime.datetime | None = None) -> list[UptimeMonitor]:
    """Enabled monitors whose interval has passed, in active orgs that have the uptime module on."""
    now = now or utcnow()
    rows = (
        db.query(UptimeMonitor, Organization)
        .join(Organization, Organization.id == UptimeMonitor.organization_id)
        .filter(UptimeMonitor.enabled.is_(True), Organization.is_active.is_(True))
        .order_by(UptimeMonitor.id)
        .all()
    )
    return [monitor for monitor, org in rows if organizations.module_enabled(org, "uptime") and _is_due(monitor, now)]


def _is_due(monitor: UptimeMonitor, now: datetime.datetime) -> bool:
    if monitor.last_checked_at is None:
        return True
    next_check = monitor.last_checked_at + datetime.timedelta(minutes=monitor.interval_minutes)
    return now >= next_check - DUE_EARLY


def check_now(db, org_id: int, monitor_id: int) -> dict:
    """Check one monitor now, enabled or not. Returns the check and the monitor. Commits."""
    monitor = service.require_monitor(db, org_id, monitor_id)
    result = run_checks(db, [monitor])[0]
    check = {key: value for key, value in result.items() if key not in ("id", "name")}
    return {"check": check, "monitor": service.get_monitor(db, org_id, monitor_id)}


def prune(db, now: datetime.datetime | None = None) -> int:
    """Delete checks older than RETENTION_DAYS. Returns the number deleted. Commits."""
    cutoff = (now or utcnow()) - datetime.timedelta(days=RETENTION_DAYS)
    deleted = db.query(UptimeCheck).filter(UptimeCheck.checked_at < cutoff).delete(synchronize_session=False)
    db.commit()
    return int(deleted)


# One round of checks


def run_checks(db, monitors: list[UptimeMonitor], now: datetime.datetime | None = None) -> list[dict]:
    """Check each monitor, save each result and send an event for each change of state. Commits.

    The HTTP requests run in WORKERS threads. The database work stays in this thread.
    """
    now = now or utcnow()
    targets = [_find_target(db, monitor) for monitor in monitors]
    # the checks are only waiting for other servers, so do 8 at a time. one dead site that takes 30 seconds shouldnt
    # hold up the rest. the db session is not made for threads, so everything with db happens before or after this.
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda target: target.check(), targets))

    changed = []
    rows = []
    for monitor, result in zip(monitors, results, strict=True):
        check = _to_check(monitor, result, now)
        db.add(check)
        if _update_state(monitor, check, now):
            changed.append((monitor, check))
        rows.append({"id": monitor.id, "name": monitor.name, **service.check_to_dict(check)})
    db.commit()
    # tell people after the commit, so we never announce something that then isnt saved.
    for monitor, check in changed:
        _announce(monitor, check)
    return rows


def _to_check(monitor: UptimeMonitor, result: probe.Result, now: datetime.datetime) -> UptimeCheck:
    """The row of a result. A result with a status code is up when the code is the expected one."""
    up = bool(result.ok)
    error = result.error
    if result.ok is None and result.status_code is not None:
        up = status_matches(monitor.expected_status, result.status_code)
        if not up:
            error = f"Status {result.status_code}, expected {monitor.expected_status}"
    return UptimeCheck(
        monitor_id=monitor.id,
        checked_at=now,
        up=up,
        status_code=result.status_code,
        latency_ms=result.latency_ms,
        error=error[:MAX_ERROR] if error else None,
    )


def status_matches(expected: str, status: int) -> bool:
    """Whether a status code matches a status class such as 2xx, or one status code."""
    if expected.endswith("xx"):
        return status // 100 == int(expected[0])
    return status == int(expected)


def _update_state(monitor: UptimeMonitor, check: UptimeCheck, now: datetime.datetime) -> bool:
    """Put the check on the monitor. True when people should hear of it."""
    monitor.last_checked_at = now
    before = monitor.state
    state = "up" if check.up else "down"
    if state == before:
        return False
    monitor.state = state
    monitor.state_since = now
    # a brand new monitor thats up is not news. a brand new monitor thats down is.
    return before is not None or state == "down"


def _announce(monitor: UptimeMonitor, check: UptimeCheck) -> None:
    """Send monitor.down or monitor.up for a monitor whose state changed. emit() also saves the notification."""
    fields = [("Target", monitor.target)]
    if check.status_code is not None:
        fields.append(("Status", str(check.status_code)))
    if check.latency_ms is not None:
        fields.append(("Latency", f"{check.latency_ms} ms"))
    if check.error:
        fields.append(("Error", str(check.error)))
    state = "up" if check.up else "down"
    message = events.Message(
        title=f"Monitor {monitor.name} is {state}",
        fields=tuple(fields),
        color=events.GREEN if check.up else events.RED,
    )
    events.emit(monitor.organization_id, f"monitor.{state}", message)


# What a check knocks on


# a monitor can be a url, an app on our own server, or something we cant even reach. each one knows how to check
# itself, so the threads above just call check() and dont care which one it is.
class _Target(Protocol):
    def check(self) -> probe.Result: ...


@dataclass(frozen=True)
class _Url:
    url: str
    timeout_seconds: int

    def check(self) -> probe.Result:
        return probe.fetch(self.url, self.timeout_seconds)


@dataclass(frozen=True)
class _ServerApp:
    """An app on This server. It has a private address, which the HTTP probe refuses, so its provider runs the app's
    own health check: an HTTP path, a TCP connect (None), or its running state ("running")."""

    provider: Any
    pod_id: str
    port: int
    health_check: str | None

    def check(self) -> probe.Result:
        return probe.provider_check(self.provider, self.pod_id, self.port, self.health_check)


@dataclass(frozen=True)
class _NoAddress:
    error: str

    def check(self) -> probe.Result:
        return probe.Result(error=self.error)


def _find_target(db, monitor: UptimeMonitor) -> _Target:
    if monitor.target_kind == "url":
        return _Url(monitor.target, monitor.timeout_seconds)
    app = db.query(App).filter_by(organization_id=monitor.organization_id, name=monitor.target).first()
    if app is None:
        return _NoAddress(f"No app named {monitor.target} on the Hosting page")
    if app.pod_id and app.provider == "server":
        health = json.loads(app.manifest).get("health") or {}
        health_check = "running" if health.get("running") else health.get("path")
        return _ServerApp(hosting.get("server"), str(app.pod_id), int(health.get("port") or 0), health_check)
    try:
        return _Url(service.app_url(app), monitor.timeout_seconds)
    except service.UptimeError as error:
        return _NoAddress(error.message)
