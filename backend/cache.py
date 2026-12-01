"""Answer and retrieval caches.

Exact cache    key = normalised question + document scope + index version +
               prompt id + generation model + guardrail settings.
Semantic cache a past question whose embedding is very close (cosine >=
               SEMANTIC_CACHE_THRESHOLD) in the same scope / index / model is
               reused only if both questions carry the same "facts that change
               the answer": numbers, identifiers, quoted strings and negations.
               So "revenue in 2019" never returns the answer for 2020.
Retrieval      in-process LRU of retrieval results, keyed the same way, so a
               different prompt can be tried without retrieving again.

The index version is derived from the FAISS index and mapping files, which
change on every ingestion or removal; `invalidate()` additionally clears the
table when documents change. Cache failures never break a request.
"""

import hashlib
import json
import re
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

import numpy as np

from backend import config

logger = config.get_logger("structrag.cache")

_retrieval_cache = OrderedDict()
_retrieval_lock = threading.Lock()
_semantic_rows = {}      # (scope_key, index_version, model) -> (ids, matrix, rows)
_semantic_lock = threading.Lock()


# --- Keys ----------------------------------------------------------------------------

def normalize_query(query):
    text = (query or "").lower().strip()
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"[?.!\s]+$", "", text)


_NEGATION = re.compile(r"\b(not|no|never|without|except|excluding|neither|nor|none)\b|n't\b", re.IGNORECASE)
_QUOTED = re.compile(r"\"([^\"]+)\"|'([^']{2,})'")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*%?")


def answer_facts(query):
    """The parts of a question that change its answer even when the wording is
    almost the same: numbers, identifiers (P-256, E-1047, Table 3), quoted text,
    negation and comparison direction."""
    from backend.retrieval import analyze_query

    analysis = analyze_query(query)
    text = query or ""
    lowered = text.lower()
    return {
        "numbers": sorted(set(_NUMBER.findall(text))),
        "identifiers": sorted(i.lower() for i in analysis.identifiers),
        "references": sorted(analysis.references),
        "pages": sorted(analysis.pages),
        "quoted": sorted({(a or b).lower() for a, b in _QUOTED.findall(text)}),
        "negated": bool(_NEGATION.search(text)),
        "direction": sorted(w for w in ("highest", "lowest", "maximum", "minimum", "most", "least", "first",
                                        "last", "increase", "decrease", "before", "after")
                            if re.search(rf"\b{w}\b", lowered)),
    }


def scope_key(document_ids=None, source_files=None):
    scope = {"documents": sorted(document_ids or []), "files": sorted(source_files or [])}
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()[:32]


def index_version():
    """Changes whenever the FAISS index or the mapping file changes."""
    from backend import vector_store

    signature = (vector_store._file_signature(config.FAISS_INDEX_PATH),
                 vector_store._file_signature(config.MAPPING_PATH), config.EMBEDDING_MODEL)
    return hashlib.sha256(repr(signature).encode()).hexdigest()[:32]


# Increase this when code (not a setting) changes the evidence, the answer or its
# verification, so that results of the old code are not served from the cache.
PIPELINE_VERSION = 3


