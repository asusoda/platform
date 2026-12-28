"""The outside services an org connects, the keys each one needs, and the modules that use it. No Flask here.

An integration has fields, each one an org secret, so its keys are saved encrypted with core.secrets. Some
integrations have a default for the whole deployment from .env; the org's own keys replace it. The org's keys
replace the deployment default as a whole, never field by field. An integration with no fields is set
only in .env, and the dashboard shows its state. Modules call register() for the
services they own and use() for the services they read.
"""

# every outside service has the same boring needs: which keys, is it connected, test it, who uses it. so a service
# only describes itself here, and the connections page draws itself from that. a new integration needs no new page.

import dataclasses
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import urlsplit

from core import limits, net, secrets
from core.errors import ServiceError
from core.log import get_logger

logger = get_logger("integrations")


class IntegrationError(ServiceError):
    """A test of an integration failed. The message says why, with no secret in it."""


@dataclass(frozen=True)
class Field:
    """One key of an integration, saved as the org secret name."""

    name: str
    label: str
    hint: str = ""
    # text: one line; url: an http(s) URL on a public host; json: a JSON document, such as a Google service account key
    kind: str = "text"
    # A secret field is never sent back. Other fields, such as a URL, show their saved value.
    secret: bool = True
    # The org can leave an optional field empty and still use its own keys
    optional: bool = False
    # A url field that must be https: the integration sends its key to this URL
    https_only: bool = False


@dataclass(frozen=True)
class Integration:
    key: str
    title: str
    description: str
    fields: tuple[Field, ...] = ()
    # The page of the docs site under /docs, such as modules/calendar
    docs: str | None = None
    # Whether .env gives a default for the whole deployment
    deployment: Callable[[], bool] | None = None
    # Connects with the org's keys, or the deployment default, and returns a short result
    test: Callable[[object, int], str] | None = None
    used_by: list[str] = dataclasses.field(default_factory=list)
    # Called with the session and org id after the org's keys change
    on_save: Callable[[object, int], None] | None = None

    def has_default(self) -> bool:
        """Whether .env gives a default for orgs with no keys of their own."""
        return bool(self.deployment and self.deployment())


INTEGRATIONS: dict[str, Integration] = {}


def register(integration: Integration) -> None:
    """Add an integration and declare its fields as org secrets."""
    INTEGRATIONS[integration.key] = integration
    for field in integration.fields:
        secrets.declare(field.name, f"{integration.title}: {field.label}")


def use(key: str, module: str) -> None:
    """Record that module reads the integration key."""
    integration = INTEGRATIONS.get(key)
    if integration is not None and module not in integration.used_by:
        integration.used_by.append(module)


def secret_names() -> set[str]:
    """The org secrets that integrations own."""
    return {field.name for integration in INTEGRATIONS.values() for field in integration.fields}


def status(db, org_id: int) -> list[dict]:
    """Each integration with its fields, whether the org set them, and where the keys come from."""
    saved = {secret["name"]: secret for secret in secrets.list_secrets(db, org_id)}
    by_title = sorted(INTEGRATIONS.values(), key=lambda integration: integration.title.lower())
    return [_integration_status(db, org_id, integration, saved) for integration in by_title]


def _integration_status(db, org_id: int, integration: Integration, saved: dict[str, dict]) -> dict:
    fields = [_field_status(db, org_id, field, saved.get(field.name, {})) for field in integration.fields]
    org_set = _org_set(integration, {field["name"] for field in fields if field["set"]})
    uses_default = not org_set and integration.has_default()
    return {
        "key": integration.key,
        "title": integration.title,
        "description": integration.description,
        "docs": integration.docs,
        "fields": fields,
        "editable": bool(fields),
        "source": "org" if org_set else "deployment" if uses_default else None,
        # With the deployment's keys, the org's use counts against these limits
        "metered_by": limits.metering(integration.key) if uses_default else [],
        "testable": integration.test is not None,
        "used_by": sorted(integration.used_by),
    }


def _field_status(db, org_id: int, field: Field, secret: dict) -> dict:
    """The field and its saved state. The value of a secret field never goes out."""
    is_set = bool(secret.get("set"))
    return {
        "name": field.name,
        "label": field.label,
        "hint": field.hint,
        "kind": field.kind,
        "secret": field.secret,
        "optional": field.optional,
        "set": is_set,
        "value": secrets.get_secret(db, org_id, field.name) if is_set and not field.secret else None,
        "updated_at": secret.get("updated_at"),
    }


