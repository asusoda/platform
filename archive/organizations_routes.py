"""Archived 2026-11-29: /api/organizations/<id>/stats and /activity. Both returned fixed sample data, not the
org's data, and no client called them. Nothing imports this file.
"""


@organizations_blueprint.route("/<int:org_id>/stats", methods=["GET"])
@auth_required
def get_organization_stats(org_id):
    """Get organization statistics"""
    try:
        db = next(db_connect.get_db())
        org = db.query(Organization).filter_by(id=org_id, is_active=True).first()

        if not org:
            return jsonify({"error": "Organization not found"}), 404

        # Fixed sample values, not computed from the org's data
        stats = {"totalMembers": 25, "totalPoints": 1250, "activeEvents": 3, "monthlyPoints": 340}

        return jsonify(stats)
    except Exception:
        logger.exception("Error while fetching organization stats for org_id=%s", org_id)
        return jsonify({"error": "Internal server error"}), 500
    finally:
        db.close()


@organizations_blueprint.route("/<int:org_id>/activity", methods=["GET"])
@auth_required
def get_organization_activity(org_id):
    """Get recent organization activity"""
    try:
        db = next(db_connect.get_db())
        org = db.query(Organization).filter_by(id=org_id, is_active=True).first()

        if not org:
            return jsonify({"error": "Organization not found"}), 404

        # Fixed sample values, not read from the org's data
        activity = [
            {
                "user_name": "John Doe",
                "description": "Attended weekly meeting",
                "points": 10,
                "timestamp": "2025-07-24T12:00:00Z",
            },
            {
                "user_name": "Jane Smith",
                "description": "Completed project milestone",
                "points": 25,
                "timestamp": "2025-07-23T15:30:00Z",
            },
        ]

        return jsonify(activity)
    except Exception:
        logger.exception("Error while fetching organization activity for org_id=%s", org_id)
        return jsonify({"error": "Internal server error"}), 500
    finally:
        db.close()
