"""Jobs go through the Procrastinate queue: heavy jobs take a per-org lock, and periodic jobs pass the module gate."""

import io
import threading
import time

import pytest
from sqlalchemy.orm.attributes import flag_modified

from tests.contract.conftest import MEMBER_EMAIL, run_queued_jobs


def test_modules_register_their_jobs(app):
    from core import jobs

    assert jobs.JOBS["auth.cleanup_tokens"].cron == "0 * * * *"
    assert jobs.JOBS["points.import_event_csv"].cron is None
    assert "calendar.sync_all" in jobs.JOBS
    heavy = {name for name, entry in jobs.JOBS.items() if entry.heavy}
    assert heavy == {
        "knowledge.crawl_org",
        "knowledge.crawl_source",
        "knowledge.reindex",
        "knowledge.reembed",
        "hosting.check_org_deployments",
    }
    assert jobs.JOBS["leetcode.post_daily"].module == "bot.leetcode"
    assert jobs.JOBS["uptime.prune"].always


def _csv_points():
    from core.db import db_connect
    from modules.points.models import Points

    with db_connect.SessionLocal() as db:
        total = 0.0
        for row in db.query(Points).filter_by(event="CSV Night").all():
            assert row.points is not None
            total += row.points
        return total


def test_csv_upload_awards_points_through_a_job(client, officer_headers, run_jobs):
    csv_body = f"First Name,Last Name,Email,Checked-In Date\nAlice,A,{MEMBER_EMAIL},2026-10-01\n"
    response = client.post(
        "/api/points/soda/uploadEventCSV",
        data={"file": (io.BytesIO(csv_body.encode()), "event.csv"), "event_name": "CSV Night", "event_points": "4"},
        headers=officer_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 202, response.get_data(as_text=True)
    assert _csv_points() == 0
    run_jobs()
    assert _csv_points() == 4


def test_queued_job_runs_in_the_worker(app, run_jobs):
    from core import jobs

    seen = []
    jobs.job("test.queued", retry=1)(lambda value: seen.append(value))
    try:
        assert jobs.defer("test.queued", value=7) is None
        assert seen == []
        run_jobs()
    finally:
        jobs.JOBS.pop("test.queued")
    assert seen == [7]


@pytest.fixture
def uptime_off_everywhere(app):
    """Every org has uptime off. The old configs come back after the test."""
    from core.db import db_connect
    from modules.organizations.models import Organization

    db = db_connect.SessionLocal()
    saved = {}
    for org in db.query(Organization).all():
        saved[org.id] = org.config
        modules = dict((org.config or {}).get("modules") or {}) | {"uptime": False}
        org.config = dict(org.config or {}) | {"modules": modules}
        flag_modified(org, "config")
    db.commit()

    def turn_on(prefix: str) -> None:
        org = db.query(Organization).filter_by(prefix=prefix).one()
        config = dict(org.config or {})
        org.config = config | {"modules": dict(config.get("modules") or {}) | {"uptime": True}}
        flag_modified(org, "config")
        db.commit()

    yield turn_on
    for org in db.query(Organization).all():
        org.config = saved[org.id]
        flag_modified(org, "config")
    db.commit()
    db.close()


def _periodic(name: str, **options):
    """Register a periodic test job that records its runs, and return the runs and the job's task."""
    from core import jobs

    runs: list[int] = []
    jobs.job(name, cron="* * * * *", audit=False, **options)(lambda: runs.append(1))
    return runs, jobs.JOBS[name].task


def test_a_periodic_job_runs_only_while_an_org_has_its_module_on(uptime_off_everywhere):
    from core import jobs

    runs, task = _periodic("uptime.test_gate")
    core_runs, core_task = _periodic("audit.test_gate")
    always_runs, always_task = _periodic("uptime.test_always", always=True)
    try:
        for each in (task, core_task, always_task):
            each(timestamp=0)
        assert runs == []  # no org has uptime on
        assert core_runs == [1]  # a Core module is always on
        assert always_runs == [1]
        uptime_off_everywhere("soda")
        task(timestamp=0)
        assert runs == [1]
    finally:
        for name in ("uptime.test_gate", "audit.test_gate", "uptime.test_always"):
            jobs.JOBS.pop(name)


def test_heavy_jobs_of_one_org_run_one_at_a_time_and_other_orgs_go_on(app):
    from core import jobs

    spans: list[tuple[int | None, float, float]] = []
    lock = threading.Lock()

    def heavy(org_id: int | None, number: int) -> None:
        start = time.monotonic()
        time.sleep(0.5)
        with lock:
            spans.append((org_id, start, time.monotonic()))

    jobs.job("test.heavy", heavy=True, audit=False)(heavy)
    try:
        jobs.defer("test.heavy", org_id=1, number=1)
        jobs.defer("test.heavy", org_id=1, number=2)
        jobs.defer("test.heavy", org_id=2, number=1)
        jobs.defer("test.heavy", org_id=None, number=1)
        run_queued_jobs(concurrency=4)
    finally:
        jobs.JOBS.pop("test.heavy")

    assert sorted(org for org, _, _ in spans if org is not None) == [1, 1, 2]
    (a_start, a_end), (b_start, b_end) = sorted((start, end) for org, start, end in spans if org == 1)
    assert b_start >= a_end  # the second job of org 1 waited for the first
    others = [(start, end) for org, start, end in spans if org != 1]
    assert len(others) == 2 and all(
        start < a_end and end > a_start for start, end in others
    )  # org 2 and shared ran meanwhile


def test_heavy_jobs_use_the_heavy_queue_and_an_org_lock(app):
    from sqlalchemy import text

    from core import jobs
    from core.db import db_connect

    jobs.job("test.heavy_row", heavy=True, audit=False)(lambda org_id: None)
    try:
        jobs.defer("test.heavy_row", org_id=5)
        jobs.defer("test.heavy_row", org_id=None)
    finally:
        jobs.JOBS.pop("test.heavy_row")
    with db_connect.engine.connect() as connection:
        rows = connection.execute(
            text("SELECT queue_name, lock FROM procrastinate_jobs WHERE task_name = 'test.heavy_row' ORDER BY id")
        ).all()
    assert [tuple(row) for row in rows] == [("heavy", "org:5"), ("heavy", "org:shared")]


@pytest.mark.parametrize(
    ("env", "value"),
    [({}, {"default": 4, "heavy": 2}), ({"WORKER_CONCURRENCY": "8", "WORKER_HEAVY_CONCURRENCY": "1"}, None)],
)
def test_worker_concurrency_comes_from_the_environment(monkeypatch, env, value):
    from core import jobs

    monkeypatch.delenv("WORKER_CONCURRENCY", raising=False)
    monkeypatch.delenv("WORKER_HEAVY_CONCURRENCY", raising=False)
    for key, raw in env.items():
        monkeypatch.setenv(key, raw)
    assert jobs.worker_concurrency() == (value or {"default": 8, "heavy": 1})


@pytest.mark.parametrize("raw", ["0", "-2", "many"])
def test_worker_concurrency_below_one_is_refused(monkeypatch, raw):
    import worker_main
    from core import jobs

    monkeypatch.setenv("WORKER_CONCURRENCY", raw)
    with pytest.raises(ValueError, match="WORKER_CONCURRENCY"):
        jobs.worker_concurrency()
    assert worker_main.main() == 1


def test_running_lists_the_jobs_that_run_now(app):
    from sqlalchemy import text

    from core import jobs
    from core.db import db_connect

    jobs.job("test.running", audit=False)(lambda org_id: None)
    try:
        jobs.defer("test.running", org_id=3)
    finally:
        jobs.JOBS.pop("test.running")
    with db_connect.engine.begin() as connection:
        connection.execute(text("UPDATE procrastinate_jobs SET status = 'doing' WHERE task_name = 'test.running'"))
    with db_connect.SessionLocal() as db:
        assert {"name": "test.running", "org_id": 3, "count": 1} in jobs.running(db)
        assert jobs.queue_counts(db).get("doing", 0) >= 1
