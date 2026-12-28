"""HTTP routes for apps on a hosting provider. Machine tokens only; the organization is the token's."""

from functools import partial

from flask import Blueprint, g, request

from core.http.responses import json_body
from modules.auth.routes import machine_route

from . import deploys, service, templates

apps_blueprint = Blueprint("apps", __name__)
_route = partial(machine_route, apps_blueprint, module="hosting")


@_route("", "apps:read", ["GET"])
def list_apps(db, org):
    return {"apps": service.list_apps(db, org.id)}


@_route("/templates", "apps:read", ["GET"])
def list_templates(db, org):
    return {"templates": templates.list_templates()}


@_route("/templates/<string:template>", "apps:manage", ["POST"])
def create_from_template(db, org, template):
    return template_response(db, org, template, g.machine_caller.actor)


@_route("/<string:name>", "apps:read", ["GET"])
def get_app(db, org, name):
    return service.get_app(db, org.id, name)


@_route("/<string:name>", "apps:manage", ["PUT"])
def put_app(db, org, name):
    data = json_body()
    return service.put_app(
        db,
        org.id,
        name,
        data.get("manifest"),
        data.get("repo"),
        data.get("manifest_path"),
        data.get("provider"),
        data.get("pod_id"),
    )


@_route("/<string:name>", "apps:manage", ["DELETE"])
def delete_app(db, org, name):
    return service.delete_app(db, org.id, name)


@_route("/<string:name>/deployments", "apps:read", ["GET"])
def list_deployments(db, org, name):
    return {"deployments": service.deployments(db, org.id, name)}


@_route("/<string:name>/pod", "apps:read", ["GET"])
def get_pod(db, org, name):
    return {"pod": service.pod(db, org.id, name)}


@_route("/<string:name>/action", "apps:manage", ["POST"])
def app_action(db, org, name):
    """Start, stop or restart the app. Body: {"action": "restart"}."""
    return service.app_action(db, org.id, name, json_body().get("action"))


@_route("/<string:name>/logs", "apps:read", ["GET"])
def app_logs(db, org, name):
    """The last lines of the app's output, ?lines=1..1000 (This server apps)."""
    return service.app_logs(db, org.id, name, request.args.get("lines", 200, type=int))


@_route("/<string:name>/deploy", "apps:deploy", ["POST"])
def deploy(db, org, name):
    return deploy_response(db, org, name, g.machine_caller.actor)


@_route("/<string:name>/rollback", "apps:manage", ["POST"])
def rollback(db, org, name):
    return rollback_response(db, org, name, g.machine_caller.actor)


# the officers have the same three buttons in the dashboard (officer_api.py), only the actor is a different one.
def template_response(db, org, template: str, actor: str):
    """Create an app from a template. Body: name, values, secrets and provider."""
    body = json_body()
    app = templates.create(
        db, org.id, template, body.get("name"), body.get("values"), body.get("secrets"), body.get("provider"), actor
    )
    return app, 201


def deploy_response(db, org, name: str, actor: str):
    """Deploy a tag. Body: tag, ref and dry_run. 202 when the deploy started, 200 for a dry run."""
    body = json_body()
    dry_run = body.get("dry_run") is True
    result = deploys.deploy(db, org.id, org.prefix, name, body.get("tag"), actor, dry_run=dry_run, ref=body.get("ref"))
    return result, 200 if dry_run else 202


def rollback_response(db, org, name: str, actor: str):
    """Roll back to the last healthy tag. Body: dry_run. 202 when the deploy started, 200 for a dry run."""
    dry_run = json_body().get("dry_run") is True
    result = deploys.rollback(db, org.id, org.prefix, name, actor, dry_run=dry_run)
    return result, 200 if dry_run else 202
