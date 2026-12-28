"""The services on the server: each container and host process that the host agent sees, who owns it, and how to
start, stop and read it through the This server runner. No Flask here."""

from dataclasses import dataclass
from typing import Any, Protocol

from core import host, hosting
from core.errors import ServiceError
from core.hosting import server as runner
from core.log import get_logger
from core.time import utcnow
from modules.organizations.models import Organization
from modules.superadmin.models import ServiceOwner

logger = get_logger(__name__)

OWNERS = ("platform", "infrastructure", "org")
SERVICE_ACTIONS = ("start", "stop", "restart")
MAX_SERVICE_NAME = 128
# What the page gets of a service, out of all that the host agent writes
SERVICE_KEYS = (
    "name",
    "kind",
    "state",
    "status",
    "image",
    "project",
    "memory_used",
    "memory_limit",
    "cpu_percent",
    "ports",
    "domains",
)
# The first part of the name of a container that Platform started for an app
APP_CONTAINER_PREFIXES = ("app-", "shared-")


class ServerError(ServiceError):
    """A bad request about the server's services."""


# The list and the owners


def list_services(db) -> dict:
    """Each container and host process on the server, from the host agent, with its owner."""
    snapshot = host.agent_snapshot()
    if snapshot is None:
        return {"agent": None, "services": []}
    owner_rows = {row.name: row for row in db.query(ServiceOwner).all()}
    orgs = db.query(Organization).all()
    services = []
    for service in snapshot["services"]:
        if not isinstance(service, dict) or not service.get("name"):
            continue
        shown = {key: service.get(key) for key in SERVICE_KEYS}
        services.append(shown | _find_owner(service, owner_rows.get(service["name"]), orgs))
    return {"agent": {"age_seconds": snapshot["age_seconds"], "stale": snapshot["stale"]}, "services": services}


# three sources, best one first: what a superadmin said -> the label on the container -> nobody knows.
def _find_owner(service: dict, row: ServiceOwner | None, orgs: list[Organization]) -> dict:
    """The owner the superadmin set; else the org of a platform.org label; else Platform for Platform's own
    containers."""
    if row is not None:
        org = next((org for org in orgs if org.id == row.organization_id), None)
        return {"owner": row.owner, "org": _brief(org), "set": True}
    labelled = next((org for org in orgs if org.prefix and org.prefix == service.get("org")), None)
    if labelled is not None:
        return {"owner": "org", "org": _brief(labelled), "set": False}
    if service.get("platform"):
        return {"owner": "platform", "org": None, "set": False}
    return {"owner": None, "org": None, "set": False}


def _brief(org: Organization | None) -> dict | None:
    if org is None:
        return None
    return {"id": org.id, "name": org.name, "prefix": org.prefix}


def set_owner(db, name: str, body: Any, actor: str | None) -> dict:
    """Set the owner of a service: {"owner": "platform" | "infrastructure" | "org" | null, "organization_id": id}.
    null goes back to the owner from the labels. Commits."""
    if not name or len(name) > MAX_SERVICE_NAME:
        raise ServerError(f"The service name must have 1 to {MAX_SERVICE_NAME} characters")
    if not isinstance(body, dict) or "owner" not in body:
        raise ServerError('Send "owner": platform, infrastructure, org or null')
    row = db.query(ServiceOwner).filter_by(name=name).first()
    owner = body["owner"]
    if owner is None:
        return _clear_owner(db, name, row, actor)
    if owner not in OWNERS:
        raise ServerError(f"owner must be one of {', '.join(OWNERS)}, or null")
    org_id = _validate_org_id(db, body.get("organization_id")) if owner == "org" else None

    if row is None:
        row = ServiceOwner(name=name)
        db.add(row)
    row.owner = owner
    row.organization_id = org_id
    row.updated_at = utcnow()
    row.updated_by = actor
    db.commit()
    logger.info("service owner set name=%s owner=%s org=%s actor=%s", name, owner, org_id, actor)
    return {"name": name, "owner": owner, "organization_id": org_id}


