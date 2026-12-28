"""Shared apps: apps the deployment owns on This server, which orgs subscribe to and use. No Flask here.

A shared app is an App row with no org. The superadmin registers, deploys and rolls it back with the same hosting
service as an org's app. Its secrets are deployment secrets named shared_<app>_<key>. A dash in the app name is
two underscores, so one app's secret cannot match another's. An org subscribes on the Shared tab of Explore.
The manifest's "access" field says what a subscription does in the app:

- vaultwarden: Platform signs in to the Vaultwarden admin page with the app's ADMIN_TOKEN and invites each email.
  Each person sets their own master password, so Platform never holds the keys of an org's vault. The first officer
  makes the org's Vaultwarden organization, and the org's items stay inside it.
"""

# some apps make sense once for everyone, like one password vault for the whole server instead of one per org. thats
# a shared app: a normal app row, just with no org on it. so deploy, rollback and health all work the same and we
# didnt need a second system.

import re
from typing import Any

import requests

from core import secrets
from core.errors import ServiceError
from core.log import get_logger
from core.time import iso
from hosting import base, service
from hosting.models import App, SharedAppSubscription

logger = get_logger(__name__)

SECRET_PREFIX = "shared_"  # nosec B105 - a secret name prefix, not a value
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")
MAX_EMAILS = 20
TIMEOUT_SECONDS = 15
SECRET_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


class SharedAppError(ServiceError, ValueError):
    pass


def _find(db, name: str) -> App:
    app = db.query(App).filter(App.organization_id.is_(None), App.name == name).first()
    if app is None:
        raise SharedAppError("No shared app with this name", 404)
    return app


def _access_kind(app: App) -> str | None:
    """What a subscription does in the app, or None for an app that orgs do not subscribe to."""
    return (base.manifest_of(app).get("access") or {}).get("kind")


def _summary(db, app: App) -> dict:
    manifest = base.manifest_of(app)
    subscribers = db.query(SharedAppSubscription).filter_by(app_id=app.id).count()
    return {
        "name": app.name,
        "kind": manifest.get("kind", "service"),
        "description": manifest.get("description"),
        "url": manifest.get("url"),
        "access": _access_kind(app),
        "current_tag": app.current_tag,
        "subscribers": subscribers,
    }


# The superadmin side


def list_shared(db) -> list[dict]:
    """Every shared app, with its latest deployment and how many orgs subscribe."""
    apps = db.query(App).filter(App.organization_id.is_(None)).order_by(App.name).all()
    return [service.app_dict(db, app) | {"subscribers": _summary(db, app)["subscribers"]} for app in apps]


def put_shared(db, name: str, manifest: Any) -> dict:
    """Create a shared app or replace its manifest. Shared apps run on This server. Commits."""
    return service.put_app(db, None, name, manifest=manifest, provider=base.SERVER)


def get_shared(db, name: str) -> dict:
    app = _find(db, name)
    return service.get_app(db, None, name) | {
        "secrets": _secret_keys(db, name),
        "subscribers": [
            {
                "org_id": subscription.organization_id,
                "invited": len(subscription.invited or []),
                "since": iso(subscription.created_at),
            }
            for subscription in db.query(SharedAppSubscription).filter_by(app_id=app.id).all()
        ],
    }


# why the double underscore? say we have an app "vault" and another one "vault-db". with a single underscore, vault
# + DB_PASS and vault-db + PASS both become shared_vault_db_pass, and one app reads the others secret.
def _secret_prefix(name: str) -> str:
    """shared_<app>_ with each dash in the app name written as two underscores."""
    return f"{SECRET_PREFIX}{name.replace('-', '__')}_"


def secret_name(app_name: str, key: str) -> str:
    """The deployment secret that a shared app's manifest names in secret_env."""
    return _secret_prefix(app_name) + key.lower()


def _secret_keys(db, name: str) -> list[str]:
    """The env keys saved for this app. A secret that only shares the name prefix of another app is left out."""
    prefix = _secret_prefix(name)
    keys = []
    for secret in secrets.deployment_secret_names(db, prefix):
        key = secret[len(prefix) :]
        if SECRET_KEY.match(key.upper()):
            keys.append(key)
    return keys


def set_secrets(db, name: str, values: Any, actor: str | None) -> dict:
    """Save or remove (null) the shared app's secrets, by env key. Values are never returned. Commits."""
    _find(db, name)
    if not isinstance(values, dict) or not values:
        raise SharedAppError('Send "secrets": an object of env key to value, or null to remove')
    chosen = []
    for key, value in values.items():
        if not isinstance(key, str) or not SECRET_KEY.match(key):
            raise SharedAppError("A secret key is an env name in capitals, such as ADMIN_TOKEN")
        secret = secret_name(name, key)
        if len(secret) > 100:
            raise SharedAppError("The secret name is too long. Use a shorter app name or env key")
        chosen.append((secret, value))
    for secret, value in chosen:
        try:
            if value is None:
                secrets.delete_deployment_secret(db, secret)
            else:
                secrets.set_deployment_secret(db, secret, value, actor)
        except secrets.SecretsError as error:
            raise SharedAppError(str(error), 503) from error
    return {"secrets": _secret_keys(db, name)}


