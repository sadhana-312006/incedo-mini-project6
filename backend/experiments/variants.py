"""Variant indexes for embedding-level ablations.

raw_content:           every element represented by its raw content only (no
                       section path, caption or context prefix) for both the
                       dense index and BM25.
no_image_description:  figures represented without the vision-model
                       description line; all other elements unchanged.

Variants are built from the stored PostgreSQL elements (no PDF re-parsing),
cached per run directory, and only unchanged vectors are copied from the
production index.
"""

from contextlib import contextmanager

import numpy as np

from backend import config, element_types as m, vector_store
from backend.lexical import set_text_override

logger = config.get_logger("structrag.experiments.variants")


def variant_texts(name):
    """{chunk_id: text} for the variant, covering every chunk in PostgreSQL."""
    from backend.models import Chunk, SessionLocal

    session = SessionLocal()
    try:
        rows = session.query(Chunk.chunk_id, Chunk.chunk_type, Chunk.content, Chunk.search_text).all()
    finally:
        session.close()
    texts = {}
    for row in rows:
        original = row.search_text or row.content
        if name == "raw_content":
            texts[row.chunk_id] = row.content
        elif name == "no_image_description":
            if row.chunk_type == m.IMAGE and row.search_text:
                texts[row.chunk_id] = "\n".join(line for line in row.search_text.splitlines()
                                                if not line.startswith("Description:"))
            else:
                texts[row.chunk_id] = original
        else:
            raise ValueError(f"unknown index variant {name!r}")
    return texts, {row.chunk_id: row.search_text or row.content for row in rows}


def build_variant(name, folder):
    from backend.embeddings import encode_passages

    folder.mkdir(parents=True, exist_ok=True)
    index_path, mapping_path = folder / f"{name}.bin", folder / f"{name}.npy"
    texts, originals = variant_texts(name)
    if index_path.exists() and mapping_path.exists():
        return index_path, mapping_path, texts
    store = vector_store.get_store()
    chunk_ids = list(store.mapping)
    changed = [c for c in chunk_ids if texts.get(c, originals.get(c)) != originals.get(c)]
    logger.info("Building variant %s: re-embedding %d of %d elements", name, len(changed), len(chunk_ids))
    vectors = store.index.reconstruct_n(0, store.count) if store.count else np.zeros((0, config.EMBEDDING_DIMENSION))
    if changed:
        new = encode_passages([texts[c] for c in changed])
        for chunk_id, vector in zip(changed, new):
            vectors[store.position_of[chunk_id]] = vector
    vector_store.build_index(vectors, chunk_ids, index_path, mapping_path)
    return index_path, mapping_path, texts


@contextmanager
def variant_context(name, folder):
    index_path, mapping_path, texts = build_variant(name, folder / name)
    set_text_override(name, texts)
    try:
        with vector_store.override_paths(index_path, mapping_path):
            yield
    finally:
        set_text_override(None, None)
