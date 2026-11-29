"""Archived 2026-11-29: the /webhooks aliases of the /alerts routes in modules/alerts/api.py.

The dashboard calls /alerts since the rename. Nothing imports this file.
"""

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
