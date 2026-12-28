"""HTTP rules of the MCP server that sit in front of the mcp SDK. ASGI middleware, no Flask here.

The log of refused requests is in refusal_log.py, the limit of requests in oauth_rate_limit.py.

- OriginCheck: the Streamable HTTP transport must refuse a request to /mcp whose Origin header is present and
  not allowed (403), against DNS rebinding.
- ScopeChallenge: a 401 from /mcp names the scopes to ask for first (scope hint). A tools/call from an OAuth
  token for a tool that needs a scope the token does not have gets 403 insufficient_scope with that scope, so
  the client can sign in again and ask for it (step-up).
- IssuerOnErrors: an error redirect from /authorize that the SDK makes gets iss (RFC 9207), as the metadata says.
- ClientIdFromBasic: a /token or /revoke request with HTTP Basic client authentication and no client_id in the
  form gets the client_id of the header in the form, because the SDK reads it from the form (RFC 6749 2.3.1).
"""

# what is this file? we dont write the mcp protocol ourselves, the sdk does. but there are some things we want
# different at the edge, and we dont want to patch the sdk. so each class here is one thin layer around it: look at
# the request, maybe answer it yourself, otherwise pass it on.

import json
from typing import cast
from urllib.parse import parse_qs, urlencode, urlsplit

from anyio import to_thread
from mcp.server.auth.provider import construct_redirect_uri
from mcp.server.transport_security import DEFAULT_MAX_REQUEST_BODY_SIZE

from core import audit
from core.db import db_connect
from core.log import get_logger
from modules.auth import machine_tokens
from modules.mcp import oauth, oauth_discovery, runtime
from modules.mcp.asgi import (
    get_header,
    parse_basic,
    parse_bearer,
    read_body,
    replay_messages,
    rewrite_header,
    send_json,
)

logger = get_logger(__name__)

# A body larger than this is not read for the step-up check; the SDK refuses it later
MAX_CHECKED_BODY = 4 * 1024 * 1024


def _is_mcp(scope, path: str) -> bool:
    return scope["type"] == "http" and scope.get("path", "").rstrip("/") == path


def is_origin_allowed(origin: str) -> bool:
    """The public origin of the MCP server, and any port on this computer (local tools such as MCP Inspector)."""
    parts = urlsplit(origin)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.hostname in oauth.LOOPBACK_HOSTS:
        return True
    public = oauth.public_url()
    if not public:
        return False
    ours = urlsplit(public)
    return (parts.scheme, (parts.netloc or "").lower()) == (ours.scheme, ours.netloc.lower())


# dns rebinding: you open a bad website, and its javascript tries to talk to a server through your browser. the
# browser always says where the script came from (Origin), so we can say no. a normal mcp client sends no Origin at
# all, and thats fine.
class OriginCheck:
    """Refuse a request to /mcp from the page of another website."""

    def __init__(self, app, path: str):
        self.app = app
        self.path = path.rstrip("/")

    async def __call__(self, scope, receive, send):
        origin = get_header(scope, b"origin") if _is_mcp(scope, self.path) else None
        if origin is None or is_origin_allowed(origin):
            await self.app(scope, receive, send)
            return
        logger.warning("mcp request refused: origin %s is not allowed", origin)
        body = {"jsonrpc": "2.0", "error": {"code": -32600, "message": "Origin not allowed"}}
        await send_json(send, 403, body)


def _parse_tool_names(body: bytes) -> list[str]:
    """The tools that a JSON-RPC tools/call runs: its name, the tool of a gateway call, or each call of a batch.

    Any other body names no tool.
    """
    try:
        message = json.loads(body)
    except ValueError:
        return []
    request = cast(dict, message) if isinstance(message, dict) else {}
    params = request.get("params") if request.get("method") == "tools/call" else None
    name = cast(dict, params).get("name") if isinstance(params, dict) else None
    if not isinstance(name, str):
        return []
    return _called_tools(name, cast(dict, params).get("arguments"))


def _called_tools(name: str, arguments: object) -> list[str]:
    """The tools that one call runs. A batch holds no batch, so this goes two levels deep at most."""
    args = cast(dict, arguments) if isinstance(arguments, dict) else {}
    if name == runtime.CALL:
        tool = args.get("tool")
        return [tool] if isinstance(tool, str) else []
    if name != runtime.BATCH:
        return [name]
    calls = args.get("calls")
    names: list[str] = []
    for call in calls if isinstance(calls, list) else []:
        if isinstance(call, dict) and isinstance(call.get("tool"), str):
            names += _called_tools(call["tool"], call.get("arguments"))
    return names


