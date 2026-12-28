"""Count the agent surface: modules, routes, tools, scopes, and how many officer write actions an agent can also do.

    DATABASE_URL=postgresql://... uv run python benchmarks/surface.py > surface.json

"Officer write action" is a dashboard route under /<org_prefix> or /<int:org_id> with POST, PUT, PATCH or DELETE
whose view runs behind auth_required. It counts as reachable by an agent when a write tool calls at least one of
the same service functions (names of functions defined in modules/ and hosting/ outside the edge files such as api.py
and tools.py, read with ast from the source of the view and of the tool). This is a static match, so it can miss a tool that
reaches the same code through a helper with another name.
"""

# the question here: out of everything an officer can change by clicking in the dashboard, how much can an agent do
# too? nobody wants to count that by hand, so we read the code itself. if a route and a tool call the same service
# function, they do the same thing.

import ast
import inspect
import json
import textwrap
from collections import Counter
from pathlib import Path

import main
from core.tools import TOOLS
from modules import manifest
from modules.auth import scopes

ROOT = Path(__file__).resolve().parent.parent
WRITE = {"POST", "PUT", "PATCH", "DELETE"}


# Files of a module that are an edge: they call the service code and hold none of it
EDGE_FILES = {"api.py", "officer_api.py", "member_api.py", "routes.py", "tools.py", "jobs.py", "models.py"}
# a service function called "get" would match every dict in the code, so that one doesnt count
AMBIGUOUS = {"get"}
ORG_IN_PATH = ("<string:org_prefix>", "<org_prefix>", "<int:org_id>")


def main_() -> None:
    manifest.load_tools()
    rules = [rule for rule in main.app.url_map.iter_rules() if rule.endpoint != "static"]
    tools = list(TOOLS.values())
    writes = [tool for tool in tools if not tool.read_only]
    actions = officer_write_actions(rules, writes)
    report = {
        "modules_in_catalog": len(manifest.CATALOG),
        "layers": len(manifest.LAYERS),
        "submodules": sum(len(names) for names in manifest.SUBMODULES.values()),
        "routes": len(rules),
        "route_methods": sum(len((rule.methods or set()) - {"HEAD", "OPTIONS"}) for rule in rules),
        "tools_registered": len(tools),
        "tools_read_only": len(tools) - len(writes),
        "tools_write": len(writes),
        "tools_need_confirm": len([tool for tool in tools if tool.confirm]),
        "tool_groups": len({tool.group for tool in tools}),
        "tools_by_group": dict(Counter(tool.group for tool in tools).most_common()),
        "scopes_declared": len(scopes.SCOPES),
        "admin_scopes": sorted(scopes.ADMIN),
        "tools_with_admin_scope": len([tool for tool in tools if tool.scope in scopes.ADMIN]),
        "officer_write_actions": len(actions),
        "officer_write_actions_reachable_by_tool": len([action for action in actions if action["tools"]]),
        "officer_write_actions_without_service_call": len(
            [action for action in actions if not action["service_calls"]]
        ),
        "detail": actions,
    }
    print(json.dumps(report, indent=1))


def officer_write_actions(rules: list, write_tools: list) -> list[dict]:
    """Each route and method that an officer can change something with, and the tools that call the same service."""
    known = service_functions()
    calls_by_tool = {}
    for tool in write_tools:
        calls_by_tool[tool.name] = service_calls(tool.func, known)
        if tool.preview:  # the preview of a confirm tool often calls the same service
            calls_by_tool[tool.name] |= service_calls(tool.preview, known)

    actions = []
    for rule in rules:
        methods = (rule.methods or set()) & WRITE
        if not methods or not any(part in rule.rule for part in ORG_IN_PATH):
            continue
        view = view_function(rule.endpoint)
        if ".public" in getattr(view, "__module__", "") or "member" in rule.endpoint:
            continue
        calls = service_calls(view, known)
        covered = sorted(name for name, tool_calls in calls_by_tool.items() if calls & tool_calls)
        for method in sorted(methods):
            actions.append({"route": f"{method} {rule.rule}", "service_calls": sorted(calls), "tools": covered})
    return actions


def service_functions() -> set[str]:
    """The names of the public functions in the service code of modules/ and hosting/."""
    names = set()
    for folder in ("modules", "hosting"):
        for path in (ROOT / folder).rglob("*.py"):
            if path.name in EDGE_FILES:
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                    names.add(node.name)
    return names - AMBIGUOUS


def service_calls(func, known: set[str]) -> set[str]:
    """The service functions that the source of func calls."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(inspect.unwrap(func))))
    except (OSError, TypeError):
        return set()
    calls = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute):
            calls.add(node.func.attr)
        elif isinstance(node.func, ast.Name):
            calls.add(node.func.id)
    return calls & known


# decorators wrap the view like an onion. inspect would show us the wrapper, not the view, so keep peeling until
# there is nothing left to peel.
def view_function(endpoint: str):
    """The undecorated view: officer_route and friends keep the original as the closure's `view` cell."""
    func = main.app.view_functions[endpoint]
    while True:
        inner = _closure_values(func).get("view") or getattr(func, "__wrapped__", None)
        if inner is None or inner is func:
            return func
        func = inner


def _closure_values(func) -> dict:
    """The functions that func holds in its closure, by name."""
    code, closure = getattr(func, "__code__", None), getattr(func, "__closure__", None)
    if code is None or not closure:
        return {}
    values = {}
    for name, cell in zip(code.co_freevars, closure, strict=False):
        value = getattr(cell, "cell_contents", None)
        if callable(value):
            values[name] = value
    return values


if __name__ == "__main__":
    main_()
