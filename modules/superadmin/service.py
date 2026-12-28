"""Superadmin logic: guilds without an org, an officer's orgs, guild roles, new and deleted orgs, the org list, the
server's health, and each org's limits. No Flask here. The services on the server are in server_services.py."""

import re
from typing import Any

from sqlalchemy import ForeignKey, delete, func, or_, select, update

from core import error_log, host, jobs
from core import limits as core_limits
from core.audit import AuditEntry
from core.config import superadmin_ids
from core.db import Base
from core.error_log import ErrorGroup
from core.errors import ServiceError
from core.integrations.discord import DiscordUnavailable
from core.log import get_logger
from core.time import iso
from hosting.models import App
from modules.godfather.models import ComputePod
from modules.members.models import UserOrganizationMembership
from modules.organizations import service as organizations
from modules.organizations.models import Organization

logger = get_logger(__name__)

ORG_HAS_PODS = "The org has apps or pods on a hosting provider. Delete them first, then delete the org"
ERROR_ACTIONS = ("resolve", "reopen")
MAX_ERROR_IDS = 200
# A limit is near when the org uses this share of it or more
NEAR = 0.8
MAX_PREFIX = 20


def is_superadmin(discord_id: object) -> bool:
    """Whether the Discord id is one of the ids in SYS_ADMIN."""
    return str(discord_id) in superadmin_ids()


# Discord servers and their roles


def require_directory(directory):
    """The Discord directory when the bot is ready. Raises ServiceError 503 when it is not."""
    if directory is None or not directory.is_ready():
        raise ServiceError("Bot not available", 503)
    return directory


def get_guild(directory, guild_id: object) -> dict:
    """A guild that the bot is in. Raises ServiceError: 503 with no bot, 400 for a bad id, 404 for no guild."""
    require_directory(directory)
    try:
        number = int(str(guild_id))
    except ValueError as error:
        logger.warning("superadmin guild refused: guild_id=%r is not a number", guild_id)
        raise ServiceError("Invalid guild ID format", 400) from error
    guild = directory.get_guild(number)
    if not guild:
        logger.warning("superadmin guild refused: the bot is not in guild_id=%s", number)
        raise ServiceError("Guild not found", 404)
    return guild


def list_guild_roles(directory, guild_id: object) -> list[dict]:
    """The guild's roles without @everyone and integration roles, highest position first. Raises ServiceError."""
    get_guild(directory, guild_id)
    roles = []
    for role in directory.get_guild_roles(int(str(guild_id))):
        if role["name"] != "@everyone" and not role["managed"]:
            roles.append({key: role[key] for key in ("id", "name", "color", "position", "permissions")})
    roles.sort(key=lambda role: role["position"], reverse=True)
    return roles


def is_role_in_guild(directory, guild_id: Any, role_id: Any) -> bool:
    """Whether the guild has the role. Raises ValueError when an id is not a number."""
    role_ids = {role["id"] for role in directory.get_guild_roles(int(guild_id))}
    return str(int(role_id)) in role_ids


def dashboard(db, directory, officer_id: object) -> dict:
    """Guilds without an org, every org, and the orgs whose guild has the officer. Raises ServiceError 503."""
    require_directory(directory)
    guilds = directory.list_guilds()
    orgs = db.query(Organization).all()
    return {
        "available_guilds": available_guilds(guilds, orgs),
        "existing_orgs": [org.to_dict() for org in orgs],
        "officer_orgs": [org.to_dict() for org in officer_orgs(directory, orgs, officer_id)],
    }


def available_guilds(guilds: list[dict], orgs: list[Organization]) -> list[dict]:
    """The bot's guilds that have no org yet."""
    taken = {org.guild_id for org in orgs}
    return [
        {"id": guild["id"], "name": guild["name"], "icon": {"url": guild["icon_url"]}}
        for guild in guilds
        if guild["id"] not in taken
    ]


def officer_orgs(directory, orgs: list[Organization], officer_id: object) -> list[Organization]:
    """The orgs whose guild has the member. An org whose guild cannot be read is left out."""
    if not officer_id:
        return []
    found = []
    for org in orgs:
        try:
            if directory.check_user_membership(officer_id, org.guild_id):
                found.append(org)
        except (ValueError, DiscordUnavailable) as error:
            logger.debug("officer org check skipped org_id=%s guild_id=%s: %s", org.id, org.guild_id, error)
    return found


# Orgs


def get_org(db, org_id: int) -> Organization:
    org = db.query(Organization).filter_by(id=org_id).first()
    if org is None:
        raise ServiceError("Organization not found", 404)
    return org


