"""App deploys: create or change the pod, adopt a pod a failed create left, health checks, rollback. No Flask here.

The first deploy creates the pod; later deploys change its image, which restarts it. A create can fail after
the provider made the pod: the call times out, or the provider answers 5xx. So a first deploy looks for a pod
with the app's pod name first, and again after such a failure, and adopts it instead of making a second one.
A job polls the health path and marks the deployment healthy or failed.
"""

# a deploy = "run this image tag now". sounds like one api call, but the annoying part is everything that can go
# wrong in the middle: the provider times out but made the pod anyway, two people press deploy at once, the new
# version starts and never answers. most of this file is about those.

import datetime
import json
from typing import Any, Literal, NoReturn

from core import events, hosting
from core.log import get_logger
from core.time import utcnow
from hosting import base, service
from hosting import manifest as manifests
from hosting.base import AppError
from hosting.models import App, AppDeployment
from modules.godfather.models import ComputePod

logger = get_logger(__name__)

events.declare("app.deployed", "App deploys", "An app deploy ends: healthy, or failed with the reason.")

HEALTH_TIMEOUT = datetime.timedelta(minutes=15)
REDACTED = "(secret)"
FIRST_DEPLOY_RUNS = "The first deploy of this app still runs. Wait for it to finish, then deploy again"


def announce(app: App, deployment: AppDeployment) -> None:
    """Send the app.deployed event for a deployment that ended."""
    healthy = deployment.status == "healthy"
    fields = [("Tag", deployment.tag), ("By", str(deployment.actor or "-"))]
    if not healthy:
        fields.append(("Error", str(deployment.error or "-")))
    message = events.Message(
        title=f"App {app.name} {'is healthy' if healthy else 'deploy failed'}",
        fields=tuple(fields),
        color=events.GREEN if healthy else events.RED,
    )
    events.emit(app.organization_id, "app.deployed", message)


# the manifest never has secret values in it, only the NAME of the secret. the real value goes in right here, at the
# last moment. and for a dry run we show "(secret)" instead.
def _build_env(db, org_id: int | None, manifest: dict, redact: bool) -> dict[str, str]:
    env = dict(manifest.get("env") or {})
    for var, secret_name in (manifest.get("secret_env") or {}).items():
        if redact:
            env[var] = REDACTED
            continue
        value = base.secret_value(db, org_id, secret_name)
        if value is None:
            raise AppError(f"The org secret {secret_name} for {var} is not set", 409)
        env[var] = value
    return env


class _Call:
    """What a deploy sends: the image, the env, and the provider request for a pod id."""

    def __init__(
        self, db, org_id: int | None, org_prefix: str | None, app: App, manifest: dict, tag: str, redact: bool
    ):
        self.app = app
        self.org_prefix = org_prefix
        self.manifest = manifest
        self.image = f"{manifest['image']}@{tag}" if tag.startswith("sha256:") else f"{manifest['image']}:{tag}"
        self.env = _build_env(db, org_id, manifest, redact)
        self._create: tuple[str, str, dict] | None = None

    def request(self, pod_id: str | None, client: hosting.HostingClient | None) -> tuple[str, str, dict]:
        """The provider call: create the pod when pod_id is None, else change that pod.

        The create call is made once, because a provider may read its catalog for it. Raises AppError: 502
        when the provider did not answer, else 400.
        """
        if pod_id is None and self._create is not None:
            return self._create
        provider = base.provider_of(self.app)
        try:
            found = provider.request(
                str(self.app.name), self.org_prefix, pod_id, self.manifest, self.image, self.env, client
            )
        except hosting.HostingError as error:
            raise AppError(f"{provider.title}: {error.message}", 502 if hosting.retryable(error) else 400) from error
        if pod_id is None:
            self._create = found
        return found


# two people press deploy on a new app at the same second. without this we would create (and pay for) two pods. so
# touch the row first, postgres locks it, the second one waits and then sees that someone is already creating it.
def _claim(db, app: App) -> None:
    """Lock the app row until the next commit and refuse a deploy while the first deploy creates the pod.

    The update locks the row, so a second deploy waits here
    and then reads the pod id and deployments that the first deploy committed.
    """
    db.query(App).filter(App.id == app.id).update({App.id: App.id}, synchronize_session=False)
    db.refresh(app)
    if app.pod_id:
        return
    creating = db.query(AppDeployment.id).filter_by(app_id=app.id, status="deploying").first()
    if creating is not None:
        db.rollback()
        raise AppError(FIRST_DEPLOY_RUNS, 409)


# before we adopt a pod just because the name fits, make sure it isnt someone elses.
def _taken_pod_ids(db, app: App) -> set[str]:
    """The pod ids that another app or a Godfather pod of the org already has, so a deploy never adopts them."""
    apps = db.query(App.pod_id).filter(
        App.organization_id.is_(None) if app.organization_id is None else App.organization_id == app.organization_id,
        App.provider == app.provider,
        App.id != app.id,
        App.pod_id.isnot(None),
    )
    held = {str(pod_id) for (pod_id,) in apps}
    if app.organization_id is not None:
        pods = db.query(ComputePod.pod_id).filter_by(organization_id=app.organization_id, provider=app.provider)
        held |= {str(pod_id) for (pod_id,) in pods}
    return held


