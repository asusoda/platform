"""Notifications for officers: the problems an org has now, the events it had, and which ones an officer resolved.

A problem is a current state: an enabled feed whose last run failed, an app whose latest deploy failed,
a crawled knowledge source whose last fetch failed, or a calendar sync that failed. Its id is a hash of the module, the subject and the
message, so a new error on the same subject is a new notification. An event is one event of the org
(core/events.py saves each one): an error, a failed job, a pod started or stopped, a deploy, a store order,
a new member, a failed calendar sync or LeetCode post. Its id is event-<row id>. Resolved ids are in the org config key dashboard.resolved. When a
problem goes away or an event is dropped or deleted, its id is removed at the next resolve or reopen.
"""

# two very different things in one list. a problem is something that is broken RIGHT NOW, nobody saves it, we look
# every time. an event happened once and is a row. thats why you can delete an event but not a problem: a problem
# only goes away when you fix it.

import hashlib
from typing import cast

from core import events
from core.errors import ServiceError
from core.time import iso, utcnow
from hosting.models import App
from hosting.service import latest_deployment
from modules.feeds import service as feeds
from modules.feeds.models import Feed
from modules.knowledge.models import KnowledgeSource
from modules.organizations.models import Organization

MAX_KNOWLEDGE = 200
MAX_EVENTS = 200
MAX_MESSAGE = 300  # characters of a problem message
# The page that shows each event, relative to /<org>/
EVENT_LINKS = {
    "errors": "activity?tab=errors",
    "job.failed": "activity?tab=knowledge",
    "knowledge.crawl_failed": "activity?tab=knowledge",
    "pod.started": "godfather",
    "pod.stopped": "godfather",
    "app.deployed": "hosting",
    "order.created": "store",
    "member.joined": "points",
    "asu.session_expired": "explore?tab=shared",
    "monitor.down": "uptime",
    "monitor.up": "uptime",
    "calendar.sync_failed": "calendar",
    "leetcode.post_failed": "leetcode",
}
# The module label of each event in the dashboard
EVENT_MODULES = {
    "errors": "errors",
    "job.failed": "jobs",
    "pod.started": "godfather",
    "pod.stopped": "godfather",
    "monitor.down": "uptime",
    "monitor.up": "uptime",
}
# The dashboard page of each kind of feed
FEED_PAGES = {"github_jobs": "job-alerts", "hackathons": "hackathons"}
ERROR_COLORS = (events.RED, events.AMBER)
MAX_IDS = 500


class NoticeError(ServiceError):
    """A refused change to notifications."""


# why a hash with the message in it? you resolve "timeout" on a feed. tomorrow the same feed says "404". thats a new
# problem, so it should show up again, and with another message the id is another one.
def notice_id(module: str, subject: str, message: str) -> str:
    """The id of a notification: the same problem with the same message keeps its id."""
    return hashlib.sha256(f"{module}\0{subject}\0{message}".encode()).hexdigest()[:20]


def _build_notice(module: str, subject: str, message: str, link: str) -> dict:
    return {
        "id": notice_id(module, subject, message),
        "module": module,
        "subject": subject,
        "message": message,
        "link": link,
        "kind": "problem",
        "level": "error",
        "at": None,
    }


def _event_to_notice(row: events.Notification) -> dict:
    event = str(row.event)
    module = EVENT_MODULES.get(event) or event.split(".")[0]
    return {
        "id": f"event-{row.id}",
        "module": module,
        "subject": str(row.title),
        "message": str(row.text or ""),
        "link": EVENT_LINKS.get(event, ""),
        "kind": "event",
        "level": "error" if row.color in ERROR_COLORS else "info",
        "at": iso(row.created_at),
    }


def saved_events(db, org_id: int) -> list[dict]:
    """The org's saved events, newest first."""
    rows = (
        db.query(events.Notification)
        .filter_by(organization_id=org_id)
        .order_by(events.Notification.id.desc())
        .limit(MAX_EVENTS)
    )
    return [_event_to_notice(row) for row in rows]


def current(db, org_id: int) -> list[dict]:
    """Every notification of the org: problems first, then events, newest first."""
    return problems(db, org_id) + saved_events(db, org_id)


def problems(db, org_id: int) -> list[dict]:
    """Every current problem of the org, feeds first, then apps, knowledge and the calendar sync."""
    return [
        *_feed_problems(db, org_id),
        *_app_problems(db, org_id),
        *_knowledge_problems(db, org_id),
        *_calendar_problems(db, org_id),
    ]


def _feed_problems(db, org_id: int) -> list[dict]:
    kinds_on = feeds.kinds_on(db, org_id)
    rows = (
        db.query(Feed)
        .filter_by(organization_id=org_id, enabled=True)
        .filter(Feed.last_error.isnot(None))
        .order_by(Feed.key)
    )
    return [
        _build_notice("feeds", feed.key, feed.last_error, FEED_PAGES[feed.kind])
        for feed in rows
        if feed.kind in kinds_on
    ]


