"""The This server runner: starts, stops and removes the app containers of orgs on this server for Platform.

It runs on the host as root, because podman runs the server's containers as root. The API reaches it over a
Unix socket in the Platform data folder. The runner is the security boundary: it checks each request against
/etc/platform-runner.json, so the API cannot run a container that the policy does not allow.

    python3 platform_runner.py --config /etc/platform-runner.json

Each app is one container named app-<org>--<app>, on a network of its org (app-<org>), with a memory and
CPU cap. No org prefix, app name or group holds two dashes in a row, so a name belongs to one org and one app. The
labels platform.org and platform.app name the owner, and the runner acts on a container only when they match the
request. A container from an earlier runner, named app-<org>-<app>, moves to the new name at its next deploy. A
shared app, which the deployment owns and every org uses, is shared-<app> on shared-apps, with the
policy's "shared" section in place of an org's. A port is published only on the bind addresses of the policy (localhost and the podman gateway, where
Nginx Proxy Manager reaches it), never on a public address. A volume is a folder under data_root, or a host
path that the policy allows for that org. Every container runs with no-new-privileges, except the apps that an
org's no_new_privileges_off lists: databases whose images drop privileges with gosu. The parts of one app share a
group network (app-<org>--<group>), where each answers to its
alias. The policy's host_control list names the other containers and systemd units that the superadmin may start,
stop, restart and read the logs of. The policy's commands map names to fixed command lines that the superadmin may
run; a request names a command and sends no arguments. The policy's shell, off unless enabled is true, runs any
command line as its unprivileged user, never root. Standard library only. See docs/operations.md, "This server runner".
"""

# this is the only piece with root, so its the one that has to be paranoid. the api talks to the whole internet. if
# someone ever breaks into it, all they get is this socket, and behind it a program that checks every request
# against a file the api cant write.

import argparse
import fnmatch
import json
import os
import pwd
import re
import shutil
import socket
import socketserver
import subprocess  # nosec B404 - runs podman with fixed arguments
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
# An app name or a group: no two dashes in a row, which separate the parts of container and network names
APP = re.compile(r"^(?!.*--)[a-z0-9][a-z0-9-]{0,62}$")
# An org prefix (modules/organizations PREFIX_PATTERN), with no two dashes in a row
ORG = re.compile(r"^(?!.*--)[a-z0-9_-]{2,20}$")
IMAGE = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,250}(:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}|@sha256:[a-f0-9]{64})$")
ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
CONTAINER_PATH = re.compile(r"^/[A-Za-z0-9_./-]{0,250}$")
# A container or systemd unit that the policy lets the superadmin control
HOST_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
CONTROL_ACTIONS = ("start", "stop", "restart")
LABEL = "platform.managed"
MAX_LOG_LINES = 1000
MAX_LOG_CHARACTERS = 200_000
MAX_BODY = 200_000
MAX_ENV_VALUE = 20_000
MAX_ARGUMENTS = 32
MAX_ARGUMENT = 500
MIN_MEMORY_MB = 16
MIN_CPUS = 0.05
PIDS_LIMIT = "512"
PULL_TIMEOUT_SECONDS = 900
HEALTH_TIMEOUT_SECONDS = 5
MAX_COMMAND_OUTPUT = 20_000
COMMAND_TIMEOUT_SECONDS = 600
MAX_SHELL_COMMAND = 4000
SHELL_TIMEOUT_SECONDS = 120
SHELL_PATH = "/usr/local/bin:/usr/bin:/bin"
# The container that keeps podman's default bridge and its 10.88.0.1 address up
BRIDGE = "platform-bridge"
# Held while a run request counts memory and ports and replaces a container
_lock = threading.Lock()