# three small group by queries and then dict lookups, instead of asking three times for each org. with 50 orgs thats
# 3 queries and not 150.
def list_orgs(db) -> list[dict]:
    """Every org with its member count, modules on, limits near, open errors and last audit time. Needs no bot."""
    members = _count_members(db)
    open_errors = _count_open_errors(db)
    last_activity = _last_audit_times(db)
    rows = []
    for org in db.query(Organization).order_by(Organization.name).all():
        rows.append(
            {
                "id": org.id,
                "name": org.name,
                "prefix": org.prefix,
                "guild_id": org.guild_id,
                "icon_url": org.icon_url,
                "is_active": org.is_active,
                "officer_role_id": org.officer_role_id,
                "created_at": iso(org.created_at),
                "members": members.get(org.id, 0),
                "modules_on": [state["name"] for state in organizations.module_states(org) if state["enabled"]],
                "near": org_limits(db, org)["near"],
                "open_errors": open_errors.get(org.prefix, 0),
                "last_activity": iso(last_activity.get(org.prefix)),
            }
        )
    return rows


def _count_members(db) -> dict[int, int]:
    """The number of members of each org, by org id."""
    return dict(
        db.query(UserOrganizationMembership.organization_id, func.count(UserOrganizationMembership.id))
        .group_by(UserOrganizationMembership.organization_id)
        .all()
    )


def _count_open_errors(db) -> dict[str, int]:
    """The number of open error groups of each org, by prefix."""
    return dict(
        db.query(ErrorGroup.org, func.count(ErrorGroup.id))
        .filter(ErrorGroup.resolved_at.is_(None), ErrorGroup.org.isnot(None))
        .group_by(ErrorGroup.org)
        .all()
    )


def _last_audit_times(db) -> dict[str, Any]:
    """The time of the last audit entry of each org, by prefix."""
    return dict(
        db.query(AuditEntry.org, func.max(AuditEntry.created_at))
        .filter(AuditEntry.org.isnot(None))
        .group_by(AuditEntry.org)
        .all()
    )


# the prefix ends up in urls, so from "Club @ ASU!" we get club_asu.
def prefix_for(name: str, guild_id: object) -> str:
    """A prefix from a guild name: lowercase letters, digits and underscores, 2 to 20 characters."""
    prefix = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:MAX_PREFIX].rstrip("_")
    if len(prefix) < 2:
        return f"org_{str(guild_id)[-6:]}"
    if prefix in organizations.RESERVED_PREFIXES:
        return f"{prefix}_org"
    return prefix


def add_organization(db, guild: dict) -> Organization:
    """Create the org for a guild through organizations.create_organization, with a prefix from the guild name.

    Raises ServiceError: 409 when the prefix is taken or the guild has an org, 400 for any other refusal. Commits.
    """
    prefix = prefix_for(guild["name"], guild["id"])
    if organizations.find_by_prefix(db, prefix) is not None:
        raise ServiceError(f"The prefix {prefix} is already taken", 409)
    if db.query(Organization.id).filter_by(guild_id=str(guild["id"])).first() is not None:
        raise ServiceError(f"Guild {guild['id']} already has an organization", 409)
    try:
        org = organizations.create_organization(
            db,
            name=guild["name"],
            prefix=prefix,
            guild_id=str(guild["id"]),
            description=f"Discord server: {guild['name']}",
        )
    except organizations.OrganizationError as error:
        db.rollback()
        raise ServiceError(str(error), 400) from error
    org.icon_url = guild.get("icon_url")
    db.commit()
    logger.info("org added id=%s prefix=%s guild=%s", org.id, org.prefix, org.guild_id)
    return org


def set_officer_role(db, directory, org_id: int, data: Any) -> dict:
    """Set the org's officer role, after a check that its guild has the role. An empty id clears it. Commits."""
    if not data or "officer_role_id" not in data:
        raise ServiceError("officer_role_id is required", 400)
    officer_role_id = data["officer_role_id"]
    require_directory(directory)
    org = get_org(db, org_id)
    try:
        if not directory.get_guild(int(org.guild_id)):
            logger.warning("officer role refused: the bot is not in guild_id=%s org_id=%s", org.guild_id, org_id)
            raise ServiceError("Guild not found", 404)
        if officer_role_id and not is_role_in_guild(directory, org.guild_id, officer_role_id):
            logger.warning("officer role refused: role_id=%s is not in guild_id=%s", officer_role_id, org.guild_id)
            raise ServiceError("Role not found in guild", 404)
    except (ValueError, AttributeError) as error:
        logger.warning("officer role refused: role_id=%r org_id=%s: %s", officer_role_id, org_id, error)
        raise ServiceError("Invalid role ID format", 400) from error
    org.officer_role_id = officer_role_id
    db.commit()
    logger.info("officer role set org_id=%s role_id=%s", org_id, officer_role_id)
    return {"message": f"Officer role updated successfully for {org.name}", "organization": org.to_dict()}


