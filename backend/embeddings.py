"""Process-wide model singletons: the BGE embedder and the cross-encoder."""

import threading
import time

import numpy as np

from backend import config

logger = config.get_logger("structrag.embeddings")

_lock = threading.Lock()
_embedder = None


def get_embedder():
    global _embedder
    if _embedder is None:
        with _lock:
            if _embedder is None:
                from sentence_transformers import SentenceTransformer

                start = time.time()
                model = SentenceTransformer(config.EMBEDDING_MODEL)
                get_dimension = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
                dimension = get_dimension()
                if dimension != config.EMBEDDING_DIMENSION:
                    raise RuntimeError(
                        f"Embedding model {config.EMBEDDING_MODEL} produces {dimension}-d vectors "
                        f"but EMBEDDING_DIMENSION={config.EMBEDDING_DIMENSION}."
                    )
                logger.info("Loaded embedding model %s (%dd) in %.1fs",
                            config.EMBEDDING_MODEL, dimension, time.time() - start)
                _embedder = model
    return _embedder


_rerankers = {}


def get_reranker(model_name=None):
    """Cross-encoder, loaded once per model name (default: config.RERANKER_MODEL)."""
    name = model_name or config.RERANKER_MODEL
    if name not in _rerankers:
        with _lock:
            if name not in _rerankers:
                from sentence_transformers import CrossEncoder

                start = time.time()
                _rerankers[name] = CrossEncoder(name)
                logger.info("Loaded reranker %s in %.1fs", name, time.time() - start)
    return _rerankers[name]


def _normalize(vectors):
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return vectors / norms


def encode_passages(texts):
    """Embed document elements. Returns float32 array of shape (n, dim)."""
    if not texts:
        return np.zeros((0, config.EMBEDDING_DIMENSION), dtype="float32")
    model = get_embedder()
    vectors = model.encode(
        [f"{config.EMBEDDING_PASSAGE_PREFIX}{text}" for text in texts],
        batch_size=config.EMBEDDING_BATCH_SIZE,
        show_progress_bar=False,
    )
    return _normalize(np.asarray(vectors, dtype="float32"))


def encode_query(query):
    model = get_embedder()
    vector = model.encode(f"{config.EMBEDDING_QUERY_PREFIX}{query}", show_progress_bar=False)
    return _normalize(np.asarray([vector], dtype="float32"))
