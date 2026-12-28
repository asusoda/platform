"""Background jobs, on the Procrastinate queue in Postgres.

Modules declare jobs with @job in their jobs.py and start them with defer(). defer() writes a row to
procrastinate_jobs, and the worker process (worker_main.py) runs it, with retries and run history.

A job made with once names the arguments that make a run unique, such as ("org_id",), or () for one
run at a time. While a run with the same values is queued, defer() raises JobBusy, so one org cannot
queue the same job again and again.

A heavy job (crawl, reindex, re-embed, deploy check) goes to the heavy queue and takes the lock
org:<org_id> (org:shared with no org). The worker runs one job of a lock at a time and takes other
jobs past it, so the heavy jobs of one org run one after the other and other orgs go on.

Each job belongs to a module: the part of its name before the first dot, or the module that @job names.
A periodic job of a module that no org has on does not run (set_module_gate). always=True runs it anyway.
"""

# a job is a function that runs later, somewhere else. defer("knowledge.crawl", org_id=3) writes one row in
# postgres, and the worker sees it.
#
# why a queue in postgres and not celery + redis? one less thing to run. and the row is in the same database, so we
# can just ask it with sql what is running right now.

import contextvars
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

from core.errors import ServiceError
from core.log import get_logger

logger = get_logger("jobs")

DEFAULT_QUEUE = "default"
HEAVY_QUEUE = "heavy"
BUSY = "This job is already queued for these arguments. Wait for it to finish"


def _conninfo() -> str:
    """DATABASE_URL as a libpq URL. Procrastinate's psycopg connector does not read SQLAlchemy driver names."""
    from core.config import config

    _, _, rest = config.DATABASE_URL.partition("://")
    return "postgresql://" + rest


@dataclass
class Job:
    name: str
    func: Callable
    cron: str | None
    retry: int
    audit: bool = True
    task: object | None = None
    once: tuple[str, ...] | None = None
    heavy: bool = False
    # The module that owns the job, for the module gate
    module: str = ""
    # Runs on schedule also when no org has the module on
    always: bool = False

    @property
    def queue(self) -> str:
        return HEAVY_QUEUE if self.heavy else DEFAULT_QUEUE


class JobBusy(ServiceError):
    """The same job with the same arguments is already queued."""


JOBS: dict[str, Job] = {}
# The name of the job that runs in this context, for the error log
current_job: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_job", default=None)

_app = None
_open_lock = threading.Lock()
# fn(module) -> bool: whether any org has the module on. None runs every periodic job.
_module_gate: Callable[[str], bool] | None = None


def procrastinate_app():
    """The Procrastinate app, created on first use."""
    global _app
    if _app is None:
        import procrastinate

        _app = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=_conninfo()))
    return _app


def set_module_gate(gate: Callable[[str], bool] | None) -> None:
    """Set the check that a periodic job runs before its body. modules/manifest.load_jobs() sets it."""
    global _module_gate
    _module_gate = gate


def _periodic_enabled() -> bool:
    """JOBS_PERIODIC=false registers periodic jobs without a schedule. The tests set it."""
    return os.environ.get("JOBS_PERIODIC", "true").strip().lower() != "false"


# cron = it runs by itself on a schedule. no cron = it runs when someone calls defer().
def job(
    name: str,
    *,
    cron: str | None = None,
    retry: int = 0,
    audit: bool = True,
    once: tuple[str, ...] | None = None,
    heavy: bool = False,
    module: str | None = None,
    always: bool = False,
):
    """Register a job. `cron` makes it periodic; `retry` is how many times a failure is retried;
    `audit` records each run in the audit log (turn it off for frequent housekeeping);
    `once` names the arguments that make a run unique; `heavy` puts it on the heavy queue with a per-org lock;
    `module` names the module that owns it; `always` skips the module gate (see the module docstring)."""

    def register(func: Callable) -> Callable:
        entry = Job(
            name=name,
            func=func,
            cron=cron,
            retry=retry,
            audit=audit,
            once=once,
            heavy=heavy,
            module=module or name.partition(".")[0],
            always=always,
        )
        entry.task = _periodic_task(entry, cron) if cron else _queued_task(entry)
        JOBS[name] = entry
        return func

    return register


def _periodic_task(entry: Job, cron: str):
    def periodic(timestamp: int) -> None:
        # no org uses the module -> dont bother. no point in checking feeds every few minutes if nobody
        # turned feeds on.
        if gate_open(entry):
            _execute(entry, {})

    app = procrastinate_app()
    task = app.task(name=entry.name, retry=entry.retry, queue=entry.queue, queueing_lock=entry.name)(periodic)
    if _periodic_enabled():
        app.periodic(cron=cron, periodic_id=entry.name)(task)
    return task


def _queued_task(entry: Job):
    def queued(**kwargs) -> None:
        _execute(entry, kwargs)

    return procrastinate_app().task(name=entry.name, retry=entry.retry, queue=entry.queue)(queued)


def gate_open(entry: Job) -> bool:
    """Whether a periodic run of the job goes on. False when no org has the job's module on."""
    if entry.always or _module_gate is None or _module_gate(entry.module):
        return True
    logger.info("job skipped name=%s module=%s no org has it on", entry.name, entry.module)
    return False