def _clear_owner(db, name: str, row: ServiceOwner | None, actor: str | None) -> dict:
    if row is not None:
        db.delete(row)
        db.commit()
    logger.info("service owner cleared name=%s actor=%s", name, actor)
    return {"name": name, "owner": None}


def _validate_org_id(db, org_id: object) -> int:
    # true is an int in python, so without the bool check it would mean org 1.
    if not isinstance(org_id, int) or isinstance(org_id, bool) or db.get(Organization, org_id) is None:
        raise ServerError("organization_id must be the id of an org")
    return org_id


# Start, stop and logs


def control(name: str, action: object, actor: str | None) -> dict:
    """Start, stop or restart a service: an app container through its app, another container or unit through the
    runner's host_control list."""
    if action not in SERVICE_ACTIONS:
        raise ServerError(f"action must be one of {', '.join(SERVICE_ACTIONS)}")
    try:
        result = _find_target(name).control(str(action))
    except hosting.HostingError as error:
        raise ServerError(error.message, error.status or 502) from error
    logger.info("service %s name=%s actor=%s", action, name, actor)
    return result


def read_logs(name: str, lines: int = 200) -> dict:
    """The last lines of a service's output."""
    try:
        return {"logs": _find_target(name).read_logs(lines)}
    except hosting.HostingError as error:
        raise ServerError(error.message, error.status or 502) from error


# one list in the dashboard, but behind it are different things: our own apps, and everything else (other containers,
# systemd units). each one is controlled in another way, but both can do these two things. so find out once what it
# is, and after that nobody has to ask again.
class _Target(Protocol):
    def control(self, action: str) -> dict: ...

    def read_logs(self, lines: int) -> str: ...


class _AppContainer:
    """The container of an app, or of a shared app when org is None."""

    def __init__(self, name: str, org: str | None):
        self.name = name
        self.client = runner.ServerClient(org)

    def control(self, action: str) -> dict:
        if action == "start":
            self.client.start_pod(self.name)
        elif action == "stop":
            self.client.stop_pod(self.name)
        else:
            self.client.restart_pod(self.name)
        pod = self.client.get_pod(self.name) or {}
        return {"name": self.name, "state": str(pod.get("state"))}

    def read_logs(self, lines: int) -> str:
        return self.client.logs(self.name, lines)


@dataclass(frozen=True)
class _HostService:
    """A container that is not an app, or a systemd unit. The runner's policy lists the ones it may touch."""

    kind: str  # containers or units, as in the runner's paths
    name: str

    def control(self, action: str) -> dict:
        return runner.host_action(self.kind, self.name, action)

    def read_logs(self, lines: int) -> str:
        return runner.host_logs(self.kind, self.name, lines)


def _find_target(name: str) -> _Target:
    """How to control a service of the host agent's list. Raises ServerError when it cannot be controlled."""
    service = _get_service(name)
    if service.get("kind") == "container":
        app = _find_app(name)
        if app is None:
            return _HostService("containers", name)
        return _AppContainer(name, None if app.get("shared") else str(app["org"]))
    if str(service.get("status") or "").startswith("systemd "):
        return _HostService("units", name)
    raise ServerError("This process is not in a systemd unit, so it cannot be controlled", 409)


def _get_service(name: str) -> dict:
    snapshot = host.agent_snapshot() or {}
    for service in snapshot.get("services", []):
        if service.get("name") == name:
            return service
    raise ServerError("No service with this name on the server", 404)


def _find_app(name: str) -> dict | None:
    """The app that the runner started this container for, or None."""
    if not name.startswith(APP_CONTAINER_PREFIXES):
        return None
    for app in runner.call("GET", "/apps")["apps"]:
        if app.get("id") == name:
            return app
    return None