class Refused(Exception):
    """A request the policy does not allow, or a podman failure. status is the HTTP status to answer."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def main() -> None:
    parser = argparse.ArgumentParser(description="Run org app containers on this server for Platform.")
    parser.add_argument("--config", default="/etc/platform-runner.json")
    serve(load_policy(parser.parse_args().config))


# podman


def _require_program(name: str) -> str:
    """The path of a program, or Refused when the server does not have it."""
    path = shutil.which(name)
    if path is None:
        raise Refused(f"{name} is not installed on this server", 500)
    return path


def podman(*args: str, check: bool = True, timeout: int = 300) -> str:
    path = _require_program("podman")
    result = subprocess.run(  # nosec B603 - fixed command, arguments checked against the policy
        [path, *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    if check and result.returncode != 0:
        raise Refused(f"podman {args[0]} failed: {result.stderr.strip()[:500]}", 502)
    return result.stdout


def exists(*args: str) -> bool:
    """Whether a podman exists check (image exists, network exists) answers yes."""
    path = _require_program("podman")
    result = subprocess.run([path, *args], capture_output=True, timeout=60, check=False)  # nosec B603 - fixed command
    return result.returncode == 0


def _inspect(name: str) -> dict | None:
    out = podman("container", "inspect", name, check=False)
    try:
        found = json.loads(out or "[]")
    except ValueError:
        return None
    return found[0] if found else None


def managed() -> list[dict]:
    """Every container the runner made, as podman inspect shows it."""
    return _list_containers(f"label={LABEL}=1")


def _network_members(network: str) -> list[dict]:
    """The containers on a network, running or stopped, as podman inspect shows them."""
    return _list_containers(f"network={network}")


def _list_containers(podman_filter: str) -> list[dict]:
    found = []
    for name in podman("ps", "-a", "--filter", podman_filter, "--format", "{{.Names}}").split():
        info = _inspect(name)
        # it can be gone again between the list and the inspect
        if info:
            found.append(info)
    return found


def _output(*args: str) -> str:
    """stdout and stderr of a read-only command, such as podman logs, which writes the container's stderr to its
    own."""
    path = _require_program(args[0])
    result = subprocess.run(  # nosec B603 - fixed command, checked names
        [path, *args[1:]], capture_output=True, text=True, timeout=30, check=False
    )
    return (result.stdout + result.stderr)[-MAX_LOG_CHARACTERS:]


# The policy


def load_policy(path: str) -> dict:
    return load_policy_dict(json.loads(Path(path).read_text()))


def load_policy_dict(policy: dict) -> dict:
    """The policy with a default for each key it leaves out."""
    policy.setdefault("data_root", "/var/lib/platform-apps")
    policy.setdefault("bind_ips", ["127.0.0.1"])
    policy.setdefault("registries", ["ghcr.io/"])
    policy.setdefault("memory_mb_total", 1536)
    policy.setdefault("memory_mb_max", 1024)
    policy.setdefault("cpus_max", 1.0)
    policy.setdefault("port_range", [20000, 20999])
    policy.setdefault("orgs", {})
    policy.setdefault("host_control", {"containers": [], "units": []})
    policy.setdefault("commands", {})
    policy.setdefault("shell", {"enabled": False})
    # A container on podman's default network keeps the bridge, and so the 10.88.0.1 bind address, in place
    policy.setdefault("bridge_image", "docker.io/library/nginx:alpine")
    return policy


def _section(policy: dict, org: str | None) -> dict:
    """The policy entry of an org, or the shared section for a shared app."""
    return (policy.get("shared") if org is None else policy["orgs"].get(org)) or {}


# realpath first, then compare. /data/../etc looks like its inside /data, and a symlink can point anywhere. so
# follow it to where it really ends and check that.
def _is_allowed_host_path(policy: dict, org: str | None, path: str) -> bool:
    real = os.path.realpath(path)
    for allowed in _section(policy, org).get("host_paths") or []:
        base = os.path.realpath(allowed)
        if real == base or real.startswith(base.rstrip("/") + "/"):
            return True
    return False


# Names and owners of containers and networks


def container_name(org: str | None, app: str) -> str:
    """app-<org>--<app>, or shared-<app> for a shared app (org None)."""
    return f"shared-{app}" if org is None else f"app-{org}--{app}"


def legacy_name(org: str | None, app: str) -> str | None:
    """The name an earlier runner gave the app's container, app-<org>-<app>. Another org's app can have this name
    too. None for a shared app, whose name did not change."""
    return None if org is None else f"app-{org}-{app}"


def network_name(org: str | None, group: str | None) -> str:
    """The network of an org (app-<org>) or of a group of its apps (app-<org>--<group>). Shared apps use
    shared-apps."""
    base = "shared-apps" if org is None else f"app-{org}"
    return base + (f"--{group}" if group else "")


def legacy_network(org: str | None, group: str | None) -> str:
    """The network name of an earlier runner. Another org's network can have this name too."""
    return f"platform-{org or 'shared'}" + (f"-{group}" if group else "")


def _owner_label(org: str | None) -> str:
    return "platform.shared=1" if org is None else f"platform.org={org}"


def _labels(info: dict) -> dict:
    return (info.get("Config") or {}).get("Labels") or {}


def _owner(labels: dict) -> str | None:
    """The org that a managed container belongs to: its prefix, "" for a shared app, None for no owner."""
    if labels.get(LABEL) != "1":
        return None
    if labels.get("platform.shared") == "1":
        return ""
    return labels.get("platform.org") or None


# never trust the name alone, "app-soda-hack-api" can be read two ways. the labels say who it belongs to.
def owns(info: dict, org: str | None, app: str) -> bool:
    """Whether the container's labels name this org (or the shared apps, org None) and this app."""
    labels = _labels(info)
    return _owner(labels) == (org or "") and labels.get("platform.app") == app


def _in_group(info: dict, org: str | None, group: str | None) -> bool:
    """Whether the container's labels name this org (or the shared apps) and this group (None for no group)."""
    labels = _labels(info)
    return _owner(labels) == (org or "") and labels.get("platform.group") == group


