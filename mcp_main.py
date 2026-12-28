"""Run the MCP server (streamable HTTP on /mcp, port MCP_PORT or 8001).

Clients authenticate with a machine token: Authorization: Bearer plat_..., or get one with OAuth.
"""

# mcp = the way ai agents call our tools. its the same code and the same database as the api, just another door with
# another protocol, so it gets its own process.

import os
import socket
import struct
from pathlib import Path

import uvicorn

from core.config import config
from core.log import get_logger, init_sentry
from modules.dashboard import errors as error_alerts
from modules.manifest import load_jobs, load_tools
from modules.mcp.server import build_app

logger = get_logger(__name__)


# linux writes its routing table in /proc/net/route, in hex and backwards (little endian). so "0110A8C0"-like
# numbers turn into an ip with struct + inet_ntoa.
def default_gateway(route_file: str = "/proc/net/route") -> str | None:
    """The IPv4 address of the default gateway, or None. In a container, the gateway is the host."""
    try:
        lines = Path(route_file).read_text().splitlines()[1:]
    except OSError:
        return None
    for line in lines:
        fields = line.split()
        # Destination 00000000 is the default route; flag 0x2 marks a gateway
        if len(fields) > 3 and fields[1] == "00000000" and int(fields[3], 16) & 0x2:
            return socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
    return None


# we sit behind a proxy, so every request looks like it comes from the proxy. the real ip is in the X-Forwarded-For
# header. but anyone can write that header! so only believe it when the request really came from our proxy. rate
# limits per ip depend on this.
def forwarded_allow_ips(route_file: str = "/proc/net/route") -> str:
    """The addresses whose X-Forwarded-For uvicorn uses for the client IP.

    FORWARDED_ALLOW_IPS wins, but "*" raises ValueError. Else this computer and the default gateway: the reverse proxy on the host
    reaches the container from the gateway address, and no other client can send from it. Never "*":
    uvicorn then takes the first X-Forwarded-For address, which the client sets.
    """
    configured = os.environ.get("FORWARDED_ALLOW_IPS", "")
    if configured:
        if "*" in [part.strip() for part in configured.split(",")]:
            raise ValueError(
                "FORWARDED_ALLOW_IPS must not be *: a client could then set its own IP. Name the proxy's address"
            )
        return configured
    gateway = default_gateway(route_file)
    return ",".join(["127.0.0.1", "::1", *([gateway] if gateway else [])])


def main() -> None:
    init_sentry(config.SENTRY, "mcp")
    error_alerts.setup("mcp")
    load_tools()
    # On the inline queue a job runs in the process that queues it, such as events.deliver after a tool call
    load_jobs()
    port = int(os.environ.get("MCP_PORT", "8001"))
    proxies = forwarded_allow_ips()
    logger.info("Starting MCP server on port %s; X-Forwarded-For trusted from %s", port, proxies)
    uvicorn.run(
        build_app(),
        host="0.0.0.0",  # nosec B104 - the container binds all interfaces; compose publishes on 127.0.0.1
        port=port,
        log_level="info",
        forwarded_allow_ips=proxies,
    )


if __name__ == "__main__":
    main()
