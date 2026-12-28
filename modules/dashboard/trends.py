"""Daily counts of an org's activity for the dashboard charts. Each series counts one day per UTC date."""

import datetime
from collections.abc import Iterable

from core.audit import AuditEntry
from core.time import utcnow
from modules.feeds.models import Feed, FeedRun
from modules.knowledge.models import KnowledgeRun
from modules.organizations import service as organizations
from modules.organizations.models import Organization
from modules.points.models import Points
from modules.points.submodules.store.models import Order

DEFAULT_DAYS = 30
MAX_DAYS = 90


def _to_day(value: datetime.datetime | None) -> str | None:
    return value.date().isoformat() if value else None


def _build_series(
    key: str, title: str, unit: str, dates: list[str], rows: Iterable[tuple[datetime.datetime | None, float, bool]]
) -> dict:
    """Sums values per day. A row is (time, value, failed); failed rows also count in the day's failed total."""
    # start with a zero for every day. otherwise a day where nothing happened is missing, and the chart draws a line
    # right over the gap.
    values = dict.fromkeys(dates, 0.0)
    failed = dict.fromkeys(dates, 0.0)
    for when, value, bad in rows:
        day = _to_day(when)
        if day not in values:
            continue
        values[day] += value
        if bad:
            failed[day] += value
    return {
        "key": key,
        "title": title,
        "unit": unit,
        "total": sum(values.values()),
        "failed": sum(failed.values()),
        "days": [{"date": date, "value": values[date], "failed": failed[date]} for date in dates],
    }


def trends(db, org: Organization, days: int = DEFAULT_DAYS) -> dict:
    """One series per chart for the last days days, only for modules the org has on."""
    org_id = org.id
    prefix = org.prefix
    days = max(7, min(int(days), MAX_DAYS))
    today = utcnow().date()
    dates = [(today - datetime.timedelta(days=day)).isoformat() for day in range(days - 1, -1, -1)]
    since = datetime.datetime.combine(today - datetime.timedelta(days=days - 1), datetime.time.min)

    def on(name: str) -> bool:
        return organizations.module_enabled(org, name)

    audit_rows = (
        db.query(AuditEntry.created_at, AuditEntry.source, AuditEntry.status, AuditEntry.details)
        .filter(AuditEntry.org == prefix, AuditEntry.created_at >= since)
        .all()
    )
    series = [
        _build_series(
            "actions",
            "Officer and app actions",
            "actions",
            dates,
            ((when, 1, False) for when, source, _, _ in audit_rows if source != "job"),
        ),
        _build_series(
            "jobs",
            "Job runs",
            "runs",
            dates,
            (
                (when, 1, (details or {}).get("result") == "failed")
                for when, source, _, details in audit_rows
                if source == "job"
            ),
        ),
    ]

    if on("points"):
        rows = db.query(Points.timestamp, Points.points).filter(
            Points.organization_id == org_id, Points.timestamp >= since, Points.points > 0
        )
        series.append(
            _build_series(
                "points", "Points given", "points", dates, ((when, points or 0, False) for when, points in rows)
            )
        )
    if on("points.store"):
        rows = db.query(Order.created_at).filter(Order.organization_id == org_id, Order.created_at >= since)
        series.append(_build_series("orders", "Store orders", "orders", dates, ((when, 1, False) for (when,) in rows)))
    # Knowledge is always on, so its chart shows only when the window has data.
    rows = db.query(KnowledgeRun.started_at, KnowledgeRun.error).filter(
        KnowledgeRun.organization_id == org_id, KnowledgeRun.started_at >= since
    )
    series.append(
        _build_series("knowledge", "Knowledge runs", "runs", dates, ((when, 1, bool(error)) for when, error in rows))
    )
    if on("feeds"):
        rows = (
            db.query(FeedRun.started_at, FeedRun.posted, FeedRun.error)
            .join(Feed, Feed.id == FeedRun.feed_id)
            .filter(Feed.organization_id == org_id, FeedRun.started_at >= since)
        )
        series.append(
            _build_series(
                "feed_posts", "Webhook posts", "posts", dates, ((when, posted or 0, False) for when, posted, _ in rows)
            )
        )
    series = [item for item in series if item["key"] != "knowledge" or item["total"]]
    return {"days": days, "series": series, "generated_at": utcnow().isoformat()}
