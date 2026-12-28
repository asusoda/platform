"""Clerk session tokens: the sign-in of the public website. verify_clerk_token gives the user behind one."""

from typing import Any

import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions

from core.config import config
from core.log import get_logger

logger = get_logger(__name__)

LOCAL_PARTIES = ["http://localhost:3000", "http://localhost:5173"]

clerk_secret = config.CLERK_SECRET_KEY
authorized_parties_env = config.CLERK_AUTHORIZED_PARTIES

_clerk_client = None


def get_clerk_client():
    """The Clerk client, created on first use."""
    global _clerk_client
    if _clerk_client is None:
        _clerk_client = Clerk(bearer_auth=clerk_secret)
    return _clerk_client


def verify_clerk_token(token: str) -> tuple[str, Any] | None:
    """The email and the Clerk user of a session token, or None when the token is bad or Clerk cannot tell."""
    try:
        clerk = get_clerk_client()
        user_id = _signed_in_user_id(clerk, token)
        if user_id is None:
            return None
        user = _fetch_user(clerk, user_id)
        if user is None:
            return None
        email = _user_email(user)
        if email is None:
            logger.warning("No email address could be resolved for user")
            return None
        logger.info("Successfully verified token for: %s", email)
        return email, user
    except Exception as error:
        logger.error("Error verifying token: %s", error)
        return None


# which websites may this token come from? a token that clerk made for some other site shouldnt work with us.
def _authorized_parties() -> list[str]:
    if not authorized_parties_env:
        return LOCAL_PARTIES
    return [party.strip() for party in authorized_parties_env.split(",") if party.strip()]


def _signed_in_user_id(clerk: Clerk, token: str) -> str | None:
    # Clerk checks a whole request, so put the token in one. The URL does not matter for the check
    request = httpx.Request("GET", "https://api.clerk.com/v1", headers={"Authorization": f"Bearer {token}"})
    state = clerk.authenticate_request(request, AuthenticateRequestOptions(authorized_parties=_authorized_parties()))
    if not state.is_signed_in:
        logger.warning("Token invalid. Reason: %s", state.reason)
        return None
    payload = state.payload
    logger.debug("Token payload: %s", payload)
    user_id = getattr(state, "user_id", None) or (payload or {}).get("sub")
    if not user_id:
        logger.warning("No user_id found in request state or token payload")
        return None
    return user_id


# the token only has the user id in it, not the email. so one more question to clerk.
def _fetch_user(clerk: Clerk, user_id: str):
    try:
        return clerk.users.get(user_id=user_id)
    except Exception as error:
        logger.error("Failed to fetch Clerk user for id %s: %s", user_id, error)
        return None


def _user_email(user) -> str | None:
    """The user's primary email address, or the first one when none is primary."""
    addresses = getattr(user, "email_addresses", None) or []
    primary_id = getattr(user, "primary_email_address_id", None)
    if primary_id:
        for address in addresses:
            if _field(address, "id") == primary_id and _field(address, "email_address"):
                return _field(address, "email_address")
    return (_field(addresses[0], "email_address") or None) if addresses else None


def _field(address, name: str):
    """A field of an email address, which the SDK gives as an object or as a dict."""
    return address.get(name) if isinstance(address, dict) else getattr(address, name, None)
