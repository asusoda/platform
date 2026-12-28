"""Leaderboard tools."""

from core.tools import object_schema, tool
from modules.points.submodules.leaderboard import service


@tool(
    "points.leaderboard",
    description="Top members by points in this organization. Names and totals only.",
    scope="points:read",
    module="points.leaderboard",
    input_schema=object_schema({"limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10}}),
)
def points_leaderboard(db, org, caller, limit: int = 10):
    return {"leaderboard": service.leaderboard(db, org, limit)}
