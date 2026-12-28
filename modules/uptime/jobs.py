"""Uptime checks on a schedule, and the daily removal of old checks."""

from core.db import db_connect
from core.jobs import job


@job("uptime.check_due", cron="* * * * *", audit=False)
def check_due() -> None:
    """Check every enabled monitor whose interval has passed."""
    from modules.uptime import service

    with db_connect.SessionLocal() as db:
        service.check_due(db)


@job("uptime.prune", cron="50 3 * * *", always=True)
def prune() -> None:
    """Delete checks older than UPTIME_RETENTION_DAYS (default 30)."""
    from modules.uptime import service

    with db_connect.SessionLocal() as db:
        service.prune(db)
