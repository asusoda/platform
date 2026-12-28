"""Client keys for MCP OAuth: private_key_jwt client authentication (RFC 7523). No Flask here.

A client with token_endpoint_auth_method private_key_jwt publishes public keys in its Client ID Metadata
Document, as jwks or jwks_uri. At /token and /revoke it sends client_assertion, a JWT that it signs with its
private key. Platform checks the signature, the claims and that the jti was not used before.

The mcp SDK's ClientAuthenticator does not support private_key_jwt, so ClientAuthenticator here replaces it on
those two routes and leaves the other methods to the SDK.
"""

# whats the point of this? a normal client proves who it is with a secret that both sides know. but then both sides
# can leak it. here the client keeps a private key and signs a small note ("its me, for this server, until in 5
# minutes"), and we only have the public key. we could publish our whole database and nobody could pretend to be
# that client.

import datetime
import hashlib
import hmac
import json
import threading
import time
from dataclasses import dataclass
from typing import Any, cast

import jwt
from mcp.server.auth.middleware.client_auth import AuthenticationError
from mcp.server.auth.middleware.client_auth import ClientAuthenticator as SdkClientAuthenticator
from sqlalchemy.exc import IntegrityError

from core.log import get_logger
from core.time import utcnow
from modules.mcp import oauth, oauth_fetch
from modules.mcp.asgi import parse_basic
from modules.mcp.models import OAuthAssertion

logger = get_logger(__name__)

ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
# Asymmetric algorithms only: a client that shares a secret is not a key client
ALGORITHMS = ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA")
MAX_LIFETIME_SECONDS = 300
LEEWAY_SECONDS = 30
JWKS_MAX_BYTES = 20 * 1024
# A key set is fetched again for an unknown kid, but not more often than this
JWKS_REFETCH_SECONDS = 60
# Members of a JWK that only a private key has
PRIVATE_MEMBERS = ("d", "p", "q", "dp", "dq", "qi", "oth", "k")
# The key type (kty) that each algorithm needs
KEY_TYPES = {"RS": "RSA", "PS": "RSA", "ES": "EC", "Ed": "OKP"}
JWKS_MAX_ENTRIES = 1000


@dataclass(frozen=True)
class CachedKeys:
    """A key set fetched from a jwks_uri. jwks is None for a fetch that failed, so that it is not tried again at once."""

    until: float
    fetched_at: float
    jwks: dict | None


_jwks_cache: dict[str, CachedKeys] = {}
_jwks_lock = threading.Lock()


class InvalidAssertion(ValueError):
    """The client assertion is not valid."""


def parse_keys(jwks: object) -> list[tuple[dict, jwt.PyJWK]]:
    """The signing keys of a JWK set, each with its JSON. Raises oauth.OAuthError for a set that is not valid or
    has private keys."""
    items = cast(dict, jwks).get("keys") if isinstance(jwks, dict) else None
    if not isinstance(items, list) or not items:
        raise oauth.OAuthError("jwks must be a JWK set with one or more keys")
    keys = []
    for item in items:
        if not isinstance(item, dict):
            raise oauth.OAuthError("Each key of jwks must be a JSON object")
        if any(member in item for member in PRIVATE_MEMBERS):
            raise oauth.OAuthError("jwks must have public keys only")
        if item.get("use") not in (None, "sig"):
            continue
        try:
            keys.append((item, jwt.PyJWK(item)))
        except (jwt.PyJWKError, jwt.InvalidKeyError) as error:
            raise oauth.OAuthError(f"A key of jwks is not valid: {error}") from error
    if not keys:
        raise oauth.OAuthError("jwks has no key for signatures")
    return keys


def fetch_jwks(url: str) -> oauth_fetch.Fetched:
    return oauth_fetch.fetch_public(url, JWKS_MAX_BYTES)


def _load_keys(url: str, *, refresh: bool = False) -> list[tuple[dict, jwt.PyJWK]]:
    """The keys at a jwks_uri, cached for the time its headers allow. refresh fetches again after a short wait.

    A failed fetch is kept for JWKS_REFETCH_SECONDS, so requests in that time fail at once.
    """
    now = time.monotonic()
    with _jwks_lock:
        cached = _jwks_cache.get(url)
    if cached is not None and now < cached.until:
        if cached.jwks is None:
            raise oauth.OAuthError(f"{url} failed a moment ago. Try again later")
        may_refetch = now - cached.fetched_at > JWKS_REFETCH_SECONDS
        if not (refresh and may_refetch):
            return parse_keys(cached.jwks)
    try:
        jwks, seconds = _fetch_key_set(url)
        keys = parse_keys(jwks)
    except oauth.OAuthError:
        _cache_keys(url, CachedKeys(now + JWKS_REFETCH_SECONDS, now, None))
        raise
    _cache_keys(url, CachedKeys(now + seconds, now, jwks))
    return keys