def find(org: str | None, app: str) -> dict | None:
    """The app's container: the current name first, then the legacy name. A container whose labels name another org
    or app does not count."""
    for name in (container_name(org, app), legacy_name(org, app)):
        info = _inspect(name) if name else None
        if info is not None and owns(info, org, app):
            return info
    return None


# Containers as the API sees them


def _networks(info: dict) -> dict[str, dict]:
    """The networks of a container by name, each with the container's address on it."""
    return (info.get("NetworkSettings") or {}).get("Networks") or {}


def _memory_mb(info: dict) -> int:
    return int((info.get("HostConfig") or {}).get("Memory") or 0) // (1024 * 1024)


def _published(info: dict) -> list[tuple[int, int]]:
    """The (container port, host port) pairs of a container."""
    pairs = set()
    # podman gives {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "20001"}, ...]}, one entry for each address
    for key, bindings in ((info.get("HostConfig") or {}).get("PortBindings") or {}).items():
        container_port = int(key.split("/")[0])
        for binding in bindings or []:
            if binding.get("HostPort"):
                pairs.add((container_port, int(binding["HostPort"])))
    return sorted(pairs)


def describe(info: dict) -> dict:
    """The container as the API sees it: state, image, cap and ports."""
    labels = _labels(info)
    state = info.get("State") or {}
    ports = _published(info)
    return {
        "id": info["Name"].lstrip("/"),
        "org": labels.get("platform.org"),
        "shared": labels.get("platform.shared") == "1",
        "app": labels.get("platform.app"),
        "image": (info.get("Config") or {}).get("Image"),
        "state": str(state.get("Status") or "unknown"),
        "started_at": state.get("StartedAt"),
        "group": labels.get("platform.group"),
        "memory_mb": _memory_mb(info),
        "cpus": round(int((info.get("HostConfig") or {}).get("NanoCpus") or 0) / 1e9, 2),
        "ports": [{"container": container, "host": host} for container, host in ports],
    }


# The checks of a run request


# one function for each part of the request. each one gives back the clean value or refuses, and what comes out of
# here is the only thing that ever gets near a podman command.
def validate_request(policy: dict, org: str | None, app: str, body: dict) -> dict:
    """The run request after the policy checks, with each volume's host path. org None is a shared app. Raises
    Refused."""
    if (org is not None and not ORG.match(org)) or not APP.match(app):
        raise Refused("org is an org prefix, and app is lowercase letters, digits and single dashes")
    # Postgres and Redis drop to their own user with gosu, which no-new-privileges stops on this kernel
    may_change_user = app in (_section(policy, org).get("no_new_privileges_off") or [])
    return {
        "image": _validate_image(policy, body.get("image")),
        "no_new_privileges": not may_change_user,
        "env": _validate_env(body.get("env") or {}),
        "memory_mb": _validate_memory(policy, org, app, body.get("memory_mb")),
        "cpus": _validate_cpus(policy, body.get("cpus", 0.5)),
        "ports": [_validate_port(policy, org, port) for port in body.get("ports") or []],
        "volumes": [_validate_volume(policy, org, app, volume) for volume in body.get("volumes") or []],
        "command": _validate_command(body.get("command") or []),
        "workdir": _validate_workdir(body.get("workdir")),
        "group": _validate_name(body.get("group"), APP, "group is lowercase letters, digits and single dashes"),
        "alias": _validate_name(body.get("alias"), NAME, "alias is lowercase letters, digits and dashes"),
    }


def _validate_image(policy: dict, image: object) -> str:
    if not isinstance(image, str) or not IMAGE.match(image):
        raise Refused("image must be a name with a tag or a sha256 digest")
    if not image.startswith(tuple(policy["registries"])):
        raise Refused(f"image must come from one of: {', '.join(policy['registries'])}")
    return image


def _validate_env(env: object) -> dict[str, str]:
    refused = Refused("env must map variable names to text")
    if not isinstance(env, dict):
        raise refused
    for name, value in env.items():
        if not isinstance(name, str) or not ENV_KEY.match(name):
            raise refused
        if not isinstance(value, str) or len(value) > MAX_ENV_VALUE:
            raise refused
    return env


def _validate_memory(policy: dict, org: str | None, app: str, memory: object) -> int:
    # isinstance(True, int) is true in python, so the bool has to be sorted out by hand.
    if (
        not isinstance(memory, int)
        or isinstance(memory, bool)
        or not MIN_MEMORY_MB <= memory <= policy["memory_mb_max"]
    ):
        raise Refused(f"memory_mb must be a whole number from {MIN_MEMORY_MB} to {policy['memory_mb_max']}")
    _ensure_memory_left(policy, org, app, memory)
    return memory


def _validate_cpus(policy: dict, cpus: object) -> float:
    if not isinstance(cpus, (int, float)) or isinstance(cpus, bool) or not MIN_CPUS <= cpus <= policy["cpus_max"]:
        raise Refused(f"cpus must be from {MIN_CPUS} to {policy['cpus_max']}")
    return float(cpus)