# half filled in = not set. using the orgs url with our key would send our key to someone elses server. so its all
# theirs or all ours.
def _org_set(integration: Integration, set_names: set[str]) -> bool:
    required = {field.name for field in integration.fields if not field.optional}
    return bool(set_names) and required <= set_names


def connected(db, org_id: int, key: str) -> bool:
    """Whether the org has its own keys for the integration, or the deployment gives a default."""
    integration = INTEGRATIONS.get(key)
    if integration is None:
        return False
    return org_values(db, org_id, key) is not None or integration.has_default()


def org_values(db, org_id: int, key: str) -> dict[str, str] | None:
    """The org's own field values when it set every required field, else None. Optional fields may be missing."""
    integration = INTEGRATIONS.get(key)
    if integration is None or not integration.fields:
        return None
    values = {field.name: secrets.get_secret(db, org_id, field.name) for field in integration.fields}
    found = {name: value for name, value in values.items() if value}
    return found if _org_set(integration, set(found)) else None


def save(db, org_id: int, key: str, values: object, actor: str | None) -> None:
    """Set or clear the fields of an integration. A null value clears that field; a missing key leaves it.

    Every value is checked before the first write, so a bad value changes no field.
    """
    integration = INTEGRATIONS.get(key)
    if integration is None or not integration.fields:
        raise IntegrationError("This integration has no keys to set")
    changes = _checked_changes(integration, values)
    _ensure_complete(db, org_id, integration, changes)
    for name, value in changes.items():
        _write(db, org_id, name, value, actor)
    if integration.on_save is not None:
        try:
            integration.on_save(db, org_id)
        except Exception:
            logger.exception("on_save failed integration=%s org=%s", key, org_id)


def _checked_changes(integration: Integration, values: object) -> dict[str, str | None]:
    """values as field name to new value, or an IntegrationError that names the first problem."""
    if not isinstance(values, dict) or not values:
        raise IntegrationError("fields must be an object of field names and values")
    fields = {field.name: field for field in integration.fields}
    unknown = set(values) - set(fields)
    if unknown:
        raise IntegrationError(f"Unknown fields: {', '.join(sorted(unknown))}")
    changes = cast(dict[str, Any], values)
    if any(value is not None for value in changes.values()) and not secrets.configured():
        raise IntegrationError("SECRETS_KEY is not configured on this server")
    for name, value in changes.items():
        if value is not None:
            _validate_value(fields[name], value)
    return changes


def _validate_value(field: Field, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise IntegrationError(f"{field.name} must be a non-empty string")
    if field.kind == "json" and not _is_json_object(value):
        raise IntegrationError(f"{field.name} must be a JSON object")
    if field.kind == "url":
        try:
            net.check_public(value)
        except ValueError as error:
            raise IntegrationError(str(error)) from error
        if field.https_only and urlsplit(value).scheme != "https":
            raise IntegrationError("Use an https URL: the key would be sent in clear text")


def _ensure_complete(db, org_id: int, integration: Integration, changes: dict[str, str | None]) -> None:
    """Refuse a change that would leave the integration half set."""
    names = {field.name for field in integration.fields}
    saved = {secret["name"] for secret in secrets.list_secrets(db, org_id) if secret["set"]} & names
    # work out how it would look AFTER saving and check that, before we write anything.
    set_now = {name for name, value in changes.items() if value is not None}
    cleared = set(changes) - set_now
    after = (saved | set_now) - cleared
    if after and not _org_set(integration, after):
        missing = [field.label for field in integration.fields if not field.optional and field.name not in after]
        raise IntegrationError(f"Also set: {', '.join(missing)}")


def _write(db, org_id: int, name: str, value: str | None, actor: str | None) -> None:
    if value is None:
        secrets.delete_secret(db, org_id, name)
        return
    try:
        secrets.set_secret(db, org_id, name, value, actor)
    except secrets.SecretsError as error:
        raise IntegrationError(str(error)) from error


def _is_json_object(value: str) -> bool:
    try:
        return isinstance(json.loads(value), dict)
    except ValueError:
        return False


def test(db, org_id: int, key: str) -> str:
    """Run the integration's test. Raises IntegrationError when it fails."""
    integration = INTEGRATIONS.get(key)
    if integration is None or integration.test is None:
        raise IntegrationError("This integration has no test")
    return integration.test(db, org_id)
