"""Organization logic shared by the REST API, the bot and jobs. No Flask here."""

import re
from typing import cast
from urllib.parse import urlparse

from core import submodules
from core.errors import ServiceError
from modules.auth import scopes
from modules.manifest import NEW_ORG_MODULES, load_submodules
from modules.organizations.models import Organization

scopes.declare("org:read", "Read the org's name, description, settings and enabled modules")
scopes.declare(
    "settings:write",
    "Turn modules on or off; change the description, points settings, branding, CI repos and LeetCode post; "
    "resolve and delete notifications and errors",
)

# Modules an organization can turn off. Every other module is always on. A module missing from an org's config is
# on, so existing orgs keep every feature until an officer turns one off. A new org starts with the modules in
# NEW_ORG_MODULES of modules/manifest.py on and the rest of these off.
OPTIONAL_MODULES = {
    "points": "Points, leaderboards and event check-ins",
    "calendar": "Notion to Google Calendar sync and the public events feed",
    "godfather": "GPU and CPU pods on the org's RunPod account that members SSH into",
    "feeds": "New job listings and hackathons posted to an alert destination",
    "uptime": "Checks of sites and Hosting apps, with an event when one goes down or up",
    "knowledge": "Pages and documents that agents search",
    "integrations": "Tools of the services the org connects, for agents",
    "hosting": "Apps the org deploys to a hosting provider",
}

# Old switch keys, accepted on write for one release and saved under the new key. Responses use the new keys only.
LEGACY_SWITCHES = {
    "runpod": "hosting",
    "storefront": "points.store",
    "leetcode": "bot.leetcode",
    "games": "bot.games",
}

# For one release, a sub-module that may be on while its module is off, when this other module is on. The web
# search tool belonged to integrations before knowledge.web, and an org with integrations on and knowledge off
# keeps it.
LEGACY_PARENTS = {"knowledge.web": "integrations"}

BRANDING_KEYS = ("logo_url", "accent_color", "website_url")
MAX_URL = 500
MAX_DESCRIPTION = 500
SETTING_KEYS = ("description",)
# Org config keys that their own routes write. PUT settings keeps their stored values.
# this route takes the config from the request body. and once it took all of it, so an officer could just write
# access.knowledge_publisher in there and give their own org the right to publish for everyone. so now these keys
# always keep what is stored, no matter what the body says.
OWN_ROUTE_KEYS = ("modules", "leetcode", "knowledge", "branding", "dashboard", "godfather", "access")

# No two dashes in a row: they separate the org and the app in container names on This server
PREFIX_PATTERN = re.compile(r"^(?!.*--)[a-z0-9_-]{2,20}$")
# First path parts of the dashboard that are not an org, so no org may take them as its prefix
RESERVED_PREFIXES = frozenset({"admin", "auth", "login", "store", "godfather"})
ACCENT_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")


class ModuleError(ServiceError, ValueError):
    pass


class OrganizationError(ServiceError, ValueError):
    pass


class BrandingError(ServiceError, ValueError):
    pass


class SettingsError(ServiceError, ValueError):
    pass


# Find an org


def find_active(db, org_id: int) -> Organization | None:
    """The active org with this id, or None."""
    return db.query(Organization).filter_by(id=org_id, is_active=True).first()


def find_by_prefix(db, prefix: str | None, *, active_only: bool = False) -> Organization | None:
    """The org with this prefix, or None. With active_only, an inactive org is None too."""
    query = db.query(Organization).filter_by(prefix=prefix)
    if active_only:
        query = query.filter_by(is_active=True)
    return query.first()


def name_for_guild(db, guild_id: object) -> str | None:
    """The name of the active org on this Discord server, or None."""
    org = db.query(Organization).filter_by(guild_id=str(guild_id), is_active=True).first()
    return org.name if org else None


# Module switches


def switch_keys() -> list[str]:
    """Every key an org can turn on or off: the optional modules, then each sub-module as <module>.<name>."""
    load_submodules()
    return [*OPTIONAL_MODULES, *submodules.SUBMODULES]


def switch_key(name: str) -> str:
    """The current key for a switch name, which may be a legacy key such as storefront."""
    return LEGACY_SWITCHES.get(name, name)


def new_org_switches() -> dict[str, bool]:
    """The switches of a new org: on for the modules in NEW_ORG_MODULES, off for the other modules and every
    sub-module."""
    return {name: name in NEW_ORG_MODULES for name in switch_keys()}


# the one question the whole platform keeps asking: is this on for this org? careful, "not set" means two different
# things. a module that isnt set is on (so older orgs didnt lose anything when switches came), a sub-module that
# isnt set is off.
def module_enabled(org: Organization, name: str) -> bool:
    """Whether a module or a sub-module is on. A sub-module is on when its module is on and its own switch is on.

    A missing module switch is on. A missing sub-module switch is off. A sub-module in LEGACY_PARENTS is also on
    when its own switch and the module it names are on.
    """
    # "points.store" -> module points, submodule store. "points" -> module points, no submodule.
    switches = org.section("modules")
    module, _, submodule = name.partition(".")
    if submodule:
        if switches.get(name) is not True:
            return False
        legacy_parent = LEGACY_PARENTS.get(name)
        return module_enabled(org, module) or (legacy_parent is not None and module_enabled(org, legacy_parent))
    if name not in OPTIONAL_MODULES:
        return True
    return switches.get(name, True) is not False


