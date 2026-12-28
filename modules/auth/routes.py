"""Route registration for officer, member, machine-token and open views.

Each view gets a database session and the org and returns a JSON-able value, a (body, status)
tuple or a response. A ServiceError becomes {"error": message} with its status and rolls the
session back.
"""

from flask import Blueprint, Response, g, jsonify

from core.db import db_connect
from core.errors import ServiceError
from core.http.responses import error_response
from modules.auth.decorators import auth_required, machine_scope_required, member_required
from modules.organizations import service as organizations
from modules.organizations.models import Organization

INACTIVE_ORG = "The token's organization is inactive or gone"


def module_off(org: Organization, module: str | None):
    """A 404 response when the optional module is off for the org, else None."""
    if module and not organizations.module_enabled(org, module):
        return error_response(f"The {module} feature is turned off for this organization", 404)
    return None


def token_org(db) -> Organization | None:
    """The active organization of the calling machine token."""
    return db.query(Organization).filter_by(id=g.machine_caller.organization_id, is_active=True).first()


def respond(db, view, *args, **kwargs):
    """Call view(db, *args, **kwargs) and make its result or ServiceError a response."""
    try:
        result = view(db, *args, **kwargs)
        if isinstance(result, Response):
            return result
        if isinstance(result, tuple):
            body, *rest = result
            return (body if isinstance(body, Response) else jsonify(body), *rest)
        return jsonify(result)
    except ServiceError as error:
        db.rollback()
        return error_response(error.message, error.status)


# all the *_route helpers below do the same dance: open a session -> find the org -> check the module is on -> run
# the view -> close the session. so a view is only the interesting part, and nobody can forget the close.
def machine_route(blueprint: Blueprint, rule: str, scope: str, methods: list[str], *, module: str | None = None):
    """Register a route for machine tokens holding scope. The view gets (db, org, **path args).

    With module set, the route returns 404 when that optional module is off for the token's org.
    """

    def decorator(view):
        def wrapper(**kwargs):
            db = db_connect.SessionLocal()
            try:
                org = token_org(db)
                if org is None:
                    return error_response(INACTIVE_ORG, 403)
                return module_off(org, module) or respond(db, view, org, **kwargs)
            finally:
                db.close()

        wrapper.__name__ = view.__name__
        blueprint.route(rule, methods=methods)(machine_scope_required(scope)(wrapper))
        return view

    return decorator


def officer_route(blueprint: Blueprint, rule: str, methods: list[str], *, module: str | None = None):
    """Register a route under /<org_prefix> for officers of that active org. The view gets (db, org, **path args).

    With module set, the route returns 404 when that optional module is off for the org.
    """

    def decorator(view):
        def wrapper(org_prefix, **kwargs):
            db = db_connect.SessionLocal()
            try:
                org = organizations.find_by_prefix(db, org_prefix, active_only=True)
                if org is None:
                    return error_response("Organization not found", 404)
                return module_off(org, module) or respond(db, view, org, **kwargs)
            finally:
                db.close()

        wrapper.__name__ = view.__name__
        blueprint.route(f"/<string:org_prefix>{rule}", methods=methods)(auth_required(wrapper))
        return view

    return decorator


def public_route(blueprint: Blueprint, rule: str, methods: list[str]):
    """Register an open route under /<org_prefix>, active org or not. The view gets (db, org, **path args)."""

    def decorator(view):
        def wrapper(org_prefix, **kwargs):
            db = db_connect.SessionLocal()
            try:
                org = organizations.find_by_prefix(db, org_prefix)
                if org is None:
                    return error_response("Organization not found", 404)
                return respond(db, view, org, **kwargs)
            finally:
                db.close()

        wrapper.__name__ = view.__name__
        blueprint.route(f"/<string:org_prefix>{rule}", methods=methods)(wrapper)
        return view

    return decorator


def org_id_route(blueprint: Blueprint, rule: str, methods: list[str]):
    """Register a route under /<int:org_id> for signed-in officers. The view gets (db, org, **path args).

    An org that is missing or inactive answers 404 Organization not found.
    """

    def decorator(view):
        def wrapper(org_id, **kwargs):
            db = db_connect.SessionLocal()
            try:
                org = organizations.active_org(db, org_id)
                if org is None:
                    return error_response("Organization not found", 404)
                return respond(db, view, org, **kwargs)
            finally:
                db.close()

        wrapper.__name__ = view.__name__
        blueprint.route(f"/<int:org_id>{rule}", methods=methods)(auth_required(wrapper))
        return view

    return decorator


def member_view(view):
    """Wrap a view for members signed in with Discord (member_required). It gets (db, org, discord_id, **path args)."""

    def wrapper(org_prefix, user_discord_id=None, organization=None, **kwargs):
        db = db_connect.SessionLocal()
        try:
            return respond(db, view, organization, str(user_discord_id), **kwargs)
        finally:
            db.close()

    wrapper.__name__ = view.__name__
    return member_required(wrapper)
