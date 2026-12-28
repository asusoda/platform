import json
import os
from collections.abc import Hashable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from cachetools import TTLCache, cachedmethod, keys
from croniter import croniter

from core import events, secrets
from core.config import config
from core.db import db_connect
from core.errors import ServiceError
from core.integrations import registry
from core.log import get_logger
from core.time import utcnow
from modules.auth import scopes
from modules.organizations import service as organizations
from modules.organizations.models import Organization

from . import sync
from .clients import GoogleCalendarClient, NotionCalendarClient
from .events import CalendarEventDTO, Property
from .integrations import GOOGLE_SECRET, NOTION_SECRET

logger = get_logger(__name__)

scopes.declare("calendar:read", "Read the org's events and calendar settings", uses=("notion",))
scopes.declare(
    "calendar:manage",
    "Change the calendar settings, make the org's Google Calendar, and sync Notion to it now",
    uses=("notion", "google"),
)
events.declare(
    "calendar.sync_failed",
    "Calendar sync failures",
    "A sync of the Notion events to Google Calendar fails, such as for a missing Notion property.",
    "calendar",
)

# the officers write their events in notion, because thats where they plan. but people want them in their own
# calendar and on the website. so notion is the truth, and google is only a copy that we keep up to date. it goes
# one way, never back.
DEFAULT_SYNC_CRON = "0 6 * * *"
MAX_CRON = 100


def default_sync_cron() -> str:
    """The schedule of an org that has none of its own: CALENDAR_SYNC_CRON, else daily at 06:00 in TIMEZONE."""
    return os.environ.get("CALENDAR_SYNC_CRON") or DEFAULT_SYNC_CRON


def _finish(db, org: Organization, result: dict[str, Any], missing: list[Property]) -> None:
    """Save the time, error and missing Notion properties of a sync, and send calendar.sync_failed on a failure."""
    failed = result.get("status") != "success"
    message = str(result.get("message") or "The sync failed")
    labels = [name.label() for name in missing]
    org.calendar_last_attempt_at = utcnow()
    org.calendar_last_error = message[:1000] if failed else None
    org.calendar_missing_properties = labels or None
    db.commit()
    if failed:
        logger.warning("calendar sync failed org=%s error=%s missing=%s", org.id, message, ",".join(labels) or "-")
        fields = [("Missing Notion properties", ", ".join(labels))] if labels else []
        events.emit(
            int(org.id),
            "calendar.sync_failed",
            events.Message(title="Calendar sync failed", text=message, fields=tuple(fields), color=events.RED),
        )
    else:
        logger.info("calendar sync done org=%s events=%s", org.id, len(result.get("events_processed", [])))


