"""Uptime monitors: list, add, change and delete them, and the monitors of Hosting apps. No Flask here.

A monitor checks a URL, or the health URL of one of the org's Hosting apps. checks.py runs the checks.
"""

import datetime
import json
import re
from urllib.parse import urlsplit

from sqlalchemy import case, func

from core import events, hosting, limits, net
from core.errors import ServiceError
from core.time import iso, utcnow
from hosting.models import App
from modules.auth import scopes
from modules.organizations import service as organizations
from modules.organizations.models import Organization

from .models import UptimeCheck, UptimeMonitor

scopes.declare("uptime:read", "List uptime monitors, their state, uptime, checks and the apps they can check")
scopes.declare("uptime:manage", "Add, change and delete uptime monitors, and check them now")
events.declare("monitor.down", "Monitors down", "An uptime monitor finds its address down.", "uptime")
events.declare("monitor.up", "Monitors up", "An uptime monitor that was down finds its address up again.", "uptime")

KINDS = ("url", "app")
STATUS_PATTERN = re.compile(r"^([1-5]xx|[1-5][0-9]{2})$")
MAX_IDS = 100  # ids in one bulk call
MAX_NAME = 100
MAX_URL = 500
TIMEOUT_RANGE = (1, 30)
INTERVAL_RANGE = (1, 1440)
RECENT = 30  # checks in the bar of each monitor in a list
HISTORY = 100  # checks in the answer for one monitor
# The fields of a monitor and the value each one has in a new monitor. None must come from the request.
NEW_MONITOR = {
    "name": None,
    "target_kind": "url",
    "target": None,
    "expected_status": "2xx",
    "timeout_seconds": 10,
    "interval_minutes": 5,
    "enabled": True,
}

MONITORS_LIMIT = "uptime.monitors"

limits.declare(
    MONITORS_LIMIT,
    "uptime",
    "Uptime monitors",
    50,
    unit="monitors",
    usage=lambda db, org_id: db.query(UptimeMonitor).filter_by(organization_id=org_id).count(),
)


class UptimeError(ServiceError):
    pass


def list_monitors(db, org_id: int) -> list[dict]:
    """The org's monitors by name, each with its state, uptime over 24 hours and 7 days, and its last checks."""
    monitors = db.query(UptimeMonitor).filter_by(organization_id=org_id).order_by(UptimeMonitor.name).all()
    return _describe_all(db, monitors, RECENT)


def get_monitor(db, org_id: int, monitor_id: int) -> dict:
    """One monitor with its last HISTORY checks."""
    return _describe_all(db, [require_monitor(db, org_id, monitor_id)], HISTORY)[0]


def create_monitor(db, org_id: int, body: dict) -> dict:
    """Add a monitor. Commits."""
    limits.check(db, org_id, MONITORS_LIMIT)
    fields = _parse_fields(db, org_id, body, None)
    _ensure_name_free(db, org_id, fields["name"])
    monitor = UptimeMonitor(organization_id=org_id, **fields)
    db.add(monitor)
    db.commit()
    return _describe_all(db, [monitor], RECENT)[0]


def update_monitor(db, org_id: int, monitor_id: int, body: dict) -> dict:
    """Change a monitor. A new target, a new expected status or a resume clears the state. Commits."""
    monitor = require_monitor(db, org_id, monitor_id)
    fields = _parse_fields(db, org_id, body, monitor)
    _ensure_name_free(db, org_id, fields["name"], monitor_id)
    # if you change the address, the old "down since 3 days" means nothing for the new one. so start fresh.
    reset = (
        fields["target_kind"] != monitor.target_kind
        or fields["target"] != monitor.target
        or fields["expected_status"] != monitor.expected_status
        or (fields["enabled"] and not monitor.enabled)
    )
    for key, value in fields.items():
        setattr(monitor, key, value)
    if reset:
        monitor.state = None
        monitor.state_since = None
    monitor.updated_at = utcnow()
    db.commit()
    return _describe_all(db, [monitor], RECENT)[0]


def delete_monitor(db, org_id: int, monitor_id: int) -> None:
    """Delete a monitor and its checks. Commits."""
    _delete_with_checks(db, [require_monitor(db, org_id, monitor_id)])
    db.commit()


def delete_monitors(db, org_id: int, monitor_ids: list[int]) -> dict:
    """Delete monitors and their checks in one commit. If one id is missing, nothing changes."""
    ids = list(dict.fromkeys(monitor_ids))
    monitors = [require_monitor(db, org_id, monitor_id) for monitor_id in ids]
    _delete_with_checks(db, monitors)
    db.commit()
    return {"deleted": ids}


