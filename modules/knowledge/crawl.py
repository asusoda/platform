"""Crawled sources: the platform fetches a URL on a schedule, extracts, chunks, embeds and indexes it.

A run is skipped after
the fetch when the page hash is unchanged, and refused when the extracted text shrank below half
of the last indexed version, so a broken page cannot wipe a good index. No Flask here.
"""

# fetch the page -> did it change? -> pull the text out -> cut it into chunks -> embed -> save. boring when it
# works. the interesting part is what to do when the page is broken today, because yesterdays good text is still
# better than todays error page.

import datetime
import hashlib
from collections.abc import Callable
from typing import Any, Literal

from sqlalchemy import or_, select

from core import limits
from core.env import env_int
from core.log import get_logger
from core.submodules import SubmoduleSubscription
from core.time import utcnow
from modules.knowledge import extract, fetch, render, runs, settings
from modules.knowledge.embedder import Embedder
from modules.knowledge.models import KnowledgeSource, KnowledgeVersion
from modules.knowledge.service import (
    JOBS_LIMIT,
    KEY_PATTERN,
    MAX_CHUNKS,
    KnowledgeError,
    can_publish,
    check_passages,
    embed_rows,
    find_source,
    new_source,
    parse_optional_text,
    parse_text,
    source_to_dict,
    write_version,
)
from modules.organizations import service as organizations
from modules.organizations.models import Organization

logger = get_logger("knowledge.crawl")

MAX_EVERY_HOURS = 24 * 30
QUALITY_FLOOR_RATIO = 0.5
QUALITY_FLOOR_MIN_CHARS = 500
MAX_ERROR_CHARS = 1000
# An org id, None for the sources of shared submodules, or "all" for every source
Owner = int | None | Literal["all"]


def schedule(db, org_id: int, org_prefix: str, key: str, data: dict) -> dict:
    """Create or update a crawled source from untrusted input. Commits."""
    if not isinstance(key, str) or not KEY_PATTERN.match(key):
        raise KnowledgeError("key must be 1 to 255 letters, digits or ._:/- and start with a letter or digit")
    url = parse_text(data.get("url"), "url", 2000) or ""
    if not url.startswith(("https://", "http://")):
        raise KnowledgeError("url must start with http:// or https://")
    category = parse_text(data.get("category"), "category", 100)
    title = parse_optional_text(data.get("title"), "title", 500)
    every = data.get("fetch_every_hours", 24)
    if not isinstance(every, int) or isinstance(every, bool) or not 1 <= every <= MAX_EVERY_HOURS:
        raise KnowledgeError(f"fetch_every_hours must be an integer from 1 to {MAX_EVERY_HOURS}")
    public, enabled = data.get("public", False), data.get("enabled", True)
    if not isinstance(public, bool) or not isinstance(enabled, bool):
        raise KnowledgeError("public and enabled must be true or false")
    if public and not can_publish(db, org_prefix):
        raise KnowledgeError("This organization may not write public sources", 403)

    source = db.query(KnowledgeSource).filter_by(organization_id=org_id, key=key).first()
    if source is None:
        source = new_source(db, org_id, key=key, url=url, category=category)
    if source.url != url:
        source.last_attempt_at = None  # a new URL is due at once
    source.url, source.category, source.public, source.enabled = url, category, public, enabled
    source.title = title or source.title
    source.fetch_every_hours = every
    source.updated_at = utcnow()
    db.commit()
    return source_to_dict(source, db.query(KnowledgeVersion).filter_by(id=source.current_version_id).first())


def run(db, org_id: int, key: str, embedder: Embedder | None, force: bool = False) -> dict:
    """Crawl one source of the org now. Commits."""
    source = find_source(db, org_id, key)
    if source.fetch_every_hours is None:
        raise KnowledgeError("This source is written by a client, not crawled", 409)
    return crawl(db, source, embedder, force=force)


