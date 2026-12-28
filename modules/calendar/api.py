"""HTTP routes for the calendar. The logic is in service.py.

The bodies keep the website's shape: {"status": "error", "message": ...} on an error.
"""

from functools import wraps

from flask import Blueprint, jsonify

from core.db import db_connect
from modules.auth.decorators import auth_required

from . import service

calendar_blueprint = Blueprint("calendar", __name__)


def _answer(result: dict):
    """The result with 500 when its status is error, else 200."""
    return jsonify(result), 500 if result.get("status") == "error" else 200


def _calendar_error(message: str, status: int):
    return jsonify({"status": "error", "message": message}), status


def _with_session(view):
    """Call view(db, org_prefix) with a database session. A CalendarError becomes the website's error body."""

    @wraps(view)
    def wrapper(org_prefix):
        try:
            with db_connect.SessionLocal() as db:
                return view(db, org_prefix)
        except service.CalendarError as error:
            return _calendar_error(error.message, error.status)

    return wrapper


def _active_org(db, org_prefix: str):
    org = service.organizations.find_by_prefix(db, org_prefix, active_only=True)
    if org is None:
        raise service.CalendarError("Organization not found", 404)
    return org


@calendar_blueprint.route("/<org_prefix>/events", methods=["GET"])
@_with_session
def get_organization_events(db, org_prefix):
    """Open: the org's published events, as the website shows them."""
    return _answer(service.list_events(db, service.find_organization(db, org_prefix)))


@calendar_blueprint.route("/<org_prefix>/sync", methods=["POST"])
@auth_required
@_with_session
def sync_organization_calendar(db, org_prefix):
    """Copy the org's Notion events into its Google Calendar now."""
    return _answer(service.sync_organization(db, _active_org(db, org_prefix)))


@calendar_blueprint.route("/<org_prefix>/setup", methods=["POST"])
@auth_required
@_with_session
def setup_organization_calendar(db, org_prefix):
    """Make the org's Google Calendar when it has none."""
    org = _active_org(db, org_prefix)
    calendar_id = service.setup_calendar(db, org)
    if not calendar_id:
        return _calendar_error("Failed to set up calendar", 500)
    return jsonify(
        {
            "status": "success",
            "message": f"Calendar set up for organization {org_prefix}",
            "calendar_id": calendar_id,
            "organization_id": org.id,
        }
    ), 200
