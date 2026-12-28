"""HTTP routes for the calendar. The logic is in service.py.

The bodies keep the website's shape: {"status": "error", "message": ...} on an error.
"""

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


@calendar_blueprint.route("/<org_prefix>/events", methods=["GET"])
def get_organization_events(org_prefix):
    """Open: the org's published events, as the website shows them."""
    db = db_connect.SessionLocal()
    try:
        org = service.find_organization(db, org_prefix)
        return _answer(service.list_events(db, org))
    except service.CalendarError as error:
        return _calendar_error(error.message, error.status)
    finally:
        db.close()


def _active_org(db, org_prefix: str):
    org = service.organizations.find_by_prefix(db, org_prefix, active_only=True)
    if org is None:
        raise service.CalendarError("Organization not found", 404)
    return org


@calendar_blueprint.route("/<org_prefix>/sync", methods=["POST"])
@auth_required
def sync_organization_calendar(org_prefix):
    """Copy the org's Notion events into its Google Calendar now."""
    db = db_connect.SessionLocal()
    try:
        return _answer(service.sync_organization(db, _active_org(db, org_prefix)))
    except service.CalendarError as error:
        return _calendar_error(error.message, error.status)
    finally:
        db.close()


@calendar_blueprint.route("/<org_prefix>/setup", methods=["POST"])
@auth_required
def setup_organization_calendar(org_prefix):
    """Make the org's Google Calendar when it has none."""
    db = db_connect.SessionLocal()
    try:
        org = _active_org(db, org_prefix)
        calendar_id = service.setup_calendar(db, org)
    except service.CalendarError as error:
        return _calendar_error(error.message, error.status)
    finally:
        db.close()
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
