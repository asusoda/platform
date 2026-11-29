"""End to end: each declared event, sent by the code that sends it in production, goes through the events.deliver
job to a strict fake Discord (the sent fixture refuses what Discord refuses). Each one must save a notification,
post one body Discord takes, write a deliveries row and set the destination's last result. No network."""

import datetime
from collections.abc import Callable

import pytest

from core import events
from core.db import db_connect
from tests.contract.conftest import run_queued_jobs

URL = "https://discord.com/api/webhooks/3333333333/e2e-TOKEN"
LONG = "x" * 5000


def _org_id() -> int:
    from modules.organizations.models import Organization

    db = db_connect.SessionLocal()
    try:
        return int(db.query(Organization).filter_by(prefix="ais").one().id)
    finally:
        db.close()


def _error(org_id: int) -> None:
    from modules.dashboard import errors

    group = {"kind": "KeyError", "message": LONG, "source": "api", "org": "ais", "route": "/api/points"}
    errors._alert(group)


def _job_failed(org_id: int) -> None:
    from core import jobs

    def fails(org_prefix: str) -> None:
        raise RuntimeError("the source answered 500")

    jobs.job("test.e2e_fails")(fails)
    try:
        jobs.defer("test.e2e_fails", org_prefix="ais")
        run_queued_jobs()
    finally:
        jobs.JOBS.pop("test.e2e_fails")


def _pod(action: str) -> Callable[[int], None]:
    def run(org_id: int) -> None:
        from modules.godfather import base

        base.announce(org_id, "gpu-1", "pod-abc", action, "officer:1")

    return run


def _root_access(org_id: int) -> None:
    from modules.godfather import connections

    connections.announce_root(org_id, "gpu-1", "pod-abc", "ada")


def _app_deployed(org_id: int) -> None:
    from hosting import deploys
    from hosting.models import App, AppDeployment

    app = App(name="hermes", organization_id=org_id)
    deploys.announce(app, AppDeployment(status="failed", tag="v2", actor=None, error=LONG))


def _order(org_id: int) -> None:
    from types import SimpleNamespace

    from modules.points.submodules.store import service

    service._announce(SimpleNamespace(id=7, total_amount=15), 2, org_id)


def _member(org_id: int) -> None:
    from modules.members import service
    from modules.members.models import User

    service._announce_join(org_id, User(name=None, username=None))


def _crawl_failed(org_id: int) -> None:
    from modules.knowledge import runs

    db = db_connect.SessionLocal()
    try:
        runs.record(db, org_id, "e2e-docs", "crawl", runs.Timer(), error="Timeout after 30 seconds")
        db.rollback()
    finally:
        db.close()


def _monitor(up: bool) -> Callable[[int], None]:
    def run(org_id: int) -> None:
        from modules.uptime import service
        from modules.uptime.models import UptimeCheck, UptimeMonitor

        monitor = UptimeMonitor(name="Website", target="https://example.org", organization_id=org_id)
        check = UptimeCheck(up=up, status_code=None if up else 503, latency_ms=80, error=None if up else "Status 503")
        service._announce(monitor, check)

    return run


def _asu_expired(org_id: int, monkeypatch) -> None:
    from modules.knowledge.submodules.asu_signin import service

    monkeypatch.setattr(service, "_saved", lambda db, org: {"state": {}, "signed_in_by": "officer"})
    monkeypatch.setattr(service, "_save", lambda db, org, value, actor: None)
    db = db_connect.SessionLocal()
    try:
        service._expire(db, org_id, "ais")
    finally:
        db.close()


def _leetcode_failed(org_id: int) -> None:
    from modules.bot.submodules.leetcode import daily

    target = daily.Target(scope=f"org:{org_id}", channel_id=42, role_ping=None, post_time=datetime.time(9))
    db = db_connect.SessionLocal()
    try:
        daily._log_failure(db, target, datetime.date.today(), "Daily LeetCode: Two Sum", "DiscordUnavailable: 503")
    finally:
        db.close()


class FakeNotion:
    """A Notion database with no Date property."""

    def missing_properties(self, data_source_id):
        from modules.calendar.events import PROPERTIES

        return [p for p in PROPERTIES if p.name in ("Date", "Location")]

    def fetch_events(self, *args, **kwargs):
        raise AssertionError("A sync with a missing required property must not read the pages")


def _calendar_failed(org_id: int, monkeypatch) -> None:
    from modules.calendar import service
    from modules.organizations.models import Organization

    monkeypatch.setattr(service.get_service(), "notion_for", lambda db, org: FakeNotion())
    db = db_connect.SessionLocal()
    org = db.get_one(Organization, org_id)
    org.notion_database_id = "notion-e2e"
    db.commit()
    db.close()
    try:
        result = service.get_service().sync_organization_notion_to_google(org_id)
        assert result["status"] == "error"
    finally:
        db = db_connect.SessionLocal()
        org = db.get_one(Organization, org_id)
        org.notion_database_id = None
        org.calendar_last_error = None
        org.calendar_missing_properties = None
        org.calendar_last_attempt_at = None
        db.commit()
        db.close()


