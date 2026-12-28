"""Hybrid search over knowledge chunks. No Flask here.

Search fuses a vector leg (pgvector) and a text leg (Postgres full-text search) with reciprocal rank
fusion over the caller's organization, public sources, and the sources of the submodules the org
subscribes to. Both legs run in SQL.
"""

# two ways to search, and both are bad at something. text search finds "CSE 340" exactly but doesnt know that "dorm"
# and "residence hall" are the same thing. vector search knows that, but is fuzzy on codes and names. so run both
# and mix the two lists.

from typing import Any

from sqlalchemy import text

from core import limits
from core.log import get_logger
from core.time import iso
from modules.knowledge import settings
from modules.knowledge.embedder import Embedder, EmbeddingError
from modules.knowledge.models import Embedding, KnowledgeChunk, KnowledgeSource
from modules.knowledge.service import KnowledgeError, parse_optional_text, parse_text, parse_vector

logger = get_logger("knowledge")

MAX_TOP_K = 50
MAX_WINDOW = 5
CANDIDATES = 50
TEXT_CONFIG = "english"
# What an org reads: its own chunks, public chunks, and the chunks of the submodules it subscribes to
# who may see what is decided in here, once, and both searches use it. so nobody can forget it in one of them.
VISIBLE_SQL = (
    "(c.organization_id = :org OR c.public OR c.submodule_id IN"
    " (SELECT submodule_id FROM submodule_subscriptions WHERE organization_id = :org))"
)


# "<=>" is the cosine distance from pgvector, 0 means same direction. and why the model check? because numbers from
# two different models live in two different worlds, comparing them gives you a number but it means nothing.
def _search_vectors(db, org_id: int, category: str | None, vector: list[float], model: str, limit: float) -> list[str]:
    params: dict[str, Any] = {
        "org": org_id,
        "vec": Embedding().process_bind_param(vector, None),
        "model": model,
        "n": CANDIDATES,
        "max": limit,
    }
    where = f"{VISIBLE_SQL} AND c.embedding IS NOT NULL AND v.embedding_model = :model"
    if category:
        where += " AND c.category = :category"
        params["category"] = category
    sql = (
        "SELECT id FROM ("  # nosec B608 - only fixed fragments are formatted
        " SELECT c.id, c.embedding <=> CAST(:vec AS vector) AS distance"
        " FROM knowledge_chunks c JOIN knowledge_versions v ON v.id = c.version_id"
        f" WHERE {where} ORDER BY distance LIMIT :n"
        # the nearest one can still be far away. so cut off whats too far, otherwise every question gets an
        # "answer".
        ") nearest WHERE distance <= :max"
    )
    return [row[0] for row in db.execute(text(sql), params)]


# to_tsvector breaks the text into word stems (running -> run), websearch_to_tsquery reads the question the way
# google would, with quotes and minus.
def _search_words(db, org_id: int, category: str | None, query_text: str) -> list[str]:
    params: dict[str, Any] = {"org": org_id, "q": query_text, "n": CANDIDATES}
    where = VISIBLE_SQL
    if category:
        where += " AND c.category = :category"
        params["category"] = category
    tsv = f"to_tsvector('{TEXT_CONFIG}', c.content)"
    tsq = f"websearch_to_tsquery('{TEXT_CONFIG}', :q)"
    sql = (
        f"SELECT c.id FROM knowledge_chunks c WHERE {where} AND {tsv} @@ {tsq}"  # nosec B608 - fixed fragments
        f" ORDER BY ts_rank_cd({tsv}, {tsq}) DESC LIMIT :n"
    )
    return [row[0] for row in db.execute(text(sql), params)]


# how do you mix two lists when one has distances and the other has text scores? you cant compare the numbers. so
# forget the numbers and only look at the place: first place gives 1/61, second 1/62 and so on. whoever is high up
# in both lists wins.
def rrf(lists: list[list[str]], k: float = 60.0) -> list[tuple[str, float]]:
    """Reciprocal rank fusion. Each ranked list contributes 1 / (k + rank)."""
    scores: dict[str, float] = {}
    for ranked in lists:
        for rank, item in enumerate(ranked):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)


def _parse_int(value: Any, field: str, default: int, low: int, high: int) -> int:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise KnowledgeError(f"{field} must be an integer from {low} to {high}")
    return value


