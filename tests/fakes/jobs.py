"""Run a job the way the worker does, so it goes through core.jobs.execute: logged, audited, gated."""

from sqlalchemy import text


def run_job(name: str, **kwargs) -> list[tuple[str, str]]:
    """Queue the job, run the queue until no job is due, and return (task name, status) of every job that ran.

    A periodic job takes the timestamp argument that the scheduler gives it.
    """
    from core import jobs
    from core.db import db_connect
    from tests.contract.conftest import run_queued_jobs

    if jobs.JOBS[name].cron and not kwargs:
        kwargs = {"timestamp": 0}
    jobs.defer(name, **kwargs)
    run_queued_jobs()
    with db_connect.engine.connect() as connection:
        rows = connection.execute(text("SELECT task_name, status FROM procrastinate_jobs ORDER BY id")).all()
    return [(str(task), str(status)) for task, status in rows]
