"""Officer actions on Godfather pods: list, create, recreate, share, start, stop and terminate. No Flask here.

Pods run on an org's own hosting provider account for members to SSH into. Each pod keeps the name of its
provider (core.hosting). Only RunPod gives pods an SSH address, with the org secret runpod_api_key, shared
with hosting. The default pod image is an org setting (settings.py); without one,
GODFATHER_POD_IMAGE in .env gives it. The other files of the service:

- base.py: GodfatherError, provider clients, the org's SSH keys and pod lookup
- pod_spec.py: the create body and settings of a pod, and the member setup checks
- settings.py: the org's default pod image
- connections.py: the pods a member may reach, SSH certificates and root SFTP
- members.py: who may connect, who got a certificate and who is connected now
- gpu_stock.py: GPU stock and prices
- schedule.py: sessions that start and stop a pod
"""

# godfather = gpu pods for members. most of this is talking to a cloud that costs real money per hour, so the
# question behind nearly every odd looking line is: can we end up paying for a pod that nobody knows about?

import uuid
from typing import cast

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import flag_modified

from core import hosting, limits
from core.config import config
from core.log import get_logger
from core.time import iso, utcnow
from hosting.models import App
from modules.auth import scopes
from modules.godfather import base
from modules.godfather.base import GodfatherError
from modules.godfather.image import ImageInfo
from modules.godfather.models import ComputeConnection, ComputePod, ComputeSession
from modules.godfather.pod_spec import SETUP_NEEDS_IMAGE, allowed_users, member_setup, pod_request, setup_supported

logger = get_logger("godfather")

scopes.declare(
    "godfather:manage",
    "Create, list and change the org's Godfather pods, their sessions, files and settings; start, stop, restart or "
    "terminate them",
    uses=("runpod",),
)

ACTIONS = ("start", "stop", "restart", "terminate", "recreate")
PROVISIONING = "PROVISIONING"
OFFICER_ACTOR = "an officer or a tool"  # who did it, in the alert
CREATE_RUNS = "A pod for this request is still being created. Wait for it, then list the pods"

PODS_LIMIT = "godfather.pods"
limits.declare(
    PODS_LIMIT,
    "godfather",
    "Pods",
    10,
    unit="pods",
    usage=lambda db, org_id: db.query(ComputePod).filter_by(organization_id=org_id).count(),
)
# The settings of a pod that a recreate sends again. Env values are not stored, so env is not copied.
RECREATE_KEYS = (
    "name",
    "cloud_type",
    "use_cpu_only",
    "volume_in_gb",
    "container_disk_in_gb",
    "volume_mount_path",
    "cpu_flavor",
    "vcpu_count",
    "gpu_type_id",
    "member_setup",
)


def _pod_to_dict(row: ComputePod, live: dict | None) -> dict:
    provider = base.provider_of(row)
    return {
        "id": row.pod_id,
        "name": row.name,
        "provider": provider.name,
        "status": provider.status(live),
        "is_public": bool(row.is_public),
        "allowed_users": list(row.allowed_users or []),
        "created_by": row.created_by,
        "created_at": iso(row.created_at),
        "machine": provider.machine(live),
        "cost_per_hour": (live or {}).get("cost"),
        "image": (row.config or {}).get("image_name"),
        "image_version": row.image_version,
        "image_current": base.image_current(row),
        "admin_enabled": bool(row.admin_enabled),
        "admin_enabled_by": row.admin_enabled_by,
        "owner": row.created_by,
        "member_setup": (row.config or {}).get("member_setup"),
    }


def list_pods(db, org_id: int, client: hosting.HostingClient | None = None) -> list[dict]:
    """Every pod the org created here, with its live status from its provider. A pod still being created is
    PROVISIONING."""
    rows = db.query(ComputePod).filter_by(organization_id=org_id).order_by(ComputePod.created_at).all()
    clients = base.Clients(db, org_id, client)
    pods = []
    for row in rows:
        if base.pending(row):
            pods.append(_pod_to_dict(row, None) | {"status": PROVISIONING})
        else:
            pods.append(_pod_to_dict(row, base.call(clients(row).get_pod, str(row.pod_id))))
    return pods


