"""The log of refused /register, /token and /revoke requests, as ASGI middleware. No Flask here.

The client often shows only a general error, so the reason and a summary of the request go in our log. Secrets, keys,
codes and tokens are never logged.
"""

import json
import re
import urllib.parse
from typing import cast
from urllib.parse import urlsplit, urlunsplit

from core.log import get_logger
from modules.mcp.asgi import get_header

logger = get_logger(__name__)

# The registration fields whose values RefusalLog writes. The other fields get their names only
LOGGED_FIELDS = (
    "client_name",
    "redirect_uris",
    "token_endpoint_auth_method",
    "grant_types",
    "response_types",
    "application_type",
    "scope",
    "client_uri",
    "software_id",
)
MAX_LOGGED_BODY = 64 * 1024
# The form fields of /token and /revoke whose values RefusalLog writes. The others get "present" only
LOGGED_FORM_FIELDS = (
    "grant_type",
    "client_id",
    "redirect_uri",
    "scope",
    "resource",
    "token_type_hint",
    "client_assertion_type",
)
# About as many bytes of an answer are kept, and at most this many characters of each part go in one log line
MAX_KEPT_ANSWER = 2048
MAX_ANSWER_CHARS = 500
MAX_SHOWN_CHARS = 1000
MAX_OTHERS_CHARS = 500
# A URL in a log line: a scheme, then anything up to a space, quote or bracket. It runs through
# backslashes, so an escaped character cannot end a URL early and leave its query behind
URL_IN_TEXT = re.compile(r"""\b[A-Za-z][A-Za-z0-9+.\-]*:/[^\s"'<>]*""")


def redact_urls(text: str) -> str:
    """The text with each URL cut to scheme, host, port and path. A user, password, query or fragment can hold
    a credential, so it becomes ?…"""

    def cut(match: re.Match) -> str:
        try:
            parts = urlsplit(match.group(0))
            port = parts.port
        except ValueError:
            return "<url>"
        host = parts.hostname or ""
        netloc = f"{host}:{port}" if port else host
        hidden = "?…" if parts.query or parts.fragment or "@" in parts.netloc else ""
        return urlunsplit((parts.scheme, netloc, parts.path, "", "")) + hidden

    return URL_IN_TEXT.sub(cut, text)


def _redact_values(value):
    """Each string in a JSON value with its URLs cut, before json.dumps escapes anything."""
    if isinstance(value, str):
        return redact_urls(value)
    if isinstance(value, list):
        return [_redact_values(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact_values(item) for key, item in value.items()}
    return value


def _redact_answer(text: str) -> str:
    """The error that the client got, with its URLs cut. Text that is not JSON is cut as text."""
    try:
        return json.dumps(_redact_values(json.loads(text)))
    except ValueError:
        return redact_urls(text)


def summarize_registration(body: bytes) -> str:
    """The safe part of a registration request: some field values, and the names of the other fields."""
    try:
        request = json.loads(body)
    except ValueError:
        return f"body is not JSON ({len(body)} bytes)"
    if not isinstance(request, dict):
        return f"body is a JSON {type(request).__name__}, not an object"
    fields = cast(dict, request)
    shown = {field: _redact_values(fields[field]) for field in LOGGED_FIELDS if field in fields}
    others = sorted(str(field) for field in fields if field not in LOGGED_FIELDS)
    # json.dumps escapes newlines and other control characters, so a field name cannot forge a log line
    return redact_urls(_join_fields(shown, others))


def _join_fields(shown: dict, others: list[str]) -> str:
    """The shown fields with their values, then the names of the others, each held to a length."""
    return f"{json.dumps(shown, default=str)[:MAX_SHOWN_CHARS]} other fields: {json.dumps(others)[:MAX_OTHERS_CHARS]}"


def summarize_form(body: bytes, authorization: str | None) -> str:
    """The safe part of a /token or /revoke request: some field values, the names of the others, and the kind
    of client authentication. Codes, verifiers, tokens, secrets and assertions are never written."""
    fields = urllib.parse.parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
    shown = {field: _redact_values(fields[field][0]) for field in LOGGED_FORM_FIELDS if field in fields}
    others = sorted(field for field in fields if field not in LOGGED_FORM_FIELDS)
    kind = (authorization or "").split(" ", 1)[0].lower() or "none"
    return redact_urls(f"{_join_fields(shown, others)} authorization: {json.dumps(kind)}")


class _Exchange:
    """One request on its way through: passes every message on unchanged and keeps what the log line needs."""

    def __init__(self, receive, send):
        self._receive = receive
        self._send = send
        self.body = bytearray()
        self.is_body_cut = False
        self.status = 0
        self.answer = b""

    async def receive(self):
        message = await self._receive()
        if message["type"] == "http.request":
            piece = message.get("body", b"")
            room = max(MAX_LOGGED_BODY - len(self.body), 0)
            self.body.extend(piece[:room])
            if len(piece) > room:
                self.is_body_cut = True
        return message

    async def send(self, message):
        if message["type"] == "http.response.start":
            self.status = message["status"]
        elif message["type"] == "http.response.body" and len(self.answer) < MAX_KEPT_ANSWER:
            self.answer += message.get("body", b"")
        await self._send(message)


# this is for the moment when somebody says "it doesnt connect" and the client only shows "error". then the reason
# is in our log. but only field names and safe values, because the same requests carry secrets.
class RefusalLog:
    """Log each answer of 400 or more from POST <path><route>, with the answer and a safe summary of the request."""

    def __init__(self, app, path: str, route: str, label: str):
        self.app = app
        self.route = f"{path.rstrip('/')}{route}"
        self.label = label

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != self.route or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        exchange = _Exchange(receive, send)
        await self.app(scope, exchange.receive, exchange.send)
        if exchange.status >= 400:
            client = scope.get("client") or ("unknown", 0)
            logger.warning(
                "%s refused ip=%s status=%s answer=%s request=%s",
                self.label,
                client[0],
                exchange.status,
                _redact_answer(exchange.answer.decode("utf-8", "replace"))[:MAX_ANSWER_CHARS],
                self._summarize(scope, exchange),
            )

    def _summarize(self, scope, exchange: _Exchange) -> str:
        if exchange.is_body_cut:
            return f"body larger than {MAX_LOGGED_BODY} bytes"
        if self.route.endswith("/register"):
            return summarize_registration(bytes(exchange.body))
        return summarize_form(bytes(exchange.body), get_header(scope, b"authorization"))
