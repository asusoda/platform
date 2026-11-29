"""Officer routes for one org by id, under /api/organizations/<org_id>. The logic is in service.py."""

from flask import Blueprint, jsonify, request

from core import audit
from core.db import db_connect
from core.errors import ServiceError
from core.http.responses import json_body
from modules.auth.access import current_principal, is_superadmin, visible_org_filter
from modules.auth.decorators import auth_required
from modules.auth.routes import org_id_route
from modules.bot.submodules.leetcode import service as leetcode
from modules.calendar import service as calendar
from modules.organizations import service
from modules.organizations.models import Organization

organizations_blueprint = Blueprint("organizations", __name__)


def _caller_id() -> str | None:
    principal = current_principal()
    return principal.discord_id if principal else None


@organizations_blueprint.route("/", methods=["GET"])
@auth_required
def get_organizations():
    """The active orgs the caller can see."""
    db = db_connect.SessionLocal()
    try:
        orgs = db.query(Organization).filter_by(is_active=True).order_by(Organization.id).all()
        visible = visible_org_filter()
        if visible is not None:
            orgs = [org for org in orgs if str(org.guild_id) in visible]
        return jsonify([org.to_dict() for org in orgs])
    finally:
        db.close()


@org_id_route(organizations_blueprint, "", ["GET"])
def get_organization(db, org):
    return org.to_dict()


@org_id_route(organizations_blueprint, "/settings", ["PUT"])
def update_organization_settings(db, org):
    """Body: officer_role_id and prefix (superadmin only), config, description."""
    caller = _caller_id()
    service.update_org(db, org, request.get_json(silent=True), superadmin=bool(caller) and is_superadmin(caller))
    return {"message": "Settings updated successfully"}


@org_id_route(organizations_blueprint, "/calendar", ["GET"])
def get_organization_calendar_settings(db, org):
    return calendar.calendar_settings(org)


@org_id_route(organizations_blueprint, "/calendar", ["PUT"])
def update_organization_calendar_settings(db, org):
    calendar.save_calendar_settings(db, org, json_body())
    return {"message": "Calendar settings updated successfully"}


@org_id_route(organizations_blueprint, "/modules", ["GET"])
def get_organization_modules(db, org):
    """Which optional modules are on for this organization."""
    return {"modules": service.module_states(org)}


@org_id_route(organizations_blueprint, "/modules", ["PUT"])
def update_organization_modules(db, org):
    """Turn optional modules on or off. Body: {"modules": {"points.store": false}}."""
    data = request.get_json(silent=True) or {}
    return {"modules": service.set_modules(db, org, data.get("modules"))}


@org_id_route(organizations_blueprint, "/limits", ["GET"])
def get_organization_limits(db, org):
    """The org's limits and what it uses, for the modules it has on. Only the superadmin changes them."""
    return {"limits": [row for row in service.limits(db, org) if row["enabled"]]}


@org_id_route(organizations_blueprint, "/leetcode", ["GET"])
def get_organization_leetcode(db, org):
    """The org's daily LeetCode post settings."""
    return {"settings": leetcode.settings(org), "enabled": service.module_enabled(org, "bot.leetcode")}


@org_id_route(organizations_blueprint, "/leetcode", ["PUT"])
def update_organization_leetcode(db, org):
    """Body: {"channel_id": "...", "role_ping": "...", "daily_time": "09:00"}."""
    saved = leetcode.save_settings(db, org, request.get_json(silent=True))
    return {"settings": saved, "enabled": service.module_enabled(org, "bot.leetcode")}


@org_id_route(organizations_blueprint, "/audit", ["GET"])
def get_organization_audit(db, org):
    """Recent changes in this organization, newest first. ?limit=100&before_id=<id> to page."""
    entries = audit.list_entries(
        db,
        org=org.prefix,
        limit=request.args.get("limit", 100, type=int),
        before_id=request.args.get("before_id", type=int),
    )
    return {"entries": entries}


@org_id_route(organizations_blueprint, "/secrets", ["GET"])
def list_organization_secrets(db, org):
    """Which secrets this org has saved. Values are never returned."""
    return service.secret_names(db, org.id)


@org_id_route(organizations_blueprint, "/secrets/<string:name>", ["PUT"])
def set_organization_secret(db, org, name):
    """Body: {"value": "..."}."""
    data = request.get_json(silent=True) or {}
    service.save_secret(db, org.id, name, data.get("value"), _caller_id())
    return {"name": name, "set": True}


@org_id_route(organizations_blueprint, "/secrets/<string:name>", ["DELETE"])
def delete_organization_secret(db, org, name):
    if not service.delete_secret(db, org.id, name):
        raise ServiceError("Secret not set", 404)
    return {"name": name, "set": False}


@org_id_route(organizations_blueprint, "/tokens", ["GET"])
def list_machine_tokens(db, org):
    """Active machine tokens for this org, and the scopes a token can hold."""
    return service.token_list(db, org.id)


@org_id_route(organizations_blueprint, "/tokens", ["POST"])
def create_machine_token(db, org):
    """Body: {"name", "kind": app|agent|cli, "scopes": [...], "expires_days"?}. The value is in this response only."""
    return service.issue_token(db, org.id, request.get_json(silent=True) or {}, _caller_id()), 201


@org_id_route(organizations_blueprint, "/tokens/<int:token_id>", ["DELETE"])
def revoke_machine_token(db, org, token_id):
    if not service.revoke_token(db, org.id, token_id):
        raise ServiceError("Token not found", 404)
    return {"message": "Token revoked"}