# for jobs. why crawl anything if no org has it on?
def any_org_uses(db, name: str) -> bool:
    """Whether an active org has the module or sub-module on. True for a module that no org can turn off."""
    load_submodules()
    if name not in OPTIONAL_MODULES and name not in submodules.SUBMODULES:
        return True
    return any(module_enabled(org, name) for org in db.query(Organization).filter_by(is_active=True))


def module_states(org: Organization) -> list[dict]:
    """Each switch and whether it is on. A sub-module row names its parent and is on only when the parent is on."""
    load_submodules()
    rows: list[dict] = []
    for name, description in OPTIONAL_MODULES.items():
        rows.append({"name": name, "description": description, "enabled": module_enabled(org, name)})
    for submodule in submodules.SUBMODULES.values():
        rows.append(
            {
                "name": submodule.key,
                "description": submodule.description,
                "enabled": module_enabled(org, submodule.key),
                "parent": submodule.module,
                "shared": submodule.shared,
            }
        )
    return rows


def limits(db, org: Organization) -> list[dict]:
    """Each declared limit for the org, what it uses, and whether the limit's module is on for it."""
    from core import limits as core_limits
    from modules.manifest import load_tools

    load_tools()  # imports every module's service, so each limit is declared
    return [row | {"enabled": module_enabled(org, row["module"])} for row in core_limits.report(db, org.id)]


# check everything first, write after. if one name in the request is wrong, nothing changes at all.
def set_modules(db, org: Organization, changes: object, actor: str | None = None) -> list[dict]:
    """Turn modules and sub-modules on or off. `changes` maps a switch key (or a legacy key) to a bool. Commits.

    A shared sub-module also gets or loses its subscription row in the same commit, with the subscriptions limit
    checked. A sub-module that goes from off to on runs its on_enable after the commit.
    """
    switches = _validate_switches(changes)
    # remember which ones go from off to on. we need that later, and after we save they all just look on.
    turned_on = []
    for key, is_on in switches.items():
        submodule = submodules.get(key)
        if submodule is None:
            continue
        if is_on and not module_enabled(org, key):
            turned_on.append(submodule)
        if submodule.shared:
            submodules.set_subscription(db, org.id, submodule, is_on, actor)
    org.set_section("modules", org.section("modules") | switches)
    db.commit()
    # only after the commit. the hook can start real work, and that work should see the switch as on.
    for submodule in turned_on:
        if submodule.on_enable is not None and module_enabled(org, submodule.key):
            submodule.on_enable(db, org.id)
    return module_states(org)


def _validate_switches(changes: object) -> dict[str, bool]:
    """The changes under the current switch keys. Raises ModuleError for an unknown key or a value that is no bool."""
    if not isinstance(changes, dict) or not changes:
        raise ModuleError("Send a non-empty object of module name to true or false")
    keys = switch_keys()
    switches: dict[str, bool] = {}
    for name, enabled in changes.items():
        key = switch_key(name)
        if key not in keys:
            raise ModuleError(f"Unknown or required module: {name}")
        if not isinstance(enabled, bool):
            raise ModuleError(f"Value for {name} must be true or false")
        switches[key] = enabled
    return switches


# A new org


def create_organization(
    db,
    *,
    name: str,
    prefix: str,
    guild_id: str,
    officer_role_id: str | None = None,
    description: str | None = None,
    modules_on: tuple[str, ...] = (),
    modules_off: tuple[str, ...] = (),
) -> Organization:
    """Create an org with default settings and the module switches of a new org, then the given changes through
    set_modules, so a shared sub-module gets its subscription row. Commits."""
    _validate_new_org(db, prefix, guild_id)
    _validate_module_names((*modules_on, *modules_off))
    org = Organization(
        name=name,
        prefix=prefix,
        guild_id=str(guild_id),
        officer_role_id=officer_role_id,
        description=description,
        is_active=True,
        config=_new_org_config(),
    )
    db.add(org)
    db.commit()
    changes = dict.fromkeys(modules_on, True) | dict.fromkeys(modules_off, False)
    if changes:
        set_modules(db, org, changes)
    return org


def _validate_new_org(db, prefix: str, guild_id: str) -> None:
    if not PREFIX_PATTERN.match(prefix):
        raise OrganizationError("Prefix must be 2-20 characters of lowercase letters, numbers, - and _, with no --")
    if not str(guild_id).isdigit():
        raise OrganizationError("Guild id must be a Discord id (digits only)")
    if prefix in RESERVED_PREFIXES:
        raise OrganizationError(f"Prefix {prefix} is reserved for a dashboard page")
    if find_by_prefix(db, prefix):
        raise OrganizationError(f"Prefix {prefix} is taken")
    if db.query(Organization).filter_by(guild_id=str(guild_id)).first():
        raise OrganizationError(f"Guild {guild_id} already has an organization")


