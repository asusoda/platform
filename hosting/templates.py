"""App templates: ready-made manifests in apps/<name>/platform.app.yaml. No Flask here.

A template file is a manifest with a template block: a title, a summary, a suggested tag and the inputs an
officer fills in. Creating an app from a template fills the inputs, saves secret inputs as org secrets,
and registers the manifest inline through service.put_app.
"""

# writing a manifest from zero is a pain. a template is a manifest with holes in it: we ask for the values, fill the
# holes, and from there its a normal app.

import copy
import functools
import re
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from core import secrets
from core.log import get_logger

from . import base, service
from . import manifest as manifests
from .base import AppError
from .models import App

logger = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[1] / "apps"
FILE = "platform.app.yaml"
INPUT_KINDS = ("image", "env", "secret", "volume", "data_center")
MAX_VALUE = 2000
SECRET_NAME_PATTERN = re.compile(r"^app_[a-z0-9_]{1,96}$")

TEMPLATE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "minLength": 1, "maxLength": 60},
        "summary": {"type": "string", "minLength": 1, "maxLength": 120},
        "tag": {"type": "string", "pattern": manifests.TAG_PATTERN.pattern},
        "inputs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"enum": list(INPUT_KINDS)},
                    "key": {"type": "string", "pattern": r"^[A-Z][A-Z0-9_]{0,31}$"},
                    "label": {"type": "string", "minLength": 1, "maxLength": 60},
                    "required": {"type": "boolean"},
                },
                "required": ["kind", "label"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "summary", "inputs"],
    "additionalProperties": False,
}

# Values that stand in for inputs when a template is checked on load
_SAMPLES = {"image": "ghcr.io/example/app", "env": "x", "volume": "vol_example", "data_center": "US-KS-2"}


def _input_key(item: dict) -> str:
    """The key of an input in a create request: the env var name, or the kind for the other kinds."""
    return item["key"] if item["kind"] in ("env", "secret") else item["kind"]


def _secret_name(app: str, key: str) -> str:
    return f"{service.SECRET_PREFIX}{app.replace('-', '_')}_{key.lower()}"


def _fill(name: str, manifest: dict, inputs: list[dict], values: dict[str, str]) -> dict:
    """The manifest with each input that has a value set in it. Secret inputs map to org secret names."""
    filled = copy.deepcopy(manifest)
    for item in inputs:
        key = _input_key(item)
        if item["kind"] == "secret":
            filled.setdefault("secret_env", {})[key] = _secret_name(name, key)
        elif values.get(key):
            _set_input(filled, item["kind"], key, values[key])
    return filled


def _set_input(manifest: dict, kind: str, key: str, value: str) -> None:
    """Set one input in the manifest, at the place its kind says."""
    match kind:
        case "image":
            manifest["image"] = value
        case "env":
            manifest.setdefault("env", {})[key] = value
        case "volume":
            for mount in (manifest.get("mounts") or {}).get("network") or []:
                mount["volumeId"] = value
        case "data_center":
            manifest["dataCenterIds"] = [value]


def _parse_template(name: str, data: Any) -> dict:
    """The template in a loaded file, checked. Raises ValueError when the file is not a valid template."""
    if not isinstance(data, dict) or not isinstance(data.get("template"), dict):
        raise ValueError(f"{name}: no template block")
    manifest = {key: value for key, value in data.items() if key != "template"}
    meta = data["template"]
    try:
        jsonschema.validate(meta, TEMPLATE_SCHEMA)
    except jsonschema.ValidationError as error:
        raise ValueError(f"{name}: template: {error.message}") from error
    inputs = meta["inputs"]
    for item in inputs:
        if item["kind"] in ("env", "secret") and "key" not in item:
            raise ValueError(f"{name}: an {item['kind']} input needs a key")
        if item["kind"] == "volume" and not (manifest.get("mounts") or {}).get("network"):
            raise ValueError(f"{name}: a volume input needs mounts.network in the manifest")
    keys = [_input_key(item) for item in inputs]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{name}: two inputs have the same key")
    # fill it with dummy values and check it when we load. so a broken template shows up right away, and not when an
    # officer clicks create.
    sample = _fill(name, manifest, inputs, {_input_key(item): _SAMPLES.get(item["kind"], "x") for item in inputs})
    try:
        manifests.validated(sample)
    except AppError as error:
        raise ValueError(f"{name}: {error.message}") from error
    return {
        "name": name,
        "title": meta["title"],
        "summary": meta["summary"],
        "kind": manifest.get("kind", "service"),
        "tag": meta.get("tag"),
        "inputs": [
            {
                "key": _input_key(item),
                "kind": item["kind"],
                "label": item["label"],
                "required": item.get("required", True),
            }
            for item in inputs
        ],
        "manifest": manifest,
    }


