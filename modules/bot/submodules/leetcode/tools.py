"""LeetCode daily post tools."""

from core.tools import ToolError, tool
from modules.bot.submodules.leetcode import service

SNOWFLAKE = {"type": ["string", "null"], "pattern": service.SNOWFLAKE.pattern}


@tool(
    "leetcode.settings",
    description="The org's daily LeetCode post: channel_id, role_ping and daily_time (HH:MM).",
    scope="org:read",
    module="bot.leetcode",
)
def leetcode_settings(db, org, caller):
    return {"settings": service.settings(org)}


@tool(
    "leetcode.update_settings",
    description="Change the daily LeetCode post. null clears a value; a missing key is kept.",
    scope="settings:write",
    module="bot.leetcode",
    input_schema={
        "type": "object",
        "properties": {
            "channel_id": SNOWFLAKE,
            "role_ping": SNOWFLAKE,
            "daily_time": {"type": ["string", "null"], "pattern": service.HHMM.pattern},
        },
        "minProperties": 1,
        "additionalProperties": False,
    },
)
def leetcode_update_settings(db, org, caller, **changes):
    try:
        return {"settings": service.save_settings(db, org, changes)}
    except service.SettingsError as error:
        raise ToolError(str(error), 400) from error
