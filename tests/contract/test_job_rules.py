"""Rules over every job: each periodic job runs on the seed through the queue, each once job refuses a second
queued run, and each job body passes its arguments on to its service."""

import io

import pytest
import requests

from core import jobs
from core.db import db_connect
from modules.manifest import load_jobs
from modules.organizations.models import Organization
from tests.fakes.jobs import run_job

load_jobs()

PERIODIC = sorted(name for name, entry in jobs.JOBS.items() if entry.cron)
ONCE = sorted(name for name, entry in jobs.JOBS.items() if entry.once is not None and not entry.cron)


def _soda_id() -> int:
    db = db_connect.SessionLocal()
    try:
        return db.query(Organization.id).filter_by(prefix="soda").scalar()
    finally:
        db.close()


@pytest.fixture
def no_network(monkeypatch):
    """Every outside HTTP request gets a 503 from here, so a job that checks a site left by another test stays local."""

    def unavailable(self, method, url, *args, **kwargs):
        response = requests.Response()
        response.status_code = 503
        response.url = url
        response._content = b"{}"
        response.raw = io.BytesIO(b"{}")
        return response

    monkeypatch.setattr(requests.Session, "request", unavailable)


@pytest.mark.parametrize("name", PERIODIC)
def test_each_periodic_job_runs_on_the_seed(app, no_network, name):
    """The job succeeds, and so does each job that it queues, such as an event delivery."""
    ran = run_job(name)
    assert ran[0] == (name, "succeeded")
    assert [job for job in ran if job[1] != "succeeded"] == []


@pytest.mark.parametrize("name", ONCE)
def test_a_second_queued_run_of_a_once_job_is_busy(app, name):
    args = dict.fromkeys(jobs.JOBS[name].once or (), 1)
    jobs.defer(name, **args)
    with pytest.raises(jobs.JobBusy):
        jobs.defer(name, **args)


@pytest.fixture
def calls(monkeypatch):
    """Records the calls to the service functions that the job bodies use, in place of the real ones."""
    from hosting import deploys
    from modules.feeds import service as feeds
    from modules.knowledge import crawl, embedder, reembed, shared

    seen: list[tuple] = []
    monkeypatch.setattr(embedder, "for_org", lambda db, org_id: f"embedder:{org_id}")
    monkeypatch.setattr(embedder, "configured", lambda: "embedder:shared")
    monkeypatch.setattr(deploys, "deploying_orgs", lambda db: [_soda_id(), None])
    monkeypatch.setattr(
        deploys,
        "check_deployments",
        lambda db, org_id: seen.append(("check", org_id)) or {"healthy": 1, "failed": 0},
    )
    monkeypatch.setattr(crawl, "due_owners", lambda db: [_soda_id(), None])

    def crawl_due(db, embedder_for, only):
        seen.append(("crawl_due", only, embedder_for(only)))
        return {"crawled": 1}

    monkeypatch.setattr(crawl, "crawl_due", crawl_due)
    monkeypatch.setattr(crawl, "run", lambda db, org_id, key, emb, force: seen.append(("run", org_id, key, emb, force)))
    monkeypatch.setattr(crawl, "reindex", lambda db, org_id, emb: seen.append(("reindex", org_id, emb)) or {})
    monkeypatch.setattr(reembed, "run", lambda db, org_id, emb: seen.append(("reembed", org_id, emb)) or {})
    monkeypatch.setattr(shared, "index_result", lambda db, *args: seen.append(("index", *args)))
    monkeypatch.setattr(
        feeds, "run_now", lambda db, org_id, key, post_existing: seen.append(("feed", org_id, key, post_existing))
    )
    return seen


def test_deployment_check_queues_one_check_for_each_org(calls):
    soda = _soda_id()
    ran = run_job("hosting.check_deployments")
    assert sorted(ran) == sorted(
        [("hosting.check_deployments", "succeeded")] + [("hosting.check_org_deployments", "succeeded")] * 2
    )
    assert sorted(calls, key=str) == sorted([("check", soda), ("check", None)], key=str)


def test_crawl_due_queues_one_crawl_for_each_owner(calls):
    soda = _soda_id()
    ran = run_job("knowledge.crawl_due")
    assert [status for _, status in ran] == ["succeeded"] * 3
    assert sorted(calls, key=str) == sorted(
        [("crawl_due", soda, f"embedder:{soda}"), ("crawl_due", None, "embedder:shared")], key=str
    )


def test_a_dispatch_skips_an_org_whose_job_is_queued(calls):
    from sqlalchemy import text

    soda = _soda_id()
    jobs.defer("knowledge.crawl_org", org_id=soda)
    jobs.defer("hosting.check_org_deployments", org_id=soda)
    jobs.JOBS["knowledge.crawl_due"].func()
    jobs.JOBS["hosting.check_deployments"].func()
    with db_connect.engine.connect() as conn:
        queued = conn.execute(text("SELECT task_name, args->>'org_id' FROM procrastinate_jobs ORDER BY id")).all()
    assert [tuple(row) for row in queued] == [
        ("knowledge.crawl_org", str(soda)),
        ("hosting.check_org_deployments", str(soda)),
        ("knowledge.crawl_org", None),
        ("hosting.check_org_deployments", None),
    ]


@pytest.mark.parametrize(
    ("name", "kwargs", "call"),
    [
        ("knowledge.crawl_source", {"key": "docs", "force": True}, ("run", "{org}", "docs", "embedder:{org}", True)),
        ("knowledge.reindex", {}, ("reindex", "{org}", "embedder:{org}")),
        ("knowledge.reembed", {}, ("reembed", "{org}", "embedder:{org}")),
        ("feeds.run_feed", {"key": "internships"}, ("feed", "{org}", "internships", False)),
    ],
)
def test_an_org_job_passes_its_arguments_on(calls, name, kwargs, call):
    soda = _soda_id()
    assert run_job(name, org_id=soda, **kwargs) == [(name, "succeeded")]
    expected = tuple(
        soda if part == "{org}" else part.format(org=soda) if isinstance(part, str) else part for part in call
    )
    assert calls == [expected]


def test_index_result_writes_with_the_org_embedder(calls):
    soda = _soda_id()
    url = "https://example.edu/hours"
    args = {"org_prefix": "soda", "submodule": "asu", "query_key": "hours", "url": url, "text": "Open at 7."}
    assert run_job("submodules.index_result", org_id=soda, **args) == [("submodules.index_result", "succeeded")]
    assert calls == [("index", soda, "soda", "asu", "hours", url, "Open at 7.", f"embedder:{soda}")]


def test_a_failed_org_job_sends_job_failed(calls, monkeypatch):
    from core import events
    from modules.knowledge import crawl

    def fail(db, org_id, emb):
        raise RuntimeError("the index is locked")

    sent = []
    monkeypatch.setattr(crawl, "reindex", fail)
    monkeypatch.setattr(events, "emit", lambda org, kind, message: sent.append((org, kind, message.title)))
    soda = _soda_id()
    assert run_job("knowledge.reindex", org_id=soda) == [("knowledge.reindex", "failed")]
    assert sent == [(soda, "job.failed", "Job knowledge.reindex failed")]
