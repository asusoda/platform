"""Starts and stops pods for their scheduled sessions."""

from core.db import db_connect
from core.jobs import job


@job("godfather.schedule", cron="*/5 * * * *", audit=False)
def schedule() -> None:
    """Start pods before their sessions and stop them after."""
    from modules.godfather import schedule as sessions

    with db_connect.SessionLocal() as db:
        sessions.run(db)