def _find_adoptable_pod(db, app: App, client: hosting.HostingClient, name: str) -> str | None:
    """The id of a pod on the account with the app's pod name that nothing here has, or None."""
    found = hosting.find_by_name(base.provider_of(app), client, name, _taken_pod_ids(db, app))
    if found is None:
        return None
    logger.info("deploy adopts pod app=%s org=%s pod=%s", app.name, app.organization_id, found.get("id"))
    return str(found["id"])


def _create(db, app: App, client: hosting.HostingClient, call: _Call) -> None:
    """Give the app its pod: adopt the pod with its name, or create one. Sets app.pod_id.

    Raises HostingError when the provider fails, AppError when it cannot place the manifest.
    """
    _, _, body = call.request(None, client)
    name = str(body["name"])
    pod_id = _find_adoptable_pod(db, app, client, name)
    if pod_id is None:
        try:
            created = client.create_pod(dict(body))
        except hosting.HostingError as error:
            # create failed, but did it really? on a timeout or a 5xx the pod can exist anyway, so look again. on a
            # 4xx the provider said no, nothing to look for.
            pod_id = _find_adoptable_pod(db, app, client, name) if hosting.retryable(error) else None
            if pod_id is None:
                raise
            logger.warning("create failed and a pod with the name exists app=%s error=%s", app.name, error.message)
        else:
            app.pod_id = str(created["id"])
            return
    _, _, body = call.request(pod_id, client)
    client.update_pod(pod_id, body)
    app.pod_id = pod_id


def _end(deployment: AppDeployment, status: str, now: datetime.datetime, error: str | None = None) -> None:
    deployment.status = status
    deployment.finished_at = now
    deployment.error = error


def _fail(db, app: App, deployment: AppDeployment, error: str, cause: Exception) -> NoReturn:
    """Record the deployment as failed, send the event, and raise AppError 502."""
    _end(deployment, "failed", utcnow(), error)
    db.commit()
    announce(app, deployment)
    raise AppError(f"Deploy failed: {error}", 502) from cause


def deploy(
    db,
    org_id: int | None,
    org_prefix: str | None,
    name: str,
    tag: Any,
    actor: str | None,
    dry_run: bool = False,
    ref: Any = None,
    manifest: dict | None = None,
) -> dict:
    """Point the app's pod at a new image tag, creating the pod on the first deploy. Commits.

    An app with a repo reads its manifest file at ref first. manifest, from a rollback, skips that.
    """
    if not isinstance(tag, str) or not manifests.TAG_PATTERN.match(tag):
        raise AppError("tag must be an image tag or a sha256 digest")
    app = base.find(db, org_id, name)
    manifest_ref = None
    if manifest is None:
        manifest, manifest_ref = _read_manifest(db, org_id, app, ref)
    manifests.validated(manifest, app.provider)
    if app.provider == base.SERVER and org_id is not None:
        service.check_server(db, org_id, name, manifest, new=False)
    if dry_run:
        return _preview(db, org_id, _Call(db, org_id, org_prefix, app, manifest, tag, redact=True), tag)

    client = base.client_for(db, org_id, app.provider)
    call = _Call(db, org_id, org_prefix, app, manifest, tag, redact=False)
    if not app.pod_id:
        # Checks the create call before the claim, so a manifest the provider cannot place records no deploy
        call.request(None, client)
    _claim(db, app)
    deployment = _record_deployment(db, app, manifest, manifest_ref, tag, actor)
    try:
        if app.pod_id:
            _update(app, client, call)
        else:
            _create(db, app, client, call)
    except (hosting.HostingError, AppError) as error:
        _fail(db, app, deployment, error.message, error)
    except (KeyError, TypeError) as error:
        _fail(db, app, deployment, f"{base.provider_of(app).title} returned no pod id", error)
    app.current_tag = tag
    app.updated_at = utcnow()
    db.commit()
    logger.info("deploy started app=%s tag=%s pod=%s", app.name, tag, app.pod_id)
    return {"deployment": service.deployment_dict(deployment), "pod_id": app.pod_id}


def _read_manifest(db, org_id: int | None, app: App, ref: Any) -> tuple[dict, str | None]:
    """The manifest to deploy and the git ref it came from: the file in the app's repo at ref, else the saved one."""
    if app.repo:
        git_ref = manifests.safe_path(ref, manifests.REF_PATTERN, "ref") if ref is not None else None
        return manifests.fetch_manifest(db, org_id, str(app.repo), str(app.manifest_path), git_ref), git_ref
    if ref is not None:
        raise AppError("ref applies only to apps registered with a repo")
    return base.manifest_of(app), None


