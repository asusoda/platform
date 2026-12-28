"""Feeds: read a source on a schedule and post new items to an alert destination (a Discord webhook). No Flask here.

The kinds of feed are github_jobs (github_jobs.py: the job table of a GitHub README) and hackathons
(hackathons.py: Hack Club, Euro-Hackathons and Hackalist). Each kind belongs to a sub-module, feeds.jobs and
feeds.hackathons; when the org has it off, its feeds are hidden and do not run. The presets are the FEEDS of the
sub-modules the org has on.

A feed's first run records every current item without posting, so turning a feed on does not
flood the channel. Later runs post items not seen before, through the alerts send path (modules/alerts/delivery.py),
which logs each post in deliveries. The URL is the destination's, encrypted with SECRETS_KEY and never returned
by a route. A feed made before destinations has the org secret alert_webhook_<key>.
"""

import datetime
import re
import time
from typing import cast

import requests
from sqlalchemy.exc import IntegrityError

from core import events, limits, secrets, submodules
from core.errors import ServiceError
from core.log import get_logger
from core.time import utcnow
from modules.alerts import delivery
from modules.alerts.models import Destination
from modules.auth import scopes
from modules.feeds import github_jobs as jobs_table
from modules.feeds import hackathons
from modules.manifest import load_submodules
from modules.organizations import service as organizations
from modules.organizations.models import Organization

from .models import Feed, FeedPost, FeedRun
from .types import Item, SourceError

logger = get_logger("feeds")

scopes.declare("feeds:manage", "List, create, change, run and delete the org's feeds")

KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
WEBHOOK_PATTERN = re.compile(r"^https://(?:discord|discordapp)\.com/api/webhooks/\d+/[\w-]+$")
SECRET_PREFIX = "alert_webhook_"  # nosec B105 - a secret name prefix, not a value
KINDS = {"github_jobs": jobs_table, "hackathons": hackathons}
# The sub-module that each kind of feed belongs to
KIND_MODULES = {"github_jobs": "feeds.jobs", "hackathons": "feeds.hackathons"}
MAX_POSTS_PER_RUN = 25
POST_GAP_SECONDS = 0.5
RUNS_KEPT = 50  # runs kept per feed; older ones are deleted
HISTORY_ITEMS = 50
COLORS = {"github_jobs": 0x3447EB, "hackathons": 0x9B59B6}
USER_AGENT = "PlatformFeeds/1.0"

secrets.declare_prefix(SECRET_PREFIX, "Discord webhook URL a feed posts to")

FEEDS_LIMIT = "feeds.feeds"
limits.declare(
    FEEDS_LIMIT,
    "feeds",
    "Feeds",
    20,
    unit="feeds",
    usage=lambda db, org_id: db.query(Feed).filter_by(organization_id=org_id).count(),
)


class FeedError(ServiceError, ValueError):
    pass