def _app_problems(db, org_id: int) -> list[dict]:
    found = []
    for app in db.query(App).filter_by(organization_id=org_id).order_by(App.name):
        latest = latest_deployment(db, app)
        if latest and latest.status == "failed":
            found.append(_build_notice("apps", app.name, latest.error or "Deploy failed", "apps"))
    return found


def _knowledge_problems(db, org_id: int) -> list[dict]:
    sources = (
        db.query(KnowledgeSource)
        .filter_by(organization_id=org_id)
        .filter(KnowledgeSource.fetch_every_hours.isnot(None), KnowledgeSource.last_error.isnot(None))
        .order_by(KnowledgeSource.key)
        .limit(MAX_KNOWLEDGE)
    )
    return [
        _build_notice("knowledge", source.key, (source.last_error or "")[:MAX_MESSAGE], "knowledge")
        for source in sources
    ]


def _calendar_problems(db, org_id: int) -> list[dict]:
    org = db.get(Organization, org_id)
    if org is None or not org.calendar_last_error or not org.calendar_sync_enabled:
        return []
    missing = list(org.calendar_missing_properties or [])
    message = str(org.calendar_last_error)
    if missing and not any(name in message for name in missing):
        message += f". Missing Notion properties: {', '.join(missing)}"
    return [_build_notice("calendar", "Calendar sync", message[:MAX_MESSAGE], "calendar")]


def _resolved_notices(org: Organization) -> dict[str, dict]:
    entries = org.section("dashboard").get("resolved") or []
    return {entry["id"]: entry for entry in entries if isinstance(entry, dict) and "id" in entry}


def unresolved(org: Organization, found: list[dict]) -> list[dict]:
    """The notifications in found that no officer marked resolved."""
    resolved = _resolved_notices(org)
    return [
        notice
        for notice in found
        if notice.get("id", notice_id(notice["module"], notice["subject"], notice["message"])) not in resolved
    ]


def listing(db, org: Organization) -> dict:
    """Open and resolved notifications of the org, with who resolved each one and when."""
    resolved = _resolved_notices(org)
    notices = []
    for notice in current(db, org.id):
        entry = resolved.get(notice["id"])
        notices.append(
            notice
            | {"resolved_at": entry.get("at") if entry else None, "resolved_by": entry.get("by") if entry else None}
        )
    return {"notifications": notices, "open": sum(1 for notice in notices if not notice["resolved_at"])}


def _parse_ids(value: object) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or len(value) > MAX_IDS
        or not all(isinstance(item, str) for item in value)
    ):
        raise NoticeError(f"ids must be a list of 1 to {MAX_IDS} notification ids")
    return cast(list[str], value)


# keep only the ids that still exist, otherwise the list of resolved ones grows forever.
def _save_resolved(db, org: Organization, resolved: dict[str, dict], current_ids: set[str]) -> None:
    entries = [entry for notice_id, entry in resolved.items() if notice_id in current_ids]
    org.set_section("dashboard", org.section("dashboard") | {"resolved": entries})
    db.commit()


def resolve(db, org: Organization, ids: object, actor: str) -> dict:
    """Mark notifications resolved. Ids that match no current problem are ignored."""
    wanted = set(_parse_ids(ids))
    current_ids = {notice["id"] for notice in current(db, org.id)}
    resolved = _resolved_notices(org)
    at = iso(utcnow())
    for notice_id in wanted & current_ids:
        resolved.setdefault(notice_id, {"id": notice_id, "by": actor, "at": at})
    _save_resolved(db, org, resolved, current_ids)
    return listing(db, org)


def delete(db, org: Organization, ids: object) -> dict:
    """Delete events by id. A problem cannot be deleted, so its id is ignored; resolve it instead."""
    rows = [
        int(notice_id[6:])
        for notice_id in _parse_ids(ids)
        if notice_id.startswith("event-") and notice_id[6:].isdigit()
    ]
    if rows:
        db.query(events.Notification).filter(
            events.Notification.organization_id == org.id, events.Notification.id.in_(rows)
        ).delete(synchronize_session=False)
        db.commit()
    return listing(db, org)


def reopen(db, org: Organization, ids: object) -> dict:
    """Mark resolved notifications open again."""
    wanted = set(_parse_ids(ids))
    current_ids = {notice["id"] for notice in current(db, org.id)}
    resolved = _resolved_notices(org)
    for notice_id in wanted:
        resolved.pop(notice_id, None)
    _save_resolved(db, org, resolved, current_ids)
    return listing(db, org)