# does all the same work and stops right before sending. so what you see is exactly what would go out.
def _preview(db, org_id: int | None, call: _Call, tag: str) -> dict:
    """The answer of a dry run: the provider request, with the secret values left out."""
    try:
        client = base.client_for(db, org_id, call.app.provider)
    except AppError:
        client = None
    pod_id = str(call.app.pod_id) if call.app.pod_id else None
    method, path, body = call.request(pod_id, client)
    return {
        "dry_run": True,
        "tag": tag,
        "manifest": call.manifest,
        "request": {"method": method, "path": path, "body": body},
    }


def _record_deployment(
    db, app: App, manifest: dict, manifest_ref: str | None, tag: str, actor: str | None
) -> AppDeployment:
    """Save the manifest on the app and add the deploying row, which replaces one that still runs. Commits.

    The deploying row without a pod id is the claim that _claim refuses; the commit ends the lock.
    """
    db.query(AppDeployment).filter_by(app_id=app.id, status="deploying").update(
        {"status": "failed", "finished_at": utcnow(), "error": "Replaced by a later deployment"},
        synchronize_session=False,
    )
    stored = json.dumps(manifest, sort_keys=True)
    deployment = AppDeployment(
        app_id=app.id, tag=tag, status="deploying", actor=actor, manifest=stored, manifest_ref=manifest_ref
    )
    app.manifest = stored
    db.add(deployment)
    db.commit()
    return deployment


def _update(app: App, client: hosting.HostingClient, call: _Call) -> None:
    """Change the app's pod to the new image."""
    pod_id = str(app.pod_id)
    _, _, body = call.request(pod_id, client)
    updated = client.update_pod(pod_id, body)
    # This server moves a container with a legacy name to its new name
    if app.provider == base.SERVER and isinstance(updated, dict) and updated.get("id"):
        app.pod_id = str(updated["id"])


# there is no "undo" in here. rolling back is just another deploy, with the last tag that was healthy and the
# manifest it had back then.
def rollback(
    db, org_id: int | None, org_prefix: str | None, name: str, actor: str | None, dry_run: bool = False
) -> dict:
    """Deploy the newest healthy tag other than the current one, with the manifest it ran with."""
    app = base.find(db, org_id, name)
    previous = (
        db.query(AppDeployment)
        .filter(AppDeployment.app_id == app.id, AppDeployment.status == "healthy", AppDeployment.tag != app.current_tag)
        .order_by(AppDeployment.started_at.desc())
        .first()
    )
    if previous is None:
        raise AppError("No earlier healthy deployment to roll back to", 409)
    manifest = json.loads(str(previous.manifest)) if previous.manifest else None
    return deploy(db, org_id, org_prefix, name, str(previous.tag), actor, dry_run, manifest=manifest)


def _health_check(health: dict) -> str | None:
    """The health check a provider runs: an HTTP path, None for a TCP connect, or "running" for the state alone."""
    if health.get("running"):
        return "running"
    return health.get("path")


def _is_healthy(app: App) -> bool:
    if not app.pod_id:
        return False
    health = base.manifest_of(app)["health"]
    return base.provider_of(app).healthy(str(app.pod_id), health.get("port", 0), _health_check(health))


def deploying_orgs(db) -> list[int | None]:
    """The orgs with a deployment that is deploying. None stands for the shared apps, which have no org."""
    rows = (
        db.query(App.organization_id)
        .join(AppDeployment, AppDeployment.app_id == App.id)
        .filter(AppDeployment.status == "deploying")
        .distinct()
        .all()
    )
    return [org_id for (org_id,) in rows]


# the pod starting is not the same as the app working. so keep asking its health path until it answers, and after 15
# minutes stop hoping.
def check_deployments(db, now: datetime.datetime | None = None, org_id: int | None | Literal["all"] = "all") -> dict:
    """Mark running deployments healthy when their health path answers, failed after HEALTH_TIMEOUT. Commits.

    org_id limits the check to the apps of one org, or to the shared apps when it is None.
    """
    now = now or utcnow()
    counts = {"healthy": 0, "failed": 0, "waiting": 0}
    ended = []
    running = db.query(AppDeployment, App).join(App, App.id == AppDeployment.app_id)
    if org_id is None:
        running = running.filter(App.organization_id.is_(None))
    elif org_id != "all":
        running = running.filter(App.organization_id == org_id)
    for deployment, app in running.filter(AppDeployment.status == "deploying").all():
        if _is_healthy(app):
            _end(deployment, "healthy", now)
        elif deployment.started_at <= now - HEALTH_TIMEOUT:
            _end(deployment, "failed", now, "The health path did not answer in time")
        else:
            counts["waiting"] += 1
            continue
        counts[deployment.status] += 1
        ended.append((app, deployment))
    db.commit()
    for app, deployment in ended:
        announce(app, deployment)
    return counts
