"""The real Platform API app for the load test, with Discord replaced by a stand-in.

    gunicorn --workers 1 --threads 8 benchmarks.load.app:app        # the production server settings

Officer checks normally ask Discord's REST API (cached for 60 s). The stand-in answers that BENCH_OFFICER_ID is
an officer of every bench org (guilds 7000<i>) and nobody else is. BENCH_NO_RESPONSE_CACHE=1 turns off the
response cache of cached_json (core/http/cached.py) only, to measure what that cache buys.

GET /__bench/misses returns how many cached_json responses were built (cache misses) since the start.
BENCH_INVALIDATE=none is a diagnostic only: writes then drop no cached reads, so reads can be stale. It shows the
throughput the cache would allow if writes cost it nothing.
"""

# we want to measure our code, not discords servers. so everything is real except discord, which gets replaced by a
# tiny fake that answers right away.

import os
import threading

import main
from core.http import cached

OFFICER = os.environ.get("BENCH_OFFICER_ID", "990000000000000001")
MAX_ORGS = 10


class BenchDirectory:
    """Discord's answers: BENCH_OFFICER_ID is an officer of every bench org, and nobody else is."""

    def is_ready(self):
        return True

    def officer_guilds(self, user_id, org_roles):
        if str(user_id) != OFFICER:
            return []
        return [int(f"7000{org_number}") for org_number in range(MAX_ORGS)]

    def check_user_officer_status(self, user_id, guild_id, role_id):
        return str(user_id) == OFFICER


class NoCache:
    """The response cache with nothing in it, ever."""

    def get_or_compute(self, key, ttl, compute):
        return compute()


setattr(main.app, "discord_directory", BenchDirectory())  # noqa: B010 - a stand-in, as the tests use
if os.environ.get("BENCH_NO_RESPONSE_CACHE") == "1":
    setattr(cached, "cache", NoCache())  # noqa: B010
if os.environ.get("BENCH_INVALIDATE") == "none":
    setattr(cached, "publish", lambda *prefix: 0)  # noqa: B010

_misses = 0
_misses_lock = threading.Lock()
_encode = cached._encode


def _counted_encode(payload):
    global _misses
    with _misses_lock:
        _misses += 1
    return _encode(payload)


setattr(cached, "_encode", _counted_encode)  # noqa: B010


@main.app.get("/__bench/misses")
def bench_misses():
    return {"misses": _misses}


app = main.app
