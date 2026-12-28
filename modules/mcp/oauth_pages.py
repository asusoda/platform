"""The sign-in and consent pages of the MCP OAuth flow, served by the MCP server (Starlette). No Flask here.

The pages are under the public URL of /mcp, such as https://api.example.org/mcp/oauth/login.

1. <url>/authorize (the SDK) stores the request and sends the browser to <url>/oauth/login with the sign-in key.
2. /oauth/login puts the key in a cookie and sends the browser to Discord, with the key as the state.
3. /oauth/callback checks the state against the cookie, gets the Discord user and finds the orgs where
   the user is an officer. It replaces the cookie with a consent key and shows the consent page.
4. POST /oauth/consent checks the consent key in the form against the cookie. On approve it sends the
   browser to the client's redirect URI with a code; on deny, with error=access_denied.
"""

# two cookies would be easier to read, but its one cookie with two lives: first it holds the sign-in key, and after
# discord told us who you are, it gets a new value, the consent key. why change it? because the first key was in a
# url (discord gets it as the state), so by then its not a secret anymore.

from anyio import to_thread
from mcp.server.auth.provider import construct_redirect_uri
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route

from core import audit, sign_in
from core.config import config
from core.integrations.discord import DiscordUnavailable
from core.log import get_logger
from modules.auth import machine_tokens
from modules.mcp import oauth, oauth_requests
from modules.mcp.oauth_consent import ConsentForm, consent_page, limit_field, message_page
from modules.organizations.models import Organization

logger = get_logger(__name__)

COOKIE = "platform_mcp_oauth"

AGAIN = "Connect again from your MCP client."


def login_url(key: str) -> str:
    return construct_redirect_uri(f"{oauth.public_url()}/oauth/login", request=key)


def callback_url() -> str:
    """The Discord redirect. It must be a redirect of the Discord app."""
    return f"{oauth.public_url()}/oauth/callback"


def _cookie_path() -> str:
    return f"{oauth.public_path()}/oauth"


def _with_cookie(response: Response, value: str | None) -> Response:
    """The response with the cookie set to value, or deleted when value is None."""
    if value is None:
        response.delete_cookie(COOKIE, path=_cookie_path())
    else:
        response.set_cookie(
            COOKIE,
            value,
            max_age=oauth_requests.REQUEST_SECONDS,
            path=_cookie_path(),
            httponly=True,
            secure=oauth.public_url().startswith("https://"),
            samesite="lax",
        )
    return response


def _is_open(db, key: str) -> bool:
    return oauth_requests.find_request(db, key, signed_in=False) is not None


async def login(request: Request) -> Response:
    key = request.query_params.get("request")
    if not key or not await oauth.run_in_session(_is_open, key):
        return message_page(f"This sign-in expired or did not start here. {AGAIN}", 400)
    redirect = RedirectResponse(sign_in.discord_consent_url(config.CLIENT_ID, key, callback_url()), 302)
    return _with_cookie(redirect, key)


def _parse_limits(form) -> tuple[dict[str, dict[str, list[str]]], dict[str, str]]:
    """The limits of the form as {integration: {name: [items]}}, and the text of each field to show again."""
    limits: dict[str, dict[str, list[str]]] = {}
    texts: dict[str, str] = {}
    for integration, names in machine_tokens.LIMIT_NAMES.items():
        for name in names:
            key = limit_field(integration, name)
            texts[key] = str(form.get(key) or "")
            items = texts[key].replace(",", " ").split()
            if items:
                limits.setdefault(integration, {})[name] = items
    return limits, texts


