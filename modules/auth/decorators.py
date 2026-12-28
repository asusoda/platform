"""Route decorators: who may call a view. Each answers with JSON and a status when it refuses."""

from functools import wraps

from flask import g, jsonify, request, session

from core.db import db_connect
from core.http.request_log import bearer_token
from core.http.responses import internal_error
from core.log import get_logger
from modules.auth import clerk, machine_tokens
from modules.auth.access import (
    discord_directory,
    is_superadmin,
    org_officer_denial,
    superadmin_denial,
)
from modules.auth.tokens import token_manager
from modules.organizations import service as organizations

logger = get_logger(__name__)

# (message, status) for each problem with a platform token in a header, and in the session cookie
_HEADER_REFUSALS: dict[str, tuple[str, int]] = {
    "invalid": ("Token is invalid!", 401),
    "expired": ("Token is expired!", 403),
}
_SESSION_REFUSALS: dict[str, tuple[str, int]] = {
    "invalid": ("Session token is invalid!", 401),
    "expired": ("Session token has expired!", 401),
}


def _token_problem(token: str) -> str | None:
    """Why a platform token cannot be used: "invalid", "expired", or None when it can."""
    if not token_manager.is_token_valid(token):
        return "invalid"
    if token_manager.is_token_expired(token):
        return "expired"
    return None


def _refuse(message: str, status: int):
    return jsonify({"message": message}), status


def header_token_refusal(token: str):
    """The refusal for a bad platform token sent in the header, or None when the token is good."""
    problem = _token_problem(token)
    return _refuse(*_HEADER_REFUSALS[problem]) if problem else None


def _session_refusal():
    """The refusal for a bad session token, which also leaves the session. None when the token is good."""
    problem = _token_problem(session["token"])
    if problem is None:
        return None
    session.pop("token", None)
    return _refuse(*_SESSION_REFUSALS[problem])


def dual_auth_required(f):
    """Accept a Clerk session token, else a platform token in the session cookie or the header.

    Sets g.clerk_user_email: the Clerk email, or the platform token's username.
    A Clerk sign-in also sets g.clerk_user.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        refusal = _dual_auth_refusal()
        if refusal:
            return refusal
        return f(*args, **kwargs)

    return wrapper


# three things to try, in order: a clerk token -> our own token in the session cookie -> our own token in the
# header. the first one that works decides who you are.
def _dual_auth_refusal():
    """None when the request has a Clerk token or a platform token, and sets g. Else the refusal response.

    The view runs outside this check, so an error in the view is not answered as an auth failure.
    """
    token = bearer_token()
    if token:
        try:
            result = clerk.verify_clerk_token(token)
        except Exception as error:
            result = None
            logger.debug("dual auth: clerk check failed, trying platform token: %s", error)
        if result:
            g.clerk_user_email, g.clerk_user = result
            return None

    if session.get("token"):
        try:
            refusal = _session_refusal()
            if refusal:
                return refusal
            username = token_manager.retrieve_username(session["token"])
        except Exception as error:
            logger.debug("dual auth: session check failed: %s", error)
            session.pop("token", None)
        else:
            if username:
                g.clerk_user_email = username
            return None

    if not token:
        return _refuse("Authentication required!", 401)
    try:
        problem = _token_problem(token)
        if problem:
            return _refuse(*_HEADER_REFUSALS[problem])
        username = token_manager.retrieve_username(token)
    except Exception as error:
        logger.debug("dual auth: platform token check failed: %s", error)
        return _refuse("Authentication failed due to an internal error.", 401)
    if username:
        g.clerk_user_email = username
    return None


def auth_required(f):
    """Require a platform token in the session cookie or the header, from an officer of the org in the URL."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("token"):
            try:
                refusal = _session_refusal()
                if refusal:
                    return refusal
            except Exception:
                session.pop("token", None)
                return _refuse("Session authentication failed!", 401)
            return _with_org_scope(f, *args, **kwargs)

        token = bearer_token()
        if not token:
            return _refuse("Authentication required!", 401)

        try:
            problem = _token_problem(token)
            if problem:
                return _refuse(*_HEADER_REFUSALS[problem])
        except Exception as error:
            logger.debug("Token check error: %s", error)
            return _refuse("Authentication failed due to an internal error.", 401)
        return _with_org_scope(f, *args, **kwargs)

    return wrapper


