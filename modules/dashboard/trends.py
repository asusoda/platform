"""Daily counts of an org's activity for the dashboard charts. Each series counts one day per UTC date."""

import datetime
from collections.abc import Iterable
from dataclasses import dataclass

from core.audit import AuditEntry
from core.time import utcnow
from modules.feeds.models import Feed, FeedRun
from modules.knowledge.models import KnowledgeRun
from modules.organizations import service as organizations
from modules.organizations.models import Organization
from modules.points.models import Points
from modules.points.submodules.store.models import Order

DEFAULT_DAYS = 30
MIN_DAYS = 7
MAX_DAYS = 90


# (time, value, failed)
Row = tuple[datetime.datetime | None, float, bool]


@dataclass(frozen=True)
class Window:
    """The days the charts show: each date as text, oldest first, and the time the first one starts."""

    dates: list[str]
    since: datetime.datetime


def trends(db, org: Organization, days: int = DEFAULT_DAYS) -> dict:
    """One series per chart for the last days days, only for modules the org has on."""
    days = max(MIN_DAYS, min(int(days), MAX_DAYS))
    window = _build_window(days)
    series = _audit_series(db, org, window)
    if organizations.module_enabled(org, "points"):
        series.append(_points_series(db, org, window))
    if organizations.module_enabled(org, "points.store"):
        series.append(_order_series(db, org, window))
    # Knowledge is always on, so its chart shows only when the window has data.
    knowledge = _knowledge_series(db, org, window)
    if knowledge["total"]:
        series.append(knowledge)
    if organizations.module_enabled(org, "feeds"):
        series.append(_feed_series(db, org, window))
    return {"days": days, "series": series, "generated_at": utcnow().isoformat()}


def _build_window(days: int) -> Window:
    """The last days days, today included."""
    first = utcnow().date() - datetime.timedelta(days=days - 1)
    dates = [(first + datetime.timedelta(days=day)).isoformat() for day in range(days)]
    return Window(dates, datetime.datetime.combine(first, datetime.time.min))


def _audit_series(db, org: Organization, window: Window) -> list[dict]:
    """The actions of people and apps, and the job runs. Both are in the audit log."""
    entries = db.query(AuditEntry.created_at, AuditEntry.source, AuditEntry.details).filter(
        AuditEntry.org == org.prefix, AuditEntry.created_at >= window.since
    )
    actions: list[Row] = []
    job_runs: list[Row] = []
    for created_at, source, details in entries:
        if source == "job":
            job_runs.append((created_at, 1, (details or {}).get("result") == "failed"))
        else:
            actions.append((created_at, 1, False))
    return [
        _build_series("actions", "Officer and app actions", "actions", window, actions),
        _build_series("jobs", "Job runs", "runs", window, job_runs),
    ]


def _points_series(db, org: Organization, window: Window) -> dict:
    entries = db.query(Points.timestamp, Points.points).filter(
        Points.organization_id == org.id, Points.timestamp >= window.since, Points.points > 0
    )
    rows = [(timestamp, points or 0, False) for timestamp, points in entries]
    return _build_series("points", "Points given", "points", window, rows)


def _order_series(db, org: Organization, window: Window) -> dict:
    orders = db.query(Order.created_at).filter(Order.organization_id == org.id, Order.created_at >= window.since)
    rows = [(created_at, 1, False) for (created_at,) in orders]
    return _build_series("orders", "Store orders", "orders", window, rows)


def _knowledge_series(db, org: Organization, window: Window) -> dict:
    runs = db.query(KnowledgeRun.started_at, KnowledgeRun.error).filter(
        KnowledgeRun.organization_id == org.id, KnowledgeRun.started_at >= window.since
    )
    rows = [(started_at, 1, bool(error)) for started_at, error in runs]
    return _build_series("knowledge", "Knowledge runs", "runs", window, rows)


def _feed_series(db, org: Organization, window: Window) -> dict:
    runs = (
        db.query(FeedRun.started_at, FeedRun.posted)
        .join(Feed, Feed.id == FeedRun.feed_id)
        .filter(Feed.organization_id == org.id, FeedRun.started_at >= window.since)
    )
    rows = [(started_at, posted or 0, False) for started_at, posted in runs]
    return _build_series("feed_posts", "Webhook posts", "posts", window, rows)


def _build_series(key: str, title: str, unit: str, window: Window, rows: Iterable[Row]) -> dict:
    """The sum of the values of each day. The value of a failed row also counts in the day's failed total."""
    # start with a zero for every day. otherwise a day where nothing happened is missing, and the chart draws a line
    # right over the gap.
    values = dict.fromkeys(window.dates, 0.0)
    failed = dict.fromkeys(window.dates, 0.0)
    for time, value, is_failed in rows:
        day = time.date().isoformat() if time else None
        if day not in values:
            continue
        values[day] += value
        if is_failed:
            failed[day] += value
    return {
        "key": key,
        "title": title,
        "unit": unit,
        "total": sum(values.values()),
        "failed": sum(failed.values()),
        "days": [{"date": date, "value": values[date], "failed": failed[date]} for date in window.dates],
    }