# how do you delete EVERYTHING of an org without a list of all tables? you ask the tables. every table says what it
# points to (foreign keys), so we follow them: points at organizations -> belongs to the org. points at a table that
# belongs to the org -> belongs to it too. a new module with new tables just works.
def delete_organization(db, org_id: int) -> str:
    """Delete the org and every row that belongs to it. Returns the org's name. Commits.

    Rows that refer to the org with ON DELETE SET NULL, such as submodules, stay and lose the org.
    Refuses with 409 while an app of the org has a pod, or the org has a godfather pod.
    """
    org = get_org(db, org_id)
    _ensure_no_pods(db, org_id)
    name = org.name
    _delete_owned_rows(db, org_id)
    db.expunge(org)
    db.execute(delete(Organization.__table__).where(Organization.__table__.c.id == org_id))
    db.commit()
    logger.info("org deleted id=%s name=%s", org_id, name)
    return name


def _ensure_no_pods(db, org_id: int) -> None:
    pod = db.query(ComputePod.id).filter_by(organization_id=org_id).first()
    app = db.query(App.id).filter(App.organization_id == org_id, App.pod_id.is_not(None)).first()
    if pod is not None or app is not None:
        raise ServiceError(ORG_HAS_PODS, 409)


def _delete_owned_rows(db, org_id: int) -> None:
    owned = _find_owned_rows(org_id)
    # sorted_tables gives parents first. for deleting we need it the other way around, children first, otherwise the
    # db says no because something still points at the row.
    for table in reversed(Base.metadata.sorted_tables):
        for foreign_key in table.foreign_keys:
            if _is_org_key(foreign_key) and foreign_key.ondelete == "SET NULL":
                db.execute(update(table).where(foreign_key.parent == org_id).values({foreign_key.parent.name: None}))
        if table.name in owned:
            db.execute(delete(table).where(owned[table.name]))


def _find_owned_rows(org_id: int) -> dict[str, Any]:
    """For each table with rows of the org, the condition that selects them: directly, or through a parent row."""
    owned: dict[str, Any] = {}
    # parents first here, so when we get to a table we already know which of its parents belong to the org.
    for table in Base.metadata.sorted_tables:
        conditions = []
        for foreign_key in table.foreign_keys:
            parent = foreign_key.column.table.name
            if _is_org_key(foreign_key):
                if foreign_key.ondelete != "SET NULL":
                    conditions.append(foreign_key.parent == org_id)
            elif parent in owned:
                parent_ids = select(foreign_key.column).where(owned[parent])
                conditions.append(foreign_key.parent.in_(parent_ids))
        if conditions:
            owned[table.name] = or_(*conditions)
    return owned


def _is_org_key(foreign_key: ForeignKey) -> bool:
    return foreign_key.column.table.name == "organizations"


# The server, its errors and the limits


def server(db, bot_ready: bool | None) -> dict:
    """The server's health, whether the Discord bot answers, and the job queue."""
    return host.stats(db) | {
        "bot_ready": bot_ready,
        "jobs": {"backend": "procrastinate", "queue": jobs.queue_counts(db)},
    }


def change_errors(db, action: str, ids: Any) -> dict:
    """Resolve or reopen error groups of any org. Raises ServiceError: 404 for another action, 400 for bad ids."""
    if action not in ERROR_ACTIONS:
        raise ServiceError("Unknown action", 404)
    if not isinstance(ids, list) or not all(isinstance(error_id, int) for error_id in ids):
        raise ServiceError(f"ids must be a list of 1 to {MAX_ERROR_IDS} error ids", 400)
    if not 1 <= len(ids) <= MAX_ERROR_IDS:
        raise ServiceError(f"ids must be a list of 1 to {MAX_ERROR_IDS} error ids", 400)
    return {"changed": error_log.set_resolved(db, ids, resolved=action == "resolve", actor="superadmin")}


# max(..., 1) because a limit can be 0, and 0 used of 0 would always count as "near".
def _is_near(row: dict) -> bool:
    return row["value"] is not None and row["enabled"] and row["used"] >= NEAR * max(row["value"], 1)


def org_limits(db, org: Organization) -> dict:
    """The org, its limits with what it uses, and its overrides."""
    rows = organizations.limits(db, org)
    return {
        "org": {"id": org.id, "name": org.name, "prefix": org.prefix, "is_active": org.is_active},
        "limits": rows,
        "near": sorted(row["key"] for row in rows if _is_near(row)),
        "overrides": core_limits.overrides_of(db, org.id),
    }


def all_limits(db) -> dict:
    """Every declared limit, and each org's limits and use."""
    orgs = db.query(Organization).order_by(Organization.name).all()
    return {
        "catalog": core_limits.catalog(),
        "near": NEAR,
        "orgs": [org_limits(db, org) for org in orgs],
    }


def set_org_limits(db, org: Organization, changes: object, actor: str | None) -> dict:
    """Set the org's overrides. Commits."""
    core_limits.set_values(db, org.id, changes, actor=actor)
    return org_limits(db, org)