def http_get(url: str) -> str:
    """GET a source URL and return its text. Raises SourceError on any failure."""
    try:
        response = requests.get(url, timeout=15, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except requests.RequestException as error:
        raise SourceError(f"{url}: {error}") from error
    return response.text


def _message(item: Item, kind: str, now: datetime.datetime) -> events.Message:
    """The alert message for an item."""
    return events.Message(
        title=item.title,
        fields=tuple(item.fields),
        url=item.url,
        color=COLORS.get(kind, 0),
        footer=item.footer,
        timestamp=now.isoformat() + "Z",
    )


def _secret_name(key: str) -> str:
    return SECRET_PREFIX + key


def _destination(db, org_id: int, destination_id: int | None) -> Destination | None:
    if destination_id is None:
        return None
    return db.query(Destination).filter_by(organization_id=org_id, id=destination_id).first()


def _target(db, feed: Feed) -> delivery.Target | None:
    """Where the feed posts: its alert destination, else the older alert_webhook_<key> secret."""
    org_id = int(feed.organization_id)
    if feed.destination_id is not None:
        row = _destination(db, org_id, feed.destination_id)
        return delivery.target_of(row) if row is not None and row.enabled else None
    url = secrets.get_secret(db, org_id, _secret_name(feed.key))
    return delivery.Target("discord", url, None, org_id) if url else None


def kinds_on(db, org_id: int) -> set[str]:
    """The kinds of feed whose module is on for the org."""
    org = db.get(Organization, org_id)
    if org is None:
        return set()
    return {kind for kind, module in KIND_MODULES.items() if organizations.module_enabled(org, module)}


def _find(db, org_id: int, key: str) -> Feed:
    feed = db.query(Feed).filter_by(organization_id=org_id, key=key).first()
    if feed is None or feed.kind not in kinds_on(db, org_id):
        raise FeedError("No feed with that key", 404)
    return feed


def describe(db, feed: Feed) -> dict:
    posted = db.query(FeedPost).filter_by(feed_id=feed.id, posted=True).count()
    return {
        "key": feed.key,
        "kind": feed.kind,
        "config": feed.config,
        "every_hours": feed.every_hours,
        "enabled": feed.enabled,
        "destination_id": feed.destination_id,
        "webhook_set": _target(db, feed) is not None,
        "seeded_at": feed.seeded_at.isoformat() if feed.seeded_at else None,
        "last_run_at": feed.last_run_at.isoformat() if feed.last_run_at else None,
        "last_error": feed.last_error,
        "posted": posted,
    }


def list_feeds(db, org_id: int) -> list[dict]:
    on = kinds_on(db, org_id)
    feeds = db.query(Feed).filter_by(organization_id=org_id).order_by(Feed.key).all()
    return [describe(db, feed) for feed in feeds if feed.kind in on]


def presets(db, org_id: int) -> list[dict]:
    """The feeds that the org's feeds sub-modules offer, with the kind and config to create each, and whether the
    org has the key."""
    org = db.get(Organization, org_id)
    if org is None:
        return []
    load_submodules()
    on = kinds_on(db, org_id)
    have = {key for (key,) in db.query(Feed.key).filter_by(organization_id=org_id)}
    return [
        {
            "module": submodule.module,
            "submodule": submodule.name,
            "submodule_key": submodule.key,
            "submodule_title": submodule.title,
            "key": feed.key,
            "title": feed.title,
            "description": feed.description,
            "kind": feed.kind,
            "config": KINDS[feed.kind].validate(dict(feed.config)),
            "every_hours": feed.every_hours,
            "added": feed.key in have,
        }
        for submodule in submodules.of("feeds")
        if organizations.module_enabled(org, submodule.key)
        for feed in submodules.attribute(submodule.key, "FEEDS", ())
        if feed.kind in on
    ]


def get_feed(db, org_id: int, key: str) -> dict:
    return describe(db, _find(db, org_id, key))


def put_feed(db, org_id: int, key: str, body: dict, actor: str | None = None) -> tuple[dict, bool]:
    """Create or update a feed. Returns (feed, created). Commits."""
    if not KEY_PATTERN.match(key):
        raise FeedError("key must be lowercase letters, digits and dashes, up to 40 characters")
    feed = db.query(Feed).filter_by(organization_id=org_id, key=key).first()
    created = feed is None
    if created:
        # The org row stays locked until the commit, so two new feeds cannot both pass the limit
        db.query(Organization.id).filter_by(id=org_id).with_for_update().first()
        limits.check(db, org_id, FEEDS_LIMIT)
    kind = body.get("kind", feed.kind if feed else None)
    if kind not in KINDS:
        raise FeedError(f"kind must be one of {', '.join(KINDS)}")
    if kind not in kinds_on(db, org_id):
        raise FeedError(f"The {KIND_MODULES[kind]} feature is off for this organization", 404)
    if feed is not None and kind != feed.kind:
        raise FeedError("A feed's kind cannot change; delete it and create a new one", 409)
    try:
        config = KINDS[kind].validate(body.get("config", feed.config if feed else {}) or {})
    except ValueError as error:
        raise FeedError(str(error)) from error
    every_hours = body.get("every_hours", feed.every_hours if feed else 3)
    if not isinstance(every_hours, int) or not 1 <= every_hours <= 168:
        raise FeedError("every_hours must be an integer from 1 to 168")
    enabled = body.get("enabled", feed.enabled if feed else True)
    if not isinstance(enabled, bool):
        raise FeedError("enabled must be true or false")
    webhook = body.get("webhook_url")
    if webhook is not None and not WEBHOOK_PATTERN.match(str(webhook)):
        raise FeedError("webhook_url must be a Discord webhook URL")
    destination_id = body.get("destination_id", feed.destination_id if feed else None)
    if "destination_id" in body and destination_id is not None:
        destination = (
            _destination(db, org_id, destination_id)
            if isinstance(destination_id, int) and not isinstance(destination_id, bool)
            else None
        )
        if destination is None or destination.kind != "discord":
            raise FeedError("destination_id must be the id of a Discord destination on the Alerts page")
    if (created or "destination_id" in body) and webhook is None and destination_id is None:
        raise FeedError("destination_id is required for a new feed")
    if "destination_id" in body and destination_id is not None:
        # One route per feed: the destination replaces an older webhook secret
        secrets.delete_secret(db, org_id, _secret_name(key))
    elif webhook is not None:
        destination_id = None
        try:
            secrets.set_secret(db, org_id, _secret_name(key), webhook, updated_by=actor)
        except secrets.SecretsError as error:
            raise FeedError(str(error), 503) from error
    if feed is None:
        feed = Feed(organization_id=org_id, key=key, kind=kind)
        db.add(feed)
    feed.config = config
    feed.destination_id = destination_id
    feed.every_hours = every_hours
    feed.enabled = enabled
    db.commit()
    return describe(db, feed), created


def delete_feed(db, org_id: int, key: str) -> None:
    """Delete a feed, its posted items and its webhook secret. Commits."""
    feed = _find(db, org_id, key)
    db.query(FeedPost).filter_by(feed_id=feed.id).delete()
    db.query(FeedRun).filter_by(feed_id=feed.id).delete()
    db.delete(feed)
    db.commit()
    secrets.delete_secret(db, org_id, _secret_name(key))


# the whole thing: read the source -> which items did we never see -> post them. "seen" is just a table with one row
# per item.
def run(db, feed: Feed, post_existing: bool = False) -> dict:
    """Read the feed's source and post new items. Commits.

    On the first run, items are recorded without posting unless post_existing is true.
    """
    started = time.monotonic()
    feed.last_run_at = utcnow()
    target = _target(db, feed)
    if target is None:
        return _fail(db, feed, "No destination, the destination is off, or SECRETS_KEY is missing", started)
    try:
        items = _read(feed)
    except SourceError as e:
        return _fail(db, feed, str(e), started)
    # only ask for the keys we have right now, not for everything we ever posted.
    seen = {
        item_key
        for (item_key,) in db.query(FeedPost.item_key).filter(
            FeedPost.feed_id == feed.id, FeedPost.item_key.in_([found.key for found in items])
        )
    }
    new = list({found.key: found for found in items if found.key not in seen}.values())
    seeding = feed.seeded_at is None and not post_existing
    posted = 0
    error = None
    db.commit()
    for item in new:
        if not seeding and posted >= MAX_POSTS_PER_RUN:
            break
        # write first, then post. the other way around: post, crash, and next time we dont know that we already
        # posted it.
        # The row is written before the post. A run that runs at the same time gets the unique key error and skips it.
        row = FeedPost(feed_id=feed.id, item_key=item.key, title=item.title[:300], posted=not seeding)
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        if seeding:
            continue
        error = delivery.deliver(db, target, _message(item, str(feed.kind), utcnow()), "feed", str(feed.key))
        if error:
            # Unposted items stay new and go out on the next run
            db.delete(row)
            db.commit()
            break
        posted += 1
        time.sleep(POST_GAP_SECONDS)
    if feed.seeded_at is None:
        feed.seeded_at = utcnow()
    feed.last_error = error
    _record(db, feed, started, found=len(items), new=len(new), posted=posted, recorded=seeding, error=error)
    db.commit()
    result = {"key": feed.key, "found": len(items), "new": len(new), "posted": posted, "recorded": seeding}
    if error:
        result["error"] = error
    logger.info("feed run org=%s %s", feed.organization_id, result)
    return result


def _read(feed: Feed) -> list[Item]:
    config = cast(dict, feed.config) or {}
    if feed.kind == "github_jobs":
        return jobs_table.fetch(config, http_get, utcnow().date())
    if feed.kind == "hackathons":
        return hackathons.fetch(config, http_get, utcnow())
    raise SourceError(f"Unknown feed kind {feed.kind}")


def _fail(db, feed: Feed, message: str, started: float) -> dict:
    feed.last_error = message[:1000]
    _record(db, feed, started, error=message)
    db.commit()
    logger.warning("feed failed org=%s key=%s: %s", feed.organization_id, feed.key, message)
    return {"key": feed.key, "error": message}


def _record(db, feed: Feed, started: float, error: str | None = None, **counts) -> None:
    """Add a run row for the feed and delete its runs beyond RUNS_KEPT. The caller commits."""
    db.add(
        FeedRun(
            feed_id=feed.id,
            started_at=feed.last_run_at,
            duration_ms=int((time.monotonic() - started) * 1000),
            error=error[:1000] if error else None,
            **counts,
        )
    )
    db.flush()
    old = (
        db.query(FeedRun.id)
        .filter(FeedRun.feed_id == feed.id)
        .order_by(FeedRun.started_at.desc(), FeedRun.id.desc())
        .offset(RUNS_KEPT)
        .all()
    )
    if old:
        db.query(FeedRun).filter(FeedRun.id.in_([run_id for (run_id,) in old])).delete(synchronize_session=False)


def history(db, org_id: int, key: str) -> dict:
    """The feed's recent runs and the items it posted or recorded, newest first."""
    feed = _find(db, org_id, key)
    runs = (
        db.query(FeedRun)
        .filter_by(feed_id=feed.id)
        .order_by(FeedRun.started_at.desc(), FeedRun.id.desc())
        .limit(RUNS_KEPT)
        .all()
    )
    items = (
        db.query(FeedPost)
        .filter_by(feed_id=feed.id)
        .order_by(FeedPost.created_at.desc(), FeedPost.id.desc())
        .limit(HISTORY_ITEMS)
        .all()
    )
    return {
        "runs": [
            {
                "started_at": run.started_at.isoformat(),
                "duration_ms": run.duration_ms,
                "found": run.found,
                "new": run.new,
                "posted": run.posted,
                "recorded": run.recorded,
                "error": run.error,
            }
            for run in runs
        ],
        "items": [
            {"title": item.title, "posted": item.posted, "created_at": item.created_at.isoformat()} for item in items
        ],
    }


def run_now(db, org_id: int, key: str, post_existing: bool = False) -> dict:
    return run(db, _find(db, org_id, key), post_existing=post_existing)


def due(db, now: datetime.datetime | None = None) -> list[Feed]:
    """Enabled feeds whose every_hours has passed, in orgs that have the module of the feed on."""
    now = now or utcnow()
    feeds = []
    rows = (
        db.query(Feed, Organization)
        .join(Organization, Organization.id == Feed.organization_id)
        .filter(Feed.enabled.is_(True), Organization.is_active.is_(True))
        .all()
    )
    for feed, org in rows:
        if not organizations.module_enabled(org, KIND_MODULES[str(feed.kind)]):
            continue
        if feed.last_run_at is None or feed.last_run_at <= now - datetime.timedelta(hours=int(feed.every_hours)):
            feeds.append(feed)
    return feeds


def run_due(db, now: datetime.datetime | None = None) -> dict:
    """Run every due feed. One failing feed does not stop the others. Commits."""
    results = []
    for feed in due(db, now):
        try:
            results.append(run(db, feed))
        except Exception:
            db.rollback()
            logger.exception("feed crashed key=%s", feed.key)
            results.append({"key": feed.key, "error": "crashed"})
    return {"ran": len(results), "failed": sum(1 for result in results if result.get("error"))}