def queue(db, org_id: int, org_prefix: str, key: str, force: bool = False) -> None:
    """Start the crawl job for one source of the org. The result shows on the source as last_attempt_at and last_error.

    It counts against the org's knowledge.jobs_per_day limit. Commits.
    """
    from core.jobs import defer

    source = find_source(db, org_id, key)
    if source.fetch_every_hours is None:
        raise KnowledgeError("This source is written by a client, not crawled", 409)
    limits.consume(db, org_id, JOBS_LIMIT)
    defer("knowledge.crawl_source", org_id=org_id, key=key, force=force, org_prefix=org_prefix)
    db.commit()


def start_crawl_due() -> None:
    """Start the crawl of due sources now, unless a run is already queued or running."""
    from core.jobs import JobBusy, defer

    try:
        defer("knowledge.crawl_due")
    except JobBusy:
        logger.info("crawl of due sources already queued")


def queue_job(db, org_id: int, name: str, /, **kwargs) -> None:
    """Start knowledge.reindex or knowledge.crawl_due for the org, within its jobs_per_day limit. Commits."""
    from core.jobs import defer

    limits.consume(db, org_id, JOBS_LIMIT)
    defer(name, **kwargs)
    db.commit()


def _record(db, source: KnowledgeSource, started: runs.Timer, **outcome: Any) -> None:
    """Add a crawl run to the org's run log. A shared submodule's source has no org: its result stays on the source."""
    if source.organization_id is not None:
        runs.record(db, source.organization_id, source.key, "crawl", started, **outcome)


def crawl(db, source: KnowledgeSource, embedder: Embedder | None, *, force: bool = False, pacer: Any = None) -> dict:
    """Fetch, extract, chunk, embed and index one crawled source. Commits; records any error on the source."""
    started = runs.Timer()
    # save this BEFORE trying. if the crawl kills the whole process, the source still counts as tried, so we dont
    # run into the same wall every ten minutes.
    source.last_attempt_at = utcnow()
    db.commit()
    try:
        result = _crawl(db, source, embedder, force=force, pacer=pacer)
    except (KnowledgeError, limits.LimitError) as error:
        return _fail(db, source, started, error.message)
    except (fetch.FetchError, fetch.FetchRejected) as error:
        return _fail(db, source, started, str(error))
    source.last_error = None
    _record(db, source, started, changed=result["changed"], chunks=result["chunks"])
    db.commit()
    logger.info("crawled source=%s changed=%s chunks=%s", source.key, result["changed"], result["chunks"])
    return result


def _fail(db, source: KnowledgeSource, started: runs.Timer, reason: str) -> dict:
    """Undo the crawl and save why it failed on the source. Commits."""
    db.rollback()
    source.last_error = reason[:MAX_ERROR_CHARS]
    _record(db, source, started, error=source.last_error)
    db.commit()
    logger.warning("crawl failed source=%s error=%s", source.key, source.last_error)
    return {"key": source.key, "changed": False, "error": source.last_error}


def _crawl(db, source: KnowledgeSource, embedder: Embedder | None, *, force: bool, pacer: Any) -> dict:
    url = str(source.url)
    if pacer is not None:
        pacer.wait(url)
    org_id = source.organization_id
    firecrawl = fetch.firecrawl_for(db, org_id) if org_id is not None else fetch.deployment_firecrawl()
    with fetch.firecrawl_scope(firecrawl), render.scope(db, org_id):
        page = fetch.fetch(url)
    content_hash = hashlib.sha256(page.body).hexdigest()
    previous = db.query(KnowledgeVersion).filter_by(id=source.current_version_id).first()
    # most pages dont change most days, so this is where most runs end.
    if previous is not None and previous.content_hash == content_hash and not force:
        return {"key": source.key, "changed": False, "chunks": int(previous.chunk_count or 0)}

    custom = extract.extractor(source.extractor)
    if custom is not None:
        text = custom(page)
        title = page.title or (extract.title_of(page.body) if page.text is None else None)
    elif page.text is not None:
        text, title = page.text, page.title
    else:
        text, title = extract.extract_text(page.body), extract.title_of(page.body)
    return index_text(db, source, text, title, content_hash, embedder, previous=previous, force=force)