@functools.cache
def _load(root: Path = ROOT) -> dict[str, dict]:
    found = {}
    for path in sorted(root.glob(f"*/{FILE}")):
        name = path.parent.name
        if not manifests.NAME_PATTERN.match(name):
            raise ValueError(f"{name}: a template folder name is lowercase letters, digits and dashes")
        found[name] = _parse_template(name, yaml.safe_load(path.read_text()))
    return found


def list_templates() -> list[dict]:
    """Every template, by name."""
    return [copy.deepcopy(template) for template in _load().values()]


def get_template(name: str) -> dict:
    found = _load().get(name)
    if found is None:
        raise AppError("No app template with this name", 404)
    return copy.deepcopy(found)


def _input_text(value: Any, label: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > MAX_VALUE:
        raise AppError(f"{label} must be text of {MAX_VALUE} characters or fewer")
    return value.strip()


def create(
    db,
    org_id: int,
    template: str,
    name: Any,
    values: Any = None,
    secret_values: Any = None,
    provider: Any = None,
    actor: str | None = None,
) -> dict:
    """Register a new app from a template. Saves the secret inputs as org secrets, then calls put_app. Commits.

    values maps input keys to text. secret_values maps secret keys to values. A secret that the org
    already saved can be left out.
    """
    found = get_template(template)
    manifests.validate_name(name)
    if db.query(App).filter_by(organization_id=org_id, name=name).first():
        raise AppError("An app with this name exists", 409)
    if provider is not None:
        base.provider(provider)
    texts = _read_texts(found["inputs"], values)
    new_secrets = _read_secrets(db, org_id, name, found["inputs"], secret_values)
    manifest = manifests.validated(_fill(name, found["manifest"], found["inputs"], texts))
    for secret, value in new_secrets.items():
        try:
            secrets.set_secret(db, org_id, secret, value, actor)
        except secrets.SecretsError as error:
            raise AppError(str(error), 503 if "SECRETS_KEY" in str(error) else 400) from error
    app = service.put_app(db, org_id, name, manifest=manifest, provider=provider)
    logger.info("app created from template app=%s template=%s", name, template)
    return app | {"template": template, "suggested_tag": found["tag"]}


def _read_texts(inputs: list[dict], values: Any) -> dict[str, str]:
    """The text of each input that is no secret, by input key."""
    values = values if isinstance(values, dict) else {}
    texts = {}
    for item in inputs:
        if item["kind"] == "secret":
            continue
        text = _input_text(values.get(item["key"]), item["label"])
        if not text and item["required"]:
            raise AppError(f"{item['label']} is required", 400)
        texts[item["key"]] = text
    return texts


def _read_secrets(db, org_id: int, app_name: str, inputs: list[dict], secret_values: Any) -> dict[str, str]:
    """The secrets to save, by org secret name. One that is left out must be saved already."""
    secret_values = secret_values if isinstance(secret_values, dict) else {}
    found = {}
    for item in inputs:
        if item["kind"] != "secret":
            continue
        secret = _secret_name(app_name, item["key"])
        if not SECRET_NAME_PATTERN.match(secret):
            raise AppError("name is too long for the secret names of this template")
        value = _input_text(secret_values.get(item["key"]), item["label"])
        if value:
            found[secret] = value
        elif secrets.get_secret(db, org_id, secret) is None:
            raise AppError(f"{item['label']} is required", 400)
    return found