def _check_officer(db, key: str, discord_id: str) -> tuple[Response, str | None]:
    """The consent page for an officer, with its consent key, or a message for anybody else."""
    row = oauth_requests.find_request(db, key, signed_in=False)
    if row is None:
        return message_page(f"This sign-in expired. {AGAIN}", 400), None
    try:
        orgs = oauth_requests.officer_orgs(db, discord_id)
    except DiscordUnavailable:
        logger.warning("Discord unavailable during MCP OAuth sign-in", exc_info=True)
        return message_page("Discord is not available now. Try again shortly.", 503), None
    if not orgs:
        oauth_requests.deny(db, row)
        return message_page("Only an officer of an org can connect an MCP client. You are not an officer.", 403), None
    consent_key = oauth_requests.mark_signed_in(db, row, discord_id, [org.id for org in orgs])
    return consent_page(db, row, consent_key), consent_key


async def callback(request: Request) -> Response:
    key = request.cookies.get(COOKIE)
    state = request.query_params.get("state")
    code = request.query_params.get("code")
    # the cookie is in YOUR browser, the state came back through discord. if they match, its the same person who
    # started this.
    if not key or key != state or not code:
        return _with_cookie(
            message_page(f"This sign-in did not start in this browser, or you cancelled it. {AGAIN}", 400), None
        )
    try:
        discord_id = await to_thread.run_sync(
            sign_in.discord_user_id, config.CLIENT_ID, config.CLIENT_SECRET, code, callback_url()
        )
    except sign_in.SignInError:
        return _with_cookie(message_page(f"Discord sign-in failed. {AGAIN}", 502), None)
    response, consent_key = await oauth.run_in_session(_check_officer, key, discord_id)
    return _with_cookie(response, consent_key)


# deny is also an answer. the client gets access_denied and can stop waiting, instead of just hanging there.
def _answer_consent(db, key: str, action: str, sent: ConsentForm) -> tuple[Response, bool]:
    """The response to the consent form, and whether to keep the cookie."""
    row = oauth_requests.find_request(db, key, signed_in=True)
    if row is None:
        return message_page(f"This sign-in expired. {AGAIN}", 400), False
    # read them now, deny deletes the row
    redirect_uri, state = str(row.redirect_uri), oauth.to_optional_text(row.state)
    if action != "approve":
        oauth_requests.deny(db, row)
        return _redirect_to_client(redirect_uri, error="access_denied", state=state), False
    org_id = int(sent.org) if sent.org.isdecimal() else 0
    try:
        code = oauth_requests.approve(db, row, org_id, sent.scopes, sent.limits)
    except oauth.OAuthError as error:
        return consent_page(db, row, key, str(error), sent), True
    prefix = db.query(Organization.prefix).filter_by(id=org_id).scalar()
    audit.record(
        "mcp oauth approved",
        source="mcp",
        org=str(prefix) if prefix else None,
        actor_kind="officer",
        actor_id=str(row.discord_id),
        details={"client_id": str(row.client_id), "scopes": oauth.to_strings(row.scopes), "limits": row.limits or {}},
    )
    return _redirect_to_client(redirect_uri, code=code, state=state), False


def _redirect_to_client(redirect_uri: str, **params: str | None) -> Response:
    # iss (RFC 9207) lets a client that uses more than one authorization server check where the answer came from
    return RedirectResponse(construct_redirect_uri(redirect_uri, **params, iss=oauth.public_url()), 303)


async def consent(request: Request) -> Response:
    form = await request.form()
    key = str(form.get("consent") or "")
    if not key or request.cookies.get(COOKIE) != key:
        return message_page(f"This form did not come from this browser. {AGAIN}", 400)
    limits, limit_texts = _parse_limits(form)
    sent = ConsentForm(
        org=str(form.get("org") or ""),
        scopes=[str(scope) for scope in form.getlist("scope")],
        limits=limits,
        limit_texts=limit_texts,
    )
    action = str(form.get("action") or "")
    response, keep_cookie = await oauth.run_in_session(_answer_consent, key, action, sent)
    return response if keep_cookie else _with_cookie(response, None)


def routes() -> list[Route]:
    """The page routes, to mount under the public path."""
    return [
        Route("/oauth/login", login, methods=["GET"]),
        Route("/oauth/callback", callback, methods=["GET"]),
        Route("/oauth/consent", consent, methods=["POST"]),
    ]
