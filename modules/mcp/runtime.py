"""Lists and runs tools for a machine token. Shared by the MCP server and /api/tools. No Flask here.

The tools are the modules' tools in core.tools.TOOLS and the tools of connected services that
modules/integrations passes through to their MCP servers. The list holds the base tools, the tools of the
services the org connected (layers.py), and the gateway to module tools: modules.list, modules.skill,
modules.tools and modules.call. The guide tool gives the skills in skills/. The batch tool runs up to MAX_BATCH calls in one request; each call, also
through the gateway, gets its own scope check, confirm step and audit entry.

Each call of a tool, also inside a batch, goes through the same checks in this order:

1. mcp.calls_per_minute for the org.
2. The tool exists, the token's scopes and the org's module switches allow it, and the org allows its tool group
   (service.py). A tool that fails any of these gets 404, the same answer as an unknown tool.
3. The arguments match the tool's schema.
4. A tool whose GUARDRAILS row has confirm returns a preview without confirm=true.
5. A tool whose row has a rate class counts against tools.<class>_per_minute (429 when used up).
6. The tool runs. After a tool that writes, the cached org reads of this process are dropped.
"""

import time
from typing import Any

import jsonschema

from core import audit, limits
from core.cache import publish
from core.errors import ServiceError
from core.log import get_logger
from core.tools import TOOLS, ToolError, ToolSpec, rate_limit
from modules import manifest
from modules.auth.machine_tokens import OAUTH_KIND, MachineCaller
from modules.integrations import service as remote
from modules.mcp import layers
from modules.mcp import service as tool_groups
from modules.organizations import service as organizations
from modules.organizations.models import Organization

logger = get_logger("tools")

CALLS_LIMIT = "mcp.calls_per_minute"
limits.declare(CALLS_LIMIT, "mcp", "Tool calls a minute (MCP and /api/tools)", 300, window="minute", unit="calls")

BATCH = "batch"
MAX_BATCH = 25
BATCH_SPEC = ToolSpec(
    name=BATCH,
    description=(
        f"Run 1 to {MAX_BATCH} tool calls in order and get one result for each. Each call has the same scope "
        "check, confirm step and audit entry as a single call. A confirm tool without confirm=true in its "
        "arguments returns its preview. stop_on_error stops at the first call that fails. A batch cannot hold a batch."
    ),
    scope="",
    func=lambda *args, **kwargs: None,
    input_schema={
        "type": "object",
        "properties": {
            "calls": {
                "type": "array",
                "minItems": 1,
                "maxItems": MAX_BATCH,
                "items": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "minLength": 1, "maxLength": 200},
                        "arguments": {"type": "object"},
                    },
                    "required": ["tool"],
                    "additionalProperties": False,
                },
            },
            "stop_on_error": {"type": "boolean"},
        },
        "required": ["calls"],
        "additionalProperties": False,
    },
)

GUIDE = "guide"
GUIDE_SPEC = ToolSpec(
    name=GUIDE,
    description=(
        "How to use Platform MCP. Read it first: with no name, the list of skills and when to use each; "
        "with a name, that skill. Start with platform-mcp."
    ),
    scope="",
    func=lambda *args, **kwargs: None,
    input_schema={
        "type": "object",
        "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 64}},
        "additionalProperties": False,
    },
)


# why a gateway and not just all tools in the list? an agent reads the whole list before it does anything, and a
# long list eats its context and makes it pick worse. so the list has the basics, and for the rest it asks: which
# modules are there -> how does this one work -> what tools does it have -> call one.
def _gateway(name: str, description: str, properties: dict, required: list[str]) -> ToolSpec:
    """A gateway tool. It needs no scope of its own: the tools it lists or runs check theirs."""
    schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
    return ToolSpec(
        name=name, description=description, scope="", func=lambda *args, **kwargs: None, input_schema=schema
    )


