"""A source's full text in pages, for someone who wants the whole page and not only a search hit. No Flask here."""

from typing import Any

from sqlalchemy import func, or_, select

from core.submodules import SubmoduleSubscription
from modules.knowledge.models import KnowledgeChunk, KnowledgeSource, KnowledgeVersion
from modules.knowledge.service import MAX_LEVEL, KnowledgeError, source_to_dict

PAGE_CHARS = 200_000
PAGE_PASSAGES = 500
MIN_OVERLAP = 40  # characters that two chunks must share to count as overlap


def read_source(db, org_id: int, key: str, *, chunk_id: Any = None, offset: Any = None) -> dict:
    """One page of a source's full text: its page text rows in order, with the repeated overlap removed.

    The org reads its own sources and public ones. chunk_id picks the source that holds that chunk and marks the
    rows it covers as focus. Without an offset, the page starts at the focus.
    """
    if chunk_id is not None and (not isinstance(chunk_id, str) or len(chunk_id) > 36):
        raise KnowledgeError("chunk must be a chunk id")
    if offset is not None and (not isinstance(offset, int) or isinstance(offset, bool) or offset < 0):
        raise KnowledgeError("offset must be a non-negative integer")
    source = _find_readable(db, org_id, key, chunk_id)
    version = db.query(KnowledgeVersion).filter_by(id=source.current_version_id).first()
    own = source.organization_id == org_id
    body = source_to_dict(source, version) | {"own": own, "text_chars": version.text_chars if version else None}
    if not own:
        body["crawl"] = None
    empty = {"source": body, "passages": [], "focus": [], "offset": 0, "next_offset": None, "total": 0}
    if version is None:
        return empty

    ids, sizes = _passage_sizes(db, version.id)
    focus = _focus_ids(db, version.id, chunk_id)
    if offset is None:
        offset = _start_at_focus(ids, sizes, focus)
    offset = min(offset, len(ids))
    end = _page_end(sizes, offset)
    return empty | {
        "passages": _read_passages(db, ids, offset, end),
        "focus": focus,
        "offset": offset,
        "next_offset": end if end < len(ids) else None,
        "total": len(ids),
    }


def _passage_sizes(db, version_id: Any) -> tuple[list[str], list[int]]:
    """The ids and the lengths of the version's page text rows, in reading order."""
    rows = (
        db.query(KnowledgeChunk.id, func.length(KnowledgeChunk.content))
        .filter(KnowledgeChunk.version_id == version_id, KnowledgeChunk.level == 0)
        .order_by(KnowledgeChunk.ordinal)
        .all()
    )
    return [str(chunk_id) for chunk_id, _size in rows], [int(size or 0) for _chunk_id, size in rows]


# how far can we go from here? until we hit 500 passages or 200k characters, but always at least one, otherwise a
# single giant chunk would keep us stuck forever.
def _page_end(sizes: list[int], start: int) -> int:
    """The index after the last passage of the page that begins at start."""
    chars = 0
    for index in range(start, len(sizes)):
        chars += sizes[index]
        is_full = index - start >= PAGE_PASSAGES or chars > PAGE_CHARS
        if is_full and index > start:
            return index
    return len(sizes)


def _start_at_focus(ids: list[str], sizes: list[int], focus: list[str]) -> int:
    """Where the page begins when the request names no offset: at the top, or near a focus that is further down."""
    first = min((ids.index(chunk_id) for chunk_id in focus if chunk_id in ids), default=0)
    if first < _page_end(sizes, 0):
        return 0
    # the hit is not on the first page, so start there instead. two chunks earlier, so you still see what came
    # before it.
    return max(0, first - 2)