def index_text(
    db,
    source: KnowledgeSource,
    text: str,
    title: str | None,
    content_hash: str,
    embedder: Embedder | None,
    *,
    previous: KnowledgeVersion | None = None,
    force: bool = False,
) -> dict:
    """Chunk, embed and store text as the source's new version. Commits."""
    label: str = title or source.title or source.key
    tuning = settings.for_org(db, source.organization_id)
    pieces = extract.chunk_text(text, max_chars=tuning["chunk_chars"], overlap_chars=tuning["chunk_overlap"])
    if not pieces:
        raise KnowledgeError("No text was extracted; the index is kept")
    if len(pieces) > MAX_CHUNKS:
        raise KnowledgeError(f"The text makes {len(pieces)} passages, more than {MAX_CHUNKS}; the index is kept")
    if previous is not None and not force:
        _ensure_not_shrunk(len(text), previous.text_chars)

    # why the title in every chunk? a chunk like "open from 8 to 5" means nothing alone. "hayden library hours: open
    # from 8 to 5" does.
    rows: list[dict] = [
        {"ordinal": index, "level": 0, "parent_ordinal": None, "content": f"{label}\n{piece}", "embedding": None}
        for index, piece in enumerate(pieces)
    ]
    check_passages(db, source, len(rows))
    model = embed_rows(rows, embedder)
    source.title = label[:500]
    write_version(db, source, rows, content_hash, model, text_chars=len(text))
    db.commit()
    return {"key": source.key, "changed": True, "chunks": len(rows)}


# the page had 10000 characters last time and now its 300? probably not an edit, probably a login wall or an error page
# that says 200 ok. so below half of the last time we keep what we have and tell someone.
def _ensure_not_shrunk(chars: int, last_chars: int | None) -> None:
    """Raise KnowledgeError when the text lost more than half of its characters since the last version."""
    if last_chars is None or last_chars < QUALITY_FLOOR_MIN_CHARS:
        return
    if chars < int(last_chars * QUALITY_FLOOR_RATIO):
        raise KnowledgeError(
            f"Extracted {chars} characters against {last_chars} last time; the index is kept. Run with force to accept"
        )


# who is next? the never tried ones first, then the oldest. but take one from each org in turn, otherwise the org
# with 500 sources makes everybody else wait.
def due(
    db,
    now: datetime.datetime | None = None,
    limit: int = 20,
    skip: set[int] | None = None,
    only: Owner = "all",
) -> list[KnowledgeSource]:
    """Enabled crawled sources whose schedule has come round, never-tried ones first, of orgs not in skip.

    A shared submodule's sources are due only while an org subscribes to it. The batch takes one source of
    each org, and of each submodule, in turn, so one with many due sources does not fill it. only limits the
    sources to one org, or to the shared submodules when it is None.
    """
    now = now or utcnow()
    by_owner: dict[tuple[str, int | None], list[KnowledgeSource]] = {}
    for source in _crawlable(db, now, skip or set(), only):
        if _is_due(source, now):
            if source.organization_id is not None:
                owner = ("org", source.organization_id)
            else:
                owner = ("submodule", source.submodule_id)
            by_owner.setdefault(owner, []).append(source)
    return _take_in_turn(list(by_owner.values()), limit)


def _crawlable(db, now: datetime.datetime, skip: set[int], only: Owner) -> list[KnowledgeSource]:
    """The enabled crawled sources, never-tried ones first, then the oldest attempt."""
    query = db.query(KnowledgeSource).filter(
        KnowledgeSource.fetch_every_hours.isnot(None),
        KnowledgeSource.enabled.is_(True),
        or_(KnowledgeSource.last_attempt_at.is_(None), KnowledgeSource.last_attempt_at < now),
        or_(
            KnowledgeSource.submodule_id.is_(None),
            KnowledgeSource.submodule_id.in_(select(SubmoduleSubscription.submodule_id)),
        ),
    )
    if only is None:
        query = query.filter(KnowledgeSource.organization_id.is_(None))
    elif only != "all":
        query = query.filter(KnowledgeSource.organization_id == only)
    skipped = {org_id for org_id in skip if org_id is not None}  # NOT IN with a NULL matches no row
    if skipped:
        query = query.filter(
            or_(KnowledgeSource.organization_id.is_(None), KnowledgeSource.organization_id.notin_(skipped))
        )
    return query.order_by(
        KnowledgeSource.last_attempt_at.is_(None).desc(), KnowledgeSource.last_attempt_at, KnowledgeSource.id
    ).all()