def _fetch_key_set(url: str) -> tuple[dict, float]:
    """The JSON at a jwks_uri, and the seconds that its headers allow to keep it. Raises oauth.OAuthError."""
    fetched = fetch_jwks(url)
    if fetched.status != 200 or len(fetched.body) > JWKS_MAX_BYTES:
        raise oauth.OAuthError(f"{url} returned {fetched.status} or is too large")
    try:
        jwks = json.loads(fetched.body)
    except ValueError as error:
        raise oauth.OAuthError(f"{url} is not JSON") from error
    return jwks, oauth_fetch.cache_time(fetched.headers).total_seconds()


def _cache_keys(url: str, entry: CachedKeys) -> None:
    """Keep a key set or a failure. Past JWKS_MAX_ENTRIES, expired entries go first, then the oldest."""
    with _jwks_lock:
        # the new one goes to the end of the dict, so the first one is always the oldest.
        _jwks_cache.pop(url, None)
        if len(_jwks_cache) >= JWKS_MAX_ENTRIES:
            expired = [key for key, known in _jwks_cache.items() if known.until <= entry.fetched_at]
            for key in expired:
                del _jwks_cache[key]
        while len(_jwks_cache) >= JWKS_MAX_ENTRIES:
            del _jwks_cache[next(iter(_jwks_cache))]
        _jwks_cache[url] = entry


def clear_cache() -> None:
    with _jwks_lock:
        _jwks_cache.clear()


def _get_client_keys(client: dict, *, refresh: bool = False) -> list[tuple[dict, jwt.PyJWK]]:
    if client.get("jwks_uri"):
        return _load_keys(str(client["jwks_uri"]), refresh=refresh)
    return parse_keys(client.get("jwks"))


def _match_keys(keys: list[tuple[dict, jwt.PyJWK]], header: dict) -> list[jwt.PyJWK]:
    """The keys that can check a JWT with this header: its kid if it has one, the key type of its alg, and the
    alg of the key if the key names one."""
    kid, alg = header.get("kid"), str(header.get("alg"))
    kty = KEY_TYPES.get(alg[:2])
    return [
        key
        for data, key in keys
        if (kid is None or data.get("kid") == kid) and data.get("kty") == kty and data.get("alg") in (None, alg)
    ]


def _allowed_audiences() -> list[str]:
    public = oauth.public_url()
    return [public, f"{public}/token", f"{public}/revoke"]


def verify_assertion(db, client: dict, assertion: str) -> None:
    """Check a client assertion against the client's keys and record its jti. Raises InvalidAssertion. Commits."""
    client_id = str(client["client_id"])
    header = _read_header(client, assertion)
    keys = _find_keys(client, header)
    claims = _decode(assertion, keys, str(header["alg"]), client_id)
    if claims.get("sub") != client_id:
        raise InvalidAssertion("client_assertion sub must be the client_id")
    if float(claims["exp"]) > time.time() + MAX_LIFETIME_SECONDS + LEEWAY_SECONDS:
        raise InvalidAssertion(f"client_assertion must expire within {MAX_LIFETIME_SECONDS} seconds")
    _use_once(db, client_id, str(claims["jti"]), float(claims["exp"]))


def _read_header(client: dict, assertion: str) -> dict[str, Any]:
    """The header of the JWT, which is not signed yet at this point: it only says which key and algorithm to use."""
    try:
        header = jwt.get_unverified_header(assertion)
    except jwt.PyJWTError as error:
        raise InvalidAssertion("client_assertion is not a JWT") from error
    alg = header.get("alg")
    allowed = client.get("token_endpoint_auth_signing_alg")
    if alg not in ALGORITHMS or (allowed and alg != allowed):
        raise InvalidAssertion(f"client_assertion alg {alg} is not allowed")
    return header


def _find_keys(client: dict, header: dict[str, Any]) -> list[jwt.PyJWK]:
    """The keys of the client that can have signed a JWT with this header."""
    try:
        keys = _match_keys(_get_client_keys(client), header)
        if not keys and header.get("kid"):
            # a key we dont know? maybe the client just changed its keys and our copy is old. so fetch once more
            # before we say no.
            keys = _match_keys(_get_client_keys(client, refresh=True), header)
    except oauth.OAuthError as error:
        raise InvalidAssertion(f"The keys of the client cannot be read: {error}") from error
    return keys