# we only want links for events that are on the website. without this google would send us every event since the
# club exists.
def _lookup_start(frontend_events: list[dict[str, Any]]) -> str | None:
    """One day before the earliest event start, as an RFC 3339 time, or None without events.

    The Google lookup for the links reads only from this time. The day covers all-day events and time zones.
    """
    starts = []
    for event in frontend_events:
        try:
            start = datetime.fromisoformat(str(event["start"]).replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        starts.append(start if start.tzinfo else start.replace(tzinfo=UTC))
    if not starts:
        return None
    return (min(starts) - timedelta(days=1)).astimezone(UTC).isoformat().replace("+00:00", "Z")


# Events per org for the website, kept 5 minutes
_FRONTEND_CACHE: TTLCache[tuple[Hashable, ...], dict[str, Any]] = TTLCache(maxsize=100, ttl=300)


class MultiOrgCalendarService:
    """Service layer for multi-organization calendar operations."""

    def __init__(self, logger_instance=None):
        self.logger = logger_instance or logger
        self.gcal_client = GoogleCalendarClient(self.logger)
        self.notion_client = NotionCalendarClient(self.logger)

    # own key first, then the shared one of the server. so a small club can start without setting up anything.
    def notion_for(self, db, org) -> NotionCalendarClient:
        """The org's own Notion integration if it has saved a token, else the instance-wide one."""
        token = secrets.get_secret(db, org.id, NOTION_SECRET)
        return NotionCalendarClient(self.logger, token=token) if token else self.notion_client

    def gcal_for(self, db, org) -> GoogleCalendarClient:
        """The org's own Google service account if it has saved one, else the instance-wide one."""
        raw = secrets.get_secret(db, org.id, GOOGLE_SECRET)
        if not raw:
            return self.gcal_client
        try:
            info = json.loads(raw)
        except ValueError:
            info = None
        if not isinstance(info, dict):
            # A broken key fails the sync instead of writing with the instance account
            self.logger.error("Organization %s google_service_account secret is not a JSON object", org.id)
            info = {}
        return GoogleCalendarClient(self.logger, service_account_info=info)

    def ensure_organization_calendar(self, organization_id: int, organization_name: str) -> str | None:
        """The org's Google Calendar id, made now when the org has none. None when Google fails."""
        db = db_connect.SessionLocal()
        try:
            org = db.get(Organization, organization_id)
            if not org:
                self.logger.error("calendar setup org=%s: no such org", organization_id)
                return None
            if org.google_calendar_id:
                return org.google_calendar_id
            created = self.gcal_for(db, org).create_calendar(
                calendar_name=f"{organization_name} Events",
                description=f"Events for {organization_name} organization",
                timezone=config.TIMEZONE,
            )
            if not created:
                return None
            org.google_calendar_id = created["id"]
            db.commit()
            self.logger.info("calendar setup org=%s calendar=%s", organization_id, created["id"])
            return created["id"]
        finally:
            db.close()

    def sync_organization_notion_to_google(self, organization_id: int) -> dict[str, Any]:
        """Sync Notion events to Google Calendar for one org, and save the time, error and missing properties."""
        db = db_connect.SessionLocal()
        try:
            org = db.get(Organization, organization_id)
            if not org:
                return {"status": "error", "message": f"Organization {organization_id} not found"}
            missing: list[Property] = []
            try:
                result = self._sync(db, org, missing)
            except Exception:
                self.logger.exception("calendar sync crashed org=%s", organization_id)
                db.rollback()
                result = {"status": "error", "message": "The sync crashed. The server log has the error."}
            _finish(db, org, result, missing)
            return result
        finally:
            db.close()

    # in order: is there a database -> does it have the columns we need -> is there a google calendar (make one if
    # not) -> read notion -> make google look the same.
    def _sync(self, db, org: Organization, missing: list[Property]) -> dict[str, Any]:
        """One sync of the org. Adds each Notion property it finds missing to missing."""
        if not org.notion_database_id:
            return {"status": "error", "message": "No Notion database is set"}
        notion = self.notion_for(db, org)
        missing.extend(notion.missing_properties(org.notion_database_id) or [])
        required = [name.label() for name in missing if name.required]
        if required:
            return {"status": "error", "message": f"The Notion database is missing {', '.join(required)}"}

        if not org.google_calendar_id:
            if not self.ensure_organization_calendar(org.id, org.name):
                return {"status": "error", "message": "The Google Calendar could not be made"}
            db.refresh(org)

        notion_events = notion.fetch_events(org.notion_database_id)
        if notion_events is None:
            return {"status": "error", "message": "Failed to fetch events from Notion"}

        parsed_events = self.parse_notion_events(notion_events)
        results = sync.update_google_calendar(
            self.gcal_for(db, org), parsed_events, cast(str, org.google_calendar_id), self.logger
        )
        org.last_sync_at = datetime.now()
        return {
            "status": "success",
            "message": f"Synced {len(results)} events for organization {org.id}",
            "organization_id": org.id,
            "events_processed": results,
            "skipped": len(notion_events) - len(parsed_events),
        }

    @cachedmethod(cache=lambda _self: _FRONTEND_CACHE, key=lambda _self, org_id: keys.hashkey(org_id))
    def get_organization_events_for_frontend(self, organization_id: int) -> dict[str, Any]:
        """The org's published Notion events as the website shows them, with Google links. Cached 5 minutes."""
        db = db_connect.SessionLocal()
        try:
            org = db.get(Organization, organization_id)
            if not org:
                return {"status": "error", "message": f"Organization {organization_id} not found"}
            if not org.notion_database_id:
                return {
                    "status": "error",
                    "message": f"Organization {organization_id} has no Notion database configured",
                }
            notion_events = self.notion_for(db, org).fetch_events(org.notion_database_id)
            if notion_events is None:
                return {"status": "error", "message": "Failed to fetch events from Notion"}
            frontend_events = [event.to_frontend_format() for event in self.parse_notion_events(notion_events)]
            self._add_event_links(db, org, frontend_events)
            return {
                "status": "success",
                "organization_id": organization_id,
                "organization_name": org.name,
                "events": frontend_events,
                "total_events": len(frontend_events),
            }
        finally:
            db.close()

    def _add_event_links(self, db, org: Organization, frontend_events: list[dict[str, Any]]) -> None:
        """Set jump_url on each event that the sync copied to the org's Google Calendar, from the event's htmlLink."""
        time_min = _lookup_start(frontend_events)
        if not org.google_calendar_id or time_min is None:
            return
        try:
            links = sync.event_links(self.gcal_for(db, org), cast(str, org.google_calendar_id), time_min)
        except Exception as error:
            # The events are still useful without the links
            self.logger.warning("calendar links not read org=%s %s: %s", org.id, type(error).__name__, error)
            return
        for event in frontend_events:
            link = links.get(event["id"])
            if link:
                event["jump_url"] = link

    def parse_notion_events(self, notion_events_raw: list[dict]) -> list[CalendarEventDTO]:
        """The Notion pages that parse as events. A page without a name or date is left out."""
        parsed = [dto for dto in (CalendarEventDTO.from_notion(raw) for raw in notion_events_raw or []) if dto]
        if len(parsed) < len(notion_events_raw or []):
            self.logger.info(
                "calendar notion pages skipped=%s of %s", len(notion_events_raw) - len(parsed), len(notion_events_raw)
            )
        return parsed

    def sync_all_organizations(self) -> dict[str, Any]:
        """Sync every active org with calendar sync on. Counts processed, failed and skipped orgs."""
        db = db_connect.SessionLocal()
        try:
            rows = (
                db.query(Organization)
                .filter(Organization.is_active.is_(True), Organization.calendar_sync_enabled.is_(True))
                .all()
            )
            orgs = [(int(org.id), str(org.name), bool(org.notion_database_id)) for org in rows]
        finally:
            db.close()
        rows = [self._sync_for_all(org_id, name, has_database) for org_id, name, has_database in orgs]
        counts = {status: sum(1 for row in rows if row["status"] == status) for status in ("success", "skipped")}
        failed = len(rows) - counts["success"] - counts["skipped"]
        status = "success" if not failed else ("partial_success" if counts["success"] else "failed")
        self.logger.info(
            "calendar sync_all orgs=%s ok=%s failed=%s skipped=%s",
            len(rows),
            counts["success"],
            failed,
            counts["skipped"],
        )
        return {
            "status": status,
            "total_organizations": len(rows),
            "organizations_processed": counts["success"],
            "organizations_failed": failed,
            "organizations_skipped": counts["skipped"],
            "organization_results": rows,
        }

    def _sync_for_all(self, org_id: int, name: str, has_database: bool) -> dict[str, Any]:
        """The sync_all result row of one org."""
        row: dict[str, Any] = {"organization_id": org_id, "organization_name": name}
        if not has_database:
            return {**row, "status": "skipped", "message": "No Notion database ID configured"}
        result = self.sync_organization_notion_to_google(org_id)
        return {
            **row,
            "status": result.get("status"),
            "message": result.get("message"),
            "events_processed": len(result.get("events_processed", [])),
        }


# The calendar's functions for every caller (REST, MCP tools, jobs). They take a database session and an org.

_service: MultiOrgCalendarService | None = None


def get_service() -> MultiOrgCalendarService:
    """The process-wide calendar service, created on first use."""
    global _service
    if _service is None:
        _service = MultiOrgCalendarService(logger)
    return _service


class CalendarError(ServiceError):
    """A calendar request that cannot be served."""


def find_organization(db, org_prefix: str) -> Organization:
    """The active organization with this prefix. Raises CalendarError (404, or 403 if inactive)."""
    org = organizations.find_by_prefix(db, org_prefix, active_only=True)
    if org:
        return org
    if organizations.find_by_prefix(db, org_prefix):
        raise CalendarError(f"Organization '{org_prefix}' exists but is inactive", 403)
    raise CalendarError(f"Organization '{org_prefix}' not found", 404)


def list_events(db, org: Organization) -> dict[str, Any]:
    """The published events of the org's Notion calendar, past and upcoming, as the website shows them."""
    if not org.notion_database_id:
        raise CalendarError(f"Organization '{org.prefix}' has no Notion database configured", 400)
    return get_service().get_organization_events_for_frontend(org.id)


def sync_organization(db, org: Organization) -> dict[str, Any]:
    """Copy the org's Notion events into its Google Calendar."""
    return get_service().sync_organization_notion_to_google(org.id)


def setup_calendar(db, org: Organization) -> str | None:
    """Create the org's Google Calendar if it has none. Returns the calendar id."""
    return get_service().ensure_organization_calendar(org.id, org.name)


def sync_all() -> dict[str, Any]:
    """Sync every active org with calendar sync turned on."""
    return get_service().sync_all_organizations()


def sync_cron(org: Organization) -> str:
    return org.calendar_sync_cron or default_sync_cron()


# we dont keep a timer per org. we ask "when should it have run the last time?" and "did we try after that?". so if
# the server was off for a night, it just catches up at the next look.
def is_due(org: Organization, now: datetime) -> bool:
    """Whether the org's schedule fired after its last sync attempt. now is naive UTC, as the columns are."""
    local = now.replace(tzinfo=UTC).astimezone(ZoneInfo(config.TIMEZONE))
    fired = croniter(sync_cron(org), local).get_prev(datetime).astimezone(UTC).replace(tzinfo=None)
    last = org.calendar_last_attempt_at or org.last_sync_at
    return last is None or fired > last


def due_organizations(db, now: datetime | None = None) -> list[Organization]:
    """The orgs to sync now: active, the module on, sync on, a Notion database, Notion and Google keys, and due."""
    now = now or utcnow()
    rows = (
        db.query(Organization)
        .filter(Organization.is_active, Organization.calendar_sync_enabled, Organization.notion_database_id.isnot(None))
        .order_by(Organization.id)
        .all()
    )
    return [
        org
        for org in rows
        if organizations.module_enabled(org, "calendar")
        and registry.connected(db, org.id, "notion")
        and registry.connected(db, org.id, "google")
        and is_due(org, now)
    ]


def sync_due() -> dict[str, int]:
    """Sync each org whose schedule fired since its last attempt."""
    db = db_connect.SessionLocal()
    try:
        # only keep the ids and close the session. the syncs talk to notion and google and take a while, no reason
        # to hold a db connection for all that time.
        due = [int(org.id) for org in due_organizations(db)]
    finally:
        db.close()
    failed = 0
    for org_id in due:
        result = get_service().sync_organization_notion_to_google(org_id)
        failed += result.get("status") != "success"
    logger.info("calendar sync_due orgs=%s failed=%s", len(due), failed)
    return {"synced": len(due) - failed, "failed": failed}


def calendar_settings(org: Organization) -> dict[str, Any]:
    """The org's Notion database, Google Calendar, sync switch and schedule, and the result of the last sync."""
    attempt = org.calendar_last_attempt_at
    return {
        "notion_database_id": org.notion_database_id,
        "calendar_sync_enabled": org.calendar_sync_enabled,
        "google_calendar_id": org.google_calendar_id,
        "last_sync_at": org.last_sync_at.isoformat() if org.last_sync_at else None,
        "sync_cron": org.calendar_sync_cron,
        "default_sync_cron": default_sync_cron(),
        "last_attempt_at": attempt.isoformat() if attempt else None,
        "last_error": org.calendar_last_error,
        "missing_properties": list(org.calendar_missing_properties or []),
    }


def _cron(value: object) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value.strip()) > MAX_CRON or not croniter.is_valid(value.strip()):
        raise CalendarError("sync_cron must be a cron schedule such as 0 6 * * *", 400)
    return value.strip()


def save_calendar_settings(db, org: Organization, data: dict) -> dict[str, Any]:
    """Set the keys that data has. An empty id or schedule clears it. Commits.

    The first Notion database of an org turns sync on, unless data sets calendar_sync_enabled.
    """
    if "sync_cron" in data:
        org.calendar_sync_cron = _cron(data["sync_cron"])
    if "notion_database_id" in data:
        first = not org.notion_database_id
        org.notion_database_id = data["notion_database_id"].strip() if data["notion_database_id"] else None
        if first and org.notion_database_id and "calendar_sync_enabled" not in data:
            org.calendar_sync_enabled = True
    if "calendar_sync_enabled" in data:
        org.calendar_sync_enabled = bool(data["calendar_sync_enabled"])
    if "google_calendar_id" in data:
        org.google_calendar_id = data["google_calendar_id"].strip() if data["google_calendar_id"] else None
    db.commit()
    return calendar_settings(org)