def require_monitor(db, org_id: int, monitor_id: int) -> UptimeMonitor:
    monitor = db.query(UptimeMonitor).filter_by(organization_id=org_id, id=monitor_id).first()
    if monitor is None:
        raise UptimeError("No monitor with this id", 404)
    return monitor


def _delete_with_checks(db, monitors: list[UptimeMonitor]) -> None:
    ids = [monitor.id for monitor in monitors]
    db.query(UptimeCheck).filter(UptimeCheck.monitor_id.in_(ids)).delete(synchronize_session=False)
    for monitor in monitors:
        db.delete(monitor)


# The monitors of Hosting apps


def list_targets(db, org_id: int) -> list[dict]:
    """The org's Hosting apps that a monitor can check, and the address a check reads for each."""
    apps = db.query(App).filter_by(organization_id=org_id).order_by(App.name).all()
    return [{"name": app.name, "url": _find_app_url(app)} for app in apps]


# you deploy an app and its watched without doing anything. if the limit is full we just skip it, a deploy shouldnt
# fail because of a monitor.
def watch_app(db, org_id: int, name: str) -> None:
    """Add a monitor of a new Hosting app when the org has uptime on and no monitor checks the app. Commits."""
    org = db.get(Organization, org_id)
    if org is None or not organizations.module_enabled(org, "uptime"):
        return
    monitors = db.query(UptimeMonitor).filter_by(organization_id=org_id)
    limit = limits.value(db, org_id, MONITORS_LIMIT)
    if limit is not None and monitors.count() >= limit:
        return
    if _is_name_taken(db, org_id, name):
        return
    if monitors.filter_by(target_kind="app", target=name).first() is not None:
        return
    fields = _parse_fields(db, org_id, {"name": name, "target_kind": "app", "target": name}, None)
    db.add(UptimeMonitor(organization_id=org_id, **fields))
    db.commit()


def forget_app(db, org_id: int, name: str) -> None:
    """Delete the monitors of a Hosting app and their checks. The caller commits."""
    monitors = db.query(UptimeMonitor).filter_by(organization_id=org_id, target_kind="app", target=name).all()
    _delete_with_checks(db, monitors)


def app_url(app: App) -> str:
    """The health URL of the app's pod, else the public url of its manifest. Raises UptimeError when it has none."""
    manifest = json.loads(app.manifest)
    health = manifest.get("health") or {}
    if app.pod_id and health.get("port") and str(health.get("path", "")).startswith("/"):
        try:
            provider = hosting.get(str(app.provider or hosting.DEFAULT))
            return provider.proxy_url(str(app.pod_id), int(health["port"]), str(health["path"]))
        except hosting.ProviderError as error:
            raise UptimeError(error.message) from error
        except hosting.HostingError as error:
            if not manifest.get("url"):
                raise UptimeError(error.message) from error
    if manifest.get("url"):
        return str(manifest["url"])
    raise UptimeError(f"The app {app.name} has no pod and no url yet")


def _find_app_url(app: App) -> str | None:
    try:
        return app_url(app)
    except UptimeError:
        return None


# The fields of a new or changed monitor


def _parse_fields(db, org_id: int, body: dict, monitor: UptimeMonitor | None) -> dict:
    """The checked fields of a new or changed monitor. A missing field keeps its value, or gets the default."""
    fields = {}
    for name, default in NEW_MONITOR.items():
        fields[name] = body.get(name, getattr(monitor, name) if monitor else default)

    fields["name"] = _validate_name(fields["name"])
    if fields["target_kind"] not in KINDS:
        raise UptimeError(f"target_kind must be one of {', '.join(KINDS)}")
    if fields["target_kind"] == "url":
        fields["target"] = _validate_url(fields["target"])
    else:
        _ensure_app_exists(db, org_id, fields["target"])
    if not isinstance(fields["expected_status"], str) or not STATUS_PATTERN.match(fields["expected_status"]):
        raise UptimeError("expected_status must be a status class such as 2xx, or a status code such as 204")
    if not isinstance(fields["enabled"], bool):
        raise UptimeError("enabled must be true or false")
    _validate_int("timeout_seconds", fields["timeout_seconds"], TIMEOUT_RANGE)
    _validate_int("interval_minutes", fields["interval_minutes"], INTERVAL_RANGE)
    return fields


def _validate_name(name: object) -> str:
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME:
        raise UptimeError(f"name must have 1 to {MAX_NAME} characters")
    return name.strip()


