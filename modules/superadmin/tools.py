"""Server tools for the superadmins of the deployment.

A call runs only when the token was made by a superadmin (SYS_ADMIN), whatever its scopes. Containers and units
are those the host agent sees; control, logs and commands go through the This server runner, whose policy lists
what may be touched. server.run runs only a command the policy names. server.shell runs any command line, but only
when the policy turns the shell on, and only as the policy's unprivileged user. Each shell call goes to the audit log
with its command line.
"""

from contextlib import contextmanager

from core import audit
from core.errors import ServiceError
from core.hosting import HostingError
from core.hosting import server as runner
from core.tools import ToolError, object_schema, tool
from modules.auth import scopes

from . import server_services as services
from . import service

scopes.declare("server:read", "Read the server's health, services and logs (superadmins only)")
scopes.declare(
    "server:manage", "Start, stop and restart server services and run the runner's named commands (superadmins only)"
)

NAME = {"type": "string", "minLength": 1, "maxLength": services.MAX_SERVICE_NAME}


def _require_superadmin(caller) -> None:
    if not service.is_superadmin(caller.created_by):
        raise ToolError("Only a token made by a superadmin can use the server tools", 403)


@contextmanager
def _tool_errors():
    """An error of the service or of the runner becomes a ToolError with the same message and status."""
    try:
        yield
    except ServiceError as error:
        raise ToolError(error.message, error.status) from error
    except HostingError as error:
        raise ToolError(error.message, error.status or 502) from error


@tool(
    "server.status",
    description="The server's CPU, memory, disk, database size and job queue.",
    scope="server:read",
)
def server_status(db, org, caller):
    _require_superadmin(caller)
    return service.server(db, None)


@tool(
    "server.services",
    description="Each container and host process the host agent sees: state, image, ports, domains and owner.",
    scope="server:read",
)
def server_services(db, org, caller):
    _require_superadmin(caller)
    return services.list_services(db)


@tool(
    "server.logs",
    description="The last lines of a service's output. name is a service from server.services.",
    scope="server:read",
    input_schema=object_schema(
        {"name": NAME, "lines": {"type": "integer", "minimum": 1, "maximum": 1000}}, required=["name"]
    ),
)
def server_logs(db, org, caller, name: str, lines: int = 200):
    _require_superadmin(caller)
    with _tool_errors():
        return services.read_logs(name, lines)


@tool(
    "server.control",
    description="Start, stop or restart a service that the runner's policy lists.",
    scope="server:manage",
    input_schema=object_schema(
        {"name": NAME, "action": {"type": "string", "enum": list(services.SERVICE_ACTIONS)}},
        required=["name", "action"],
    ),
)
def server_control(db, org, caller, name: str, action: str):
    _require_superadmin(caller)
    with _tool_errors():
        return services.control(name, action, caller.actor)


@tool(
    "server.commands",
    description="The named commands that server.run can run, from the runner's policy.",
    scope="server:read",
)
def server_commands(db, org, caller):
    _require_superadmin(caller)
    with _tool_errors():
        return {"commands": runner.host_commands()}


@tool(
    "server.run",
    description="Run one named command from server.commands, such as health or deploy. Takes no arguments.",
    scope="server:manage",
    input_schema=object_schema(
        {"name": {"type": "string", "pattern": r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"}}, required=["name"]
    ),
)
def server_run(db, org, caller, name: str):
    _require_superadmin(caller)
    with _tool_errors():
        return runner.host_command(name)


@tool(
    "server.shell",
    description="Run a command line with bash on the server, as the unprivileged user of the runner's policy, not "
    "root. Off unless the policy turns the shell on. Returns the exit code and the last output.",
    scope="server:manage",
    input_schema=object_schema(
        {"command": {"type": "string", "minLength": 1, "maxLength": runner.MAX_SHELL_COMMAND}}, required=["command"]
    ),
)
def server_shell(db, org, caller, command: str):
    _require_superadmin(caller)
    with _tool_errors():
        result = runner.host_shell(command, caller.actor)
    audit.record(
        "server.shell",
        source="mcp",
        actor_kind="machine",
        actor_id=caller.actor,
        status=200,
        details={"command": command[:500], "exit_code": result.get("exit_code"), "user": result.get("user")},
    )
    return result
