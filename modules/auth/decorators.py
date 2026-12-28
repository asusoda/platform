"""Route decorators: who may call a view. Each answers with JSON and a status when it refuses."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from flask import g, request, session

from core.db import db_connect
from core.http.request_log import bearer_token
from core.http.responses import error_response, internal_error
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
from modules.organizations.models import Organization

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
    return error_response(message, status, key="message")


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


# every check below is the same idea: a function that says why not, or None when its fine. so a decorator is only
# "ask the check first, then run the view". and the view runs outside of the check, so an error in the view never
# looks like a sign-in problem.
def _run_after(check: Callable[[], Any], view):
    """view, but answered with the refusal of check() when there is one."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        refusal = check()
        if refusal:
            return refusal
        return view(*args, **kwargs)

    return wrapper


def dual_auth_required(view):
    """Accept a Clerk session token, else a platform token in the session cookie or the header.

    Sets g.clerk_user_email: the Clerk email, or the platform token's username.
    A Clerk sign-in also sets g.clerk_user.
    """
    return _run_after(_dual_auth_refusal, view)


def auth_required(view):
    """Require a platform token in the session cookie or the header, from an officer of the org in the URL."""
    return _run_after(_officer_refusal, view)


def org_officer_required(view):
    """For routes behind dual_auth_required that only officers use: refuse members and other orgs' officers."""
    return _run_after(_org_scope_refusal, view)


def superadmin_required(view):
    """Require the superadmin: a session or platform token whose discord_id is in SYS_ADMIN."""
    return _run_after(_superadmin_refusal, view)


# three things to try, in order: a clerk token -> our own token in the session cookie -> our own token in the
# header. the first one that works decides who you are.
def _dual_auth_refusal():
    """None when the request has a Clerk token or a platform token, and sets g. Else the refusal response."""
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
        refusal = header_token_refusal(token)
        if refusal:
            return refusal
        username = token_manager.retrieve_username(token)
    except Exception as error:
        logger.debug("dual auth: platform token check failed: %s", error)
        return _refuse("Authentication failed due to an internal error.", 401)
    if username:
        g.clerk_user_email = username
    return None


def _officer_refusal():
    return _platform_token_refusal() or _org_scope_refusal()


def _platform_token_refusal():
    """None when the session cookie or the header has a good platform token. Else the refusal response."""
    if session.get("token"):
        try:
            return _session_refusal()
        except Exception:
            session.pop("token", None)
            return _refuse("Session authentication failed!", 401)

    token = bearer_token()
    if not token:
        return _refuse("Authentication required!", 401)
    try:
        return header_token_refusal(token)
    except Exception as error:
        logger.debug("Token check error: %s", error)
        return _refuse("Authentication failed due to an internal error.", 401)


# two different questions here. "who are you" was answered above. this one is "may you touch THIS org", because an
# officer of one club is nobody in another club.
def _org_scope_refusal():
    """None when the caller is an officer of the org in the URL. Else the refusal response."""
    denial = org_officer_denial()
    return _refuse(*denial) if denial else None


def _superadmin_refusal():
    try:
        token = session.get("token")
        if token:
            return header_token_refusal(token) or _session_superadmin_refusal()
        if not request.headers.get("Authorization", "Bearer ").startswith("Bearer "):
            return _refuse("Invalid Authorization header format!", 401)
        token = bearer_token()
        if not token:
            return _refuse("Authentication required!", 401)
        return header_token_refusal(token) or _token_superadmin_refusal(token)
    except Exception:
        return internal_error("superadmin_required", key="message")


def _session_superadmin_refusal():
    user = session.get("user") or {}
    if user.get("role") == "admin" or is_superadmin(str(user.get("discord_id") or "")):
        return None
    return _refuse("Superadmin access required!", 403)


def _token_superadmin_refusal(token: str):
    claims = token_manager.decode_token(token)
    if not claims:
        return _refuse("Invalid token data!", 401)
    # Every token issued at login carries discord_id; tokens without it are refused
    discord_id = claims.get("discord_id")
    if not discord_id:
        return _refuse("Token missing user identification!", 401)
    # SYS_ADMIN decides alone, so the superadmin gets in while the bot is down
    denial = superadmin_denial(str(discord_id))
    return _refuse(*denial) if denial else None


# members dont get one of our tokens. they signed in with discord, so all we have is their discord id, and then we
# ask discord if they are in this orgs server.
def member_required(view):
    """Require a Discord login session from a member of the active org named by org_prefix.

    The view also gets user_discord_id and organization as keyword arguments.
    """

    @wraps(view)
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

        refusal = _membership_refusal(organization, user_discord_id)
        if refusal:
            return refusal
        kwargs["user_discord_id"] = user_discord_id
        kwargs["organization"] = organization
        return view(*args, **kwargs)

    return wrapper


def _membership_refusal(organization: Organization, discord_id: str):
    """None when the Discord user is in the org's server. Else the refusal response."""
    try:
        directory = discord_directory()
        if directory is None or not directory.is_ready():
            return _refuse("Discord bot not available", 503)
        is_member = directory.check_user_membership(int(discord_id), int(organization.guild_id))
    except Exception:
        logger.exception("member check failed org=%s", organization.prefix)
        return _refuse("Error verifying membership", 500)
    if not is_member:
        return _refuse("You must be a member of this organization to access this resource", 403)
    return None


# for machines its three checks: is the token real -> does it have this scope -> is it for this org.
def machine_scope_required(scope: str):
    """For routes called by apps and agents with a machine token (Bearer plat_...).

    The token must hold scope, and when the route names an org it must be the token's org.
    The caller is available as flask.g.machine_caller.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            with db_connect.SessionLocal() as db:
                caller = machine_tokens.verify(db, bearer_token())
                if caller is None:
                    return error_response("A valid machine token is required", 401)
                if not caller.allows(scope):
                    return error_response(f"Token lacks scope {scope}", 403)
                org_prefix = (request.view_args or {}).get("org_prefix")
                if org_prefix is not None:
                    org = organizations.find_by_prefix(db, org_prefix)
                    if org is None or org.id != caller.organization_id:
                        return error_response("Token belongs to a different organization", 403)
            g.machine_caller = caller
            return view(*args, **kwargs)

        return wrapper

    return decorator