# The production code that sends each declared event
CASES: dict[str, Callable] = {
    "errors": _error,
    "job.failed": _job_failed,
    "pod.started": _pod("start"),
    "pod.stopped": _pod("terminate"),
    "pod.root_access": _root_access,
    "app.deployed": _app_deployed,
    "order.created": _order,
    "member.joined": _member,
    "knowledge.crawl_failed": _crawl_failed,
    "monitor.down": _monitor(False),
    "monitor.up": _monitor(True),
    "asu.session_expired": _asu_expired,
    "leetcode.post_failed": _leetcode_failed,
    "calendar.sync_failed": _calendar_failed,
}
NEEDS_MONKEYPATCH = {"asu.session_expired", "calendar.sync_failed"}


def test_every_declared_event_has_a_case(app):
    from modules import manifest

    manifest.load_jobs()
    manifest.load_tools()
    assert set(CASES) == set(events.EVENTS), "Add the code that sends the new event to CASES"


@pytest.fixture
def destination(sent):
    from core import secrets
    from modules.alerts.models import Destination

    db = db_connect.SessionLocal()
    db.query(events.Notification).filter_by(organization_id=_org_id()).delete()
    row = Destination(
        organization_id=_org_id(),
        name="E2E",
        kind="discord",
        url_ciphertext=secrets.encrypt(URL),
        url_hint="discord.com ...3333",
        events=list(CASES),
    )
    db.add(row)
    db.commit()
    destination_id = int(row.id)
    db.close()
    yield destination_id
    db = db_connect.SessionLocal()
    db.query(events.Notification).filter_by(organization_id=_org_id()).delete()
    db.commit()
    db.close()


@pytest.mark.parametrize("event", sorted(CASES))
def test_event_reaches_discord_and_the_log(event, destination, sent, monkeypatch):
    from modules.alerts.models import Delivery, Destination

    org_id = _org_id()
    action = CASES[event]
    if event in NEEDS_MONKEYPATCH:
        action(org_id, monkeypatch)
    else:
        action(org_id)
    sent.wait()

    posts = [payload for url, payload in sent if url == URL]
    assert len(posts) == 1, f"{event} posted {len(posts)} times"
    embed = posts[0]["embeds"][0]
    assert embed["title"] and posts[0]["allowed_mentions"] == {"parse": []}

    db = db_connect.SessionLocal()
    try:
        saved = db.query(events.Notification).filter_by(organization_id=org_id, event=event).all()
        assert len(saved) == 1 and saved[0].title == embed["title"]
        rows = db.query(Delivery).filter_by(organization_id=org_id, source="event", ref=event).all()
        assert [(r.destination_id, r.status, r.error) for r in rows] == [(destination, "sent", None)]
        hook = db.get(Destination, destination)
        assert hook is not None and hook.last_sent_at is not None and hook.last_error is None
    finally:
        db.close()


def test_a_refused_body_is_logged_with_discords_reason(destination, sent):
    from modules.alerts.models import Delivery, Destination

    sent.status = 400
    _pod("start")(_org_id())
    sent.wait()
    db = db_connect.SessionLocal()
    try:
        [row] = db.query(Delivery).filter_by(source="event", ref="pod.started").all()
        assert row.status == "failed" and "status 400" in str(row.error)
        hook = db.get(Destination, destination)
        assert hook is not None and "status 400" in str(hook.last_error)
    finally:
        db.close()


def test_a_rate_limit_waits_once_then_sends(destination, sent):
    from modules.alerts.models import Delivery

    sent.statuses = [429, 204]
    _monitor(False)(_org_id())
    sent.wait()
    assert len([url for url, _ in sent if url == URL]) == 2
    db = db_connect.SessionLocal()
    try:
        [row] = db.query(Delivery).filter_by(source="event", ref="monitor.down").all()
        assert row.status == "sent"
    finally:
        db.close()


def requests_error():
    import requests

    return requests.ConnectionError("refused")


def not_public():
    from core import net

    return net.NotPublic("10.0.0.5 is private")


class _Answer:
    """A response whose json() raises when body is an exception."""

    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self.body = body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


@pytest.mark.parametrize(
    ("answers", "error"),
    [
        ([_Answer(204)], None),
        ([_Answer(429, {"retry_after": "soon"}), _Answer(204)], None),
        ([_Answer(429, ValueError()), _Answer(429, {})], "Discord rate limited the message twice (status 429)"),
        (
            [_Answer(404, {"message": "Unknown Webhook"})],
            "Discord refused the message with status 404: Unknown Webhook",
        ),
        ([_Answer(500, ValueError("not json"))], "Discord refused the message with status 500"),
        ([requests_error()], "Could not reach Discord: ConnectionError"),
        ([not_public()], "The Discord host is not a public address"),
    ],
)
def test_post_reports_each_kind_of_failure(monkeypatch, answers, error):
    from core import events, net
    from modules.alerts import delivery

    queue = list(answers)

    def fake_post(url, json, **kwargs):
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(net, "post", fake_post)
    monkeypatch.setattr(delivery.time, "sleep", lambda seconds: None)
    assert delivery.post("discord", "https://discord.com/api/webhooks/1/x", events.Message(title="Hi")) == error


def test_post_refuses_an_unknown_kind():
    from core import events
    from modules.alerts import delivery

    assert delivery.post("pager", "https://example.org", events.Message(title="Hi")) == "Unknown destination kind pager"


def test_a_destination_that_cannot_be_read_has_no_target(monkeypatch):
    from core import secrets
    from modules.alerts import delivery
    from modules.alerts.models import Destination

    monkeypatch.setattr(secrets, "decrypt", lambda value: None)
    row = Destination(id=1, organization_id=1, kind="discord", url_ciphertext="x")
    assert delivery.target_of(row) is None