# The org side


def for_org(db, org_id: int) -> list[dict]:
    """The deployed shared apps that orgs subscribe to (those with an access kind), and whether the org subscribes
    and whom it invited. Others, such as the embedding server, are the deployment's own."""
    deployed = db.query(App).filter(App.organization_id.is_(None), App.current_tag.isnot(None)).order_by(App.name)
    mine = {
        subscription.app_id: subscription
        for subscription in db.query(SharedAppSubscription).filter_by(organization_id=org_id).all()
    }
    found = []
    for app in deployed.all():
        if _access_kind(app) is None:
            continue
        subscription = mine.get(app.id)
        invited = list(subscription.invited or []) if subscription else []
        found.append(_summary(db, app) | {"subscribed": subscription is not None, "invited": invited})
    return found


def _parse_emails(value: Any) -> list[str]:
    if not isinstance(value, list) or not value or len(value) > MAX_EMAILS:
        raise SharedAppError(f"Send emails: a list of 1 to {MAX_EMAILS} email addresses")
    found = []
    for email in value:
        if not isinstance(email, str) or not EMAIL.match(email.strip()):
            raise SharedAppError(f"Not an email address: {email}")
        found.append(email.strip().lower())
    return sorted(set(found))


# we only send the invite. each person picks their own master password on the vault itself, so we never hold a key
# that opens anything.
def _vaultwarden_invite(db, app: App, emails: list[str]) -> dict[str, str]:
    """Invite each email to Vaultwarden through its admin page. Returns email to result."""
    manifest = base.manifest_of(app)
    url = str(manifest.get("url") or "").rstrip("/")
    token_name = (manifest.get("secret_env") or {}).get("ADMIN_TOKEN")
    token = secrets.get_deployment_secret(db, token_name) if token_name else None
    if not url or not token:
        raise SharedAppError("The vault has no url or no ADMIN_TOKEN secret yet. Ask the superadmin", 409)
    session = _vaultwarden_admin(url, token)
    return {email: _invite_email(session, url, email) for email in emails}


def _vaultwarden_admin(url: str, token: str) -> requests.Session:
    """A session that is signed in to the vault's admin page."""
    session = requests.Session()
    session.headers["User-Agent"] = "Platform shared apps"
    try:
        login = session.post(f"{url}/admin", data={"token": token}, timeout=TIMEOUT_SECONDS, allow_redirects=False)
    except requests.RequestException as error:
        raise SharedAppError(f"The vault did not answer: {type(error).__name__}", 502) from error
    if login.status_code >= 400 or "VW_ADMIN" not in session.cookies:
        raise SharedAppError("The vault refused the admin token. Ask the superadmin to save it again", 502)
    return session


def _invite_email(session: requests.Session, url: str, email: str) -> str:
    """Invite one person and say how it went. A text that starts with "not " is a failure."""
    try:
        response = session.post(f"{url}/admin/invite", json={"email": email}, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as error:
        return f"not invited: {type(error).__name__}"
    if response.status_code < 400:
        return "invited"
    if response.status_code == 409 or "already" in response.text.lower():
        return "already has an account"
    return f"not invited: the vault answered {response.status_code}"


# what "subscribe" means is different for every app, so its a dict: kind -> function. a new kind of shared app = one
# more line here.
ACCESS = {"vaultwarden": _vaultwarden_invite}


def subscribe(db, org_id: int, name: str, emails: Any, actor: str | None) -> dict:
    """Subscribe the org to a shared app and give the emails access, as the app's access kind says. Commits."""
    app = _find(db, name)
    if not app.current_tag:
        raise SharedAppError("This shared app is not deployed yet", 409)
    access = _access_kind(app)
    if not access:
        raise SharedAppError("Orgs do not subscribe to this shared app", 409)
    results = ACCESS[access](db, app, _parse_emails(emails))
    subscription = db.query(SharedAppSubscription).filter_by(app_id=app.id, organization_id=org_id).first()
    if subscription is None:
        subscription = SharedAppSubscription(app_id=app.id, organization_id=org_id, invited=[], created_by=actor)
        db.add(subscription)
    # only remember the ones that worked. the person can try the failed ones again.
    done = [email for email, result in results.items() if not result.startswith("not ")]
    subscription.invited = sorted({*(subscription.invited or []), *done})
    db.commit()
    logger.info("shared app subscribed app=%s org=%s invited=%s", name, org_id, len(done))
    return {"name": name, "subscribed": True, "results": results, "invited": subscription.invited}


def unsubscribe(db, org_id: int, name: str) -> dict:
    """End the org's subscription. The accounts in the app stay; the app's admin removes them. Commits."""
    app = _find(db, name)
    db.query(SharedAppSubscription).filter_by(app_id=app.id, organization_id=org_id).delete()
    db.commit()
    return {"name": name, "subscribed": False}
