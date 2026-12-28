"""Shared sub-modules and the live queries of knowledge content. No Flask here.

A shared sub-module, such as knowledge.asu or feeds.jobs, holds content made once for every org. An org turns it on
with its switch (modules/organizations/service.py set_modules), which also writes the subscription row in
core/submodules.py. The pages of a knowledge sub-module are its own sources (knowledge_sources.submodule_id, no
org), under keys that start with <content>/. The deployment crawls and embeds them once, with its own embedder,
Firecrawl and chunk settings, while one or more orgs subscribe. A subscribed org's search reads them. A live query
fetches one page or API with parameters, answers the caller, and then indexes what it read as a source of the org.
"""

# every ASU club wants the same dining hours and the same course pages. if we crawl them per org, thats the same
# page 20 times and 20 times the embedding bill. so crawl it once, and an org just subscribes.

import hashlib
from collections.abc import Callable
from functools import partial
from typing import Any

from sqlalchemy import func

from core import submodules
from core.jobs import defer
from core.log import get_logger
from core.submodules import SharedContent, Submodule, SubmoduleSubscription, row_for, subscribed_keys
from core.time import iso, utcnow
from modules.auth import scopes
from modules.knowledge import crawl, fetch
from modules.knowledge.content import catalog, queries, signins
from modules.knowledge.content.search import query_scope, settings
from modules.knowledge.content.types import Content, QueryError, QuerySource
from modules.knowledge.embedder import Embedder
from modules.knowledge.models import KnowledgeSource, KnowledgeVersion
from modules.knowledge.service import KnowledgeError, can_publish, new_source
from modules.organizations import service as organizations
from modules.organizations.models import Organization

logger = get_logger("knowledge.shared")

scopes.declare("submodules:read", "List the shared sub-modules and which ones the org has on")
scopes.declare("submodules:manage", "Turn the org's shared sub-modules on or off")

# Names from before the sub-modules, which clients still send: careers held both feeds sub-modules
OLD_NAMES = {"careers": ("feeds.jobs", "feeds.hackathons")}
MAX_PARAM_CHARS = 500
MAX_FAILING_SHOWN = 50


def resolve(name: object) -> list[Submodule]:
    """The shared sub-modules a name stands for: a key such as knowledge.asu, a short name such as asu, or careers."""
    found = [submodule for submodule in submodules.shared() if name in (submodule.key, submodule.name)]
    if not found and isinstance(name, str):
        old = [submodules.get(key) for key in OLD_NAMES.get(name, ())]
        found = [submodule for submodule in old if submodule is not None]
    if not found:
        raise KnowledgeError(f"No shared content named {name}", 404)
    return found


def _get_content(name: object) -> Content:
    """The knowledge content by its name (asu) or the key of its sub-module (knowledge.asu)."""
    content = catalog.get(name)
    if content is None and isinstance(name, str) and (submodule := submodules.get(name)) is not None:
        content = catalog.of(submodule)
    if content is None:
        raise KnowledgeError(f"No shared content named {name}", 404)
    return content


def _list_parts(submodule: Submodule, content: Content | None) -> list[dict]:
    """What the sub-module brings to a subscribed org, and who pays for each part (see core.limits.PAID_BY)."""
    parts = []
    if content is not None and content.sources:
        parts.append({"kind": "pages", "count": len(content.sources), "paid_by": "shared", "module": submodule.module})
    if content is not None and content.queries:
        # A live result is indexed as a source of the org, so it counts against the org's knowledge limits
        parts.append({"kind": "queries", "count": len(content.queries), "paid_by": "org", "module": submodule.module})
    feeds = submodules.attribute(submodule.key, "FEEDS", ())
    if feeds:
        # A feed made from a preset is the org's own feed and webhook
        parts.append({"kind": "feeds", "count": len(feeds), "paid_by": "org", "module": submodule.module})
    return parts


