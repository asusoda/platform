"""Count the agent surface: modules, routes, tools, scopes, and how many officer write actions an agent can also do.

    DATABASE_URL=postgresql://... uv run python benchmarks/surface.py > surface.json

"Officer write action" is a dashboard route under /<org_prefix> or /<int:org_id> with POST, PUT, PATCH or DELETE
whose view runs behind auth_required. It counts as reachable by an agent when a write tool calls at least one of
the same service functions (names of functions defined in modules/**/service*.py and hosting/**/service*.py,
read with ast from the source of the view and of the tool). This is a static match, so it can miss a tool that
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


def service_functions() -> set[str]:
    names = set()
    for path in [
        *ROOT.glob("modules/**/service*.py"),
        *ROOT.glob("hosting/**/service*.py"),
        *ROOT.glob("modules/**/service/*.py"),
    ]:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                names.add(node.name)
    return names


def called(func, known: set[str]) -> set[str]:
    func = inspect.unwrap(func)
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    except (OSError, TypeError):
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
            if name in known:
                out.add(name)
    return out


# decorators wrap the view like an onion. inspect would show us the wrapper, not the view, so keep peeling until
# there is nothing left to peel.
def view_function(endpoint):
    """The undecorated view: officer_route and friends keep the original as the closure's `view` cell."""
    fn = main.app.view_functions[endpoint]
    seen = set()
    while fn is not None and id(fn) not in seen:
        seen.add(id(fn))
        code, closure = getattr(fn, "__code__", None), getattr(fn, "__closure__", None)
        cells = {
            name: cell.cell_contents
            for name, cell in zip(code.co_freevars if code else (), closure or (), strict=False)
            if callable(getattr(cell, "cell_contents", None))
        }
        inner = cells.get("view") or cells.get("f") or getattr(fn, "__wrapped__", None)
        if inner is None:
            return fn
        fn = inner
    return fn


def main_() -> None:
    manifest.load_tools()
    rules = [r for r in main.app.url_map.iter_rules() if r.endpoint != "static"]
    route_methods = sum(len((r.methods or set()) - {"HEAD", "OPTIONS"}) for r in rules)
    known = service_functions()

    tools = list(TOOLS.values())
    writes = [t for t in tools if not t.read_only]
    tool_calls = {t.name: called(t.func, known) for t in writes}
    for t in writes:  # the preview of a confirm tool often calls the same service
        if t.preview:
            tool_calls[t.name] |= called(t.preview, known)

    officer_writes = []
    for r in rules:
        methods = (r.methods or set()) & WRITE
        if not methods or not ("<string:org_prefix>" in r.rule or "<int:org_id>" in r.rule or "<org_prefix>" in r.rule):
            continue
        view = view_function(r.endpoint)
        mod = getattr(view, "__module__", "")
        if ".public" in mod or "member" in r.endpoint:
            continue
        calls = called(view, known)
        covered = sorted(n for n, c in tool_calls.items() if calls & c)
        for m in sorted(methods):
            officer_writes.append({"route": f"{m} {r.rule}", "service_calls": sorted(calls), "tools": covered})

    reachable = [w for w in officer_writes if w["tools"]]
    out = {
        "modules_in_catalog": len(manifest.CATALOG),
        "layers": len(manifest.LAYERS),
        "submodules": sum(len(v) for v in manifest.SUBMODULES.values())
        if isinstance(manifest.SUBMODULES, dict)
        else None,
        "routes": len(rules),
        "route_methods": route_methods,
        "tools_registered": len(tools),
        "tools_read_only": len(tools) - len(writes),
        "tools_write": len(writes),
        "tools_need_confirm": sum(1 for t in tools if t.confirm),
        "tool_groups": len({t.group for t in tools}),
        "tools_by_group": dict(Counter(t.group for t in tools).most_common()),
        "scopes_declared": len(scopes.SCOPES),
        "admin_scopes": sorted(scopes.ADMIN),
        "tools_with_admin_scope": sum(1 for t in tools if t.scope in scopes.ADMIN),
        "officer_write_actions": len(officer_writes),
        "officer_write_actions_reachable_by_tool": len(reachable),
        "officer_write_actions_without_service_call": sum(1 for w in officer_writes if not w["service_calls"]),
        "detail": officer_writes,
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main_()