TOOL_NAME = {"type": "string", "minLength": 1, "maxLength": 200}
DOMAIN_NAME = {"type": "string", "minLength": 1, "maxLength": 64}
GATEWAYS = {
    spec.name: spec
    for spec in [
        _gateway(
            "modules.list",
            "The org's modules that this token can use, with how many tools each has. "
            "Read a module's skill with modules.skill before the first call to its tools.",
            {},
            [],
        ),
        _gateway(
            "modules.skill",
            "How to use a module: what it is for, which tool to call when, and what to check first.",
            {"name": DOMAIN_NAME},
            ["name"],
        ),
        _gateway(
            "modules.tools",
            "The tools of one module, with their arguments. Run one with modules.call.",
            {"name": DOMAIN_NAME},
            ["name"],
        ),
        _gateway(
            "modules.call",
            "Run one module tool, as tool and its arguments. A confirm tool needs confirm=true in arguments.",
            {"tool": TOOL_NAME, "arguments": {"type": "object"}},
            ["tool"],
        ),
    ]
}
CALL_GATEWAYS = ("modules.call",)


def _org(db, caller: MachineCaller) -> Organization:
    org = db.query(Organization).filter_by(id=caller.organization_id, is_active=True).first()
    if org is None:
        raise ToolError("The token's organization is inactive or gone", 403)
    return org


def _usable(db, spec: ToolSpec, org: Organization, caller: MachineCaller, *, any_scope: bool = False) -> bool:
    """Whether the caller may call the tool. any_scope skips the scope check, for step-up."""
    if not any_scope and not caller.allows(spec.scope):
        return False
    if not tool_groups.reaches(org, spec.name):
        return False
    if spec.module is not None and not organizations.module_enabled(org, spec.module):
        return False
    return spec.available is None or spec.available(db, caller.organization_id)


def available(db, caller: MachineCaller, *, step_up: bool = False) -> list[ToolSpec]:
    """Tools this token may call: its scopes allow them, its org has their module on and their service connected.

    With step_up, also the module tools that need a scope the token does not have, so that an OAuth client
    can call one, get 403 insufficient_scope and ask the officer for the scope (see edges.py).
    """
    org = _org(db, caller)
    local = [spec for spec in TOOLS.values() if _usable(db, spec, org, caller, any_scope=step_up)]
    return sorted(local + _remote(db, org, caller), key=lambda spec: spec.name)


def listed(db, caller: MachineCaller, *, step_up: bool = False) -> list[ToolSpec]:
    """The tool list: the base and service tools, batch, guide, and the modules gateway when a module tool is behind it."""
    found = available(db, caller, step_up=step_up)
    if not found:
        return []
    top = [spec for spec in found if layers.layer(spec) != "module"]
    gates = list(GATEWAYS.values()) if len(top) < len(found) else []
    return sorted([*top, *gates, BATCH_SPEC, GUIDE_SPEC], key=lambda spec: spec.name)


def missing_scope(db, caller: MachineCaller, name: str) -> str | None:
    """The scope that a module tool needs and the caller does not have, or None.

    None also when the tool does not exist or its org cannot use it: those calls get 404 from call().
    """
    spec = TOOLS.get(name)
    if spec is None or caller.allows(spec.scope):
        return None
    org = db.query(Organization).filter_by(id=caller.organization_id, is_active=True).first()
    if org is None or not _usable(db, spec, org, caller, any_scope=True):
        return None
    return spec.scope


def _remote(db, org: Organization, caller: MachineCaller) -> list[ToolSpec]:
    """The tools of the org's connected MCP servers, when the integrations module is on."""
    if not organizations.module_enabled(org, "integrations"):
        return []
    return [
        spec for spec in remote.tools_for(db, caller.organization_id, caller) if tool_groups.reaches(org, spec.name)
    ]