def _is_due(source: KnowledgeSource, now: datetime.datetime) -> bool:
    if source.last_attempt_at is None:
        return True
    return source.last_attempt_at + datetime.timedelta(hours=int(source.fetch_every_hours or 0)) <= now


# like dealing cards: one for you, one for you, one for you, next round
def _take_in_turn(queues: list[list[KnowledgeSource]], limit: int) -> list[KnowledgeSource]:
    """Up to limit sources, one from each queue in each round."""
    batch: list[KnowledgeSource] = []
    longest = max((len(queue) for queue in queues), default=0)
    for turn in range(longest):
        for queue in queues:
            if len(batch) >= limit:
                return batch
            if turn < len(queue):
                batch.append(queue[turn])
    return batch


def _skipped_orgs(db) -> set[int]:
    """The orgs whose sources are not crawled: inactive, or with knowledge off."""
    return {
        organization.id
        for organization in db.query(Organization).all()
        if not organization.is_active or not organizations.module_enabled(organization, "knowledge")
    }


def due_owners(db, now: datetime.datetime | None = None) -> list[int | None]:
    """The orgs with a due source, and None when a shared submodule has one. knowledge.crawl_due queues one
    knowledge.crawl_org job for each."""
    owners = {source.organization_id for source in due(db, now, limit=10**6, skip=_skipped_orgs(db))}
    return sorted(owners, key=lambda owner: (owner is not None, owner or 0))


def crawl_due(
    db,
    embedder_for: Callable[[int | None], Embedder | None],
    now: datetime.datetime | None = None,
    only: Owner = "all",
) -> dict:
    """Crawl every due source with its org's embedder, one host at a time per KNOWLEDGE_CRAWL_GAP_SECONDS. Commits.

    embedder_for(None) gives the embedder of a shared submodule's sources: the deployment's. only limits the run
    to one org, or to the shared submodules when it is None.
    """
    pacer = fetch.HostPacer(env_int("KNOWLEDGE_CRAWL_GAP_SECONDS", 2))
    results = []
    for source in due(db, now, limit=env_int("KNOWLEDGE_CRAWL_BATCH", 20), skip=_skipped_orgs(db), only=only):
        started = runs.Timer()
        try:
            results.append(crawl(db, source, embedder_for(source.organization_id), pacer=pacer))
        except Exception:
            # One broken source must not stop the rest of the batch
            db.rollback()
            logger.exception("crawl crashed source=%s", source.key)
            _record(db, source, started, error="The crawl crashed. The server log has the details")
            db.commit()
            results.append({"key": source.key, "error": "crashed"})
    return {
        "crawled": len(results),
        "changed": sum(1 for result in results if result.get("changed")),
        "failed": sum(1 for result in results if result.get("error")),
    }


def reindex(db, org_id: int, embedder: Embedder | None) -> dict:
    """Crawl every crawled source of the org with force, one host at a time. Commits."""
    pacer = fetch.HostPacer(env_int("KNOWLEDGE_CRAWL_GAP_SECONDS", 2))
    sources = (
        db.query(KnowledgeSource)
        .filter(KnowledgeSource.organization_id == org_id, KnowledgeSource.fetch_every_hours.isnot(None))
        .order_by(KnowledgeSource.key)
        .all()
    )
    results = [crawl(db, source, embedder, force=True, pacer=pacer) for source in sources]
    return {"crawled": len(results), "failed": sum(1 for result in results if result.get("error"))}
