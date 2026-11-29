"""Calendar jobs."""

from core.jobs import job


@job("calendar.sync_due", cron="*/15 * * * *", audit=False)
def sync_due() -> None:
    """Sync each org whose schedule (its own, else CALENDAR_SYNC_CRON, else daily at 06:00) fired since its last try."""
    from modules.calendar import service

    service.sync_due()


@job("calendar.sync_all", retry=2)
def sync_all() -> None:
    """Sync every active org with calendar sync turned on, due or not."""
    from modules.calendar import service

    service.sync_all()
