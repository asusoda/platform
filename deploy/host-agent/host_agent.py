"""Write a snapshot of the server's services to a JSON file that the API reads.

The agent runs on the host as root, because only root sees every container and process. It only reads: podman
ps and stats, the proxy hosts of Nginx Proxy Manager, the listening ports and the cgroups of host processes. It
writes one file, data/host.json in the Platform checkout, which the containers see as /app/data/host.json.

    python3 host_agent.py --root /var/www/soda-internal-api --port 8080

A service is a container, or a host process that listens on a port that a proxy host forwards to or that --port
names. Each service has the domains whose proxy host forwards to one of its ports. Standard library only.
"""

# the api lives in a container, so it cant see what else runs on the machine. this small thing runs outside, looks
# around, and writes what it sees into a json file the api can read. one direction only: nothing the api does can
# reach back into this program.

import argparse
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess  # nosec B404 - runs podman and ss with fixed arguments
import tempfile
import time
from pathlib import Path

VERSION = 1
NPM_DATABASE = "/var/www/nginx-proxy-manager/data/database.sqlite"
UNITS = {"k": 10**3, "m": 10**6, "g": 10**9, "t": 10**12}
# A temporary file older than this is left from a run that was killed
STALE_SECONDS = 600
# The container id in the cgroup of a podman container's process
LIBPOD_ID = re.compile(r"libpod-([0-9a-f]{64})")

logger = logging.getLogger("host_agent")


def _run(*args: str) -> str:
    """The output of a command, or an empty string when it fails."""
    path = shutil.which(args[0])
    if path is None:
        return ""
    try:
        result = subprocess.run(  # nosec B603 - fixed arguments, no shell
            [path, *args[1:]], capture_output=True, text=True, timeout=20, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout


def size(text: str) -> int | None:
    """Bytes from a podman size such as 9.421MB or 512kB (powers of 1000)."""
    found = re.fullmatch(r"\s*([\d.]+)\s*([kKmMgGtT]?)i?B\s*", text or "")
    if not found:
        return None
    return int(float(found.group(1)) * UNITS.get(found.group(2).lower(), 1))


def percent(text: str) -> float | None:
    try:
        return round(float((text or "").rstrip("%")), 2)
    except ValueError:
        return None


def memory_total() -> int | None:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    return None


def proxy_hosts(path: str) -> dict[int, list[str]]:
    """The domains of each forwarded port, from the proxy hosts of Nginx Proxy Manager. Opened read-only."""
    if not os.path.exists(path):
        return {}
    by_port: dict[int, list[str]] = {}
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT domain_names, forward_port FROM proxy_host WHERE enabled = 1 AND is_deleted = 0"
        )
        for names, port in rows:
            by_port.setdefault(int(port), []).extend(json.loads(names or "[]"))
    except sqlite3.Error:
        return {}
    finally:
        connection.close()
    return by_port


def containers(root: str, total: int | None, domains: dict[int, list[str]]) -> list[dict]:
    """Every container that podman knows, running or stopped. total is the memory of the server."""
    stats = {entry["name"]: entry for entry in _podman_json("stats", "--no-stream")}
    rows = []
    for container in _podman_json("ps", "-a"):
        name = container["Names"][0]
        labels = container.get("Labels") or {}
        usage = stats.get(name, {})
        # "85.4MB / 512MB"
        used, _, limit = usage.get("mem_usage", "").partition("/")
        ports = sorted({int(port["host_port"]) for port in container.get("Ports") or [] if port.get("host_port")})
        rows.append(
            {
                "id": container.get("Id"),
                "name": name,
                "kind": "container",
                "state": container.get("State"),
                "status": container.get("Status"),
                "image": container.get("Image"),
                "project": labels.get("com.docker.compose.project"),
                "platform": _is_platform(labels, root),
                # The org of a container that Platform starts for an app
                "org": labels.get("platform.org"),
                "memory_used": size(used),
                "memory_limit": _memory_cap(size(limit), total),
                "cpu_percent": percent(usage.get("cpu_percent", "")),
                "ports": ports,
                "domains": _domains_of(ports, domains),
            }
        )
    return rows


def _podman_json(*args: str) -> list[dict]:
    return json.loads(_run("podman", *args, "--format", "json") or "[]")


def _is_platform(labels: dict, root: str) -> bool:
    """Platform's own compose containers, and the shared apps that the runner starts for the deployment."""
    return labels.get("com.docker.compose.project.working_dir") == root or labels.get("platform.shared") == "1"


def _memory_cap(limit: int | None, total: int | None) -> int | None:
    # podman shows the host's memory when the container has no cap
    if limit and total and limit < total * 0.98:
        return limit
    return None


def _domains_of(ports: list[int], domains: dict[int, list[str]]) -> list[str]:
    found = set()
    for port in ports:
        found.update(domains.get(port, []))
    return sorted(found)


def _cgroup(pid: str) -> str:
    """The cgroup of a process, such as /system.slice/wayfinder.service."""
    try:
        return Path(f"/proc/{pid}/cgroup").read_text().strip().split("::")[-1]
    except OSError:
        return ""