def search(
    db,
    org_id: int,
    query: Any,
    *,
    category: Any = None,
    top_k: Any = None,
    window: Any = None,
    embedding: Any = None,
    embedding_model: Any = None,
    embedder: Embedder | None = None,
) -> dict:
    """Ranked passages for a query from the org's sources and public ones. Arguments come from callers.

    The org's knowledge settings give the mode, the defaults of top_k and window, the distance limit and
    the fusion constant.
    """
    tuning = settings.for_org(db, org_id)
    query_text = parse_text(query, "query", 1000) or ""
    category = parse_optional_text(category, "category", 100)
    top_k = _parse_int(top_k, "top_k", tuning["top_k"], 1, MAX_TOP_K)
    window = _parse_int(window, "window", tuning["window"], 0, MAX_WINDOW)

    vector, model = None, None
    if embedding is not None:
        vector = parse_vector(embedding, "embedding")
        model = parse_text(embedding_model, "embedding_model", 200)
    elif embedder is not None and tuning["mode"] != "text":
        vector, model = _embed_query(db, embedder, query_text)
    if tuning["mode"] == "text":
        vector = None

    # one ranked list of chunk ids for each way to search. mode vector skips the text one, unless there is no vector.
    ranked: list[list[str]] = []
    if vector is not None and model is not None:
        ranked.append(_search_vectors(db, org_id, category, vector, model, tuning["max_distance"]))
    if not ranked or tuning["mode"] != "vector":
        ranked.append(_search_words(db, org_id, category, query_text))

    hits = _load_hits(db, rrf(ranked, float(tuning["rrf_k"])), top_k)
    return {"results": _add_neighbors(db, hits, window), "dense": vector is not None}


def _embed_query(db, embedder: Embedder, query_text: str) -> tuple[list[float] | None, str | None]:
    """The query's vector and its model, or (None, None) when it cannot be embedded. Commits."""
    try:
        vector = parse_vector(embedder.embed_query(query_text), "query embedding")
        db.commit()  # keeps the count of the embedded query
    except (EmbeddingError, KnowledgeError, limits.LimitError):
        # no embedding, no problem. half a search is better than an error.
        logger.warning("query embedding failed or is over the org's limit, searching on text only")
        return None, None
    return vector, embedder.model


def _load_hits(db, fused: list[tuple[str, float]], top_k: int) -> list[tuple[KnowledgeChunk, KnowledgeSource, float]]:
    """The best top_k chunks with their source and score, best first. A chunk whose summary ranked higher is left out."""
    if not fused:
        return []
    rows = {
        chunk.id: (chunk, source)
        for chunk, source in db.query(KnowledgeChunk, KnowledgeSource)
        .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
        .filter(KnowledgeChunk.id.in_([chunk_id for chunk_id, _score in fused]))
    }
    seen: set[tuple[str, int]] = set()
    hits = []
    for chunk_id, score in fused:
        if chunk_id not in rows:
            continue
        chunk, source = rows[chunk_id]
        # the summary already told the story, the detail under it would only take a spot from something new.
        if chunk.parent_ordinal is not None and (chunk.version_id, chunk.parent_ordinal) in seen:
            continue
        seen.add((chunk.version_id, chunk.ordinal))
        hits.append((chunk, source, score))
        if len(hits) == top_k:
            break
    return hits


# a chunk alone is often cut in the middle of a thought. so hand over the neighbors before and after it too. and if
# two hits are neighbors, their windows overlap, so the second one is skipped.
def _add_neighbors(db, hits: list, window: int) -> list[dict]:
    """Each hit as evidence; page text hits carry `window` neighbors on each side, without repeats."""
    covered: dict[str, list[tuple[int, int]]] = {}
    results = []
    for chunk, source, score in hits:
        content = chunk.content
        if window and chunk.level == 0:
            spans = covered.setdefault(chunk.version_id, [])
            if any(start <= chunk.ordinal <= end for start, end in spans):
                continue
            start, end = chunk.ordinal - window, chunk.ordinal + window
            spans.append((start, end))
            neighbors = (
                db.query(KnowledgeChunk.content)
                .filter(
                    KnowledgeChunk.version_id == chunk.version_id,
                    KnowledgeChunk.level == 0,
                    KnowledgeChunk.ordinal.between(start, end),
                )
                .order_by(KnowledgeChunk.ordinal)
                .all()
            )
            content = "\n".join(row[0] for row in neighbors) or content
        results.append(
            {
                "chunk_id": chunk.id,
                "source_key": source.key,
                "title": source.title,
                "url": source.url,
                "category": chunk.category,
                "public": bool(chunk.public),
                "content": content,
                "score": round(score, 6),
                "fetched_at": iso(chunk.fetched_at),
            }
        )
    return results