def evidence_version(version, settings):
    """Index version combined with the retrieval settings. Used as the version in
    every cache key, so evidence or answers produced by another selector (or any
    other retrieval setting) are never reused."""
    raw = json.dumps([PIPELINE_VERSION, version, settings.to_dict()], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def cache_key(query_norm, scope, version, prompt_id, model, guard_key):
    raw = json.dumps([query_norm, scope, version, prompt_id, model, guard_key])
    return hashlib.sha256(raw.encode()).hexdigest()


# --- Retrieval cache (in memory) -----------------------------------------------------------

def retrieval_get(key):
    with _retrieval_lock:
        if key in _retrieval_cache:
            _retrieval_cache.move_to_end(key)
            return _retrieval_cache[key]
    return None


def retrieval_put(key, value):
    if config.RETRIEVAL_CACHE_SIZE <= 0:
        return
    with _retrieval_lock:
        _retrieval_cache[key] = value
        _retrieval_cache.move_to_end(key)
        while len(_retrieval_cache) > config.RETRIEVAL_CACHE_SIZE:
            _retrieval_cache.popitem(last=False)


def retrieval_key(query_norm, scope, version):
    return hashlib.sha256(json.dumps([query_norm, scope, version]).encode()).hexdigest()


# --- Answer cache (PostgreSQL) -------------------------------------------------------------

def _fresh_after():
    return datetime.now(timezone.utc) - timedelta(hours=config.CACHE_TTL_HOURS)


def _hit(session, row, kind, similarity=None):
    row.hits = (row.hits or 0) + 1
    row.last_hit_at = datetime.now(timezone.utc)
    session.commit()
    response = dict(row.response_json)
    response["cache"] = {"kind": kind, "similarity": None if similarity is None else round(float(similarity), 4),
                         "cached_at": row.created_at.isoformat() if row.created_at else None,
                         "original_query": row.query_norm}
    return response


def lookup(query, scope, version, prompt_id, model, guard_key, query_vector=None):
    """Return a cached response dict (with a "cache" field) or None."""
    if not config.CACHE_ENABLED:
        return None
    from backend.models import AnswerCache, SessionLocal

    query_norm = normalize_query(query)
    session = SessionLocal()
    try:
        key = cache_key(query_norm, scope, version, prompt_id, model, guard_key)
        row = session.query(AnswerCache).filter(AnswerCache.cache_key == key,
                                                AnswerCache.created_at >= _fresh_after()).first()
        if row is not None:
            return _hit(session, row, "exact")
        if not config.SEMANTIC_CACHE or query_vector is None:
            return None
        candidates = _semantic_candidates(session, scope, version, model, guard_key)
        if candidates is None:
            return None
        ids, matrix, facts = candidates
        similarities = matrix @ np.asarray(query_vector, dtype="float32").reshape(-1)
        order = np.argsort(-similarities)
        wanted = answer_facts(query)
        for position in order[:5]:
            similarity = float(similarities[position])
            if similarity < config.SEMANTIC_CACHE_THRESHOLD:
                break
            if facts[position] != wanted:
                continue
            row = session.get(AnswerCache, ids[position])
            if row is not None and (row.prompt_id == prompt_id or prompt_id is None):
                return _hit(session, row, "semantic", similarity)
        return None
    except Exception as error:
        session.rollback()
        logger.warning("Cache lookup failed: %s", error)
        return None
    finally:
        session.close()


def _semantic_candidates(session, scope, version, model, guard_key):
    from backend.models import AnswerCache

    key = (scope, version, model, guard_key)
    with _semantic_lock:
        if key in _semantic_rows:
            return _semantic_rows[key]
    rows = (session.query(AnswerCache.id, AnswerCache.embedding, AnswerCache.identifiers_json)
            .filter(AnswerCache.scope_key == scope, AnswerCache.index_version == version,
                    AnswerCache.model == model, AnswerCache.guard_key == guard_key,
                    AnswerCache.embedding.isnot(None), AnswerCache.created_at >= _fresh_after())
            .order_by(AnswerCache.id.desc()).limit(5000).all())
    if not rows:
        value = None
    else:
        ids = [r[0] for r in rows]
        matrix = np.vstack([np.frombuffer(r[1], dtype="float32") for r in rows])
        value = (ids, matrix, [r[2] for r in rows])
    with _semantic_lock:
        _semantic_rows[key] = value
    return value


def store(query, scope, version, prompt_id, model, guard_key, response, query_vector=None):
    """Save a response. Errors, blocked requests and partial answers are never cached."""
    if not config.CACHE_ENABLED:
        return
    from backend.models import AnswerCache, SessionLocal

    query_norm = normalize_query(query)
    key = cache_key(query_norm, scope, version, prompt_id, model, guard_key)
    session = SessionLocal()
    try:
        row = session.query(AnswerCache).filter(AnswerCache.cache_key == key).first()
        if row is None:
            row = AnswerCache(cache_key=key)
            session.add(row)
        row.query_norm = query_norm
        row.scope_key = scope
        row.index_version = version
        row.prompt_id = prompt_id
        row.model = model
        row.guard_key = guard_key
        row.identifiers_json = answer_facts(query)
        row.embedding = None if query_vector is None else np.asarray(query_vector, dtype="float32").reshape(-1).tobytes()
        row.response_json = json.loads(json.dumps(response, default=str))
        row.created_at = datetime.now(timezone.utc)
        session.commit()
        with _semantic_lock:
            _semantic_rows.pop((scope, version, model, guard_key), None)
    except Exception as error:
        session.rollback()
        logger.warning("Cache store failed: %s", error)
    finally:
        session.close()


def invalidate(reason=""):
    """Clear all cached answers and retrievals (documents changed)."""
    with _retrieval_lock:
        _retrieval_cache.clear()
    with _semantic_lock:
        _semantic_rows.clear()
    try:
        from backend.models import AnswerCache, SessionLocal

        session = SessionLocal()
        try:
            deleted = session.query(AnswerCache).delete()
            session.commit()
            logger.info("Answer cache cleared (%s): %d entries", reason or "manual", deleted)
            return deleted
        finally:
            session.close()
    except Exception as error:
        logger.warning("Cache invalidation failed: %s", error)
        return 0


def stats():
    from sqlalchemy import func

    from backend.models import AnswerCache, SessionLocal

    session = SessionLocal()
    try:
        entries, hits = session.query(func.count(AnswerCache.id), func.coalesce(func.sum(AnswerCache.hits), 0)).one()
        return {"enabled": config.CACHE_ENABLED, "semantic": config.SEMANTIC_CACHE,
                "threshold": config.SEMANTIC_CACHE_THRESHOLD, "ttl_hours": config.CACHE_TTL_HOURS,
                "entries": int(entries), "total_hits": int(hits), "retrieval_entries": len(_retrieval_cache),
                "index_version": index_version()}
    finally:
        session.close()
