"""HTTP routes for officers to manage the alert destinations of their org, under /api/dashboard/<org_prefix>/alerts."""

from flask import Blueprint, request

from core.http import audit_hook
from core.http.responses import json_body
from modules.auth import access
from modules.auth.routes import officer_route

from . import service

alerts_blueprint = Blueprint("alerts", __name__)

# A test sends a message and changes no settings
audit_hook.SKIPPED_ROUTES.add("/api/dashboard/<string:org_prefix>/alerts/<int:destination_id>/test")


def _route(rule: str, methods: list[str]):
    """Register the view at /api/dashboard/<org_prefix>/alerts<rule> for officers."""
    return officer_route(alerts_blueprint, f"/alerts{rule}", methods)


def _actor() -> str:
    principal = access.current_principal()
    return f"officer:{principal.discord_id}" if principal and principal.discord_id else "officer"


@_route("", ["GET"])
def list_destinations(db, org):
    return service.listing(db, org)


@_route("/deliveries", ["GET"])
def list_deliveries(db, org):
    args = request.args
    return service.deliveries(
        db,
        org,
        source=args.get("source"),
        destination_id=args.get("destination_id"),
        status=args.get("status"),
        before=args.get("before"),
        limit=args.get("limit"),
    )


@_route("", ["POST"])
def create_destination(db, org):
    return service.create(db, org, json_body(), _actor()), 201


@_route("/<int:destination_id>", ["PUT"])
def update_destination(db, org, destination_id):
    return service.update(db, org, destination_id, json_body())


@_route("/<int:destination_id>", ["DELETE"])
def delete_destination(db, org, destination_id):
    service.delete(db, org, destination_id)
    return {"deleted": True}


@_route("/<int:destination_id>/test", ["POST"])
def test_destination(db, org, destination_id):
    return service.send_test(db, org, destination_id)
