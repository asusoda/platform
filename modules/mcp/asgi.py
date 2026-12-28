"""What the ASGI layers in front of the mcp SDK share: headers, a JSON answer, and reading a body without taking it
away from the SDK. No Flask here."""

import base64
import json
from collections.abc import Callable
from urllib.parse import unquote


def get_header(scope, name: bytes) -> str | None:
    """The first value of a request header, by its lower case name."""
    for key, value in scope.get("headers") or []:
        if key.lower() == name:
            return value.decode("latin-1")
    return None


def parse_bearer(header: str | None) -> str:
    """The token of an Authorization: Bearer header, or empty."""
    if header is None or not header.lower().startswith("bearer "):
        return ""
    return header[len("bearer ") :].strip()


def parse_basic(header: str | None) -> tuple[str, str] | None:
    """The client_id and client_secret of an Authorization: Basic header (RFC 6749 2.3.1), or None."""
    if header is None or not header.lower().startswith("basic "):
        return None
    try:
        decoded = base64.b64decode(header[len("basic ") :].strip(), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    client_id, colon, secret = decoded.partition(":")
    return (unquote(client_id), unquote(secret)) if colon else None


async def send_json(send, status: int, body: dict, headers: list[tuple[bytes, bytes]] | None = None) -> None:
    """Answer the request with a JSON body, and with no call to the app behind this layer."""
    data = json.dumps(body).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(data)).encode()),
                *(headers or []),
            ],
        }
    )
    await send({"type": "http.response.body", "body": data})


# the annoying part: a body can only be read once. we want to look into it, but the sdk needs it too. so we keep
# what we read and play it back.
async def read_body(receive, limit: int) -> tuple[list[dict], bytes | None]:
    """Read the request body. Returns the messages read, for replay_messages, and the body.

    The body is None when it is larger than limit, or when the client left before the end.
    """
    messages: list[dict] = []
    body = b""
    more = True
    while more:
        message = await receive()
        messages.append(message)
        if message["type"] != "http.request":
            return messages, None
        body += message.get("body", b"")
        if len(body) > limit:
            return messages, None
        more = message.get("more_body", False)
    return messages, body


def replay_messages(messages: list[dict], receive):
    """A receive that gives the messages already read, then the rest of the request."""
    pending = list(messages)

    async def replayed():
        return pending.pop(0) if pending else await receive()

    return replayed


def rewrite_header(send, statuses: tuple[int, ...], name: bytes, change: Callable[[bytes], bytes]):
    """A send that puts one header of an answer with one of these statuses through change."""

    async def rewriting(message):
        if message["type"] == "http.response.start" and message["status"] in statuses:
            headers = []
            for key, value in message.get("headers") or []:
                headers.append((key, change(value) if key.lower() == name else value))
            message = {**message, "headers": headers}
        await send(message)

    return rewriting
