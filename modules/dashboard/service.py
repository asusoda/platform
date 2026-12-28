"""One read-only view of an organization across every module. No Flask here.

Every number comes from the database; nothing here calls RunPod, Discord or a source.
"""

import datetime
import os

from sqlalchemy import func

from core import audit, submodules
from core import limits as core_limits
from core.integrations import registry as integrations
from core.time import iso, utcnow
from hosting.models import App
from hosting.service import latest_deployment
from modules.auth import scopes
from modules.auth.models import MachineToken
from modules.feeds import service as feed_service
from modules.feeds.models import Feed, FeedPost
from modules.godfather.models import ComputePod, ComputeSession
from modules.knowledge.models import KnowledgeSource
from modules.manifest import CATEGORIES, CORE, LAYERS, Need
from modules.manifest import info as manifest_info
from modules.members.models import UserOrganizationMembership
from modules.organizations import service as organizations
from modules.organizations.models import Organization
from modules.points.models import Points
from modules.points.submodules.store.models import Order, Product

from . import notices

scopes.declare("activity:read", "Read the org overview, daily trends, notifications and the audit log")
scopes.declare("integrations:manage", "See which integrations are set, set or clear their keys, and test them")


def overview(db, org: Organization) -> dict:
    """Modules, counts, problems and recent activity for one organization."""
    org_id = org.id
    now = utcnow()
    sections = {
        "members": _member_stats(db, org_id),
        "points": _point_stats(db, org_id, now),
        "storefront": _store_stats(db, org_id),
        "godfather": _godfather_stats(db, org_id, now),
        "feeds": _feed_stats(db, org_id, now),
        "apps": _app_stats(db, org_id),
        "knowledge": _knowledge_stats(db, org_id),
        "tokens": _token_stats(db, org_id, now),
    }
    entries = audit.list_entries(db, org=org.prefix, limit=200)
    return {
        "organization": {
            "id": org_id,
            "name": org.name,
            "prefix": org.prefix,
            "branding": organizations.branding(org),
        },
        "modules": organizations.module_states(org),
        "sections": sections,
        "problems": notices.unresolved(org, _find_problems(sections)),
        "activity": [entry for entry in entries if entry.get("source") != "job"][:25],
        "jobs": [entry for entry in entries if entry.get("source") == "job"][:25],
        "generated_at": now.isoformat(),
    }


def modules(db, org: Organization) -> dict:
    """Each module that is not Core, in category order, with its switch, needs, sub-modules and shared content, and
    the layers such as Hosting. A category that names a sub-module key, such as Discord, has a card for it."""
    return {
        "categories": [category for category in CATEGORIES if category != CORE],
        "modules": [_module_card(db, org, name, category) for name, category in _module_names()],
        "layers": [_module_card(db, org, name) for name in LAYERS],
    }


def _module_names() -> list[tuple[str, str]]:
    """The (module, category) of each module that is not Core, in category order."""
    found = []
    for category, names in CATEGORIES.items():
        if category != CORE:
            found += [(name, category) for name in names]
    return found


def _module_card(db, org: Organization, name: str, category: str | None = None) -> dict:
    info = manifest_info(name)
    if info is None:
        raise KeyError(f"{name} is in CATEGORIES or LAYERS of modules/manifest.py but has no catalog entry")
    needs = [_need_state(db, org.id, need) for need in info.needs]
    sub = submodules.get(name)
    return {
        "name": name,
        "title": info.title,
        "description": info.description,
        "category": category,
        "parent": sub.module if sub else None,
        "switchable": name in organizations.OPTIONAL_MODULES or sub is not None,
        "enabled": organizations.module_enabled(org, name),
        "ready": all(item["connected"] for item in needs if not item["optional"]),
        "needs": needs,
        # The limits this module's use counts against, with who pays for each
        "limits": core_limits.for_module(name),
        "submodules": [
            {
                "key": submodule.key,
                "title": submodule.title,
                "description": submodule.description,
                "shared": submodule.shared,
                "enabled": organizations.module_enabled(org, submodule.key),
            }
            for submodule in submodules.of(name)
        ],
        # The shared sub-modules: content made once for every org, which the org subscribes to with the switch
        "shared_content": [
            {
                "name": submodule.name,
                "key": submodule.key,
                "title": submodule.title,
                "description": submodule.description,
            }
            for submodule in submodules.of(name)
            if submodule.shared
        ],
    }


def _need_state(db, org_id: int, need: Need) -> dict:
    """A need and its state: an integration is connected when the org or the deployment set it, a setting when it is set."""
    if need.kind == "setting":
        connected = bool(os.environ.get(need.key, "").strip())
    else:
        connected = integrations.connected(db, org_id, need.key)
    return {"key": need.key, "label": need.label, "kind": need.kind, "optional": need.optional, "connected": connected}


# the same list read the other way around. a module says "i need github", and here we ask "who needs github?", so
# the page can say what you get when you connect it.
def unlocks() -> dict[str, list[str]]:
    """The titles of the modules, sub-modules and layers that each integration key unlocks, from their needs."""
    names = [name for name, _category in _module_names()] + list(LAYERS)
    found: dict[str, list[str]] = {}
    for name in names:
        info = manifest_info(name)
        if info is None:
            continue
        for need in info.needs:
            if need.kind == "integration":
                found.setdefault(need.key, []).append(info.title)
    return {key: sorted(titles) for key, titles in found.items()}


