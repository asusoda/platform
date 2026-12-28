"""Alert tools: list, add, change, test and delete the org's alert destinations, and read the messages sent."""

from core.tools import ToolError, tool
from modules.auth import scopes

from . import service
from .models import Destination

scopes.declare(
    "alerts:manage", "List, add, change, test and delete the org's alert destinations. URLs are never returned"
)

DESTINATION_ID = {"type": "integer", "minimum": 1}


@tool(
    "alerts.list",
    description=(
        "The org's alert destinations (Discord webhooks), the events and kinds to pick from, and the org's feeds "
        "with the destination of each. URLs are never returned."
    ),
    scope="alerts:manage",
)
def alerts_list(db, org, caller):
    return service.listing(db, org)


@tool(
    "alerts.save",
    description=(
        "Add a destination, or change the destination with id. A new one needs name and url. events may be empty for "
        "a destination that only feeds post to. The URL must match the kind and is stored encrypted. "
        "A missing field is kept."
    ),
    scope="alerts:manage",
    input_schema={
        "type": "object",
        "properties": {
            "id": DESTINATION_ID,
            "name": {"type": "string", "minLength": 1, "maxLength": service.MAX_NAME},
            "kind": {"type": "string", "maxLength": 32},
            "url": {"type": "string", "maxLength": 1000},
            "events": {"type": "array", "items": {"type": "string", "maxLength": 64}},
            "enabled": {"type": "boolean"},
        },
        "minProperties": 1,
        "additionalProperties": False,
    },
)
def alerts_save(db, org, caller, id: int | None = None, **body):
    if id is None:
        return {"webhook": service.create(db, org, body, caller.actor)}
    return {"webhook": service.update(db, org, id, body)}


@tool(
    "alerts.test",
    description="Send a test message to a destination now and return whether it worked.",
    scope="alerts:manage",
    input_schema={
        "type": "object",
        "properties": {"id": DESTINATION_ID},
        "required": ["id"],
        "additionalProperties": False,
    },
)
def alerts_test(db, org, caller, id: int):
    return service.send_test(db, org, id)


@tool(
    "alerts.delete",
    description=f"Delete destinations by id, up to {service.MAX_IDS}. If one id is missing, nothing changes.",
    scope="alerts:manage",
    input_schema={
        "type": "object",
        "properties": {"ids": {"type": "array", "items": DESTINATION_ID, "minItems": 1, "maxItems": service.MAX_IDS}},
        "required": ["ids"],
        "additionalProperties": False,
    },
)
def alerts_delete(db, org, caller, ids: list[int]):
    rows = db.query(Destination.id).filter(Destination.organization_id == org.id, Destination.id.in_(ids))
    known = {row.id for row in rows}
    missing = sorted(set(ids) - known)
    if missing:
        raise ToolError(f"No destinations with ids {', '.join(str(missing_id) for missing_id in missing)}", 404)
    for destination_id in sorted(known):
        service.delete(db, org, destination_id)
    return {"deleted": sorted(known)}


@tool(
    "alerts.history",
    description=(
        "The messages Platform sent or tried to send for the org, newest first: events, feed items, tests and "
        "LeetCode daily posts. Filter by source (event, feed, leetcode, test), destination_id or status (sent, "
        "failed). before is the next value of the previous page."
    ),
    scope="activity:read",
    input_schema={
        "type": "object",
        "properties": {
            "source": {"type": "string", "enum": list(service.SOURCES)},
            "destination_id": DESTINATION_ID,
            "status": {"type": "string", "enum": list(service.STATUSES)},
            "before": {"type": "integer", "minimum": 1},
            "limit": {"type": "integer", "minimum": 1, "maximum": service.MAX_DELIVERIES},
        },
        "additionalProperties": False,
    },
)
def alerts_history(db, org, caller, **filters):
    return service.deliveries(db, org, **filters)
