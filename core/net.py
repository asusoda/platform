"""Checks that a URL names a public host, so a URL from a user cannot make the server reach its own network.

get(), post() and request() connect only to an address that passed the check. A second DNS answer cannot move
the connection to a private address. An IPv6 address that holds an IPv4 address (IPv4-mapped, 6to4, NAT64) must
pass the check by its IPv4 part too.

Each call uses a new session, so no cookie from one call goes with the next. The connection pools are shared.
Proxies from the environment are not used (a proxy would resolve the host again), but REQUESTS_CA_BUNDLE and
CURL_CA_BUNDLE are.
"""

# ssrf, and its a sneaky one. someone gives us a url to crawl, and the url is http://169.254.169.254/ or
# http://localhost:8000/. WE fetch it, from inside our own network, where all the doors are open. so before
# connecting: is this address really on the public internet?
#
# but there is a trick on top (dns rebinding). we check the name -> public, ok. then requests looks up the name
# AGAIN -> now it says 127.0.0.1. so checking the name is not enough, we have to connect to exactly the address we
# checked. thats why there is so much urllib3 plumbing below, just to get into that one step.

import ipaddress
import os
import socket
from typing import TYPE_CHECKING, Any, ClassVar, cast
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NameResolutionError, NewConnectionError
from urllib3.poolmanager import PoolManager
from urllib3.util.connection import _TYPE_SOCKET_OPTIONS, create_connection

if TYPE_CHECKING:
    from urllib3._base_connection import BaseHTTPConnection, BaseHTTPSConnection


class NotPublic(ValueError):
    """The URL is not http(s), or its host resolves to a non-public address."""


class NoHost(ValueError):
    """The host of the URL does not resolve."""


NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _is_public(address: str) -> bool:
    """Whether the address is global, and also its embedded IPv4 address when it has one."""
    ip = ipaddress.ip_address(address)
    if not ip.is_global:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        # an ipv6 address can carry an ipv4 one inside, ::ffff:127.0.0.1 is just localhost in a costume. so look
        # inside and check that one too.
        embedded = ip.ipv4_mapped or ip.sixtofour
        if embedded is None and ip in NAT64:
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None and not embedded.is_global:
            return False
    return True


def public_addresses(host: str, port: int) -> list[str]:
    """The addresses of host, after a check that each one is public. Raises NoHost or NotPublic.

    Connect to one of these, not to the host name: a second lookup can give another address.
    """
    try:
        infos = socket.getaddrinfo(host, port)
    except socket.gaierror as error:
        raise NoHost(f"{host} does not resolve") from error
    addresses = [str(info[4][0]).split("%")[0] for info in infos]
    for address in addresses:
        if not _is_public(address):
            raise NotPublic(f"{host} resolves to a non-public address")
    if not addresses:
        raise NoHost(f"{host} does not resolve")
    return addresses


def check_public(url: str) -> None:
    """Raise NotPublic unless url is http(s) on a host that resolves only to public addresses."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NotPublic(f"Only http and https URLs are allowed: {url}")
    public_addresses(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))


# the lookup and the connect happen here together, so there is no gap in between.
def _connect_public(connection: HTTPConnection) -> socket.socket:
    """A socket to the first public address of the connection's host that accepts. TLS still uses the host name."""
    host, port = connection.host, connection.port
    try:
        addresses = public_addresses(host, port)
    except NoHost as error:
        raise NameResolutionError(host, connection, socket.gaierror(str(error))) from error
    last_error: OSError | None = None
    for address in dict.fromkeys(addresses):
        try:
            return create_connection(
                (address, port),
                connection.timeout,
                source_address=connection.source_address,
                socket_options=connection.socket_options,
            )
        except OSError as error:
            last_error = error
    if isinstance(last_error, TimeoutError):
        raise ConnectTimeoutError(
            connection, f"Connection to {host} timed out. (connect timeout={connection.timeout})"
        ) from last_error
    raise NewConnectionError(connection, f"Failed to establish a new connection: {last_error}")


class _PublicHTTPConnection(HTTPConnection):
    def _new_conn(self) -> socket.socket:
        return _connect_public(self)


class _PublicHTTPSConnection(HTTPSConnection):
    def _new_conn(self) -> socket.socket:
        return _connect_public(self)


class _PublicHTTPPool(HTTPConnectionPool):
    # urllib3 types default_socket_options as Final on HTTPConnection but writable on BaseHTTPConnection.
    ConnectionCls = cast("type[BaseHTTPConnection]", _PublicHTTPConnection)

    default_socket_options: ClassVar[_TYPE_SOCKET_OPTIONS] = []


class _PublicHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = cast("type[BaseHTTPSConnection]", _PublicHTTPSConnection)

    default_socket_options: ClassVar[_TYPE_SOCKET_OPTIONS] = []


class _PublicPoolManager(PoolManager):
    """A pool manager whose pools open connections with _connect_public."""

    pool_classes_by_scheme: dict[str, type[HTTPConnectionPool]]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.pool_classes_by_scheme = {"http": _PublicHTTPPool, "https": _PublicHTTPSPool}


class _PublicAdapter(HTTPAdapter):
    """An adapter whose connections check the host's addresses and connect to one that passed."""

    def init_poolmanager(self, connections: int, maxsize: int, block: bool = False, **pool_kwargs: Any) -> None:
        super().init_poolmanager(connections, maxsize, block, **pool_kwargs)
        self.poolmanager = _PublicPoolManager(num_pools=connections, maxsize=maxsize, block=block, **pool_kwargs)


_HTTP = _PublicAdapter()
_HTTPS = _PublicAdapter()


def _session() -> requests.Session:
    """A new session with no cookies that reaches public addresses only, through the shared pools."""
    session = requests.Session()
    # with a proxy from the environment, the PROXY would look up the name, and our check would mean nothing.
    session.trust_env = False
    session.verify = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE") or True
    session.mount("http://", _HTTP)
    session.mount("https://", _HTTPS)
    return session


def request(method: str, url: str, **kwargs: Any) -> requests.Response:
    """requests.request to a public address only. Raises NotPublic or a requests.RequestException."""
    return _session().request(method, url, **kwargs)


def get(url: str, **kwargs: Any) -> requests.Response:
    """requests.get to a public address only. Raises NotPublic or a requests.RequestException."""
    return request("GET", url, **kwargs)


def post(url: str, **kwargs: Any) -> requests.Response:
    """requests.post to a public address only. Raises NotPublic or a requests.RequestException."""
    return request("POST", url, **kwargs)
