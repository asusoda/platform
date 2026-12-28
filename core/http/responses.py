"""JSON request and response helpers shared by every blueprint."""

import functools
import uuid

from flask import jsonify, request
from werkzeug.exceptions import HTTPException

from core.errors import ServiceError
from core.log import get_logger

logger = get_logger(__name__)


def json_body() -> dict:
    """The request's JSON object, or an empty dict when the body is missing or not an object."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def raw_json_body():
    """The request's JSON of any type, or None. For a service that checks the type and has its own message for it."""
    return request.get_json(silent=True)


def error_response(message: str, status: int, key: str = "error"):
    """A JSON error response: ({key: message}, status)."""
    return jsonify({key: message}), status


# the user gets an id, the log gets the traceback with the same id. so they can say "error a1b2c3" and i can find
# it, and we dont show our insides to the whole internet.
def internal_error(where: str, key: str = "error", **fields: str):
    """A 500 with an error id and fields, and no exception text. Call it in an except block: it logs the traceback."""
    error_id = uuid.uuid4().hex[:12]
    logger.exception("unhandled error in %s error_id=%s", where, error_id)
    message = f"Something went wrong on the server (error id {error_id})"
    return jsonify({**fields, key: message, "error_id": error_id}), 500


def error_handler(view):
    """Turn a ServiceError into its message and status. The app handler answers any other exception."""

    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except ServiceError as error:
            return error_response(error.message, error.status)

    return wrapper


def register_error_responses(app) -> None:
    """Answer an exception no view handled with internal_error: a JSON 500 with an error id, traceback in the log.

    An HTTPException, such as abort(404), keeps its own response.
    """

    @app.errorhandler(Exception)
    def unhandled(error: Exception):
        if isinstance(error, HTTPException):
            return error
        return internal_error(request.endpoint or request.path)
