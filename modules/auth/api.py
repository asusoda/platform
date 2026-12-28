import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import requests
from flask import Blueprint, jsonify, redirect, request, session

from core.config import config
from core.db import db_connect
from core.http.request_log import bearer_token
from core.http.responses import error_handler, error_response, json_body
from core.integrations.discord import DiscordUnavailable
from core.log import logger
from core.time import utcnow
from modules.auth.access import decide, discord_directory, is_superadmin, officer_guilds, platform_token
from modules.auth.decorators import auth_required
from modules.auth.tokens import token_manager

auth_blueprint = Blueprint("auth", __name__, template_folder=None, static_folder=None)
CLIENT_ID = config.CLIENT_ID
CLIENT_SECRET = config.CLIENT_SECRET
REDIRECT_URI = config.REDIRECT_URI
DISCORD_API = "https://discord.com/api/v10"
DISCORD_TIMEOUT_SECONDS = 30
ACCESS_MINUTES = 30
REFRESH_DAYS = 7
# Member pages that store_login may return to, as /<page>/<org>. Another or no ?page= returns to the store.
MEMBER_PAGES = ("store", "godfather")

logger.info("Auth API using CLIENT_ID: %s and REDIRECT_URI: %s", CLIENT_ID, REDIRECT_URI)


# One-time login codes: the OAuth callback hands the browser a code, not the tokens, and the
# client trades it for the tokens with POST /exchange. Held in memory, so this assumes one API
# process (main.py runs one). Codes live LOGIN_CODE_SECONDS and work once.
LOGIN_CODE_SECONDS = 60
_login_codes: dict[str, tuple[float, str, str]] = {}


# why not just put the tokens in the url? because urls end up in the browser history and in logs. a code that works
# once and dies after 60 seconds can end up there, nobody can do anything with it.
def _issue_login_code(access_token: str, refresh_token: str) -> str:
    now = time.monotonic()
    for code in [old_code for old_code, entry in _login_codes.items() if entry[0] <= now]:
        _login_codes.pop(code, None)
    code = secrets.token_urlsafe(32)
    _login_codes[code] = (now + LOGIN_CODE_SECONDS, access_token, refresh_token)
    return code


def _client_url(client: str | None) -> str:
    """Where the browser goes after login: the dashboard when it started there and DASHBOARD_URL is set."""
    dashboard = getattr(config, "DASHBOARD_URL", "")
    return dashboard if client == "dashboard" and dashboard else config.CLIENT_URL


# the whole trip: /login -> discord asks "is this ok?" -> /callback with a code from discord -> we trade that for
# who you are -> are you an officer somewhere? -> back to the dashboard with our own one time code -> /exchange
# gives the tokens.
@auth_blueprint.route("/login", methods=["GET"])
def login():
    logger.info("Redirecting to Discord OAuth login for client_id: %s and REDIRECT_URI: %s", CLIENT_ID, REDIRECT_URI)
    # An officer login that follows an unfinished store login must not return to the store
    session.pop("store_login_org", None)
    session.pop("store_login_page", None)
    return _discord_redirect("identify guilds")


@auth_blueprint.route("/store_login", methods=["GET"])
def store_login():
    """Start a member's Discord sign-in for the org in ?org. The callback returns to the member page in ?page."""
    from modules.organizations.service import find_by_prefix

    with db_connect.SessionLocal() as db:
        organization = find_by_prefix(db, request.args.get("org", ""), active_only=True)
    if not organization:
        return error_response("Organization not found", 404)
    session["store_login_org"] = organization.prefix
    page = request.args.get("page", "")
    session["store_login_page"] = page if page in MEMBER_PAGES else "store"
    return _discord_redirect("identify")


# the state is a random note to ourselves. we put it in your session and send it along, and when you come back they
# have to match. so nobody can send you a link that signs you in as somebody else.
def _discord_redirect(scope: str):
    """Redirect to Discord's consent page with a new state that /callback checks."""
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    session["oauth_client"] = "dashboard" if request.args.get("client") == "dashboard" else "web"
    query = urlencode(
        {
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": scope,
            "state": state,
        }
    )
    return redirect(f"https://discord.com/oauth2/authorize?{query}")