def get_pod(db, org_id: int, pod_id: str, client: hosting.HostingClient | None = None) -> dict:
    row = base.find_pod(db, org_id, pod_id)
    client = client or base.get_client(db, org_id, row.provider)
    return _pod_to_dict(row, base.call(client.get_pod, pod_id))


def _parse_request_id(value: object) -> str | None:
    """The create request's request_id as a lower-case UUID, or None when it sent none. Raises GodfatherError."""
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError as error:
        raise GodfatherError("request_id must be a UUID") from error


def create_pod(
    db,
    org_id: int,
    data: object,
    creator: str | None,
    image: str,
    client: hosting.HostingClient | None = None,
) -> dict:
    """Create a pod on the org's provider account and record it, from image unless the request names one. Commits.

    provider names the hosting provider, runpod when missing. The create body follows the RunPod v2 API.
    request_id, a UUID, makes the call safe to repeat: the row is saved before the provider call, so a second
    call with the same id gets that pod, or 409 while the first call still waits for the provider.
    """
    if not isinstance(data, dict):
        raise GodfatherError("Send a JSON object")
    data = cast(dict, data)
    # making a pod is slow. so the browser gives up, or someone clicks again, and now there are two pods. so the
    # browser sends an id with the request: same id twice = same pod.
    request_id = _parse_request_id(data.get("request_id"))
    if request_id is not None:
        earlier = db.query(ComputePod).filter_by(organization_id=org_id, request_id=request_id).first()
        if earlier is not None:
            return get_pod(db, org_id, str(earlier.pod_id), client)
    limits.check(db, org_id, PODS_LIMIT)
    provider = base.get_provider(data.get("provider", hosting.DEFAULT))
    client = client or base.get_client(db, org_id, provider.name)
    allowed = allowed_users(data.get("allowed_users", []))
    body, settings, info = _prepare_create(db, org_id, data, image)
    row = _build_row(org_id, provider, settings, info)
    row.created_by = creator
    if request_id is not None:
        _reserve(db, row, request_id)
    try:
        created = _launch(db, org_id, provider, client, body)
    except Exception:
        if request_id is not None:
            db.delete(row)
            db.commit()
        raise
    row.pod_id = str(created["id"])
    row.is_public = bool(data.get("is_public", False))
    row.allowed_users = allowed
    db.add(row)
    db.commit()
    logger.info("Godfather pod created org=%s pod=%s by=%s", org_id, row.pod_id, creator)
    return _pod_to_dict(row, created)


# the database does the hard part here: the id is unique, so if two requests come at the same time, only one insert
# works and the other one gets the 409.
def _reserve(db, row: ComputePod, request_id: str) -> None:
    """Save the row before the provider call. It has no sharing yet, so no member sees it before the pod exists."""
    row.pod_id = f"{base.PENDING_PREFIX}{request_id}"
    row.request_id = request_id
    db.add(row)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise GodfatherError(CREATE_RUNS, 409) from error


def _prepare_create(db, org_id: int, data: dict, default_image: str) -> tuple[dict, dict, ImageInfo | None]:
    """The create body and settings of a pod, pinned to the image digest when the image check is on."""
    backend_public, _ = base.keypair(db, org_id, base.BACKEND_KEY)
    ca_public, _ = base.keypair(db, org_id, base.USER_CA_KEY)
    body, settings = pod_request(data, backend_public, ca_public, default_image)
    info = base.checked_image(settings["image_name"])
    if settings.get("member_setup") and info is not None and not setup_supported(info.version):
        raise GodfatherError(f"{SETUP_NEEDS_IMAGE}. Pick a newer image.", 422)
    if info is not None:
        body["image"] = info.reference
        settings["image_digest"] = info.digest
    return body, settings, info


