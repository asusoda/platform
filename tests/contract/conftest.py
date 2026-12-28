"""Fixtures for the API contract tests: the Flask app, seeded data, and stand-ins for Discord, Clerk and Notion."""

import copy
import uuid

import pytest

from tests.fakes.http import FakeResponse

OFFICER_DISCORD_ID = "900000000000000001"
MEMBER_DISCORD_ID = "900000000000000002"
MEMBER_EMAIL = "alice@asu.edu"
# The seeded orgs have every sub-module on, as the migration leaves an org that had every feature on
SUBMODULES_ON = {
    "bot.leetcode": True,
    "bot.games": True,
    "points.leaderboard": True,
    "points.checkins": True,
    "points.store": True,
    "knowledge.asu": False,
    "knowledge.web": True,
    "knowledge.asu_signin": True,
    "feeds.jobs": True,
    "feeds.hackathons": True,
}
# The shared sub-modules, which clean_submodules sets back to these values
SHARED_SEED = {"knowledge.asu": False, "feeds.jobs": True, "feeds.hackathons": True}

NOTION_PAGE = {
    "id": "notion-page-1",
    "properties": {
        "Name": {"type": "title", "title": [{"plain_text": "Hack Night", "text": {"content": "Hack Night"}}]},
        "Location": {"type": "select", "select": {"name": "BYENG 210"}},
        "Description": {
            "type": "rich_text",
            "rich_text": [{"plain_text": "Bring a laptop", "text": {"content": "Bring a laptop"}}],
        },
        "Date": {"type": "date", "date": {"start": "2026-10-10T18:00:00-07:00", "end": "2026-10-10T20:00:00-07:00"}},
    },
}


class FakeBot:
    """Stands in for the Discord directory: every caller is a member and an officer."""

    def is_ready(self):
        return True

    def officer_guilds(self, user_id, org_roles):
        return [1001]

    def check_user_membership(self, user_id, guild_id):
        return True

    def check_user_officer_status(self, user_id, guild_id, role_id):
        return True

    def check_role(self, guild_id, role_id, user_id):
        return True

    def list_guilds(self):
        return [{"id": "1001", "name": "SoDA", "icon_url": None}, {"id": "1003", "name": "New Club", "icon_url": None}]

    def get_guild(self, guild_id):
        return next((guild for guild in self.list_guilds() if guild["id"] == str(guild_id)), None)

    def get_guild_roles(self, guild_id):
        return [
            {"id": "2001", "name": "Officer", "color": "#000000", "position": 1, "permissions": 0, "managed": False}
        ]

    def get_display_name(self, guild_id, user_id):
        return "officer"

    def get_member(self, guild_id, user_id):
        return {"user": {"id": str(user_id), "username": "officer"}, "nick": None, "roles": ["2001"]}


def _seed(db_connect):
    from modules.members.models import User, UserOrganizationMembership
    from modules.organizations.models import Organization
    from modules.points.models import Points
    from modules.points.submodules.store.models import Order, OrderItem, Product

    db = db_connect.SessionLocal()
    try:
        soda = Organization(
            name="SoDA",
            prefix="soda",
            guild_id="1001",
            officer_role_id="2001",
            notion_database_id="notion-db-soda",
            is_active=True,
            config={"modules": SUBMODULES_ON},
        )
        ais = Organization(
            name="AI Society",
            prefix="ais",
            guild_id="1002",
            officer_role_id="2002",
            is_active=True,
            config={"modules": SUBMODULES_ON},
        )
        db.add_all([soda, ais])
        db.flush()

        alice = User(
            discord_id=MEMBER_DISCORD_ID,
            username="alice",
            email=MEMBER_EMAIL,
            name="Alice",
            student_id="1200000001",
            uuid=str(uuid.UUID(int=1)),
        )
        bob = User(username="bob", email="bob@asu.edu", name="Bob", student_id="1200000002", uuid=str(uuid.UUID(int=2)))
        db.add_all([alice, bob])
        db.flush()

        db.add_all(
            [
                UserOrganizationMembership(user_id=alice.id, organization_id=soda.id),
                UserOrganizationMembership(user_id=bob.id, organization_id=soda.id),
                Points(user_id=alice.id, organization_id=soda.id, points=50, event="GBM", awarded_by_officer="officer"),
                Points(user_id=bob.id, organization_id=soda.id, points=20, event="GBM", awarded_by_officer="officer"),
            ]
        )
        sticker = Product(organization_id=soda.id, name="Sticker", description="Logo sticker", price=5, stock=100)
        db.add(sticker)
        db.flush()
        order = Order(organization_id=soda.id, user_id=alice.id, total_amount=5, status="pending")
        db.add(order)
        db.flush()
        db.add(
            OrderItem(organization_id=soda.id, order_id=order.id, product_id=sticker.id, quantity=1, price_at_time=5)
        )
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="session")
def app():
    import main
    from core.db import db_connect
    from tests.conftest import create_schema

    create_schema()
    _seed(db_connect)
    setattr(main.app, "auth_bot", FakeBot())  # noqa: B010
    setattr(main.app, "discord_directory", FakeBot())  # noqa: B010
    main.app.config["TESTING"] = True
    return main.app