# everything goes through here, mcp and /api/tools, single and batch. so there is one place where the checks are and
# one place that writes the audit log.
def call(db, caller: MachineCaller, name: str, arguments: dict | None, *, source: str) -> Any:
    """Run one tool. Raises ToolError. Every call, refused or not, is written to the audit log."""
    started = time.monotonic()
    status = 200
    pending = False
    try:
        org = _org(db, caller)
        # these three only pass things on, so they dont count against the calls per minute themselves. every call
        # inside a batch comes back through here and counts then.
        if name == BATCH:
            return _batch(db, caller, arguments, source)
        if name in GATEWAYS:
            return _gate(db, caller, GATEWAYS[name], arguments, source)
        if name == GUIDE:
            return _guide(arguments)
        limits.consume(db, caller.organization_id, CALLS_LIMIT)
        db.commit()
        spec = TOOLS.get(name)
        if spec is not None and not _usable(db, spec, org, caller):
            spec = None
        if (
            spec is None
            and name not in TOOLS
            and organizations.module_enabled(org, "integrations")
            and tool_groups.reaches(org, name)
        ):
            spec = remote.find(db, caller.organization_id, caller, name)
        if spec is None:
            # Same answer for unknown and not allowed, so a token cannot probe for tools
            raise ToolError(f"No tool named {name}", 404)
        args = dict(arguments or {})
        try:
            jsonschema.validate(args, spec.input_schema)
        except jsonschema.ValidationError as error:
            raise ToolError(f"Invalid arguments: {error.message}", 400) from error
        if name in TOOLS and "additionalProperties" not in spec.input_schema:
            # A module tool takes only the arguments its schema names
            unknown = sorted(set(args) - set(spec.input_schema.get("properties") or {}))
            if unknown:
                raise ToolError(f"Invalid arguments: unknown {', '.join(unknown)}", 400)
        # "is True" on purpose. an agent that sends "yes" or 1 didnt really confirm. and pop, because the tool
        # itself doesnt know about confirm.
        confirmed = args.pop("confirm", False) is True
        if spec.confirm and not confirmed:
            pending = True
            result = _preview(spec, args)
            if spec.preview is not None:
                result["preview"] = spec.preview(db, org, caller, **args)
            return result
        rate = rate_limit(spec.guard.rate)
        if rate is not None:
            limits.consume(db, caller.organization_id, rate)
            db.commit()
        result = spec.func(db, org, caller, **args)
        if not spec.read_only:
            # Drops the cached org reads of every process, as an HTTP write does
            publish("org")
        return result
    except ToolError as error:
        status = error.status
        db.rollback()
        raise
    except ServiceError as error:
        status = error.status
        db.rollback()
        raise ToolError(error.message, error.status) from error
    except Exception:
        status = 500
        db.rollback()
        logger.exception("tool failed name=%s", name)
        # the agent only sees "Tool failed". whatever really broke is in our log and not in some chat.
        raise ToolError("Tool failed", 500) from None
    finally:
        audit.record(
            f"tool {name}",
            source=source,
            org=None if status == 403 else _prefix(db, caller),
            actor_kind="machine",
            actor_id=caller.actor,
            status=status,
            details={"ms": round((time.monotonic() - started) * 1000)} | ({"confirm": "pending"} if pending else {}),
        )


# one bad call doesnt take down the others, you get a result for each. and because it uses call() again, a batch
# cant do anything that a single call couldnt.
def _batch(db, caller: MachineCaller, arguments: dict | None, source: str) -> dict:
    """Run each call of a batch with call() and collect the results. A failed call stops the rest only with stop_on_error."""
    args = dict(arguments or {})
    try:
        jsonschema.validate(args, BATCH_SPEC.input_schema)
    except jsonschema.ValidationError as error:
        raise ToolError(f"Invalid arguments: {error.message}", 400) from error
    results = []
    for item in args["calls"]:
        name = item["tool"]
        try:
            if name == BATCH:
                raise ToolError("A batch cannot hold a batch", 400)
            result = call(db, caller, name, item.get("arguments"), source=source)
            results.append({"tool": name, "ok": True, "result": result, "status": 200})
        except ToolError as error:
            results.append({"tool": name, "ok": False, "error": error.message, "status": error.status})
            if args.get("stop_on_error") is True:
                break
    return {"results": results}