def _member_stats(db, org_id: int) -> dict:
    total = db.query(UserOrganizationMembership).filter_by(organization_id=org_id).count()
    return {"total": total}


def _point_stats(db, org_id: int, now: datetime.datetime) -> dict:
    total = db.query(func.coalesce(func.sum(Points.points), 0)).filter(Points.organization_id == org_id).scalar()
    since = now - datetime.timedelta(days=30)
    recent = (
        db.query(func.coalesce(func.sum(Points.points), 0))
        .filter(Points.organization_id == org_id, Points.timestamp >= since)
        .scalar()
    )
    return {"total": float(total or 0), "last_30_days": float(recent or 0)}


def _store_stats(db, org_id: int) -> dict:
    products = db.query(Product).filter_by(organization_id=org_id).count()
    pending = db.query(Order).filter_by(organization_id=org_id, status="pending").count()
    return {"products": products, "pending_orders": pending}


def _godfather_stats(db, org_id: int, now: datetime.datetime) -> dict:
    pods = db.query(ComputePod).filter_by(organization_id=org_id).order_by(ComputePod.name).all()
    upcoming = (
        db.query(ComputeSession)
        .filter(
            ComputeSession.organization_id == org_id,
            ComputeSession.finished.is_(False),
            ComputeSession.stop_at >= now,
        )
        .order_by(ComputeSession.start_at)
        .limit(10)
        .all()
    )
    return {
        "pods": [{"pod_id": pod.pod_id, "name": pod.name, "public": pod.is_public} for pod in pods],
        "sessions": [
            {
                "pod_id": session.pod_id,
                "title": session.title,
                "start_at": iso(session.start_at),
                "stop_at": iso(session.stop_at),
            }
            for session in upcoming
        ],
    }


def _feed_stats(db, org_id: int, now: datetime.datetime) -> dict:
    on = feed_service.kinds_on(db, org_id)
    feeds = [feed for feed in db.query(Feed).filter_by(organization_id=org_id).order_by(Feed.key) if feed.kind in on]
    since = now - datetime.timedelta(days=7)
    counts = dict(
        db.query(FeedPost.feed_id, func.count(FeedPost.id))
        .filter(
            FeedPost.feed_id.in_([feed.id for feed in feeds]), FeedPost.posted.is_(True), FeedPost.created_at >= since
        )
        .group_by(FeedPost.feed_id)
        .all()
    )
    return {
        "feeds": [
            {
                "key": feed.key,
                "kind": feed.kind,
                "module": "feeds",
                "enabled": feed.enabled,
                "every_hours": feed.every_hours,
                "last_run_at": iso(feed.last_run_at),
                "last_error": feed.last_error,
                "posted_7_days": counts.get(feed.id, 0),
            }
            for feed in feeds
        ]
    }


def _app_stats(db, org_id: int) -> dict:
    apps = db.query(App).filter_by(organization_id=org_id).order_by(App.name).all()
    result = []
    for app in apps:
        latest = latest_deployment(db, app)
        result.append(
            {
                "name": app.name,
                "provider": app.provider,
                "repo": app.repo,
                "tag": app.current_tag,
                "status": latest.status if latest else None,
                "deployed_at": iso(latest.started_at) if latest else None,
                "error": latest.error if latest else None,
            }
        )
    return {"apps": result}


def _knowledge_stats(db, org_id: int) -> dict:
    sources = db.query(KnowledgeSource).filter_by(organization_id=org_id)
    crawled = sources.filter(KnowledgeSource.fetch_every_hours.isnot(None))
    failing = crawled.filter(KnowledgeSource.last_error.isnot(None)).order_by(KnowledgeSource.key).limit(10).all()
    return {
        "sources": sources.count(),
        "crawled": crawled.count(),
        "failing": [
            {"key": source.key, "url": source.url, "error": (source.last_error or "")[:300]} for source in failing
        ],
    }


def _token_stats(db, org_id: int, now: datetime.datetime) -> dict:
    rows = (
        db.query(MachineToken)
        .filter(MachineToken.organization_id == org_id, MachineToken.revoked_at.is_(None))
        .filter((MachineToken.expires_at.is_(None)) | (MachineToken.expires_at > now))
        .order_by(MachineToken.created_at.desc())
        .all()
    )
    return {
        "tokens": [
            {"name": token.name, "kind": token.kind, "scopes": token.scopes, "last_used_at": iso(token.last_used_at)}
            for token in rows
            if token.kind != "cli"
        ],
        "cli_tokens": sum(1 for token in rows if token.kind == "cli"),
    }


def _find_problems(sections: dict) -> list[dict]:
    """Things an officer should look at, from the sections above. The same problems as notices.problems."""
    problems = []
    for feed in sections["feeds"]["feeds"]:
        if feed["enabled"] and feed["last_error"]:
            problems.append({"module": feed["module"], "subject": feed["key"], "message": feed["last_error"]})
    for app in sections["apps"]["apps"]:
        if app["status"] == "failed":
            problems.append({"module": "apps", "subject": app["name"], "message": app["error"] or "Deploy failed"})
    for source in sections["knowledge"]["failing"]:
        problems.append({"module": "knowledge", "subject": source["key"], "message": source["error"]})
    return problems
