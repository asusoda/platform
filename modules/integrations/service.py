"""Tools of connected services, passed through to their MCP servers for machine tokens. No Flask here.

A token with a server's read scope sees the tools the server marks read-only; its write scope adds the
others, which run only with confirm=true. Token limits narrow the tools by name pattern and the repos a
call may act on. With a repo limit, only tools that name one repo are shown. The tool list of each org is
cached for CACHE_SECONDS. Every call goes through modules/mcp/runtime.py, which audits it. A write passes
the server's guard first. Every org secret value in a result is replaced by [secret].
"""

import fnmatch
import json
import time
from functools import partial
from typing import Any

from core import secrets
from core.integrations import registry
from core.log import get_logger
from core.tools import REMOTE_READ, REMOTE_WRITE, ToolError, ToolSpec, with_confirm
from modules.auth.machine_tokens import MachineCaller
from modules.integrations import mcp_client
from modules.integrations.servers import SERVERS, RemoteServer

logger = get_logger(__name__)

CACHE_SECONDS = 600
MAX_RESULT_CHARS = 100_000
# Shorter secret values are not masked, so that common words are not replaced
MIN_SECRET_CHARS = 8

for _server in SERVERS.values():
    registry.use(_server.integration, "integrations")

# asking github for its tool list takes a request, and we would do it on every single call. it changes maybe once a
# month, so 10 minutes is fine.
_cache: dict[tuple[str, int], tuple[float, list[dict]]] = {}


def _fetch_tools(db, server: RemoteServer, org_id: int) -> list[dict]:
    """The server's tools for the org, cached. Empty when the org has no keys or the server fails."""
    headers = server.headers(db, org_id)
    if headers is None:
        return []
    cached = _cache.get((server.key, org_id))
    if cached is not None and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    try:
        tools = mcp_client.list_tools(server.url(), headers)
    except mcp_client.RemoteError as error:
        logger.warning("remote tool list failed server=%s org=%s reason=%s", server.key, org_id, error)
        return []
    _cache[(server.key, org_id)] = (time.monotonic(), tools)
    return tools


def clear_cache() -> None:
    _cache.clear()


# if the server doesnt say that a tool only reads, we treat it as one that writes. wrong in the safe direction.
def _read_only(tool: dict) -> bool:
    annotations = tool.get("annotations")
    return isinstance(annotations, dict) and annotations.get("readOnlyHint") is True


# how do we know if a tool works on one repo? fill all its arguments with "x" and see if a target comes out. if not,
# a token with a repo limit doesnt get to see it, because we couldnt check it.
def _takes_target(server: RemoteServer, tool: dict) -> bool:
    schema = tool.get("inputSchema")
    properties = schema.get("properties") if isinstance(schema, dict) else None
    probe = dict.fromkeys(properties, "x") if isinstance(properties, dict) else {}
    return server.target(probe) is not None


def _is_allowed_target(patterns: list[str], target: str) -> bool:
    return any(fnmatch.fnmatchcase(target, pattern) for pattern in patterns)


def _build_spec(server: RemoteServer, tool: dict, write: bool) -> ToolSpec:
    name = f"{server.key}.{tool['name']}"
    given = tool.get("inputSchema")
    schema: dict[str, Any] = dict(given) if isinstance(given, dict) else {"type": "object"}
    description = str(tool.get("description") or "")[:2000]
    if write:
        schema, description = with_confirm(schema, description)
    return ToolSpec(
        name=name,
        description=description,
        scope=server.write_scope if write else server.read_scope,
        func=partial(_call, server, str(tool["name"]), write),
        input_schema=schema,
        guard=REMOTE_WRITE if write else REMOTE_READ,
        integration=server.integration,
    )


def tools_for(db, org_id: int, caller: MachineCaller) -> list[ToolSpec]:
    """The remote tools this token may see."""
    found = []
    for server in SERVERS.values():
        can_read, can_write = caller.allows(server.read_scope), caller.allows(server.write_scope)
        if not (can_read or can_write):
            continue
        name_limits = caller.limit(server.key, "tools")
        target_limits = caller.limit(server.key, server.target_limit) if server.target_limit else None
        for tool in _fetch_tools(db, server, org_id):
            write = not _read_only(tool)
            if (write and not can_write) or (not write and not can_read):
                continue
            name = f"{server.key}.{tool['name']}"
            if name_limits is not None and not any(fnmatch.fnmatchcase(name, parameter) for parameter in name_limits):
                continue
            if target_limits is not None and not _takes_target(server, tool):
                continue
            found.append(_build_spec(server, tool, write))
    return found


def find(db, org_id: int, caller: MachineCaller, name: str) -> ToolSpec | None:
    if "." not in name or name.split(".", 1)[0] not in SERVERS:
        return None
    return next((spec for spec in tools_for(db, org_id, caller) if spec.name == name), None)


def _result_text(result: dict) -> str:
    parts = [
        block.get("text", "")
        for block in result.get("content") or []
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    return "\n".join(part for part in parts if isinstance(part, str))


# what if a github action printed our own key in its log? then the log goes to the agent with the key in it. so look
# for every secret we know and blank it out, last step before it leaves.
def _mask_secrets(value: Any, hidden: list[str]) -> Any:
    """value with every org secret value replaced by [secret]."""
    if not hidden:
        return value
    text = json.dumps(value)
    for secret in hidden:
        text = text.replace(json.dumps(secret)[1:-1], "[secret]")
    return json.loads(text)


def _call(server: RemoteServer, tool_name: str, write: bool, db, org, caller: MachineCaller, **arguments: Any) -> Any:
    target = server.target(arguments)
    target_limits = caller.limit(server.key, server.target_limit) if server.target_limit else None
    if target_limits is not None and (target is None or not _is_allowed_target(target_limits, target)):
        raise ToolError(f"This token may not act on {target or 'that target'}", 403)
    if target_limits is not None and server.target_check is not None:
        reason = server.target_check(arguments, target_limits)
        if reason:
            raise ToolError(reason, 403)
    headers = server.headers(db, org.id)
    if headers is None:
        raise ToolError(f"Connect {server.key} on the Integrations page first", 409)
    if write and server.guard is not None:
        server.guard(org, headers, tool_name, target, arguments)
    try:
        result = mcp_client.call_tool(server.url(), headers, tool_name, arguments)
    except mcp_client.RemoteError as error:
        raise ToolError(f"{server.key}: {error}", error.status) from error
    hidden = [value for value in secrets.org_values(db, org.id) if len(value) >= MIN_SECRET_CHARS]
    text = _mask_secrets(_result_text(result), hidden)
    if result.get("isError") is True:
        raise ToolError(f"{server.key}: {text[:1000] or 'the tool failed'}", 422)
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return _mask_secrets(structured, hidden)
    return {"text": text[:MAX_RESULT_CHARS], "truncated": len(text) > MAX_RESULT_CHARS}