def _validate_port(policy: dict, org: str | None, port: object) -> dict:
    """The container port, the host port that publishes it (None for no publishing), and whether that is public."""
    if not isinstance(port, dict) or not isinstance(port.get("container"), int):
        raise Refused("each port needs a container port number")
    host = port.get("host")
    if host is not None and not _may_publish(policy, org, host):
        low, high = policy["port_range"]
        raise Refused(f"host port {host} is not allowed for {org}: use {low} to {high}")
    if not 1 <= port["container"] <= 65535:
        raise Refused("a container port is from 1 to 65535")
    public = host is not None and host in (_section(policy, org).get("public_ports") or [])
    return {"container": port["container"], "host": host, "public": public}


def _may_publish(policy: dict, org: str | None, host: object) -> bool:
    """Whether the org may use this host port: one of its own ports, or one in the policy's range."""
    if not isinstance(host, int):
        return False
    low, high = policy["port_range"]
    return low <= host <= high or host in (_section(policy, org).get("host_ports") or [])


def _validate_volume(policy: dict, org: str | None, app: str, volume: object) -> dict:
    """The host path, the path in the container, and whether the container may only read it."""
    if not isinstance(volume, dict) or not isinstance(volume.get("path"), str):
        raise Refused("each volume needs a path in the container")
    if not _is_container_path(volume["path"]):
        raise Refused("a volume path must be an absolute path in the container")
    host = _volume_host_path(policy, org, app, volume)
    return {"host": host, "path": volume["path"], "read_only": bool(volume.get("read_only"))}


def _volume_host_path(policy: dict, org: str | None, app: str, volume: dict) -> str:
    """The folder of a named volume under data_root, or a host path that the policy allows for the org."""
    if volume.get("name"):
        if not NAME.match(str(volume["name"])):
            raise Refused("a volume name is lowercase letters, digits and dashes")
        # .shared cannot be an org prefix, which has no dots
        return str(Path(policy["data_root"], org or ".shared", app, str(volume["name"])))
    if volume.get("host"):
        host = str(volume["host"])
        if not _is_allowed_host_path(policy, org, host):
            raise Refused(f"the host path {host} is not allowed for {org}", 403)
        return host
    raise Refused("a volume needs a name or an allowed host path")


def _validate_command(command: object) -> list[str]:
    refused = Refused(f"command must be a list of up to {MAX_ARGUMENTS} arguments")
    if not isinstance(command, list) or len(command) > MAX_ARGUMENTS:
        raise refused
    for argument in command:
        if not isinstance(argument, str) or len(argument) > MAX_ARGUMENT:
            raise refused
    return command


def _validate_workdir(workdir: object) -> str | None:
    if workdir is None:
        return None
    if not isinstance(workdir, str) or not _is_container_path(workdir):
        raise Refused("workdir must be an absolute path in the container")
    return workdir


def _validate_name(name: object, pattern: re.Pattern, message: str) -> str | None:
    if name is None:
        return None
    if not isinstance(name, str) or not pattern.match(name):
        raise Refused(message)
    return name


def _is_container_path(path: str) -> bool:
    return bool(CONTAINER_PATH.match(path)) and ".." not in path


def _ensure_memory_left(policy: dict, org: str | None, app: str, memory: int) -> None:
    """Raise Refused when the app would put the server over memory_mb_total. The app's own container does not count."""
    others = sum(_memory_mb(info) for info in managed() if not owns(info, org, app))
    if others + memory > policy["memory_mb_total"]:
        raise Refused(
            f"This server has {policy['memory_mb_total'] - others} MB left for apps; the app asks for {memory} MB",
            409,
        )


# a stopped container counts too. it wants its port back the moment it starts again.
def _ensure_ports_free(org: str | None, ports: list[dict]) -> None:
    """Raise Refused when a container of another org, running or stopped, publishes one of the host ports."""
    wanted = {port["host"] for port in ports if port["host"] is not None}
    for info in managed():
        if _owner(_labels(info)) == (org or ""):
            continue
        taken = wanted & {host for _, host in _published(info)}
        if taken:
            raise Refused(f"host port {min(taken)} is in use by an app of another org", 409)


# Run an app container


def ensure_bridge(policy: dict) -> None:
    """Keep one small container on podman's default network. Without one, podman removes the podman0 bridge and its
    address 10.88.0.1, which the policy's bind_ips and Nginx Proxy Manager use."""
    if "10.88.0.1" not in policy["bind_ips"]:
        return
    if exists("container", "exists", BRIDGE):
        podman("start", BRIDGE, check=False)
        return
    options = ["-d", "--name", BRIDGE, "--network", "podman", "--restart", "always", "--memory", "16m"]
    podman("run", *options, "--entrypoint", "sleep", policy["bridge_image"], "infinity")