# Pod images the stand-in registry knows: reference -> godfather-base version (None: no version label).
POD_IMAGES = {
    "ghcr.io/theaisocietyasu/godfather-base:latest": "2.3.0",
    "ghcr.io/theaisocietyasu/godfather-base:2.1.0": "2.1.0",
    "ghcr.io/theaisocietyasu/godfather-base:2.4.0": "2.4.0",
    "ghcr.io/example/custom:1": "2.2.0",
    "nvidia/cuda:12.0": None,
    "example/pod:1": "2.2.0",
    "org/image:1": "2.2.0",
}


def fake_registry(reference):
    """image.resolve without the network: a made-up digest and the version from POD_IMAGES."""
    import hashlib

    from modules.godfather import image

    if reference not in POD_IMAGES:
        raise image.ImageError(f"{reference} was not found, or the image is private. Make it public.")
    digest = "sha256:" + hashlib.sha256(reference.encode()).hexdigest()
    return image.ImageInfo(image.parse(reference).pinned(digest), digest, POD_IMAGES[reference])


def run_queued_jobs(concurrency: int = 1) -> None:
    """Run every queued job on both queues in this process, as the worker does, until none is due.

    A worker with wait=False stops when it finds no job it can take, also while a job waits for the lock of a
    running one, so this starts it again until the queue has no due job.
    """
    from sqlalchemy import text

    from core import jobs
    from core.db import db_connect

    due = text(
        "SELECT count(*) FROM procrastinate_jobs WHERE status = 'todo' AND coalesce(scheduled_at, now()) <= now()"
    )
    for _ in range(20):
        jobs.procrastinate_app().run_worker(
            queues=[jobs.DEFAULT_QUEUE, jobs.HEAVY_QUEUE],
            concurrency=concurrency,
            wait=False,
            install_signal_handlers=False,
            listen_notify=False,
        )
        with db_connect.engine.connect() as connection:
            if not connection.execute(due).scalar():
                return
    raise AssertionError("Jobs are still queued after 20 worker runs")


def clear_queue() -> None:
    from sqlalchemy import text

    from core.db import db_connect

    with db_connect.engine.begin() as connection:
        connection.execute(text("DELETE FROM procrastinate_jobs"))


@pytest.fixture
def run_jobs(app):
    """A function that runs the queued jobs, for a test that checks what a job did."""
    return run_queued_jobs


@pytest.fixture(autouse=True)
def empty_queue(app):
    """Each test starts and ends with no queued jobs, so one test's jobs never run in another."""
    clear_queue()
    yield
    clear_queue()


@pytest.fixture(autouse=True)
def stubs(app, monkeypatch):
    """Replace Clerk, Notion and the image registry with local stand-ins so no test reaches the network.

    Each test starts with no cache.
    """
    from core.cache import cache
    from modules.auth import clerk
    from modules.calendar import service as calendar_service
    from modules.godfather import image

    monkeypatch.setattr(clerk, "verify_clerk_token", lambda token: (MEMBER_EMAIL, {"id": "user_clerk_1"}))
    monkeypatch.setattr(image, "resolve", fake_registry)
    monkeypatch.setattr(calendar_service.get_service().notion_client, "fetch_events", lambda *a, **k: [NOTION_PAGE])
    cache.clear()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def member_client(app):
    """A client whose session holds a Discord login, as after the OAuth callback."""
    client = app.test_client()
    with client.session_transaction() as session:
        session["discord_id"] = MEMBER_DISCORD_ID
    return client


@pytest.fixture(scope="session")
def officer_headers(app):
    from modules.auth.tokens import token_manager

    token = token_manager.generate_token(username="officer", discord_id=OFFICER_DISCORD_ID)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def clerk_headers():
    return {"Authorization": "Bearer clerk-session-token"}


@pytest.fixture
def restore_soda_config(app):
    """Put SoDA's config JSON back after a test that changes it (the contract snapshots read it)."""
    from core.db import db_connect
    from modules.organizations.models import Organization

    db = db_connect.SessionLocal()
    original = copy.deepcopy(db.query(Organization).filter_by(prefix="soda").one().config)
    db.close()
    yield
    with db_connect.SessionLocal() as db:
        db.query(Organization).filter_by(prefix="soda").one().config = original
        db.commit()


