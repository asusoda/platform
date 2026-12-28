"""Cached JSON responses for org-scoped reads, with an ETag, and the hook that drops them after a write.

A cached response is kept under the key ("org", prefix, ...) in core/cache.py. The access check of the
route runs before the cache is read, so the cache only answers callers that the route lets through.
Each response has Cache-Control: private, no-cache: the browser keeps it, asks again each time, and gets
304 with no body when the ETag still matches.
"""

# two layers and they save different things:
# our cache -> we dont run the query again
# etag      -> we dont send the body again. the browser says "i have version abc", we say 304 "still abc", empty
# answer

import hashlib
from collections.abc import Callable, Hashable
from typing import Any

from flask import Flask, Response, g, jsonify, request

from core.cache import cache, publish
from core.log import get_logger

logger = get_logger(__name__)

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def org_key(org_prefix: str, *parts: Hashable) -> tuple[Hashable, ...]:
    """The cache key of an org-scoped read."""
    return ("org", org_prefix, *parts)


def _encode(payload: Any) -> tuple[bytes, str]:
    """The JSON body as jsonify writes it, and its ETag."""
    body = jsonify(payload).get_data()
    return body, hashlib.sha256(body).hexdigest()[:32]


def conditional_json(body: bytes, etag: str) -> Response:
    """A 200 JSON response with an ETag, or 304 when If-None-Match has the same ETag."""
    response = Response(body, mimetype="application/json")
    response.set_etag(etag)
    response.headers["Cache-Control"] = "private, no-cache"
    response.vary.add("Authorization")
    response.vary.add("Cookie")
    response.make_conditional(request)
    return response


def cached_json(key: tuple[Hashable, ...], ttl: float, build: Callable[[], Any]) -> Response:
    """The JSON response of build(), kept for ttl seconds under key. Concurrent misses run build() once."""
    body, etag = cache.get_or_compute(key, ttl, lambda: _encode(build()))
    return conditional_json(body, etag)


# the safe default is: any write drops the cache of every org. a bit wasteful but never wrong. a route that knows it
# only touches one org can say so here.
def write_touches_only_org(org_prefix: str) -> None:
    """Mark this request's write as one that changes only org-scoped rows of org_prefix, such as its point entries.

    After it succeeds, only that org's cached reads are dropped. Without the mark, a write drops every org's.
    Call it only from a write that changes no row shared by several orgs, such as a user's name or email.
    """
    g.cache_scope = org_prefix


def register_cache_invalidation(app: Flask) -> None:
    """Drop cached org reads, here and in the other processes, after a successful API write.

    Every org's reads are dropped, unless the view called write_touches_only_org: then only that org's.
    """

    @app.after_request
    def _invalidate(response):
        if request.method in WRITE_METHODS and response.status_code < 400 and request.path.startswith("/api/"):
            scope = g.cache_scope if "cache_scope" in g else None
            dropped = publish("org", scope) if scope else publish("org")
            if dropped:
                logger.debug("cache invalidated entries=%s path=%s", dropped, request.path)
        return response