@auth_blueprint.route("/exchange", methods=["POST"])
def exchange_login_code():
    """Trade a one-time login code from the OAuth callback for the token pair."""
    entry = _login_codes.pop(str(json_body().get("code", "")), None)
    if entry is None or entry[0] <= time.monotonic():
        return error_response("Invalid or expired login code", 400)
    _, access_token, refresh_token = entry
    return jsonify({"access_token": access_token, "refresh_token": refresh_token}), 200


@auth_blueprint.route("/callback", methods=["GET"])
def callback():
    """Where Discord sends the browser after the consent page. A member goes to their page, an officer signs in."""
    directory = discord_directory()
    if directory is None or not directory.is_ready():
        logger.error("Discord directory is not configured for /callback")
        return error_response("Authentication service temporarily unavailable. Bot not ready.", 503)
    code = request.args.get("code")
    if not code:
        logger.warning("No authorization code provided in /callback")
        return error_response("No authorization code provided", 400)

    login = _pop_pending_login()
    # The state must match the one /login stored, so a login started elsewhere is not accepted
    if not login.state or not secrets.compare_digest(login.state, request.args.get("state", "")):
        # Refused in report mode too: /login and /store_login always store the state
        decide("oauth_state_mismatch")
        if login.member_url:
            return redirect(f"{login.member_url}?error=Sign-in expired, please try again")
        return redirect(f"{login.client_url}/auth/?error=Login expired, please try again")

    user = _fetch_discord_user(code)
    if user is None:
        return error_response("Failed to retrieve access token", 400)
    if login.member_url:
        # The store routes check that this Discord user is in the org's server
        session["discord_id"] = user["id"]
        return redirect(login.member_url)
    try:
        guilds = officer_guilds(directory, user["id"])
    except DiscordUnavailable:
        logger.exception("Discord unavailable during /callback")
        return error_response("Authentication service temporarily unavailable.", 503)
    logger.debug("Officer guilds: %s", guilds)
    if not guilds:
        return redirect(f"{login.client_url}/auth/?error=Unauthorized Access")
    login_code = _sign_in_officer(directory, user, guilds)
    # Only the one-time code goes in the URL; the tokens stay out of it
    return redirect(f"{login.client_url}/auth/?code={login_code}")


@dataclass(frozen=True)
class PendingLogin:
    """What /login or /store_login left in the session before the trip to Discord."""

    state: str | None
    client_url: str
    # The member page to return to. None for an officer login
    member_url: str | None


def _pop_pending_login() -> PendingLogin:
    state = session.pop("oauth_state", None)
    client_url = _client_url(session.pop("oauth_client", None))
    org_prefix = session.pop("store_login_org", None)
    page = session.pop("store_login_page", None)
    if page not in MEMBER_PAGES:
        page = "store"
    return PendingLogin(state, client_url, f"{client_url}/{page}/{org_prefix}" if org_prefix else None)


# two calls to discord: the code -> a discord token, the discord token -> who this is. we forget the discord token
# right after, we only wanted the name and the id.
def _fetch_discord_user(code: str) -> dict | None:
    """The Discord user behind an authorization code, or None when Discord refuses the code."""
    logger.info("Received authorization code, exchanging for token.")
    token_response = requests.post(
        f"{DISCORD_API}/oauth2/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=DISCORD_TIMEOUT_SECONDS,
    ).json()
    if "access_token" not in token_response:
        logger.error("Failed to retrieve access token from Discord: %s", token_response)
        return None
    logger.info("Access token received, fetching user info.")
    headers = {"Authorization": f"Bearer {token_response['access_token']}", "Content-Type": "application/json"}
    return requests.get(f"{DISCORD_API}/users/@me", headers=headers, timeout=DISCORD_TIMEOUT_SECONDS).json()


def _sign_in_officer(directory, user: dict, guilds: list) -> str:
    """Put the officer and their tokens in the session. Returns the one-time code for the browser."""
    name = _officer_name(directory, user, guilds[0])
    access_token, refresh_token = token_manager.generate_token_pair(
        username=name, discord_id=user["id"], access_exp_minutes=ACCESS_MINUTES, refresh_exp_days=REFRESH_DAYS
    )
    session["user"] = {"username": name, "discord_id": user["id"], "role": "officer", "officer_guilds": guilds}
    session["token"] = access_token
    session["refresh_token"] = refresh_token
    return _issue_login_code(access_token, refresh_token)