def _read_passages(db, ids: list[str], start: int, end: int) -> list[dict]:
    """The passages from start to end. The one before start is read too, to know what the first one repeats."""
    rows = db.query(KnowledgeChunk.id, KnowledgeChunk.ordinal, KnowledgeChunk.content).filter(
        KnowledgeChunk.id.in_(ids[max(0, start - 1) : end])
    )
    stored = {str(row.id): (row.ordinal, row.content) for row in rows}
    passages = []
    previous = stored[ids[start - 1]][1] if start > 0 else None
    for chunk_id in ids[start:end]:
        ordinal, text = stored[chunk_id]
        shown = strip_overlap(previous, text) if previous else text
        passages.append({"id": chunk_id, "ordinal": ordinal, "text": shown})
        previous = text
    return passages


def _find_readable(db, org_id: int, key: str, chunk_id: str | None) -> KnowledgeSource:
    """The source the org may read: the one that holds chunk_id, else its own source, else one of a submodule it
    subscribes to, else the oldest public one."""
    subscribed = select(SubmoduleSubscription.submodule_id).where(SubmoduleSubscription.organization_id == org_id)
    visible = or_(
        KnowledgeSource.organization_id == org_id,
        KnowledgeSource.public.is_(True),
        KnowledgeSource.submodule_id.in_(subscribed),
    )
    if chunk_id:
        held = (
            db.query(KnowledgeSource)
            .join(KnowledgeChunk, KnowledgeChunk.source_id == KnowledgeSource.id)
            .filter(KnowledgeChunk.id == chunk_id, KnowledgeSource.key == key, visible)
            .first()
        )
        if held is not None:
            return held
    own = db.query(KnowledgeSource).filter_by(organization_id=org_id, key=key).first()
    if own is not None:
        return own
    shared = (
        db.query(KnowledgeSource)
        .filter(KnowledgeSource.key == key, KnowledgeSource.submodule_id.in_(subscribed))
        .order_by(KnowledgeSource.submodule_id)
        .first()
    )
    if shared is not None:
        return shared
    public = (
        db.query(KnowledgeSource)
        .filter(KnowledgeSource.key == key, KnowledgeSource.public.is_(True))
        .order_by(KnowledgeSource.created_at, KnowledgeSource.id)
        .first()
    )
    if public is None:
        raise KnowledgeError("No source with this key", 404)
    return public


# search can hit a summary too, and a summary has no text of its own on the page. so walk down from it, level by
# level, until we reach the real text under it.
def _focus_ids(db, version_id: Any, chunk_id: str | None) -> list[str]:
    """The ids of the page text rows that chunk_id covers: itself, or the rows below a summary."""
    if not chunk_id:
        return []
    chunk = db.query(KnowledgeChunk).filter_by(id=chunk_id, version_id=version_id).first()
    if chunk is None:
        return []
    if chunk.level == 0:
        return [str(chunk.id)]
    found: list[str] = []
    frontier = {chunk.ordinal}
    for _ in range(MAX_LEVEL):
        if not frontier:
            break
        rows = (
            db.query(KnowledgeChunk.id, KnowledgeChunk.ordinal, KnowledgeChunk.level)
            .filter(KnowledgeChunk.version_id == version_id, KnowledgeChunk.parent_ordinal.in_(frontier))
            .all()
        )
        found.extend(str(row.id) for row in rows if row.level == 0)
        frontier = {row.ordinal for row in rows if row.level > 0}
    return found


# chunks overlap on purpose, so a sentence that got cut at the border is still whole in one of them. great for
# search, but if a human reads the page top to bottom, the same lines come twice. so take the repeated part out
# again.
def strip_overlap(previous: str, current: str) -> str:
    """current without the lines it repeats from the end of previous. The chunker repeats them as overlap."""
    probe = current[:MIN_OVERLAP]
    if len(probe) == MIN_OVERLAP:
        start = previous.find(probe)
        while start != -1:
            if current.startswith(previous[start:]):
                return current[len(previous) - start :].lstrip("\n")
            start = previous.find(probe, start + 1)
    for size in range(min(MIN_OVERLAP, len(previous), len(current)), 0, -1):
        if current[size : size + 1] == "\n" and previous.endswith(current[:size]):
            return current[size:].lstrip("\n")
    return current