# when a create times out we look for a pod with our name and take it. but not one that already belongs to something
# else.
def _taken_pod_ids(db, org_id: int, provider: str) -> set[str]:
    """The pod ids that a Godfather pod or an app of the org already has."""
    pods = db.query(ComputePod.pod_id).filter_by(organization_id=org_id, provider=provider)
    apps = db.query(App.pod_id).filter(App.organization_id == org_id, App.provider == provider, App.pod_id.isnot(None))
    return {str(pod_id) for (pod_id,) in [*pods, *apps]}


def _launch(db, org_id: int, provider: hosting.HostingProvider, client: hosting.HostingClient, body: dict) -> dict:
    """Create the pod on the provider. After a timeout or a 5xx, adopt a pod with the same name that no row has."""
    try:
        created = client.create_pod(body)
    except hosting.HostingError as error:
        if not hosting.retryable(error):
            raise base.hosting_error(error) from error
        try:
            created = hosting.find_by_name(
                provider, client, str(body["name"]), _taken_pod_ids(db, org_id, provider.name)
            )
        except hosting.HostingError:
            created = None
        if created is None:
            raise base.hosting_error(error) from error
        logger.warning(
            "Godfather create failed, adopted the pod org=%s pod=%s: %s", org_id, created["id"], error.message
        )
    if not isinstance(created, dict) or not created.get("id"):
        raise GodfatherError(f"{provider.title} did not return a pod id", 424)
    return created


def _build_row(org_id: int, provider: hosting.HostingProvider, settings: dict, info: ImageInfo | None) -> ComputePod:
    return ComputePod(
        organization_id=org_id,
        pod_id="",
        provider=provider.name,
        name=settings["name"],
        config=settings,
        image_digest=info.digest if info else None,
        image_version=info.version if info else None,
    )


# order matters: make the new one first, and only delete the old one when the new one is there and saved. if it
# breaks in the middle, you have one pod too many, and not zero.
def recreate(db, org_id: int, pod_id: str, default_image: str, client: hosting.HostingClient | None = None) -> dict:
    """Replace a pod with a new one from the default image. The old pod and its disk are deleted. Commits.

    The new pod keeps the name, sharing, owner and sessions. Pod admin starts off. Env values are not kept.
    """
    old = base.find_pod(db, org_id, pod_id)
    provider = base.provider_of(old)
    client = client or base.get_client(db, org_id, provider.name)
    saved = cast(dict, old.config) or {}
    data = {key: saved[key] for key in RECREATE_KEYS if key in saved}
    body, settings, info = _prepare_create(db, org_id, data, default_image)
    created = _launch(db, org_id, provider, client, body)
    row = _build_row(org_id, provider, settings, info)
    row.pod_id = str(created["id"])
    row.is_public = bool(old.is_public)
    row.allowed_users = list(cast(list, old.allowed_users) or [])
    row.created_by = old.created_by
    db.add(row)
    # the pod id is new, so move the scheduled sessions over to it.
    db.query(ComputeSession).filter_by(organization_id=org_id, pod_id=pod_id).update(
        {"pod_id": row.pod_id}, synchronize_session=False
    )
    db.query(ComputeConnection).filter_by(organization_id=org_id, pod_id=pod_id).delete()
    db.delete(old)
    db.commit()
    try:
        client.delete_pod(pod_id)
    except hosting.HostingError as error:
        if error.status != 404:
            logger.warning("Godfather recreate left the old pod org=%s pod=%s: %s", org_id, pod_id, error.message)
    logger.info("Godfather pod recreated org=%s old=%s new=%s", org_id, pod_id, row.pod_id)
    base.announce(org_id, row.name, str(row.pod_id), "recreate", OFFICER_ACTOR)
    return {"id": row.pod_id, "replaced": pod_id, "env_not_copied": list(saved.get("env_names") or [])}