def _ensure_network(network: str, org: str | None, group: str | None) -> None:
    if exists("network", "exists", network):
        return
    labels = ["--label", f"{LABEL}=1", "--label", _owner_label(org)]
    if group:
        labels += ["--label", f"platform.group={group}"]
    podman("network", "create", *labels, network)


# the network got a new name in a later version of the runner. if we just switched, the api part would be on the new
# network and its database still on the old one, and they cant see each other. so stay on both until every part has
# moved, then drop the old one.
def _join_legacy_network(org: str | None, group: str | None, network: str, name: str, alias: str | None) -> None:
    """Move the group from the network of an earlier runner to network. The runner changes the legacy network only
    when every container on it has the labels of this org and group. While a part is not on network yet, the new
    container joins the legacy network too. When every part is on network, the legacy network is removed."""
    old = legacy_network(org, group)
    if not exists("network", "exists", old):
        return
    members = [member for member in _network_members(old) if member["Name"].lstrip("/") != name]
    if not all(_in_group(member, org, group) for member in members):
        return
    if not all(network in _networks(member) for member in members):
        alias_option = ["--alias", alias] if alias else []
        podman("network", "connect", *alias_option, old, name, check=False)
        return
    for member in members:
        podman("network", "disconnect", old, str(member["Id"]), check=False)
    podman("network", "rm", old, check=False)


def run(policy: dict, org: str | None, app: str, body: dict) -> dict:
    """Pull the image, then replace the app's container with one from the request. Returns the new container.

    A container of the app under its legacy name is removed before the new one starts, as --replace does."""
    request = validate_request(policy, org, app, body)
    name = container_name(org, app)
    ensure_bridge(policy)
    # The apps of one group (the parts of one app) share a network, where each part answers to its alias
    network = network_name(org, request["group"])
    # check, then create. if two deploys do that at the same time, both see enough free memory and both start. so
    # one at a time from here.
    with _lock:
        # validate_request() does not hold _lock, so count the cap again before the container is created
        _ensure_memory_left(policy, org, app, request["memory_mb"])
        _ensure_ports_free(org, request["ports"])
        _ensure_name_free(name, org, app)
        legacy = _find_legacy_container(org, app)
        if not exists("image", "exists", request["image"]):
            podman("pull", "--quiet", request["image"], timeout=PULL_TIMEOUT_SECONDS)
        _ensure_network(network, org, request["group"])
        _create_volume_folders(policy, request["volumes"])
        if legacy is not None:
            # The old container holds the host ports and volumes of the app
            podman("rm", "--force", str(legacy["Id"]))
        options = _run_options(policy, org, app, network, request)
        podman("run", *options, request["image"], *request["command"])
        _join_legacy_network(org, request["group"], network, name, request["alias"])
        info = _inspect(name)
    if info is None:
        raise Refused("the container did not start", 502)
    return describe(info)


def _ensure_name_free(name: str, org: str | None, app: str) -> None:
    current = _inspect(name)
    if current is not None and not owns(current, org, app):
        raise Refused(f"The container {name} is not this app's. The server operator must remove it", 409)


def _find_legacy_container(org: str | None, app: str) -> dict | None:
    """The app's container under the name of an earlier runner. Another org's container of that name is None."""
    name = legacy_name(org, app)
    info = _inspect(name) if name else None
    if info is None or not owns(info, org, app):
        return None
    return info


def _create_volume_folders(policy: dict, volumes: list[dict]) -> None:
    """Make the folder of each named volume. A host path of the policy must exist already."""
    data_root = policy["data_root"].rstrip("/") + "/"
    for volume in volumes:
        if volume["host"].startswith(data_root):
            Path(volume["host"]).mkdir(parents=True, exist_ok=True, mode=0o750)


def _run_options(policy: dict, org: str | None, app: str, network: str, request: dict) -> list[str]:
    """The options of podman run for a checked request: name, network, caps, labels, env, ports and volumes."""
    options = ["-d", "--replace", "--name", container_name(org, app), "--network", network, "--restart", "always"]
    options += ["--memory", f"{request['memory_mb']}m", "--cpus", str(request["cpus"]), "--pids-limit", PIDS_LIMIT]
    options += ["--label", f"{LABEL}=1", "--label", _owner_label(org), "--label", f"platform.app={app}"]
    if request["no_new_privileges"]:
        options += ["--security-opt", "no-new-privileges"]
    if request["group"]:
        options += ["--label", f"platform.group={request['group']}"]
    if request["alias"]:
        options += ["--label", f"platform.alias={request['alias']}", "--network-alias", request["alias"]]
    if request["workdir"]:
        options += ["--workdir", request["workdir"]]
    for key, value in sorted(request["env"].items()):
        options += ["--env", f"{key}={value}"]
    for port in request["ports"]:
        if port["host"] is not None:
            options += _publish_options(policy, port)
    for volume in request["volumes"]:
        access = "ro" if volume["read_only"] else "rw"
        options += ["--volume", f"{volume['host']}:{volume['path']}:{access}"]
    return options