def _guide(arguments: dict | None) -> dict:
    """The list of skills, or the text of the one that arguments name."""
    args = dict(arguments or {})
    try:
        jsonschema.validate(args, GUIDE_SPEC.input_schema)
    except jsonschema.ValidationError as error:
        raise ToolError(f"Invalid arguments: {error.message}", 400) from error
    name = args.get("name")
    if name is None:
        return {"skills": layers.guides(), "next": "Call guide with a name, such as platform-mcp."}
    text = layers.guide(name)
    if text is None:
        raise ToolError(f"No skill named {name}. guide with no name lists them", 404)
    return {"name": name, "skill": text}


def _gate(db, caller: MachineCaller, spec: ToolSpec, arguments: dict | None, source: str) -> Any:
    """Run the modules gateway: list the modules or a module's tools, give its skill, or run one module tool."""
    args = dict(arguments or {})
    try:
        jsonschema.validate(args, spec.input_schema)
    except jsonschema.ValidationError as error:
        raise ToolError(f"Invalid arguments: {error.message}", 400) from error
    action = spec.name.split(".", 1)[1]
    if action == "call":
        tool = args["tool"]
        if tool in GATEWAYS or tool in (BATCH, GUIDE):
            raise ToolError(f"{spec.name} cannot run {tool}", 400)
        target = TOOLS.get(tool)
        found = layers.layer(target) if target else ("service" if layers.domain(tool) in layers.SERVERS else "module")
        if found != "module":
            raise ToolError(f"{tool} is in the tool list. Call it by its name, not through {spec.name}", 400)
        return call(db, caller, tool, args.get("arguments"), source=source)
    # An OAuth client also sees the tools that need a scope it lacks, as in the tool list (step-up)
    groups = layers.grouped(available(db, caller, step_up=caller.kind == OAUTH_KIND), "module")
    name = args.get("name")
    if name is None:
        return {"modules": [_summary(key, specs) for key, specs in groups.items()]}
    specs = groups.get(name)
    if specs is None:
        raise ToolError(f"No module named {name}", 404)
    if action == "skill":
        text = layers.skill(name, specs)
        if text is None:
            raise ToolError(f"The {name} module has no skill. modules.tools lists its tools", 404)
        return {"name": name, "skill": text}
    return {"name": name, "tools": [describe(s) | {"description": described(s, caller)} for s in specs]}


def _summary(name: str, specs: list[ToolSpec]) -> dict:
    info = manifest.info(layers.owner(name, specs))
    return {
        "name": name,
        "tools": len(specs),
        "description": info.description if info else "",
        "skill": layers.skill(name, specs) is not None,
    }


def _preview(spec: ToolSpec, args: dict) -> dict:
    """The answer to a confirm tool called without confirm=true. Nothing has changed."""
    return {
        "confirm_required": True,
        "tool": spec.name,
        "arguments": args,
        "message": f"Nothing changed. To run {spec.name}, call it again with the same arguments and confirm=true.",
    }


def _prefix(db, caller: MachineCaller) -> str | None:
    org = db.query(Organization).filter_by(id=caller.organization_id).first()
    return str(org.prefix) if org else None


def described(spec: ToolSpec, caller: MachineCaller) -> str:
    """The description, with a note when the caller lacks the scope and can ask for it (step-up)."""
    if not spec.scope or caller.allows(spec.scope):
        return spec.description
    return (
        f"{spec.description} Needs the {spec.scope} scope, which this connection does not have: "
        "a call asks an officer to approve it."
    )


def describe(spec: ToolSpec) -> dict:
    return {
        "name": spec.name,
        "description": spec.description,
        "scope": spec.scope,
        "read_only": spec.read_only,
        "confirm": spec.confirm,
        "rate": spec.guard.rate,
        "group": spec.group,
        "input_schema": spec.input_schema,
    }
