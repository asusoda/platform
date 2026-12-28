"""An org's secrets and machine tokens: what the Connections page shows, and what the access tools do. No Flask here.

core/secrets.py keeps the values, and modules/auth/machine_tokens.py makes and checks the tokens.
"""

import datetime

from core import secrets
from modules.auth import machine_tokens, scopes
from modules.organizations.service import SettingsError

scopes.declare("secrets:manage", "List the names of the org's secrets, and set or delete them. Values are never read")
scopes.declare(
    "tokens:manage",
    "List, make and revoke machine tokens. A token made with a tool gets only scopes that the calling token has",
)


# Secrets


def list_secrets(db, org_id: int) -> dict:
    """Whether SECRETS_KEY is set, and the names of the secrets the org saved. Values are never returned."""
    return {"configured": secrets.configured(), "secrets": secrets.list_secrets(db, org_id)}


def save_secret(db, org_id: int, name: str, value: object, set_by: str | None) -> None:
    """Save an org secret. Raises secrets.SecretsError when the name or value is refused."""
    secrets.set_secret(db, org_id, name, value, set_by)


def delete_secret(db, org_id: int, name: str) -> bool:
    """Delete an org secret. False when it was not set."""
    return secrets.delete_secret(db, org_id, name)


def delete_secrets(db, org_id: int, names: list[str]) -> dict:
    """Delete org secrets by name. Returns the names deleted and the names that were not set."""
    deleted = []
    not_set = []
    for name in dict.fromkeys(names):
        if secrets.delete_secret(db, org_id, name):
            deleted.append(name)
        else:
            not_set.append(name)
    return {"deleted": deleted, "not_set": not_set}


# Machine tokens


def list_tokens(db, org_id: int) -> dict:
    """All that the dashboard needs to show the tokens and draw the form of a new one.

    groups puts the scopes that no integration owns in groups, admin lists the scopes that give access, and presets
    are the sets of scopes that the form chooses with one click. uses names the integrations that a scope reaches,
    integrations has the same the other way around, and mcp is how a client reaches the MCP server.
    """
    return {
        "tokens": machine_tokens.list_active(db, org_id),
        "scopes": scopes.SCOPES,
        "groups": [{"title": title, "scopes": names} for title, names in scopes.groups()],
        "admin": sorted(scopes.ADMIN),
        "presets": [{"key": key, "label": label, "scopes": names} for key, (label, names) in scopes.presets().items()],
        "integrations": _list_integrations(db, org_id),
        "uses": _integrations_by_scope(),
        "mcp": mcp_connection(),
    }


def _list_integrations(db, org_id: int) -> list[dict]:
    """Each integration with the scopes that reach it, by title.

    scopes give its own tools: tools names the Platform tools under each scope, and remote is true when the tools
    come from the service's own MCP server. through are Platform scopes that call it for the agent, and used_by
    names the modules that use it.
    """
    from core.integrations import registry
    from modules.integrations.servers import SERVERS

    tools = _tools_by_integration()
    own_scopes = _own_scopes_by_integration()
    through_scopes = _through_scopes_by_integration()
    remote = {server.integration for server in SERVERS.values()}
    # a scope can name an integration that isnt registered here. then we show its key, and nothing uses it.
    titles = {key: integration.title for key, integration in registry.INTEGRATIONS.items()}

    rows = []
    for key in sorted({*titles, *own_scopes}, key=lambda key: titles.get(key, key).lower()):
        integration = registry.INTEGRATIONS.get(key)
        rows.append(
            {
                "key": key,
                "title": titles.get(key, key),
                "connected": registry.connected(db, org_id, key),
                "scopes": sorted(own_scopes.get(key, [])),
                "through": sorted(through_scopes.get(key, [])),
                "limits": sorted(machine_tokens.LIMIT_NAMES.get(key, ())),
                "tools": tools.get(key, {}),
                "remote": key in remote,
                "used_by": sorted(integration.used_by) if integration else [],
            }
        )
    return rows


# the three below only turn a map around. the modules say "this scope belongs to github", and the page wants
# "github has these scopes".
def _tools_by_integration() -> dict[str, dict[str, list[str]]]:
    """The names of the tools under each scope of each integration."""
    from core.tools import TOOLS

    tools: dict[str, dict[str, list[str]]] = {}
    for spec in sorted(TOOLS.values(), key=lambda spec: spec.name):
        if spec.integration is not None:
            tools.setdefault(spec.integration, {}).setdefault(spec.scope, []).append(spec.name)
    return tools