def _officer_name(directory, user: dict, guild_id: str) -> str | None:
    """The nickname in the officer's guild, else the Discord display name."""
    try:
        nickname = directory.get_display_name(guild_id, user["id"])
    except DiscordUnavailable:
        nickname = None
    return nickname or user.get("global_name") or user.get("username")


@auth_blueprint.route("/refresh", methods=["POST"])
def refresh_token():
    """A new access token for a refresh token."""
    data = json_body()
    if "refresh_token" not in data:
        return error_response("Refresh token required", 400)
    new_access_token = token_manager.refresh_access_token(data["refresh_token"])
    if not new_access_token:
        return error_response("Invalid or expired refresh token", 401)
    return jsonify(
        {
            "access_token": new_access_token,
            "token_type": "Bearer",  # nosec B105 - OAuth2 token type, not a password
            "expires_in": ACCESS_MINUTES * 60,
        }
    ), 200


@auth_blueprint.route("/appToken", methods=["GET"])
@auth_required
@error_handler
def get_app_token():
    """A 120-day app token for the app in ?appname, issued by the signed-in officer."""
    if not request.headers.get("Authorization"):
        return error_response("No authorization header", 401)
    token = bearer_token()
    appname = request.args.get("appname")
    if not appname:
        return error_response("appname query parameter is required", 400)

    username = token_manager.retrieve_username(token)
    if not username:
        return error_response("Invalid user token", 401)

    logger.info("Generating app token for user %s, app: %s", username, appname)
    app_token = token_manager.generate_app_token(username, appname, token_manager.retrieve_discord_id(token))
    return jsonify({"app_token": app_token}), 200


@auth_blueprint.route("/logout", methods=["POST"])
def logout():
    """Revoke the refresh token and the bearer token, and clear the session."""
    data = json_body()
    if "refresh_token" in data:
        token_manager.revoke_refresh_token(data["refresh_token"])

    token = bearer_token()
    if token:
        token_manager.delete_token(token)

    session.clear()

    return jsonify({"message": "Logged out successfully"}), 200


@auth_blueprint.route("/appTokens", methods=["GET"])
@auth_required
def list_app_tokens():
    """App tokens the signed-in officer issued and has not revoked."""
    from modules.auth.models import AppToken

    discord_id = _caller_discord_id()
    with db_connect.SessionLocal() as db:
        tokens = (
            db.query(AppToken)
            .filter(AppToken.discord_id == discord_id, AppToken.revoked_at.is_(None))
            .order_by(AppToken.created_at.desc())
            .all()
        )
        return jsonify(
            [
                {
                    "id": token.id,
                    "app_name": token.app_name,
                    "created_at": token.created_at.isoformat() if token.created_at else None,
                    "expires_at": token.expires_at.isoformat(),
                }
                for token in tokens
            ]
        ), 200


@auth_blueprint.route("/appTokens/<int:token_id>", methods=["DELETE"])
@auth_required
def revoke_app_token(token_id):
    """Revoke one of the signed-in officer's app tokens. The superadmin may revoke any."""
    from modules.auth.models import AppToken

    discord_id = _caller_discord_id()
    with db_connect.SessionLocal() as db:
        token = db.query(AppToken).filter(AppToken.id == token_id).first()
        if token is None or (token.discord_id != discord_id and not is_superadmin(discord_id)):
            return error_response("App token not found", 404)
        token.revoked_at = utcnow()
        db.commit()
        return jsonify({"message": "App token revoked"}), 200


def _caller_discord_id():
    token = platform_token()
    return token_manager.retrieve_discord_id(token) if token else None


@auth_blueprint.route("/machine/whoami", methods=["GET"])
def machine_whoami():
    """What a machine token is: its org, name, kind and scopes. 401 for anything else."""
    from modules.auth import machine_tokens
    from modules.organizations.models import Organization

    token = bearer_token()
    with db_connect.SessionLocal() as db:
        caller = machine_tokens.verify(db, token)
        if caller is None:
            return error_response("A valid machine token is required", 401)
        org = db.query(Organization).filter_by(id=caller.organization_id).first()
        return jsonify(
            {
                "org": org.prefix if org else None,
                "name": caller.name,
                "kind": caller.kind,
                "scopes": sorted(caller.scopes),
            }
        )
