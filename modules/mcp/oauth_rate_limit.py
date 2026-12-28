"""The limit of requests of each client IP on the OAuth routes of the MCP server, as ASGI middleware."""

# why here and not in core/limits like everything else? those count per org. here nobody has signed in yet, so all
# we know is an ip.

import threading
import time

from modules.mcp.asgi import send_json

# Requests of one client IP in a window, by the path under the public URL: (count, seconds)
RATE_LIMITS: dict[str, tuple[int, int]] = {
    "/register": (10, 3600),
    "/authorize": (30, 60),
    "/oauth": (30, 60),
    "/token": (60, 60),
    "/revoke": (30, 60),
}


class RateLimit:
    """ASGI middleware: at most RATE_LIMITS requests of one client IP in a window. Counts in this process.

    The client IP is the address that uvicorn gives. Behind a reverse proxy, set FORWARDED_ALLOW_IPS to
    the proxy's address, so that uvicorn uses X-Forwarded-For.
    """

    MAX_KEYS = 50000

    def __init__(self, app, prefix: str):
        self.app = app
        self.prefix = prefix.rstrip("/")
        # One table per rule, so a flood on one route does not fill the table of another
        self.counts: dict[str, dict[str, tuple[int, int]]] = {rule: {} for rule in RATE_LIMITS}
        self.pruned: dict[str, float] = {}
        self.lock = threading.Lock()

    def _find_rule(self, path: str) -> str | None:
        if not path.startswith(self.prefix + "/"):
            return None
        rest = path[len(self.prefix) :]
        for rule in RATE_LIMITS:
            if rest == rule or rest.startswith(rule + "/"):
                return rule
        return None

    # time is cut into windows. now // 60 gives the same number for a whole minute, so "same number" = "same
    # window". no timers, no reset job, an old number just doesnt match anymore.
    def allow(self, rule: str, ip: str, now: float | None = None) -> int:
        """0 when the request may go on, else the seconds until the window ends."""
        limit, seconds = RATE_LIMITS[rule]
        now = time.time() if now is None else now
        window = int(now // seconds)
        wait = max(1, int((window + 1) * seconds - now))
        with self.lock:
            if not self._has_room(rule, ip, window, now):
                return wait
            seen_window, seen = self.counts[rule].get(ip, (window, 0))
            used = seen if seen_window == window else 0
            if used >= limit:
                return wait
            self.counts[rule][ip] = (window, used + 1)
        return 0

    # somebody with a lot of ips could make this table grow forever. so it has a max.
    def _has_room(self, rule: str, ip: str, window: int, now: float) -> bool:
        """Whether the table of the rule can count this IP. A full table drops the counts of old windows first."""
        table = self.counts[rule]
        if ip in table or len(table) < self.MAX_KEYS:
            return True
        # Prune at most once a second; while the table stays full, a new IP waits for the next window
        if now - self.pruned.get(rule, 0.0) >= 1:
            table = {key: value for key, value in table.items() if value[0] == window}
            self.counts[rule] = table
            self.pruned[rule] = now
        return len(table) < self.MAX_KEYS

    async def __call__(self, scope, receive, send):
        rule = self._find_rule(scope.get("path", "")) if scope["type"] == "http" else None
        if rule is None:
            await self.app(scope, receive, send)
            return
        client = scope.get("client") or ("unknown", 0)
        wait = self.allow(rule, str(client[0]))
        if not wait:
            await self.app(scope, receive, send)
            return
        body = {"error": "too_many_requests", "error_description": "Too many requests. Try again later"}
        await send_json(send, 429, body, [(b"retry-after", str(wait).encode())])