def _publish_options(policy: dict, port: dict) -> list[str]:
    # A public port binds every address, as a service that clients reach by the server's IP needs
    addresses = ["0.0.0.0"] if port["public"] else policy["bind_ips"]  # nosec B104 - only the policy's public_ports
    options = []
    for address in addresses:
        options += ["--publish", f"{address}:{port['host']}:{port['container']}"]
    return options


# Logs and host control


def _parse_lines(query: dict) -> str:
    """The number of log lines that the request asks for, as an argument for podman or journalctl."""
    lines = int((query.get("lines") or ["200"])[0])
    return str(max(1, min(lines, MAX_LOG_LINES)))


def app_logs(info: dict, query: dict) -> dict:
    """The last lines of the container's logs. podman takes its own id, so no name from a request reaches it."""
    return {"logs": _output("podman", "logs", "--tail", _parse_lines(query), str(info["Id"]))}


def _may_control(policy: dict, kind: str, name: str) -> bool:
    """Whether the policy lets the superadmin control this container (names may use * patterns) or unit."""
    patterns = (policy.get("host_control") or {}).get(kind) or []
    return bool(HOST_NAME.match(name)) and any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


# small trick: we never put the text from the request on the command line, not even after checking it. we find the
# same name in the policy and use THAT string.
def _find_unit(policy: dict, name: str) -> str | None:
    """The unit as the policy writes it. Units are exact names, so the command line takes the policy's text."""
    for unit in (policy.get("host_control") or {}).get("units") or []:
        if unit == name:
            return unit
    return None


def host_control(policy: dict, kind: str, name: str, action: str, query: dict) -> dict:
    """Start, stop, restart or read the logs of a container or systemd unit that the policy lists."""
    if kind == "containers" and _may_control(policy, kind, name):
        return _control_container(name, action, query)
    unit = _find_unit(policy, name) if kind == "units" else None
    if unit is None:
        raise Refused(f"{name} is not in the host_control list of the policy", 403)
    return _control_unit(unit, action, query)


def _control_container(name: str, action: str, query: dict) -> dict:
    info = _inspect(name)
    if info is None:
        raise Refused(f"No container named {name}", 404)
    if _labels(info).get(LABEL) == "1":
        raise Refused("This is an app container. Control it through its app", 409)
    container = str(info["Id"])
    if action == "logs":
        return {"logs": _output("podman", "logs", "--tail", _parse_lines(query), container)}
    podman(action, container)
    state = (_inspect(container) or {}).get("State") or {}
    return {"name": name, "state": str(state.get("Status"))}


def _control_unit(name: str, action: str, query: dict) -> dict:
    unit = f"{name}.service"
    if action == "logs":
        return {"logs": _output("journalctl", "-u", unit, "-n", _parse_lines(query), "--no-pager", "-o", "short-iso")}
    path = _require_program("systemctl")
    subprocess.run([path, action, unit], capture_output=True, timeout=60, check=False)  # nosec B603 - checked name
    state = _output("systemctl", "is-active", unit).strip()
    return {"name": name, "state": state}


# Policy commands and the shell


def _get_command(policy: dict, name: str) -> dict:
    """The policy's command of this name: argv (a list of strings), optional cwd, timeout and description."""
    entry = (policy.get("commands") or {}).get(name) if HOST_NAME.match(name) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("argv"), list) or not entry["argv"]:
        raise Refused(f"{name} is not in the commands of the policy", 403)
    if not all(isinstance(argument, str) for argument in entry["argv"]):
        raise Refused(f"The argv of {name} must be a list of strings", 500)
    return entry


def list_commands(policy: dict) -> dict:
    """The name and description of each command of the policy."""
    rows = []
    for name, entry in sorted((policy.get("commands") or {}).items()):
        if isinstance(entry, dict):
            rows.append({"name": name, "description": str(entry.get("description") or "")})
    return {"commands": rows}


# the caller sends a name and thats all. what really runs is written in the policy file on the server.
def run_command(policy: dict, name: str) -> dict:
    """Run one command of the policy with its fixed argv. Nothing from the request reaches the command line."""
    entry = _get_command(policy, name)
    program, *arguments = entry["argv"]
    path = _require_program(program)
    timeout = min(int(entry.get("timeout") or COMMAND_TIMEOUT_SECONDS), COMMAND_TIMEOUT_SECONDS)
    cwd = entry.get("cwd") if isinstance(entry.get("cwd"), str) else None
    started = time.monotonic()
    try:
        result = subprocess.run(  # nosec B603 - argv comes from the policy file, not the request
            [path, *arguments], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False
        )
        output = (result.stdout or "") + (result.stderr or "")
        exit_code = result.returncode
    except subprocess.TimeoutExpired as error:
        raw = error.output or b""
        output = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
        exit_code = None
    return {"name": name, **_command_result(started, exit_code, output)}