def _audit_args(kwargs: dict) -> dict:
    """Small scalar arguments only; file contents and long strings stay out of the audit log."""
    return {
        key: value
        for key, value in kwargs.items()
        if isinstance(value, int | float | bool) or (isinstance(value, str) and len(value) <= 100)
    }


# every job goes through here, so timing, logging, the audit row and the failure alert are written once and not in
# each job. it raises again at the end because the queue has to know it failed, thats how retries work.
def _execute(entry: Job, kwargs: dict) -> None:
    """Run a job, log it, and record it in the audit log. Re-raises so the queue can retry."""
    started = time.monotonic()
    status = "succeeded"
    token = current_job.set(entry.name)
    try:
        entry.func(**kwargs)
        logger.info("job finished name=%s seconds=%.2f", entry.name, time.monotonic() - started)
    except Exception as error:
        status = "failed"
        logger.exception("job failed name=%s", entry.name)
        _send_failure(entry, kwargs, error)
        raise
    finally:
        current_job.reset(token)
        if entry.audit:
            from core.audit import record

            record(
                f"job {entry.name}",
                source="job",
                org=kwargs.get("org_prefix"),
                actor_kind="job",
                actor_id=entry.name,
                details={"result": status, "args": _audit_args(kwargs)},
            )


# careful with loops here: a failed job sends an event, sending an event is also a job, and if THAT fails... so
# events.* jobs dont report themselves.
def _send_failure(entry: Job, kwargs: dict, error: Exception) -> None:
    """Send the job.failed event when the job ran for one org. An events.* job sends none, so it cannot loop."""
    from core import events

    org = kwargs.get("org_id") or kwargs.get("org_prefix")
    if isinstance(org, int | str) and not entry.name.startswith("events."):
        message = events.Message(
            title=f"Job {entry.name} failed",
            text=f"{type(error).__name__}: {error}"[:500],
            fields=tuple((key, str(value)) for key, value in _audit_args(kwargs).items()),
            color=events.RED,
        )
        events.emit(org, "job.failed", message)


# double clicks. someone presses "crawl now" five times -> same name, same org -> same lock -> only the first one
# gets in, the others hear "already queued".
def _queueing_lock(entry: Job, kwargs: dict) -> str | None:
    if entry.once is None:
        return None
    return entry.name + ":" + ":".join(f"{name}={kwargs.get(name)}" for name in entry.once)


# different from the one above. that one stops duplicates in the queue, this one says one heavy job per org at a
# TIME. so one org with 20 crawls waits for itself, and not everyone else for it.
def org_lock(org_id: object) -> str:
    """The lock of a heavy job: one heavy job of an org runs at a time."""
    return f"org:{org_id if org_id is not None else 'shared'}"


def defer(name: str, **kwargs) -> None:
    """Queue a job by name.

    Raises JobBusy when the job has once and a run with the same arguments is queued.
    """
    from procrastinate.exceptions import AlreadyEnqueued

    entry = JOBS[name]
    _open_app()
    options: dict[str, Any] = {}
    queueing_lock = _queueing_lock(entry, kwargs)
    if queueing_lock is not None:
        options["queueing_lock"] = queueing_lock
    if entry.heavy:
        options["lock"] = org_lock(kwargs.get("org_id"))
    task = cast(Any, entry.task)
    if options:
        task = task.configure(**options)
    try:
        task.defer(**kwargs)
    except AlreadyEnqueued as error:
        raise JobBusy(BUSY, 409) from error
    logger.info("job queued name=%s", name)


def _open_app() -> None:
    """Open the app's sync pool for defer() calls from web requests and the CLI. The pool opens once and stays.

    In the worker the async pool is open and sync calls go through it, so nothing opens here. After the async pool
    closes, the next defer() opens a new sync pool.
    """
    app = procrastinate_app()
    with _open_lock:
        connector = app.connector.get_sync_connector()
        if connector is not app.connector:
            connector.open()


def _positive_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip() or str(default)
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a whole number, not {raw!r}") from None
    if value < 1:
        raise ValueError(f"{name} must be 1 or more, not {value}")
    return value


def worker_concurrency() -> dict[str, int]:
    """How many jobs the worker runs at the same time on each queue: WORKER_CONCURRENCY (default 4) and
    WORKER_HEAVY_CONCURRENCY (default 2). Raises ValueError for a value below 1."""
    return {
        DEFAULT_QUEUE: _positive_env("WORKER_CONCURRENCY", 4),
        HEAVY_QUEUE: _positive_env("WORKER_HEAVY_CONCURRENCY", 2),
    }


def queue_counts(db) -> dict[str, int]:
    """Jobs in the queue by status, such as {"todo": 3, "doing": 1}."""
    from sqlalchemy import text

    rows = db.execute(text("SELECT status, count(*) FROM procrastinate_jobs GROUP BY status")).all()
    return {str(status): int(count) for status, count in rows}


def running(db) -> list[dict]:
    """The jobs that run now, by task name and org_id, such as [{"name": "knowledge.reindex", "org_id": 3, "count": 1}]."""
    from sqlalchemy import text

    rows = db.execute(
        text(
            "SELECT task_name, args->>'org_id' AS org_id, count(*) FROM procrastinate_jobs"
            " WHERE status = 'doing' GROUP BY task_name, args->>'org_id' ORDER BY task_name, org_id"
        )
    ).all()
    return [
        {"name": str(name), "org_id": int(org_id) if org_id is not None else None, "count": int(count)}
        for name, org_id, count in rows
    ]