def _validate_module_names(names: tuple[str, ...]) -> None:
    keys = switch_keys()
    unknown = [name for name in names if switch_key(name) not in keys]
    if unknown:
        raise OrganizationError(f"Unknown or required module: {', '.join(unknown)}")


def _new_org_config() -> dict:
    from modules.organizations.config import OrganizationSettings

    config = OrganizationSettings().to_dict()
    config["modules"] = new_org_switches()
    return config


# Branding


def branding(org: Organization) -> dict:
    """The org's logo URL, accent color and website URL from config.branding, each None when unset."""
    saved = org.section("branding")
    return {key: saved.get(key) or None for key in BRANDING_KEYS}


# officers can put any url here and every visitors browser will load it. so https only, and nothing weird inside.
def _validate_url(field: str, value: object) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > MAX_URL:
        raise BrandingError(f"{field} must be an https URL of at most {MAX_URL} characters")
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise BrandingError(f"{field} must not contain spaces or control characters")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise BrandingError(f"{field} must be an https URL")
    return value


def _validate_accent(value: object) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not ACCENT_PATTERN.fullmatch(value):
        raise BrandingError("accent_color must be a hex color like #1f6feb")
    return value.lower()


def set_branding(db, org: Organization, changes: object) -> dict:
    """Update the given branding keys. An empty string or null clears a key. Commits."""
    if not isinstance(changes, dict) or not changes:
        raise BrandingError("Send an object with one or more of logo_url, accent_color and website_url")
    unknown = [key for key in changes if key not in BRANDING_KEYS]
    if unknown:
        raise BrandingError(f"Unknown branding field: {', '.join(sorted(unknown))}")
    current = branding(org)
    for field in ("logo_url", "website_url"):
        if field in changes:
            current[field] = _validate_url(field, cast(dict, changes)[field])
    if "accent_color" in changes:
        current["accent_color"] = _validate_accent(cast(dict, changes)["accent_color"])
    org.set_section("branding", {key: value for key, value in current.items() if value})
    db.commit()
    return branding(org)


# Settings


def settings(org: Organization) -> dict:
    """The org's name, prefix and description."""
    return {"name": org.name, "prefix": org.prefix, "description": org.description}


def set_settings(db, org: Organization, changes: object) -> dict:
    """Set the description that changes has. Commits."""
    if not isinstance(changes, dict) or not changes or set(changes) - set(SETTING_KEYS):
        raise SettingsError(f"Send an object with one or more of {', '.join(SETTING_KEYS)}")
    value = cast(dict, changes).get("description")
    if value is not None and (not isinstance(value, str) or len(value.strip()) > MAX_DESCRIPTION):
        raise SettingsError(f"description must be text of at most {MAX_DESCRIPTION} characters")
    org.description = value.strip() if value else None
    db.commit()
    return settings(org)


def update_org(db, org: Organization, data: object, *, superadmin: bool) -> None:
    """Apply PUT settings: officer_role_id and prefix (superadmin only), config, and the SETTING_KEYS. Commits."""
    if not isinstance(data, dict):
        raise SettingsError("Send a JSON object")
    if ("officer_role_id" in data or "prefix" in data) and not superadmin:
        raise SettingsError("Only the superadmin can change the officer role or the prefix", 403)
    if "officer_role_id" in data:
        org.officer_role_id = data["officer_role_id"]
    if "config" in data:
        if not isinstance(data["config"], dict):
            raise SettingsError("config must be an object")
        org.config = _merge_config(org.config or {}, data["config"])
    if "prefix" in data:
        org.prefix = _validate_prefix(db, org, data["prefix"])
    changes = {name: data[name] for name in SETTING_KEYS if name in data}
    if changes:
        set_settings(db, org, changes)
    db.commit()


def _merge_config(saved: dict, sent: dict) -> dict:
    """The sent config, with the saved values of the keys that have their own routes."""
    merged = {key: value for key, value in sent.items() if key not in OWN_ROUTE_KEYS}
    for key in OWN_ROUTE_KEYS:
        if key in saved:
            merged[key] = saved[key]
    return merged


def _validate_prefix(db, org: Organization, prefix: object) -> str:
    """The new prefix, stripped, or SettingsError saying which rule it breaks."""
    new_prefix = str(prefix or "").strip()
    if len(new_prefix) < 2:
        raise SettingsError("Prefix must be at least 2 characters")
    if len(new_prefix) > 20:
        raise SettingsError("Prefix must be 20 characters or less")
    if not re.match(r"^[a-z0-9_-]+$", new_prefix):
        raise SettingsError("Prefix can only contain lowercase letters, numbers, hyphens, and underscores")
    if new_prefix != org.prefix and "--" in new_prefix:
        raise SettingsError("Prefix cannot contain two hyphens in a row")
    if new_prefix != org.prefix and new_prefix in RESERVED_PREFIXES:
        raise SettingsError(f"Prefix {new_prefix} is reserved for a dashboard page")
    taken = find_by_prefix(db, new_prefix)
    if taken and taken.id != org.id:
        raise SettingsError("Prefix is already taken by another organization")
    return new_prefix