def _command_result(started: float, exit_code: int | None, output: str) -> dict:
    """What a command answers. exit_code None is a command that a timeout stopped."""
    return {
        "exit_code": exit_code,
        "timed_out": exit_code is None,
        "seconds": round(time.monotonic() - started, 1),
        "output": output[-MAX_COMMAND_OUTPUT:],
        "truncated": len(output) > MAX_COMMAND_OUTPUT,
    }


# if you give people a shell, at least dont give them root. the policy names a normal user, and if somebody writes
# root in there, we refuse to start it.
def shell_user(policy: dict) -> pwd.struct_passwd:
    """The account the shell runs as. Refused when the shell is off, the user is missing, or the user is root."""
    shell = policy.get("shell") or {}
    if shell.get("enabled") is not True:
        raise Refused("The shell is off in the policy of this server", 403)
    name = shell.get("user")
    if not isinstance(name, str) or not name:
        raise Refused("The shell of the policy names no user", 500)
    try:
        account = pwd.getpwnam(name)
    except KeyError as error:
        raise Refused(f"The shell user {name} does not exist on this server", 500) from error
    if account.pw_uid == 0 or account.pw_gid == 0:
        raise Refused("The shell user must not be root", 500)
    return account


# the command can start other programs, and killing only bash would leave those running forever. so it gets its own
# session, and on a timeout we kill the whole group.
def run_shell(policy: dict, body: dict) -> dict:
    """Run one command line with bash as the policy's shell user, in a new session that a timeout kills whole."""
    account = shell_user(policy)
    command = body.get("command")
    if not isinstance(command, str) or not command.strip() or len(command) > MAX_SHELL_COMMAND or "\0" in command:
        raise Refused(f"command must be text of 1 to {MAX_SHELL_COMMAND} characters")
    shell = policy.get("shell") or {}
    timeout = min(int(shell.get("timeout") or SHELL_TIMEOUT_SECONDS), COMMAND_TIMEOUT_SECONDS)
    cwd = shell.get("cwd") if isinstance(shell.get("cwd"), str) else account.pw_dir
    env = {"PATH": SHELL_PATH, "HOME": account.pw_dir, "USER": account.pw_name, "LANG": "C.UTF-8"}
    actor = str(body.get("actor") or "unknown")[:128]
    sys.stderr.write(f"runner: shell by {actor} as {account.pw_name}: {command[:500]!r}\n")
    started = time.monotonic()
    process = subprocess.Popen(  # nosec B603 - the superadmin's command, as the policy's unprivileged user
        ["/bin/bash", "--noprofile", "--norc", "-c", command],
        user=account.pw_uid,
        group=account.pw_gid,
        extra_groups=[],
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        raw, _ = process.communicate(timeout=timeout)
        exit_code = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, 9)
        raw, _ = process.communicate()
        exit_code = None
    output = (raw or b"").decode(errors="replace")
    return {"user": account.pw_name, **_command_result(started, exit_code, output)}


# Health


def health(org: str | None, app: str, port: int, path: str | None) -> dict:
    """GET path on the container's port, from the host: on 127.0.0.1 when the port is published, else on the
    container's own address. With path None, only check that the port accepts a connection."""
    info = find(org, app)
    if info is None:
        return {"ok": False, "error": "No container"}
    if path is not None and not CONTAINER_PATH.match(path):
        return {"ok": False, "error": "The path is not valid"}
    error = "The container has no address"
    for host, host_port in _addresses(info, port):
        try:
            if path is None:
                return _probe_tcp(host, host_port)
            return _probe_http(f"http://{host}:{host_port}{path}")
        except (OSError, ValueError) as failure:
            # no answer on this address. there can be a second one, so try that before we say its down.
            error = type(failure).__name__
    return {"ok": False, "error": error}


def _addresses(info: dict, port: int) -> list[tuple[str, int]]:
    """Where the host reaches the container's port: the published port on 127.0.0.1, then its own address."""
    addresses = []
    for container_port, host_port in _published(info):
        if container_port == port:
            addresses.append(("127.0.0.1", host_port))
            break
    for network in _networks(info).values():
        if network.get("IPAddress"):
            addresses.append((network["IPAddress"], port))
            break
    return addresses


def _probe_tcp(host: str, port: int) -> dict:
    with socket.create_connection((host, port), timeout=HEALTH_TIMEOUT_SECONDS):
        return {"ok": True}


def _probe_http(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=HEALTH_TIMEOUT_SECONDS) as response:  # nosec B310 - http to a container
            return {"ok": response.status < 400, "status": response.status}
    except urllib.error.HTTPError as error:
        return {"ok": False, "status": error.code}


# The socket server


