"""Archived 2026-11-29: /api/calendar/debug/organizations (any officer listed every org) and /api/calendar/sync-all
(any officer synced every org). No client called them. The worker job still syncs every org.
Nothing imports this file.
"""


@calendar_blueprint.route("/debug/organizations", methods=["GET"])
def debug_organizations():
    """Debug endpoint to list all organizations."""
    denial = any_officer_denial()
    if denial:
        return jsonify({"message": denial[0]}), denial[1]
    try:
        with next(db_connect.get_db()) as session:
            orgs = session.query(Organization).filter(Organization.is_active).all()
            org_list = [{"id": org.id, "name": org.name, "prefix": org.prefix} for org in orgs]
            return jsonify({"status": "success", "organizations": org_list, "count": len(org_list)})
    except Exception:
        return internal_error("debug_organizations", key="message", status="error")


@calendar_blueprint.route("/sync-all", methods=["POST"])
@auth_required
def sync_all_organizations():
    """
    Admin endpoint to sync all organizations with calendar sync enabled.
    Accessible via: /api/calendar/sync-all
    Requires authentication.
    """
    transaction = start_transaction(op="admin", name="sync_all_organizations")
    route_error_handler.transaction = transaction
    route_error_handler.operation_name = "sync_all_organizations"
    logger.info("Received POST request to sync all organizations")
    set_tag("request_type", "POST")

    try:
        sync_result = service.sync_all(transaction)

        if sync_result.get("status") == "error":
            logger.error(f"Failed to sync all organizations: {sync_result.get('message')}")
            return jsonify(sync_result), 500
        else:
            logger.info(f"Successfully synced {sync_result.get('organizations_processed', 0)} organizations")
            return jsonify(sync_result), 200

    except Exception as e:
        route_error_handler.handle_generic_error(e)
        return jsonify({"status": "error", "message": "An unexpected error occurred"}), 500
    finally:
        route_error_handler.transaction = None
        if transaction:
            transaction.finish()
