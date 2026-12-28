"""What an agent loads up front: the layered tool list against the flat list of every tool it can reach.

    PYTHONPATH=. uv run pytest -p tests.conftest -p tests.contract.conftest benchmarks/agents/test_tool_listing.py -s

A token of SoDA (every module on in the contract seed) with every scope lists GET /api/tools: the base tools and
the gateway (modules.list, skill, tools, call). Module tools come from modules.tools. "Flat" is every tool the
token can reach, as the list was before the gateway. The size is the JSON of name, description and input schema,
which is what a tools/list answer carries per tool. Tokens are an estimate: bytes / 4.
"""

# every tool we show to an agent costs tokens before it even starts working. so instead of all of them, we show a
# few plus a way to ask for more. this measures how much that saves.

import json
import os
from pathlib import Path

from core.db import db_connect
from tests.contract.tool_names import every_tool

OUT = Path(os.environ.get("LISTING_OUT", Path(__file__).with_name("tool_listing.json")))


def size(tools) -> int:
    keep = [
        {key: tool.get(key) for key in ("name", "description", "input_schema", "inputSchema") if key in tool}
        for tool in tools
    ]
    return len(json.dumps(keep, separators=(",", ":")).encode())


def test_layered_listing_is_smaller(app, client):
    from modules.auth import machine_tokens
    from modules.auth.scopes import SCOPES

    with db_connect.SessionLocal() as db:
        value, _ = machine_tokens.issue(db, org_id=1, name="listing", kind="agent", scopes=sorted(SCOPES))
    headers = {"Authorization": f"Bearer {value}"}
    listed = client.get("/api/tools", headers=headers).get_json()["tools"]
    flat = every_tool(client, headers)
    names = {tool["name"] for tool in listed}
    flat_all = flat + [
        tool for tool in listed if tool["name"] in ("modules.list", "modules.skill", "modules.tools", "modules.call")
    ]
    out = {
        "listed_tools": len(listed),
        "listed_bytes": size(listed),
        "listed_tokens_est": size(listed) // 4,
        "flat_tools": len(flat),
        "flat_bytes": size(flat),
        "flat_tokens_est": size(flat) // 4,
        "module_tools_behind_gateway": len([tool for tool in flat if tool["name"] not in names]),
        "check_flat_includes_gateway": len(flat_all),
    }
    OUT.write_text(json.dumps(out, indent=1))
    print("LISTING", json.dumps(out))
    assert out["listed_bytes"] < out["flat_bytes"]  # nosec B101 - a pytest check