def _parse_app_path(parts: list[str]) -> tuple[str | None, str, str | None]:
    """The org, app and action of /apps/<org>/<app>[/<action>], or of /shared/<app>[/<action>] with org None."""
    if len(parts) >= 3 and parts[0] == "apps" and "--" in parts[1]:
        raise Refused("An org prefix with two dashes in a row cannot have apps on this server")
    if len(parts) >= 2 and parts[0] == "shared" and APP.match(parts[1]):
        return None, parts[1], parts[2] if len(parts) > 2 else None
    if len(parts) >= 3 and parts[0] == "apps" and ORG.match(parts[1]) and APP.match(parts[2]):
        return parts[1], parts[2], parts[3] if len(parts) > 3 else None
    raise Refused("Not found", 404)


class Handler(BaseHTTPRequestHandler):
    policy: dict = {}

    def log_message(self, format, *args):
        sys.stderr.write("runner: " + (format % args) + "\n")

    def _answer(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise Refused("The request is too large", 413)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw)
        except ValueError as error:
            raise Refused("The body must be JSON") from error
        if not isinstance(body, dict):
            raise Refused("The body must be a JSON object")
        return body

    def _route(self, method: str) -> None:
        """Answer the request: 200 with the result, or the status of a Refused."""
        url = urlparse(self.path)
        parts = [part for part in url.path.split("/") if part]
        query = parse_qs(url.query)
        try:
            result = self._result(method, parts, query)
        except Refused as error:
            return self._answer(error.status, {"error": error.message})
        except (ValueError, subprocess.SubprocessError) as error:
            return self._answer(400, {"error": f"Bad request: {type(error).__name__}"})
        return self._answer(200, result)

    def _result(self, method: str, parts: list[str], query: dict) -> dict:
        """Run the request. The first part of the path is health, apps, host or shared."""
        if method == "GET" and parts == ["health"]:
            used = sum(_memory_mb(info) for info in managed())
            return {"ok": True, "memory_mb_total": self.policy["memory_mb_total"], "memory_mb_used": used}
        if method == "GET" and parts == ["apps"]:
            return {"apps": [describe(info) for info in managed()]}
        if parts[:1] == ["host"]:
            return self._host_result(method, parts[1:], query)
        org, app, action = _parse_app_path(parts)
        return self._app_result(method, org, app, action, query)

    def _host_result(self, method: str, parts: list[str], query: dict) -> dict:
        """/host/commands, /host/commands/<name>, /host/shell and /host/<kind>/<name>/<action>."""
        if method == "GET" and parts == ["commands"]:
            return list_commands(self.policy)
        if method == "POST" and len(parts) == 2 and parts[0] == "commands":
            return run_command(self.policy, parts[1])
        if method == "POST" and parts == ["shell"]:
            return run_shell(self.policy, self._body())
        if len(parts) == 3:
            kind, name, action = parts
            if (method == "GET" and action == "logs") or (method == "POST" and action in CONTROL_ACTIONS):
                return host_control(self.policy, kind, name, action, query)
        raise Refused("Not found", 404)

    def _app_result(self, method: str, org: str | None, app: str, action: str | None, query: dict) -> dict:
        """One app container: run it (PUT), read it, its health and its logs, control it, or delete it."""
        if method == "PUT" and action is None:
            return run(self.policy, org, app, self._body())
        if method == "GET" and action == "health":
            port = int((query.get("port") or ["0"])[0])
            path = None if query.get("tcp") else (query.get("path") or ["/"])[0]
            return health(org, app, port, path)

        # Only a container whose labels name this org and app
        info = find(org, app)
        if info is None:
            raise Refused("No app container", 404)
        container = str(info["Id"])
        if method == "GET" and action is None:
            return describe(info)
        if method == "GET" and action == "logs":
            return app_logs(info, query)
        if method == "POST" and action in CONTROL_ACTIONS:
            podman(action, container)
            return describe(_inspect(container) or info)
        if method == "DELETE" and action is None:
            podman("rm", "--force", container)
            return {"deleted": describe(info)["id"]}
        raise Refused("Not found", 404)

    def do_GET(self):
        self._route("GET")

    def do_PUT(self):
        self._route("PUT")

    def do_POST(self):
        self._route("POST")

    def do_DELETE(self):
        self._route("DELETE")


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve(policy: dict) -> None:
    path = policy.get("socket", "/var/www/soda-internal-api/data/runner.sock")
    if os.path.exists(path):
        os.unlink(path)
    Handler.policy = policy
    ensure_bridge(policy)
    server = bind(path, int(policy.get("socket_gid", 0)))
    server.serve_forever()


def bind(path: str, gid: int) -> Server:
    """The server on a new socket at path, mode 0660 and group gid. Never follows a symlink planted at path.

    The umask makes the socket 0660 when bind creates it, so no chmod runs on the path. lchown changes the
    path itself, not a link target.
    """
    # why not create the socket and then chmod it? because in between the two, for a tiny moment, anyone could
    # connect. with the umask its born with the right permissions.
    previous_umask = os.umask(0o117)
    try:
        server = Server(path, Handler)
    finally:
        os.umask(previous_umask)
    if os.geteuid() == 0:
        os.lchown(path, 0, gid)
    return server


if __name__ == "__main__":
    main()