def set_pod_admin(db, org_id: int, pod_id: str, enabled: object, caller: str | None, is_superadmin: bool) -> dict:
    """Turn pod admin on or off. Only the pod owner or the superadmin may. Commits."""
    if not isinstance(enabled, bool):
        raise GodfatherError("enabled must be true or false")
    row = base.find_pod(db, org_id, pod_id)
    if not is_superadmin and (caller is None or caller != row.created_by):
        raise GodfatherError("Only the pod owner can change pod admin", 403)
    row.admin_enabled = enabled
    row.admin_enabled_by = caller if enabled else None
    row.admin_enabled_at = utcnow() if enabled else None
    db.commit()
    logger.info("Godfather pod admin org=%s pod=%s enabled=%s by=%s", org_id, pod_id, enabled, caller)
    return _pod_to_dict(row, None) | {"status": None}


def update_pod(db, org_id: int, pod_id: str, data: object) -> dict:
    """Change who may connect (is_public, allowed_users) and the member setup. Commits.

    The pod gets a changed member setup on the next member connection.
    """
    if not isinstance(data, dict) or not ({"is_public", "allowed_users", "member_setup"} & set(data)):
        raise GodfatherError("Send is_public, allowed_users or member_setup")
    data = cast(dict, data)
    row = base.find_pod(db, org_id, pod_id)
    if "is_public" in data:
        if not isinstance(data["is_public"], bool):
            raise GodfatherError("is_public must be true or false")
        row.is_public = data["is_public"]
    if "allowed_users" in data:
        row.allowed_users = allowed_users(data["allowed_users"])
    if "member_setup" in data:
        setup = member_setup(data["member_setup"])
        if setup and not setup_supported(row.image_version):
            raise GodfatherError(f"{SETUP_NEEDS_IMAGE}. Recreate the pod first.", 422)
        saved = {key: value for key, value in (row.config or {}).items() if key != "member_setup"}
        # member_setup_clear asks the next connection to remove the files from the pod
        saved |= {"member_setup": setup} if setup else {"member_setup_clear": True}
        row.config = saved
        flag_modified(row, "config")
    db.commit()
    return _pod_to_dict(row, None) | {"status": None}


def act(
    db,
    org_id: int,
    pod_id: str,
    action: object,
    client: hosting.HostingClient | None = None,
    default_image: str | None = None,
) -> dict:
    """Start, stop, restart, terminate or recreate a pod. Terminate also forgets it. Commits."""
    if action not in ACTIONS:
        raise GodfatherError(f"action must be one of {', '.join(ACTIONS)}")
    if action == "recreate":
        return recreate(db, org_id, pod_id, default_image or config.GODFATHER_POD_IMAGE, client)
    row = base.find_pod(db, org_id, pod_id)
    name = row.name
    client = client or base.get_client(db, org_id, row.provider)
    if action == "start":
        base.call(client.start_pod, pod_id)
    elif action == "stop":
        base.call(client.stop_pod, pod_id)
    # there is no restart in the api. so stop and start.
    elif action == "restart":
        base.call(client.stop_pod, pod_id)
        base.call(client.start_pod, pod_id)
    else:
        _terminate(db, row, client)
    logger.info("Godfather pod %s org=%s pod=%s", action, org_id, pod_id)
    base.announce(org_id, name, pod_id, str(action), OFFICER_ACTOR)
    return {"id": pod_id, "action": action}


def _terminate(db, row: ComputePod, client: hosting.HostingClient) -> None:
    """Delete the pod on its provider, with its sessions, connections and row here. Commits."""
    org_id, pod_id = row.organization_id, row.pod_id
    try:
        client.delete_pod(pod_id)
    except hosting.HostingError as error:
        # we wanted it gone, and its gone. so thats a success, and we forget it here too.
        if error.status != 404:
            raise base.hosting_error(error) from error
        logger.info("Godfather pod already gone on %s org=%s pod=%s", row.provider, org_id, pod_id)
    db.query(ComputeSession).filter_by(organization_id=org_id, pod_id=pod_id).delete()
    db.query(ComputeConnection).filter_by(organization_id=org_id, pod_id=pod_id).delete()
    db.delete(row)
    db.commit()
