"""Archived 2026-11-29: auth routes no client called: validToken, validateToken, revoke, name, success.

The dashboard uses login, exchange, refresh and logout. Nothing imports this file.
"""


@auth_blueprint.route("/validToken", methods=["GET"])
@auth_required
def validToken():
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return jsonify({"status": "error", "valid": False, "message": "No authorization header"}), 401
    token = bearer_token()
    if token_manager.is_token_valid(token):
        return jsonify({"status": "success", "valid": True, "expired": False}), 200
    else:
        return jsonify({"status": "error", "valid": False}), 401


@auth_blueprint.route("/revoke", methods=["POST"])
@auth_required
def revoke_token():
    """
    Revoke refresh token (logout).
    """
    try:
        data = request.get_json(silent=True)
        if not data or "refresh_token" not in data:
            return jsonify({"error": "Refresh token required"}), 400

        refresh_token = data["refresh_token"]

        if token_manager.revoke_refresh_token(refresh_token):
            current_token = bearer_token()
            if current_token:
                token_manager.delete_token(current_token)

            return jsonify({"message": "Token revoked successfully"}), 200
        else:
            return jsonify({"error": "Invalid refresh token"}), 400

    except Exception:
        return internal_error("revoke_token")


@auth_blueprint.route("/validateToken", methods=["GET"])
def valid_token():
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return jsonify({"status": "error", "valid": False, "message": "No authorization header"}), 401
    token = bearer_token()
    if token_manager.is_token_valid(token):
        if token_manager.is_token_expired(token):
            logger.info("Token is valid but expired.")
            return jsonify({"status": "success", "valid": True, "expired": True}), 200
        else:
            logger.info("Token is valid and not expired.")
            return jsonify({"status": "success", "valid": True, "expired": False}), 200
    else:
        logger.warning("Token validation failed (invalid).")
        return jsonify({"status": "error", "valid": False, "message": "Token is invalid"}), 401


@auth_blueprint.route("/name", methods=["GET"])
@auth_required
def get_name():
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return jsonify({"error": "No authorization header"}), 401
    return jsonify({"name": token_manager.retrieve_username(bearer_token())}), 200


@auth_blueprint.route("/success")
def success():
    return "You have successfully logged in with Discord! (This is a generic success page)"