def _validate_url(url: object) -> str:
    if not isinstance(url, str) or not url.strip() or len(url.strip()) > MAX_URL:
        raise UptimeError(f"target must be an http or https URL of {MAX_URL} characters or fewer")
    url = url.strip()
    try:
        if urlsplit(url).scheme not in ("http", "https"):
            raise UptimeError("target must be an http or https URL")
        net.check_public(url)
    except net.NoHost:
        # A host that does not resolve now can resolve later. Each check reports it as down.
        pass
    except ValueError as error:
        # NotPublic, and the ValueError of a bad port, IPv6 address or host name
        raise UptimeError(str(error) or "target must be an http or https URL") from error
    return url


def _validate_int(name: str, value: object, bounds: tuple[int, int]) -> None:
    lowest, highest = bounds
    if isinstance(value, bool) or not isinstance(value, int) or not lowest <= value <= highest:
        raise UptimeError(f"{name} must be an integer from {lowest} to {highest}")


def _ensure_app_exists(db, org_id: int, name: object) -> None:
    if not isinstance(name, str) or db.query(App).filter_by(organization_id=org_id, name=name).first() is None:
        raise UptimeError("target must be the name of an app on the Hosting page")


def _ensure_name_free(db, org_id: int, name: str, monitor_id: int | None = None) -> None:
    if _is_name_taken(db, org_id, name, monitor_id):
        raise UptimeError("A monitor with this name exists", 409)


def _is_name_taken(db, org_id: int, name: str, monitor_id: int | None = None) -> bool:
    """Whether another monitor of the org has the name. monitor_id is the monitor that may keep it."""
    query = db.query(UptimeMonitor.id).filter_by(organization_id=org_id, name=name)
    if monitor_id is not None:
        query = query.filter(UptimeMonitor.id != monitor_id)
    return query.first() is not None


# A monitor in a response


def _describe_all(db, monitors: list[UptimeMonitor], limit: int) -> list[dict]:
    now = utcnow()
    ids = [monitor.id for monitor in monitors]
    day = _uptime_percent(db, ids, now - datetime.timedelta(days=1))
    week = _uptime_percent(db, ids, now - datetime.timedelta(days=7))
    rows = []
    for monitor in monitors:
        recent = _recent_checks(db, monitor.id, limit)
        rows.append(_monitor_to_dict(monitor, recent, day.get(monitor.id), week.get(monitor.id)))
    return rows


def _monitor_to_dict(monitor: UptimeMonitor, recent: list[UptimeCheck], day: float | None, week: float | None) -> dict:
    last = recent[-1] if recent else None
    return {
        "id": monitor.id,
        "name": monitor.name,
        "target_kind": monitor.target_kind,
        "target": monitor.target,
        "expected_status": monitor.expected_status,
        "timeout_seconds": monitor.timeout_seconds,
        "interval_minutes": monitor.interval_minutes,
        "enabled": monitor.enabled,
        "state": monitor.state,
        "state_since": iso(monitor.state_since),
        "last_checked_at": iso(monitor.last_checked_at),
        "last_check": check_to_dict(last) if last else None,
        "uptime_24h": day,
        "uptime_7d": week,
        "recent": [check_to_dict(check) for check in recent],
    }


def check_to_dict(check: UptimeCheck) -> dict:
    return {
        "checked_at": iso(check.checked_at),
        "up": check.up,
        "status_code": check.status_code,
        "latency_ms": check.latency_ms,
        "error": check.error,
    }


# no counters that we keep up to date somewhere. just count the rows: 1438 up of 1440 checks -> 99.86%.
def _uptime_percent(db, ids: list[int], since: datetime.datetime) -> dict[int, float]:
    """The percent of checks that were up since a time, for each monitor that has checks in that time."""
    if not ids:
        return {}
    rows = (
        db.query(
            UptimeCheck.monitor_id,
            func.count(UptimeCheck.id),
            func.sum(case((UptimeCheck.up.is_(True), 1), else_=0)),
        )
        .filter(UptimeCheck.monitor_id.in_(ids), UptimeCheck.checked_at >= since)
        .group_by(UptimeCheck.monitor_id)
        .all()
    )
    return {
        int(monitor_id): round(100 * int(up_count or 0) / int(total), 2)
        for monitor_id, total, up_count in rows
        if total
    }


# we need the newest N, but in the order they happened. so sort newest first, take N, and flip it.
def _recent_checks(db, monitor_id: int, limit: int) -> list[UptimeCheck]:
    """The last checks of a monitor, oldest first."""
    rows = (
        db.query(UptimeCheck)
        .filter_by(monitor_id=monitor_id)
        .order_by(UptimeCheck.checked_at.desc(), UptimeCheck.id.desc())
        .limit(limit)
        .all()
    )
    return rows[::-1]