def org_officer_required(f):
    """For routes behind dual_auth_required that only officers use: refuse members and other orgs' officers."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        return _with_org_scope(f, *args, **kwargs)

    return wrapper


# two different questions here. "who are you" was answered above. this one is "may you touch THIS org", because an
# officer of one club is nobody in another club.
def _with_org_scope(f, *args, **kwargs):
    """Run an authenticated route, refusing callers who are not officers of the org in its URL."""
    denial = org_officer_denial()
    if denial:
        return _refuse(*denial)
    return f(*args, **kwargs)


def superadmin_required(f):
    """Require the superadmin: a session or platform token whose discord_id is in SYS_ADMIN."""

    @wraps(f)
    def wrapper(*args, **kwargs):
        token = session.get("token")
        if token:
            try:
                problem = _token_problem(token)
                if problem:
                    return _refuse(*_HEADER_REFUSALS[problem])
                user = session.get("user") or {}
                if user.get("role") != "admin" and not is_superadmin(str(user.get("discord_id") or "")):
                    return _refuse("Superadmin access required!", 403)
            except Exception:
                return internal_error("superadmin_required", key="message")
            return f(*args, **kwargs)

        if "Authorization" in request.headers and not request.headers["Authorization"].startswith("Bearer "):
            return _refuse("Invalid Authorization header format!", 401)
        token = bearer_token()
        if not token:
            return _refuse("Authentication required!", 401)

        try:
            problem = _token_problem(token)
            if problem:
                return _refuse(*_HEADER_REFUSALS[problem])
            token_data = token_manager.decode_token(token)
            if not token_data:
                return _refuse("Invalid token data!", 401)

            # Every token issued at login carries discord_id; tokens without it are refused
            discord_id = token_data.get("discord_id")
            if not discord_id:
                return _refuse("Token missing user identification!", 401)

            # SYS_ADMIN decides alone, so the superadmin gets in while the bot is down
            denial = superadmin_denial(str(discord_id))
            if denial:
                return _refuse(*denial)
        except Exception:
            return internal_error("superadmin_required", key="message")
        return f(*args, **kwargs)

    return wrapper


# members dont get one of our tokens. they signed in with discord, so all we have is their discord id, and then we
# ask discord if they are in this orgs server.
def member_required(f):
    """Require a Discord login session from a member of the active org named by org_prefix.

    The view also gets user_discord_id and organization as keyword arguments.
    """

    @wraps(f)
    def wrapper(*args, **kwargs):
        org_prefix = kwargs.get("org_prefix") or (args[0] if args else None)
        if not org_prefix:
            return _refuse("Organization prefix is required", 400)

        user_discord_id = session.get("discord_id")
        if not user_discord_id:
            return _refuse("Discord authentication required", 401)

        try:
            with db_connect.SessionLocal() as db:
                organization = organizations.find_by_prefix(db, org_prefix, active_only=True)
        except Exception:
            return internal_error("member_required", key="message")
        if not organization:
            return _refuse("Organization not found", 404)

        try:
            directory = discord_directory()
            if directory is None or not directory.is_ready():
                return _refuse("Discord bot not available", 503)
            is_member = directory.check_user_membership(int(user_discord_id), int(organization.guild_id))
        except Exception:
            logger.exception("member check failed org=%s", org_prefix)
            return _refuse("Error verifying membership", 500)
        if not is_member:
            return _refuse("You must be a member of this organization to access this resource", 403)
        kwargs["user_discord_id"] = user_discord_id
        kwargs["organization"] = organization
        return f(*args, **kwargs)

    return wrapper


# for machines its three checks: is the token real -> does it have this scope -> is it for this org.
def machine_scope_required(scope: str):
    """For routes called by apps and agents with a machine token (Bearer plat_...).

    The token must hold scope, and when the route names an org it must be the token's org.
    The caller is available as flask.g.machine_caller.
    """

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            db = db_connect.SessionLocal()
            try:
                caller = machine_tokens.verify(db, bearer_token())
                if caller is None:
                    return jsonify({"error": "A valid machine token is required"}), 401
                if not caller.allows(scope):
                    return jsonify({"error": f"Token lacks scope {scope}"}), 403
                org_prefix = (request.view_args or {}).get("org_prefix")
                if org_prefix is not None:
                    org = organizations.find_by_prefix(db, org_prefix)
                    if org is None or org.id != caller.organization_id:
                        return jsonify({"error": "Token belongs to a different organization"}), 403
            finally:
                db.close()
            g.machine_caller = caller
            return f(*args, **kwargs)

        return wrapper

    return decorator