def list_submodules(db, org_id: int) -> list[dict]:
    """Every shared sub-module, whether the org subscribes, how many orgs do, its shared pages and its last crawl."""
    rows = {row.key: row for row in db.query(SharedContent).all()}
    mine = subscribed_keys(db, org_id)
    result = []
    for submodule in submodules.shared():
        content = catalog.of(submodule)
        row = rows.get(submodule.key)
        source_count, last_crawl, subscribers = 0, None, 0
        if row is not None:
            source_count, last_crawl = (
                db.query(func.count(KnowledgeSource.id), func.max(KnowledgeSource.last_attempt_at))
                .filter(KnowledgeSource.submodule_id == row.id, KnowledgeSource.enabled.is_(True))
                .one()
            )
            subscribers = _count_subscribers(db, row)
        result.append(
            {
                "name": submodule.name,
                "key": submodule.key,
                "title": submodule.title,
                "description": submodule.description,
                "key_prefix": content.key_prefix if content else None,
                "pages": len(content.sources) if content else 0,
                "queries": [query.key for query in content.queries] if content else [],
                "feeds": [feed.key for feed in submodules.attribute(submodule.key, "FEEDS", ())],
                "sources": int(source_count or 0),
                "last_crawl": iso(last_crawl),
                "subscribed": submodule.key in mine,
                "subscribers": subscribers,
                "modules": [submodule.module],
                "parts": _list_parts(submodule, content),
            }
        )
    return result


def _count_subscribers(db, row: SharedContent) -> int:
    return db.query(SubmoduleSubscription).filter_by(submodule_id=row.id).count()


# the page list lives in the code, the sources live in the database. this makes the second match the first: new ones
# get added, changed ones updated. and the ones no longer on the list are switched off, not deleted.
def sync_shared(db, submodule: Submodule, content: Content) -> dict:
    """Make the sub-module's shared crawled sources match its page list. Retired ones are disabled. Flushes."""
    row = row_for(db, submodule)
    existing = {
        source.key: source for source in db.query(KnowledgeSource).filter(KnowledgeSource.submodule_id == row.id)
    }
    counts = {"added": 0, "updated": 0, "retired": 0}
    for spec in content.sources:
        key = content.key_prefix + spec.key
        source = existing.pop(key, None)
        if source is None:
            source = KnowledgeSource(organization_id=None, submodule_id=row.id, key=key, enabled=True)
            db.add(source)
            counts["added"] += 1
        else:
            counts["updated"] += 1
        if source.url != spec.url:
            source.last_attempt_at = None
        source.url, source.category, source.public = spec.url, spec.category, False
        source.fetch_every_hours = spec.fetch_every_hours
        source.extractor = content.extractor_name(spec)
        source.enabled = True
        source.updated_at = utcnow()
    for source in existing.values():
        if source.enabled:
            source.enabled = False
            counts["retired"] += 1
    db.flush()
    return counts


def subscribe(db, org: Organization, name: object, actor: str | None = None) -> dict:
    """Turn the shared sub-modules of name on for the org, which writes the subscription rows, and bring their
    shared sources up to date. Commits.

    Returns the counts of the sync (added, updated, retired) and subscribed: true.
    """
    found = resolve(name)
    counts = {"added": 0, "updated": 0, "retired": 0}
    for submodule in found:
        content = catalog.of(submodule)
        if content is not None:
            counts = sync_shared(db, submodule, content)
    organizations.set_modules(db, org, {submodule.key: True for submodule in found}, actor=actor)
    logger.info("shared sub-module on org=%s name=%s %s", org.id, name, counts)
    return counts | {"subscribed": True}


def unsubscribe(db, org: Organization, name: object) -> dict:
    """Turn the shared sub-modules of name off. The shared sources stay for the other subscribers. Commits."""
    found = resolve(name)
    organizations.set_modules(db, org, {submodule.key: False for submodule in found})
    return {"subscribed": False}


def sync(db, org: Organization, name: object) -> dict:
    """Older name of subscribe(), for the sync routes and tools that clients still call."""
    return subscribe(db, org, name)


def overview(db) -> list[dict]:
    """Every shared sub-module row with its subscribers, shared pages, passages and failing pages, for the
    superadmin."""
    result = []
    for row in db.query(SharedContent).order_by(SharedContent.key).all():
        sources = db.query(KnowledgeSource).filter(KnowledgeSource.submodule_id == row.id)
        passages = (
            db.query(func.coalesce(func.sum(KnowledgeVersion.chunk_count), 0))
            .join(KnowledgeSource, KnowledgeSource.current_version_id == KnowledgeVersion.id)
            .filter(KnowledgeSource.submodule_id == row.id)
            .scalar()
        )
        failing = [
            {"key": source.key, "error": source.last_error}
            for source in sources.filter(KnowledgeSource.last_error.isnot(None))
        ]
        result.append(
            {
                "key": row.key,
                "title": row.title,
                "origin": row.origin,
                "status": row.status,
                "subscribers": _count_subscribers(db, row),
                "sources": sources.filter(KnowledgeSource.enabled.is_(True)).count(),
                "passages": int(passages or 0),
                "failing": failing[:MAX_FAILING_SHOWN],
            }
        )
    return result


