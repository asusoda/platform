"""HTTP routes for officers to manage the alert destinations of their org, under /api/dashboard/<org_prefix>.

Each route is at /alerts and also at its older path /webhooks, with the same view and response, for dashboard
bundles from before the rename.
"""

from flask import Blueprint, request

from core.http import audit_hook
from core.http.responses import json_body
from modules.auth import access
from modules.auth.routes import officer_route

from . import service

alerts_blueprint = Blueprint("alerts", __name__)
PATHS = ("/alerts", "/webhooks")

# A test sends a message and changes no settings
for _path in PATHS:
    audit_hook.SKIPPED_ROUTES.add(f"/api/dashboard/<string:org_prefix>{_path}/<int:destination_id>/test")


def _route(rule: str, methods: list[str]):
    """Register the view at /alerts<rule>, and at /webhooks<rule> under the endpoint <view>_old."""

    def decorator(view):
        officer_route(alerts_blueprint, f"{PATHS[0]}{rule}", methods)(view)

        def old(db, org, **kwargs):
            return view(db, org, **kwargs)

        old.__name__ = f"{view.__name__}_old"
        officer_route(alerts_blueprint, f"{PATHS[1]}{rule}", methods)(old)
        return view

    return decorator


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