def discord_problems(payload: dict) -> list[str]:
    """What Discord would refuse in a webhook body: empty strings, parts over the embed limits, a bad timestamp."""
    import datetime

    problems = []
    for embed in payload.get("embeds", []):
        fields = embed.get("fields", [])
        texts = [embed[key] for key in ("title", "description") if key in embed]
        texts += [embed["footer"]["text"]] if "footer" in embed else []
        texts += [field["name"] for field in fields] + [field["value"] for field in fields]
        if any(value == "" for value in texts) or embed.get("url") == "":
            problems.append("empty string")
        limits = [("title", 256), ("description", 4096)]
        problems += [key for key, most in limits if len(embed.get(key, "")) > most]
        if len(fields) > 25 or any(len(field["name"]) > 256 or len(field["value"]) > 1024 for field in fields):
            problems.append("fields")
        if len(embed.get("footer", {}).get("text", "")) > 2048 or sum(len(text) for text in texts) > 6000:
            problems.append("size")
        if "timestamp" in embed:
            try:
                datetime.datetime.fromisoformat(embed["timestamp"])
            except ValueError:
                problems.append("timestamp")
    return problems


class Sent(list):
    """Messages posted to destinations, as (url, payload). status is the status code the next post gets.

    statuses, when set, gives the status of each next post in turn. A body that Discord would refuse gets 400.
    Reading the list runs the queued jobs first, so each events.deliver job has posted.
    """

    status = 204

    def __init__(self) -> None:
        super().__init__()
        self.statuses: list[int] = []
        self.refused: list[list[str]] = []
        self.kwargs: list[dict] = []

    def wait(self) -> "Sent":
        """Run every queued job, so each events.deliver job has posted."""
        run_queued_jobs()
        return self

    def __len__(self) -> int:
        self.wait()
        return super().__len__()

    def __iter__(self):
        self.wait()
        return super().__iter__()

    def __getitem__(self, index):
        self.wait()
        return super().__getitem__(index)

    def __eq__(self, other) -> bool:
        self.wait()
        return list(super().__iter__()) == other


@pytest.fixture
def sent(app, monkeypatch):
    """Posts to destinations, with events delivered in the test thread. Removes destinations and the log after."""
    from cryptography.fernet import Fernet

    from core import limits, net
    from core.db import db_connect
    from modules.alerts.models import Delivery, Destination

    posts = Sent()

    def post(url, json, **kwargs):
        posts.append((url, json))
        posts.kwargs.append(kwargs)
        problems = discord_problems(json)
        if problems:
            posts.refused.append(problems)
            return FakeResponse({"message": "Invalid Form Body"}, 400)
        status = posts.statuses.pop(0) if posts.statuses else posts.status
        return FakeResponse({"retry_after": 0} if status == 429 else {}, status)

    monkeypatch.setenv("SECRETS_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(net, "post", post)
    monkeypatch.setattr(net, "check_public", lambda url: None)
    yield posts
    posts.wait()
    db = db_connect.SessionLocal()
    db.query(Delivery).delete()
    db.query(Destination).delete()
    db.query(limits.UsageCounter).filter(limits.UsageCounter.key.like("alerts.messages%")).delete(
        synchronize_session=False
    )
    db.commit()
    db.close()
    assert posts.refused == [], "Discord would refuse these bodies"


@pytest.fixture
def clean_submodules(app):
    """Removes every shared sub-module subscription and shared source after the test, and sets the shared switches
    back to the seed.

    Shared sources have no org, so the per-org cleanups of other fixtures leave them, and they are due at once.
    """
    yield
    from sqlalchemy.orm.attributes import flag_modified

    from core.db import db_connect
    from core.submodules import SharedContent, SubmoduleSubscription
    from modules.knowledge.models import KnowledgeChunk, KnowledgeSource, KnowledgeVersion
    from modules.organizations.models import Organization

    db = db_connect.SessionLocal()
    shared = [id.id for id in db.query(KnowledgeSource.id).filter(KnowledgeSource.submodule_id.isnot(None))]
    if shared:
        db.query(KnowledgeChunk).filter(KnowledgeChunk.source_id.in_(shared)).delete(synchronize_session=False)
        db.query(KnowledgeVersion).filter(KnowledgeVersion.source_id.in_(shared)).delete(synchronize_session=False)
        db.query(KnowledgeSource).filter(KnowledgeSource.id.in_(shared)).delete(synchronize_session=False)
    db.query(SubmoduleSubscription).delete()
    db.query(SharedContent).delete()
    for org in db.query(Organization).all():
        config = dict(org.config or {})
        config["modules"] = {**(config.get("modules") or {}), **SHARED_SEED}
        org.config = config
        flag_modified(org, "config")
    db.commit()
    db.close()


@pytest.fixture
def clear_tool_rates(app):
    """Removes the per-minute tool call counts after the test, so its costly calls leave the next test room."""
    yield
    from core import limits
    from core.db import db_connect

    db = db_connect.SessionLocal()
    db.query(limits.UsageCounter).filter(limits.UsageCounter.key.like("tools.%")).delete(synchronize_session=False)
    db.commit()
    db.close()