def _find_missing_scopes(token: str, names: list[str]) -> tuple[list[str], str | None]:
    """The scopes that an OAuth token lacks for these tools, and its actor for the audit log."""
    with db_connect.SessionLocal() as db:
        caller = machine_tokens.verify(db, token)
        if caller is None or caller.kind != machine_tokens.OAUTH_KIND:
            return [], None
        missing = {runtime.find_missing_scope(db, caller, name) for name in names}
        return sorted(scope for scope in missing if scope), caller.actor


# step-up: an oauth token starts small, and when it needs more, we dont just say no. we say WHICH scope is missing,
# so the client can go and ask the officer for exactly that one.
class ScopeChallenge:
    """Name the missing scopes to an OAuth client: a hint on each 401, and 403 for a call that needs more scopes."""

    def __init__(self, app, path: str):
        self.app = app
        self.path = path.rstrip("/")

    def _metadata_url(self) -> str:
        origin = urlsplit(oauth.public_url())._replace(path="", query="").geturl()
        return origin + oauth_discovery.resource_metadata_path()

    async def __call__(self, scope, receive, send):
        if not _is_mcp(scope, self.path) or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        token = parse_bearer(get_header(scope, b"authorization"))
        size = get_header(scope, b"content-length") or ""
        # Too large to check: the SDK gets the body as it comes, and its own limit applies
        is_too_large = size.isdigit() and int(size) > MAX_CHECKED_BODY
        if token and not is_too_large:
            messages, body = await read_body(receive, MAX_CHECKED_BODY)
            names = _parse_tool_names(body) if body is not None else []
            if names:
                missing, actor = await to_thread.run_sync(_find_missing_scopes, token, names)
                if missing:
                    await self._challenge(send, missing, names, actor)
                    return
            receive = replay_messages(messages, receive)
        await self.app(scope, receive, rewrite_header(send, (401,), b"www-authenticate", self._add_scope_hint))

    @staticmethod
    def _add_scope_hint(value: bytes) -> bytes:
        """The WWW-Authenticate header of the SDK, with the scopes to ask for first."""
        if b"scope=" in value:
            return value
        return value + f', scope="{" ".join(oauth_discovery.BASE_SCOPES)}"'.encode()

    async def _challenge(self, send, missing: list[str], names: list[str], actor: str | None) -> None:
        scopes = " ".join(missing)
        description = f"This connection needs the {scopes} scope. Connect again so that an officer can approve it."
        header = (
            f'Bearer error="insufficient_scope", scope="{scopes}", '
            f'resource_metadata="{self._metadata_url()}", error_description="{description}"'
        )
        audit.record(
            f"tool {', '.join(names)}"[:255],
            source="mcp",
            actor_kind="machine",
            actor_id=actor,
            status=403,
            details={"step_up": missing},
        )
        body = {"error": "insufficient_scope", "error_description": description, "scope": scopes}
        await send_json(send, 403, body, [(b"www-authenticate", header.encode())])


class IssuerOnErrors:
    """Add iss (RFC 9207) to the error redirects of /authorize."""

    def __init__(self, app, path: str):
        self.app = app
        self.authorize = f"{path.rstrip('/')}/authorize"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != self.authorize:
            await self.app(scope, receive, send)
            return
        await self.app(scope, receive, rewrite_header(send, (302, 303), b"location", self._add_iss))

    @staticmethod
    def _add_iss(value: bytes) -> bytes:
        location = value.decode("latin-1")
        query = parse_qs(urlsplit(location).query)
        if "error" not in query or "iss" in query:
            return value
        return construct_redirect_uri(location, iss=oauth.public_url()).encode("latin-1")


# two ways to say who you are, in the header or in the form. the sdk only reads the form, so copy it over.
class ClientIdFromBasic:
    """Put the client_id of an HTTP Basic header into the form of a /token or /revoke request that has none."""

    def __init__(self, app, path: str):
        self.app = app
        self.routes = {f"{path.rstrip('/')}/token", f"{path.rstrip('/')}/revoke"}

    async def __call__(self, scope, receive, send):
        basic = parse_basic(get_header(scope, b"authorization")) if scope["type"] == "http" else None
        if basic is None or scope.get("path") not in self.routes or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        # The same limit as the SDK's token and revocation routes, so every body that they take gets client_id
        messages, body = await read_body(receive, DEFAULT_MAX_REQUEST_BODY_SIZE)
        if body is None or "client_id" in parse_qs(body.decode("utf-8", "replace")):
            # Too large to change, or the form already names the client: pass it on unchanged
            await self.app(scope, replay_messages(messages, receive), send)
            return
        client_id, _ = basic
        body = body + (b"&" if body else b"") + urlencode({"client_id": client_id}).encode()
        headers = [(name, value) for name, value in scope.get("headers") or [] if name.lower() != b"content-length"]
        headers.append((b"content-length", str(len(body)).encode()))
        replayed = [{"type": "http.request", "body": body, "more_body": False}]
        await self.app({**scope, "headers": headers}, replay_messages(replayed, receive), send)
