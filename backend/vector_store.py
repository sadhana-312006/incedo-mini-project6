"""FAISS index + NumPy mapping management.

    FAISS position -> chunk_mapping[position] -> chunk_id -> PostgreSQL

FAISS positions are never treated as PostgreSQL ids. Every write happens under
a file lock against the latest on-disk state, is written to temporary files,
and is only moved into place after the PostgreSQL transaction commits. A crash
between the two leaves PostgreSQL rows without vectors, which
`python -m backend.manage check` reports and `repair` re-embeds.
"""

import json
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone

import faiss
import numpy as np
from filelock import FileLock

from backend import config

logger = config.get_logger("structrag.vector_store")


class VectorStoreError(RuntimeError):
    pass


def _file_signature(path):
    try:
        stat = os.stat(path)
        return (stat.st_mtime_ns, stat.st_size)
    except FileNotFoundError:
        return None


def expected_meta(count):
    return {
        "embedding_model": config.EMBEDDING_MODEL,
        "dimension": config.EMBEDDING_DIMENSION,
        "passage_prefix": config.EMBEDDING_PASSAGE_PREFIX,
        "metric": "L2 on unit vectors",
        "count": int(count),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def read_meta():
    try:
        with open(config.INDEX_META_PATH, encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None


def meta_problems(meta):
    """Compare stored index metadata with the configured embedding model."""
    if meta is None:
        return []
    problems = []
    if meta.get("embedding_model") != config.EMBEDDING_MODEL:
        problems.append(f"index built with {meta.get('embedding_model')!r}, configured {config.EMBEDDING_MODEL!r}")
    if meta.get("dimension") != config.EMBEDDING_DIMENSION:
        problems.append(f"index dimension {meta.get('dimension')} != configured {config.EMBEDDING_DIMENSION}")
    if meta.get("passage_prefix") != config.EMBEDDING_PASSAGE_PREFIX:
        problems.append("index passage prefix differs from EMBEDDING_PASSAGE_PREFIX")
    return problems


class VectorStore:
    def __init__(self, index, mapping, signature=None):
        self.index = index
        self.mapping = list(mapping)
        self.position_of = {chunk_id: position for position, chunk_id in enumerate(self.mapping)}
        self.signature = signature

    @property
    def count(self):
        return self.index.ntotal

    def validate(self):
        """Cheap structural checks run on every load."""
        if self.index.ntotal != len(self.mapping):
            raise VectorStoreError(
                f"FAISS has {self.index.ntotal} vectors but mapping has {len(self.mapping)} ids. "
                "Run `python -m backend.manage check` for details."
            )
        if self.index.d != config.EMBEDDING_DIMENSION:
            raise VectorStoreError(
                f"FAISS dimension {self.index.d} != configured EMBEDDING_DIMENSION {config.EMBEDDING_DIMENSION}."
            )
        if len(self.position_of) != len(self.mapping):
            raise VectorStoreError("Mapping contains duplicate chunk ids.")
        problems = meta_problems(read_meta())
        if problems:
            raise VectorStoreError("Index/model mismatch: " + "; ".join(problems))

    def search(self, query_vector, k, allowed_positions=None):
        """Return [(position, chunk_id, similarity)] best first.

        similarity is cosine similarity recovered from squared L2 distance
        between unit vectors: cos = 1 - d / 2.
        """
        if self.count == 0 or k <= 0:
            return []
        params = None
        if allowed_positions is not None:
            allowed_positions = np.asarray(sorted(set(allowed_positions)), dtype="int64")
            if allowed_positions.size == 0:
                return []
            params = faiss.SearchParameters(sel=faiss.IDSelectorBatch(allowed_positions))
            k = min(k, allowed_positions.size)
        k = min(k, self.count)
        if params is not None:
            distances, indices = self.index.search(query_vector, k, params=params)
        else:
            distances, indices = self.index.search(query_vector, k)
        results = []
        for distance, position in zip(distances[0], indices[0]):
            if position < 0:
                continue
            results.append((int(position), self.mapping[position], float(1 - distance / 2)))
        return results


def _new_index():
    return faiss.IndexFlatL2(config.EMBEDDING_DIMENSION)


def load_from_disk():
    index_exists = config.FAISS_INDEX_PATH.exists()
    mapping_exists = config.MAPPING_PATH.exists()
    if not index_exists and not mapping_exists:
        return VectorStore(_new_index(), [], signature=None)
    if index_exists != mapping_exists:
        missing = config.MAPPING_PATH if index_exists else config.FAISS_INDEX_PATH
        raise VectorStoreError(f"Missing {missing}; FAISS index and mapping must exist together.")
    signature = (_file_signature(config.FAISS_INDEX_PATH), _file_signature(config.MAPPING_PATH))
    try:
        index = faiss.read_index(str(config.FAISS_INDEX_PATH))
    except Exception as error:
        raise VectorStoreError(f"Could not read FAISS index {config.FAISS_INDEX_PATH}: {error}") from error
    try:
        mapping = np.load(str(config.MAPPING_PATH), allow_pickle=True).tolist()
    except Exception as error:
        raise VectorStoreError(f"Could not read mapping {config.MAPPING_PATH}: {error}") from error
    store = VectorStore(index, [str(chunk_id) for chunk_id in mapping], signature)
    store.validate()
    return store


_cache_lock = threading.Lock()
_cached_store = None


def get_store():
    """Return the current store, reloading only when the files changed."""
    global _cached_store
    signature = (_file_signature(config.FAISS_INDEX_PATH), _file_signature(config.MAPPING_PATH))
    with _cache_lock:
        if _cached_store is None or _cached_store.signature != signature:
            start = time.time()
            _cached_store = load_from_disk()
            logger.info("Vector store loaded: %d vectors (%.2fs)", _cached_store.count, time.time() - start)
        return _cached_store


def invalidate_cache():
    global _cached_store
    with _cache_lock:
        _cached_store = None


@contextmanager
def override_paths(index_path, mapping_path, meta_path=None):
    """Temporarily read a different FAISS index/mapping (experiment variants
    such as embedding ablations). Restores the configured paths afterwards."""
    saved = (config.FAISS_INDEX_PATH, config.MAPPING_PATH, config.INDEX_META_PATH)
    config.FAISS_INDEX_PATH, config.MAPPING_PATH = index_path, mapping_path
    config.INDEX_META_PATH = meta_path or type(saved[2])(str(index_path) + ".meta.json")
    invalidate_cache()
    try:
        yield
    finally:
        config.FAISS_INDEX_PATH, config.MAPPING_PATH, config.INDEX_META_PATH = saved
        invalidate_cache()


def build_index(vectors, chunk_ids, index_path, mapping_path):
    """Write a standalone index (used for experiment variants only)."""
    index = _new_index()
    if len(vectors):
        index.add(np.asarray(vectors, dtype="float32"))
    faiss.write_index(index, str(index_path))
    with open(mapping_path, "wb") as handle:
        np.save(handle, np.array(list(chunk_ids), dtype=object), allow_pickle=True)
    meta_path = str(index_path) + ".meta.json"
    with open(meta_path, "w", encoding="utf-8") as handle:
        json.dump(expected_meta(len(chunk_ids)), handle, indent=2)


@contextmanager
def write_lock(timeout=600):
    lock = FileLock(str(config.FAISS_INDEX_PATH) + ".lock", timeout=timeout)
    with lock:
        yield


def _write_temp(store):
    index_tmp = str(config.FAISS_INDEX_PATH) + ".tmp"
    mapping_tmp = str(config.MAPPING_PATH) + ".tmp"
    faiss.write_index(store.index, index_tmp)
    with open(mapping_tmp, "wb") as handle:
        np.save(handle, np.array(store.mapping, dtype=object), allow_pickle=True)
    return index_tmp, mapping_tmp


def _discard(*paths):
    for path in paths:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


def _write_meta(count):
    tmp = str(config.INDEX_META_PATH) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(expected_meta(count), handle, indent=2)
    os.replace(tmp, config.INDEX_META_PATH)


def _remove_from(store, chunk_ids):
    """Remove chunk_ids from an in-memory store. Returns how many were in it."""
    removed = {store.position_of[c] for c in chunk_ids if c in store.position_of}
    if removed:
        store.index.remove_ids(np.asarray(sorted(removed), dtype="int64"))
        store.mapping = [c for p, c in enumerate(store.mapping) if p not in removed]
        store.position_of = {c: p for p, c in enumerate(store.mapping)}
    return len(removed)


def append_and_commit(vectors, chunk_ids, commit, remove=()):
    """Append vectors for chunk_ids and persist, calling commit() (the
    PostgreSQL commit) only after the new FAISS/mapping files are staged.
    Vectors of the chunk ids in remove are dropped in the same step, so a
    reindexed document is never half replaced.

    Must be called while holding write_lock().
    """
    vectors = np.asarray(vectors, dtype="float32")
    if len(vectors) != len(chunk_ids):
        raise VectorStoreError("vector/chunk id count mismatch")
    if len(vectors) and vectors.shape[1] != config.EMBEDDING_DIMENSION:
        raise VectorStoreError(f"vector dimension {vectors.shape[1]} != {config.EMBEDDING_DIMENSION}")

    store = load_from_disk()
    before = store.count
    _remove_from(store, remove)
    duplicates = [chunk_id for chunk_id in chunk_ids if chunk_id in store.position_of]
    if duplicates:
        raise VectorStoreError(f"{len(duplicates)} chunk ids already indexed, e.g. {duplicates[0]}")

    start = time.time()
    if len(vectors):
        store.index.add(vectors)
        store.mapping.extend(chunk_ids)
    index_tmp, mapping_tmp = _write_temp(store)
    try:
        commit()
    except Exception:
        _discard(index_tmp, mapping_tmp)
        raise
    os.replace(index_tmp, config.FAISS_INDEX_PATH)
    os.replace(mapping_tmp, config.MAPPING_PATH)
    _write_meta(store.count)
    invalidate_cache()
    logger.info("FAISS: %d -> %d vectors persisted (%.2fs)", before, store.count, time.time() - start)
    return store.count


def remove_chunk_ids(chunk_ids, commit):
    """Remove vectors for chunk_ids (explicit admin action only)."""
    store = load_from_disk()
    removed = _remove_from(store, chunk_ids)
    index_tmp, mapping_tmp = _write_temp(store)
    try:
        commit()
    except Exception:
        _discard(index_tmp, mapping_tmp)
        raise
    os.replace(index_tmp, config.FAISS_INDEX_PATH)
    os.replace(mapping_tmp, config.MAPPING_PATH)
    _write_meta(store.count)
    invalidate_cache()
    return removed


def write_meta_for_existing():
    """Record the configured model for an index built before metadata existed."""
    store = load_from_disk()
    _write_meta(store.count)
    return read_meta()


def diagnose(session=None):
    """Full consistency report. Returns {"ok": bool, "checks": [...]}."""
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    index_exists = config.FAISS_INDEX_PATH.exists()
    mapping_exists = config.MAPPING_PATH.exists()
    if not index_exists and not mapping_exists and session is not None:
        # A new installation: the index files are created by the first ingestion.
        from backend.models import Chunk

        if session.query(Chunk.id).first() is None:
            note = "not created yet: the first ingested document creates it"
            add("faiss_index_exists", True, f"{config.FAISS_INDEX_PATH} ({note})")
            add("mapping_exists", True, f"{config.MAPPING_PATH} ({note})")
            return {"ok": True, "empty": True, "checks": checks}
    add("faiss_index_exists", index_exists, str(config.FAISS_INDEX_PATH))
    add("mapping_exists", mapping_exists, str(config.MAPPING_PATH))
    if not (index_exists and mapping_exists):
        return {"ok": False, "checks": checks}

    try:
        index = faiss.read_index(str(config.FAISS_INDEX_PATH))
        add("faiss_readable", True, f"{type(index).__name__}, {index.ntotal} vectors")
    except Exception as error:
        add("faiss_readable", False, str(error))
        return {"ok": False, "checks": checks}
    try:
        mapping = [str(c) for c in np.load(str(config.MAPPING_PATH), allow_pickle=True).tolist()]
        add("mapping_readable", True, f"{len(mapping)} ids")
    except Exception as error:
        add("mapping_readable", False, str(error))
        return {"ok": False, "checks": checks}

    add("count_matches", index.ntotal == len(mapping), f"faiss={index.ntotal} mapping={len(mapping)}")
    add("mapping_unique", len(set(mapping)) == len(mapping), f"{len(mapping) - len(set(mapping))} duplicates")
    add("dimension_matches", index.d == config.EMBEDDING_DIMENSION,
        f"faiss={index.d} configured={config.EMBEDDING_DIMENSION}")

    meta = read_meta()
    if meta is None:
        add("index_model_metadata", False,
            "no metadata sidecar; run `python -m backend.manage write-meta` if the index was built with the configured model")
    else:
        problems = meta_problems(meta)
        add("index_model_metadata", not problems, "; ".join(problems) or f"built with {meta['embedding_model']}")

    if session is not None:
        from backend.models import Chunk

        db_ids = {row[0] for row in session.query(Chunk.chunk_id).all()}
        mapped = set(mapping)
        missing_in_db = sorted(mapped - db_ids)
        missing_in_faiss = sorted(db_ids - mapped)
        add("mapping_ids_in_postgres", not missing_in_db,
            f"{len(missing_in_db)} mapped ids missing from PostgreSQL" + (f", e.g. {missing_in_db[:3]}" if missing_in_db else ""))
        add("postgres_chunks_indexed", not missing_in_faiss,
            f"{len(missing_in_faiss)} PostgreSQL chunks without vectors" + (f", e.g. {missing_in_faiss[:3]}" if missing_in_faiss else ""))

    return {"ok": all(check["ok"] for check in checks), "checks": checks}