def _decode(assertion: str, keys: list[jwt.PyJWK], alg: str, client_id: str) -> dict[str, Any]:
    """The claims of the JWT, checked with the first key that fits its signature."""
    for key in keys:
        try:
            return jwt.decode(
                assertion,
                key.key,
                algorithms=[alg],
                audience=_allowed_audiences(),
                issuer=client_id,
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "iss", "sub", "aud", "jti"]},
            )
        except jwt.InvalidSignatureError:
            continue
        except jwt.PyJWTError as error:
            raise InvalidAssertion(f"client_assertion is not valid: {error}") from error
    raise InvalidAssertion("client_assertion is not signed with a key of the client")


# somebody who sees the note could send it again. so every note has an id (jti) and we remember the used ones. the
# db does the check for us: the same id a second time breaks the unique constraint.
def _use_once(db, client_id: str, jti: str, exp: float) -> None:
    jti_hash = hashlib.sha256(f"{client_id}\n{jti}".encode()).hexdigest()
    expires = datetime.datetime.fromtimestamp(exp + LEEWAY_SECONDS, datetime.UTC).replace(tzinfo=None)
    db.add(OAuthAssertion(jti_hash=jti_hash, expires_at=expires))
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise InvalidAssertion("client_assertion was used before") from error


def cleanup(db) -> int:
    """Delete the jti of expired assertions. Commits."""
    deleted = db.query(OAuthAssertion).filter(OAuthAssertion.expires_at <= utcnow()).delete()
    db.commit()
    return deleted


def _read_field(form, name: str) -> str | None:
    """A text field of the form, or None when it is missing, empty or a file."""
    value = form.get(name)
    return value if isinstance(value, str) and value else None


class ClientAuthenticator(SdkClientAuthenticator):
    """Client authentication for /token and /revoke: a client secret, private_key_jwt, or none.

    A client with a secret may send it in the Basic header or in the form, whatever method it registered:
    RFC 7591 makes client_secret_basic the default, and the SDK records client_secret_post, so a client that
    follows the RFC would else get 401. client_id may come from the Basic header alone (RFC 6749 2.3.1).
    """

    async def authenticate_request(self, request):
        form = await request.form()
        basic = parse_basic(request.headers.get("authorization"))
        sends_assertion = form.get("client_assertion_type") is not None or form.get("client_assertion") is not None
        # RFC 6749 2.3: one client authentication method in each request
        if sum([basic is not None, bool(form.get("client_secret")), sends_assertion]) > 1:
            raise AuthenticationError("Use one client authentication method per request")
        if sends_assertion:
            return await self._check_assertion(form)
        return await self._check_secret(form, basic)

    async def _check_assertion(self, form):
        """The client of a signed assertion (private_key_jwt)."""
        assertion, client_id = _read_field(form, "client_assertion"), _read_field(form, "client_id")
        if form.get("client_assertion_type") != ASSERTION_TYPE or assertion is None:
            raise AuthenticationError(f"client_assertion_type must be {ASSERTION_TYPE}")
        if client_id is None:
            raise AuthenticationError("Missing client_id")
        client = await self.provider.get_client(client_id)
        if client is None or client.token_endpoint_auth_method != oauth.KEY_CLIENT:
            raise AuthenticationError("This client does not use private_key_jwt")
        try:
            await oauth.run_in_session(verify_assertion, client.model_dump(mode="json"), assertion)
        except InvalidAssertion as error:
            logger.warning("client assertion refused client_id=%s: %s", client_id, error)
            raise AuthenticationError(str(error)) from error
        return client

    async def _check_secret(self, form, basic: tuple[str, str] | None):
        """The client of a secret in the Basic header or the form, or a public client, which sends no secret."""
        basic_id, basic_secret = basic or (None, None)
        client_id = _read_field(form, "client_id") or basic_id
        if not client_id:
            raise AuthenticationError("Missing client_id")
        if basic and basic_id != client_id:
            raise AuthenticationError("Client ID mismatch in Basic auth")
        client = await self.provider.get_client(client_id)
        if client is None:
            raise AuthenticationError("Invalid client_id")
        if client.token_endpoint_auth_method == oauth.KEY_CLIENT:
            raise AuthenticationError("This client must send client_assertion")
        if not client.client_secret:
            if client.token_endpoint_auth_method not in (None, oauth.PUBLIC_CLIENT):
                raise AuthenticationError("The client has no stored secret")
            return client
        secret = basic_secret if basic else _read_field(form, "client_secret")
        if not secret:
            raise AuthenticationError("Client secret is required")
        if not hmac.compare_digest(client.client_secret.encode(), secret.encode()):
            raise AuthenticationError("Invalid client_secret")
        if client.client_secret_expires_at and client.client_secret_expires_at < int(time.time()):
            raise AuthenticationError("Client secret has expired")
        return client