def _cgroup_number(cgroup: str, name: str) -> int | None:
    try:
        raw = Path("/sys/fs/cgroup", cgroup.lstrip("/"), name).read_text().strip()
    except OSError:
        return None
    return int(raw) if raw.isdigit() else None


# the containers were easy, podman lists them. but some services run straight on the host with no container. how do
# we find those? go from the port: who listens on it -> pid -> cgroup -> systemd unit. and the unit name is the
# service name.
def processes(ports: set[int], container_rows: list[dict], domains: dict[int, list[str]]) -> list[dict]:
    """Host processes that listen on one of the ports, grouped by systemd unit. A port of a container on the host
    network goes on that container."""
    known_ports = {port for row in container_rows for port in row["ports"]}
    container_by_id = {row["id"]: row for row in container_rows if row.get("id")}
    process_by_name: dict[str, dict] = {}
    for port, pid in _listeners():
        if port not in ports or port in known_ports:
            continue
        cgroup = _cgroup(pid)
        container_id = LIBPOD_ID.search(cgroup)
        row = container_by_id.get(container_id.group(1)) if container_id else None
        if row is None:
            process = _process(pid, cgroup)
            row = process_by_name.setdefault(process["name"], process)
        _add_port(row, port, domains)
    return list(process_by_name.values())


def _listeners() -> list[tuple[int, str]]:
    """The (port, pid) of each listening TCP socket whose process ss can name."""
    found = []
    for line in _run("ss", "-ltnpH").splitlines():
        # LISTEN 0 511 127.0.0.1:3002 0.0.0.0:* users:(("node",pid=812,fd=20))
        parts = line.split()
        if len(parts) < 6:
            continue
        port = parts[3].rsplit(":", 1)[-1]
        pid = re.search(r"pid=(\d+)", parts[-1])
        if port.isdigit() and pid:
            found.append((int(port), pid.group(1)))
    return found


def _process(pid: str, cgroup: str) -> dict:
    """A host process with no ports yet. Its name is its systemd unit, or its pid when it is in none."""
    unit = cgroup.rsplit("/", 1)[-1].removesuffix(".service") if cgroup.endswith(".service") else None
    return {
        "name": unit or f"pid {pid}",
        "kind": "process",
        "state": "running",
        "status": f"systemd {unit}.service" if unit else "not in a systemd unit",
        "image": None,
        "project": None,
        "platform": False,
        "org": None,
        "memory_used": _cgroup_number(cgroup, "memory.current") if unit else None,
        "memory_limit": _cgroup_number(cgroup, "memory.max") if unit else None,
        "cpu_percent": None,
        "ports": [],
        "domains": [],
    }


def _add_port(row: dict, port: int, domains: dict[int, list[str]]) -> None:
    row["ports"] = sorted({*row["ports"], port})
    row["domains"] = sorted({*row["domains"], *domains.get(port, [])})


def snapshot(root: str, extra_ports: list[int], npm_database: str) -> dict:
    domains = proxy_hosts(npm_database)
    services = containers(root, memory_total(), domains)
    services += processes({*domains, *extra_ports}, services, domains)
    for service in services:
        service.pop("id", None)
    return {"version": VERSION, "generated_at": int(time.time()), "services": services}


# write to a temp file and then rename. a rename is all or nothing, so the api sees the old file or the new one,
# never half of it.
def write(path: Path, data: dict) -> None:
    """Write the file in one step, so the API never reads half a file.

    Containers can write to the directory. The temporary file is new, with a random name, and the rename replaces a
    symlink at path, so the agent never writes through a link that a container made. A directory at path is left
    alone: the write is skipped and logged.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir() and not path.is_symlink():
        logger.error("%s is a directory; snapshot not written", path)
        return
    descriptor, name = tempfile.mkstemp(prefix=".host-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w") as file:
            os.fchmod(file.fileno(), 0o644)
            file.write(json.dumps(data))
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def remove_stale(folder: Path, now: float | None = None) -> None:
    """Delete the .host-*.json files in folder that are older than STALE_SECONDS. Never follows a symlink."""
    oldest = (time.time() if now is None else now) - STALE_SECONDS
    for path in folder.glob(".host-*.json"):
        try:
            if path.lstat().st_mtime < oldest:
                path.unlink()
        except OSError as error:
            logger.warning("could not remove %s: %s", path, error)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Write a snapshot of the server's services for the API.")
    parser.add_argument("--root", default="/var/www/soda-internal-api", help="the Platform checkout")
    parser.add_argument("--port", type=int, action="append", default=[], help="a host port to list, again for more")
    parser.add_argument("--npm-database", default=NPM_DATABASE)
    parser.add_argument("--interval", type=int, default=30, help="seconds between snapshots; 0 writes one and stops")
    args = parser.parse_args()
    path = Path(args.root, "data", "host.json")
    if path.parent.is_dir():
        remove_stale(path.parent)
    while True:
        write(path, snapshot(args.root, args.port, args.npm_database))
        if args.interval <= 0:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
