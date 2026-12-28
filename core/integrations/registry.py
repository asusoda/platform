"""The outside services an org connects, the keys each one needs, and the modules that use it. No Flask here.

An integration has fields, each one an org secret, so its keys are saved encrypted with core.secrets. Some
integrations have a default for the whole deployment from .env; the org's own keys replace it. The org's keys
replace the deployment default as a whole, never field by field. An integration with no fields is set
only in .env, and the dashboard shows its state. Modules call register() for the
services they own and use() for the services they read.
"""

# every outside service has the same boring needs: which keys, is it connected, test it, who uses it. so a service
# only describes itself here, and the connections page draws itself from that. a new integration needs no new page.

import json
from collections.abc import Callable
from dataclasses import dataclass, field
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
    used_by: list[str] = field(default_factory=list)
    # Called with the session and org id after the org's keys change
    on_save: Callable[[object, int], None] | None = None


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
    result = []
    for integration in sorted(INTEGRATIONS.values(), key=lambda integration: integration.title.lower()):
        fields = []
        set_names: set[str] = set()
        for field in integration.fields:
            is_set = bool(saved.get(field.name, {}).get("set"))
            if is_set:
                set_names.add(field.name)
            fields.append(
                {
                    "name": field.name,
                    "label": field.label,
                    "hint": field.hint,
                    "kind": field.kind,
                    "secret": field.secret,
                    "optional": field.optional,
                    "set": is_set,
                    "value": secrets.get_secret(db, org_id, field.name) if is_set and not field.secret else None,
                    "updated_at": saved.get(field.name, {}).get("updated_at"),
                }
            )
        org_set = _org_set(integration, set_names)
        deployment = bool(integration.deployment and integration.deployment())
        result.append(
            {
                "key": integration.key,
                "title": integration.title,
                "description": integration.description,
                "docs": integration.docs,
                "fields": fields,
                "editable": bool(fields),
                "source": "org" if org_set else "deployment" if deployment else None,
                # With the deployment's keys, the org's use counts against these limits
                "metered_by": limits.metering(integration.key) if not org_set and deployment else [],
                "testable": integration.test is not None,
                "used_by": sorted(integration.used_by),
            }
        )
    return result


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
    if org_values(db, org_id, key) is not None:
        return True
    return bool(integration.deployment and integration.deployment())


def org_values(db, org_id: int, key: str) -> dict[str, str] | None:
    """The org's own field values when it set every required field, else None. Optional fields may be missing."""
    integration = INTEGRATIONS.get(key)
    if integration is None or not integration.fields:
        return None
    found = {field.name: v for field in integration.fields if (v := secrets.get_secret(db, org_id, field.name))}
    return found if _org_set(integration, set(found)) else None


def save(db, org_id: int, key: str, values: object, actor: str | None) -> None:
    """Set or clear the fields of an integration. A null value clears that field; a missing key leaves it.

    Every value is checked before the first write, so a bad value changes no field.
    """
    integration = INTEGRATIONS.get(key)
    if integration is None or not integration.fields:
        raise IntegrationError("This integration has no keys to set")
    if not isinstance(values, dict) or not values:
        raise IntegrationError("fields must be an object of field names and values")
    names = {field.name for field in integration.fields}
    unknown = set(values) - names
    if unknown:
        raise IntegrationError(f"Unknown fields: {', '.join(sorted(unknown))}")
    changes = cast(dict[str, Any], values)
    kinds = {field.name: field.kind for field in integration.fields}
    https_only = {field.name for field in integration.fields if field.https_only}
    if any(change is not None for change in changes.values()) and not secrets.configured():
        raise IntegrationError("SECRETS_KEY is not configured on this server")
    for name, value in changes.items():
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise IntegrationError(f"{name} must be a non-empty string")
        if value is not None and kinds[name] == "json" and not _json_object(value):
            raise IntegrationError(f"{name} must be a JSON object")
        if value is not None and kinds[name] == "url":
            try:
                net.check_public(str(value))
            except ValueError as error:
                raise IntegrationError(str(error)) from error
            if name in https_only and urlsplit(str(value)).scheme != "https":
                raise IntegrationError("Use an https URL: the key would be sent in clear text")
    saved = {secret["name"] for secret in secrets.list_secrets(db, org_id) if secret["set"]} & names
    # work out how it would look AFTER saving and check that, before we write anything.
    after = (saved | {field_name for field_name, change in changes.items() if change is not None}) - {
        field_name for field_name, change in changes.items() if change is None
    }
    if after and not _org_set(integration, after):
        missing = [field.label for field in integration.fields if not field.optional and field.name not in after]
        raise IntegrationError(f"Also set: {', '.join(missing)}")
    for name, value in changes.items():
        if value is None:
            secrets.delete_secret(db, org_id, name)
        else:
            try:
                secrets.set_secret(db, org_id, name, value, actor)
            except secrets.SecretsError as error:
                raise IntegrationError(str(error)) from error
    if integration.on_save is not None:
        try:
            integration.on_save(db, org_id)
        except Exception:
            logger.exception("on_save failed integration=%s org=%s", key, org_id)


def _json_object(value: object) -> bool:
    try:
        return isinstance(value, str) and isinstance(json.loads(value), dict)
    except ValueError:
        return False


def test(db, org_id: int, key: str) -> str:
    """Run the integration's test. Raises IntegrationError when it fails."""
    integration = INTEGRATIONS.get(key)
    if integration is None or integration.test is None:
        raise IntegrationError("This integration has no test")
    return integration.test(db, org_id)