def query_sources(name: object) -> list[dict]:
    """The live queries of the content and the parameters each one takes."""
    return [
        {
            "key": query.key,
            "description": query.description,
            "params": [
                {
                    "name": param.name,
                    "description": param.description,
                    "required": param.required,
                    "example": param.example,
                    "choices": list(param.choices),
                    "many": param.many,
                }
                for param in query.params
            ],
        }
        for query in _get_content(name).queries
    ]


def _parse_params(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict) or not all(isinstance(name, str) for name in value):
        raise KnowledgeError("params must be an object of strings")
    params = {}
    for name, item in value.items():
        if isinstance(item, list):
            item = ",".join(str(part) for part in item)
        if not isinstance(item, str | int | float) or isinstance(item, bool) or len(str(item)) > MAX_PARAM_CHARS:
            raise KnowledgeError(f"params.{name} must be a string of at most {MAX_PARAM_CHARS} characters")
        params[name] = str(item)
    return params


# not everything can be crawled ahead of time, like "seats left in CSE 340". so for those we go and look when
# someone asks.
def query(db, org_id: int, org_prefix: str, name: object, source_key: Any, params: Any) -> dict:
    """Run a live query and return the cited URL and text. Queues indexing of the result when allowed."""
    content = _get_content(name)
    source = next((live for live in content.queries if live.key == source_key), None)
    if source is None:
        raise KnowledgeError(f"The shared content {content.name} has no live source named {source_key}", 404)
    read = _signed_in_reader(db, org_id, org_prefix, source)
    try:
        with query_scope(db, org_id):
            if source.needs_search and not settings().search.base_url:
                raise KnowledgeError("Web search needs a SearXNG server. Set one on the Integrations page", 503)
            url, text = queries.run(source, _parse_params(params), read)
    except QueryError as error:
        raise KnowledgeError(str(error), 422) from error
    except fetch.FetchRejected as error:
        raise KnowledgeError(str(error), 422) from error
    except fetch.FetchError as error:
        raise KnowledgeError(str(error), 502) from error
    limit = settings().scraper.query_max_chars
    text = text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0]
    # we already paid for reading this page, so keep it. saving happens in a job though, the person who asked
    # shouldnt wait for the embedding.
    if source.index and text.strip():
        defer(
            "submodules.index_result",
            org_id=org_id,
            org_prefix=org_prefix,
            submodule=content.name,
            query_key=source.key,
            url=url,
            text=text,
        )
    return {"submodule": content.name, "source": source.key, "url": url, "text": text}


def _signed_in_reader(db, org_id: int, org_prefix: str, source: QuerySource) -> Callable | None:
    """The reader that loads pages with the org's sign-in, or None when the source needs no sign-in."""
    if source.signin is None:
        return None
    signin = signins.SIGNINS.get(source.signin)
    if signin is None or not signin.usable(db, org_id):
        raise KnowledgeError(
            f"{source.key} needs the org's {source.signin} sign-in. An officer signs in on Explore, Shared", 409
        )
    return partial(signin.read, db, org_id, org_prefix)


def index_result(
    db, org_id: int, org_prefix: str, submodule: str, query_key: str, url: str, text: str, embedder: Embedder | None
) -> dict:
    """Index a live result as a source of the org, under <content>-live/. Commits.

    It never writes into a shared crawled source, which other orgs read.
    """
    content = _get_content(submodule)
    # same url -> same key. so asking the same thing tomorrow updates the source instead of making a second one.
    digest = hashlib.sha256(url.encode()).hexdigest()[:10]
    key = f"{content.live_prefix}{query_key}-{digest}"
    source = db.query(KnowledgeSource).filter_by(organization_id=org_id, key=key).first()
    if source is None:
        category = next((query.category for query in content.queries if query.key == query_key), "live")
        source = new_source(db, org_id, key=key, url=url, category=category, public=can_publish(db, org_prefix))
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    previous = db.query(KnowledgeVersion).filter_by(id=source.current_version_id).first()
    if previous is not None and previous.content_hash == content_hash:
        db.commit()
        return {"key": source.key, "changed": False}
    title = f"{query_key.replace('_', ' ')}: {url}"
    result = crawl.index_text(db, source, text, title, content_hash, embedder, previous=previous, force=True)
    logger.info("live result indexed source=%s chunks=%s", source.key, result["chunks"])
    return result
