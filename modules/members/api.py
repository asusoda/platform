from flask import Blueprint, request

from modules.auth import access
from modules.auth.routes import officer_route
from modules.members import service as users

users_blueprint = Blueprint("users", __name__, template_folder=None, static_folder=None)


# Members from the org's Discord server


@officer_route(users_blueprint, "/discord/roles", ["GET"])
def discord_roles(db, org):
    """Server roles to filter members by."""
    return {"roles": users.server_roles(access.discord_directory(), org.guild_id)}


@officer_route(users_blueprint, "/discord/sync", ["POST"])
def discord_sync(db, org):
    """Add the server's members to the org's members. Body: roles (ids; any of them, empty for all), dry_run."""
    data = request.get_json(silent=True) or {}
    directory = access.discord_directory()
    return users.sync_from_discord(
        db, int(org.id), org.guild_id, directory, data.get("roles") or [], data.get("dry_run") is True
    )
