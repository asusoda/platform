"""Open routes for an org's public pages, under /api/public. The queries are in service.py."""

import os

from flask import Blueprint, send_from_directory

from core.db import db_connect
from modules.auth.access import member_details_allowed
from modules.auth.routes import public_route
from modules.points.submodules.leaderboard import service as leaderboards
from modules.public import service

public_blueprint = Blueprint(
    "public",
    __name__,
    template_folder=None,
    static_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"),
    static_url_path="/static/public",
)


@public_blueprint.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(public_blueprint.root_path, "static"), "favicon.ico", mimetype="image/vnd.microsoft.icon"
    )


@public_route(public_blueprint, "/leaderboard", ["GET"])
def get_leaderboard(db, org):
    board = leaderboards.public_leaderboard(db, org, member_details_allowed(org))
    return {"organization": service.org_summary(org), "leaderboard": board}


@public_blueprint.route("/leaderboard", methods=["GET"])
def get_global_leaderboard():
    """The leaderboard of all orgs combined."""
    db = db_connect.SessionLocal()
    try:
        return leaderboards.global_leaderboard(db)
    finally:
        db.close()


@public_route(public_blueprint, "/users", ["GET"])
def get_organization_users(db, org):
    return {"organization": service.org_summary(org), "users": service.members(db, org, member_details_allowed(org))}


@public_route(public_blueprint, "/stats", ["GET"])
def get_organization_stats(db, org):
    return {"organization": service.org_summary(org), "stats": service.stats(db, org)}