def _own_scopes_by_integration() -> dict[str, list[str]]:
    """The scopes that give the integration's own tools, such as github:read."""
    found: dict[str, list[str]] = {}
    for scope, integration in scopes.INTEGRATION_SCOPES.items():
        found.setdefault(integration, []).append(scope)
    return found


def _through_scopes_by_integration() -> dict[str, list[str]]:
    """The Platform scopes that call the integration for the agent, such as knowledge:read."""
    found: dict[str, list[str]] = {}
    for scope, integrations in scopes.SCOPE_USES.items():
        for integration in integrations:
            found.setdefault(integration, []).append(scope)
    return found


def _integrations_by_scope() -> dict[str, list[str]]:
    """The registered integrations that each Platform scope reaches."""
    from core.integrations import registry

    return {
        scope: [key for key in integrations if key in registry.INTEGRATIONS]
        for scope, integrations in scopes.SCOPE_USES.items()
    }


def mcp_connection() -> dict:
    """How a client reaches the MCP server: its public URL, or None when it has none, and whether OAuth is on."""
    from modules.mcp import oauth

    url = oauth.public_url()
    return {"url": url or None, "oauth": bool(url)}


def issue_token(
    db, org_id: int, data: dict, created_by: str | None, not_after: datetime.datetime | None = None
) -> dict:
    """Issue a machine token from {"name", "kind", "scopes", "expires_days", "limits"}. The value is in the result only.

    With not_after, the token expires at not_after or earlier. Raises machine_tokens.TokenError when the request is
    refused.
    """
    value, row = machine_tokens.issue(
        db,
        org_id=org_id,
        name=data.get("name"),
        kind=data.get("kind"),
        scopes=data.get("scopes"),
        created_by=created_by,
        expires_days=data.get("expires_days"),
        limits=data.get("limits"),
        not_after=not_after,
    )
    return {"token": value, **machine_tokens.to_dict(row)}


# an agent can make a token for another agent. the rule: a child never gets more than its parent. same scopes or
# fewer, same limits, and it doesnt live longer either.
def issue_child_token(db, caller: machine_tokens.MachineCaller, data: dict) -> dict:
    """Issue a token for the caller's org with a subset of the caller's scopes and the caller's limits.

    The token expires no later than the caller's token. The value is in the result only. Raises SettingsError when
    the request asks for more than the caller has.
    """
    _ensure_caller_has_scopes(caller, data.get("scopes"))
    request = {**data, "limits": dict(caller.limits) or None}
    parent = db.get(machine_tokens.MachineToken, caller.token_id)
    not_after = parent.expires_at if parent is not None else None
    try:
        return issue_token(db, caller.organization_id, request, caller.actor, not_after)
    except machine_tokens.TokenError as error:
        raise SettingsError(str(error)) from error


def _ensure_caller_has_scopes(caller: machine_tokens.MachineCaller, wanted: object) -> None:
    # not a list? leave it, machine_tokens.issue refuses it with its own message.
    if not isinstance(wanted, list):
        return
    extra = sorted({str(scope) for scope in wanted} - set(caller.scopes))
    if extra:
        raise SettingsError(f"The calling token does not have these scopes: {', '.join(extra)}", 403)


def revoke_token(db, org_id: int, token_id: int) -> bool:
    """Revoke a machine token of the org. False when there is none."""
    return machine_tokens.revoke(db, org_id, token_id)


def revoke_tokens(db, org_id: int, token_ids: list[int]) -> dict:
    """Revoke the org's active tokens with these ids. If one id is not active, nothing changes."""
    wanted = sorted(set(token_ids))
    active = {token["id"] for token in machine_tokens.list_active(db, org_id)}
    missing = [token_id for token_id in wanted if token_id not in active]
    if missing:
        raise SettingsError(f"No active tokens with ids {', '.join(str(token_id) for token_id in missing)}", 404)
    for token_id in wanted:
        machine_tokens.revoke(db, org_id, token_id)
    return {"revoked": wanted}
