"""Flat-chunk baselines (no document structure).

Content: the same text StructRAG extracted with Docling (including OCR for
scanned or slide pages, table contents flattened, figure caption/description/
OCR), concatenated per page in reading order. Table rows and captions are
skipped because their text is already contained in the table/figure. This
makes the baselines see *identical content* to StructRAG, so differences
come from structure-awareness alone, not from OCR. If a document is not in
the index, the PDF text layer (PyMuPDF) is used instead (recorded in the trace).

Each page's text is cut into fixed 1000-character windows with 150-character
overlap. Modes:
  naive         dense retrieval, top-k                               (B1)
  dense_rerank  dense top-20 -> cross-encoder -> top-k               (B2)
  hybrid        dense top-30 + BM25 top-30 -> RRF -> cross-encoder -> top-k  (B3)
The same embedding model, reranker, LLM and prompt as StructRAG are used, so
differences come from structure-awareness only.
"""

import hashlib
import time

import faiss
import fitz
import numpy as np

from backend import config
from backend.lexical import BM25

CHUNK_CHARS = 1000
OVERLAP = 150


def page_texts_from_index(path):
    """{page: text} from the elements StructRAG stored for this PDF, in
    reading order, or None if the document is not indexed."""
    import os

    from backend import element_types as m
    from backend.models import Chunk, SessionLocal

    session = SessionLocal()
    try:
        rows = (session.query(Chunk.page_number, Chunk.chunk_type, Chunk.content)
                .filter(Chunk.source_file == os.path.realpath(path))
                .order_by(Chunk.chunk_index).all())
    finally:
        session.close()
    if not rows:
        return None
    pages = {}
    for page, chunk_type, content in rows:
        if chunk_type in (m.TABLE_ROW, m.CAPTION) or page is None or not content:
            continue
        pages.setdefault(page, []).append(content)
    return {page: "\n".join(parts) for page, parts in pages.items()}


def page_texts_from_pdf(path):
    with fitz.open(path) as pdf:
        return {number: page.get_text("text") for number, page in enumerate(pdf, start=1)}


def chunk_pdf(path, chunk_chars=CHUNK_CHARS, overlap=OVERLAP):
    """Returns (chunks, content_source) where content_source is "index" or "pdf_text_layer"."""
    texts = page_texts_from_index(path)
    source = "index"
    if texts is None:
        texts, source = page_texts_from_pdf(path), "pdf_text_layer"
    chunks = []
    for page_number in sorted(texts):
        text = " ".join(texts[page_number].split())
        position = 0
        while position < len(text):
            piece = text[position:position + chunk_chars]
            if piece.strip():
                chunks.append({"source_file": str(path), "page_number": page_number, "content": piece})
            position += chunk_chars - overlap
    return chunks, source


class FlatIndex:
    """Flat chunks of a set of PDFs with a dense index and a BM25 index."""

    def __init__(self, pdf_paths):
        from backend.embeddings import encode_passages

        start = time.time()
        self.chunks, vectors, self.content_source = [], [], {}
        for path in pdf_paths:
            chunks, source = chunk_pdf(path)
            self.content_source[str(path)] = source
            for i, chunk in enumerate(chunks):
                chunk["chunk_id"] = f"flat::{hashlib.sha1(str(path).encode()).hexdigest()[:8]}::{i}"
            vectors.append(self._vectors(path, chunks, encode_passages))
            self.chunks.extend(chunks)
        self.index = faiss.IndexFlatIP(config.EMBEDDING_DIMENSION)
        if vectors and self.chunks:
            self.index.add(np.vstack(vectors).astype("float32"))
        self.bm25 = BM25([c["content"] for c in self.chunks])
        self.by_file = {}
        for position, chunk in enumerate(self.chunks):
            self.by_file.setdefault(chunk["source_file"], []).append(position)
        self.build_seconds = round(time.time() - start, 2)

    @staticmethod
    def _vectors(path, chunks, encode):
        # Keyed by the chunk texts themselves, so a change of content source
        # or chunking can never reuse stale vectors.
        digest = hashlib.sha256("\x00".join(c["content"] for c in chunks).encode("utf-8")).hexdigest()[:20]
        cache = config.DATA_DIR / "baseline" / f"{digest}_{len(chunks)}.npy"
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.exists():
            return np.load(cache)
        vectors = encode([c["content"] for c in chunks]) if chunks else np.zeros((0, config.EMBEDDING_DIMENSION), "float32")
        np.save(cache, vectors)
        return vectors

    def _allowed(self, files):
        if not files:
            return None
        return {p for f in files for p in self.by_file.get(str(f), [])}

    def _dense(self, query, k, allowed):
        from backend.embeddings import encode_query

        vector = encode_query(query)
        if allowed is None:
            scores, indices = self.index.search(vector, min(k, self.index.ntotal))
            return [(int(i), float(s)) for i, s in zip(indices[0], scores[0]) if i >= 0]
        ids = np.asarray(sorted(allowed), dtype="int64")
        params = faiss.SearchParameters(sel=faiss.IDSelectorBatch(ids))
        scores, indices = self.index.search(vector, min(k, len(ids)), params=params)
        return [(int(i), float(s)) for i, s in zip(indices[0], scores[0]) if i >= 0]

    def _bm25(self, query, k, allowed):
        scored = self.bm25.scores(query)
        hits = [(i, s) for i, s in scored.items() if allowed is None or i in allowed]
        return sorted(hits, key=lambda x: x[1], reverse=True)[:k]

    def retrieve(self, query, mode, files=None, top_k=5):
        """Returns (evidence, ranking, trace, timings) in the StructRAG formats."""
        from backend.embeddings import get_reranker
        from backend.retrieval import rrf_fuse

        allowed = self._allowed(files)
        timings = {}
        trace = {"mode": mode, "channels": {},
                 "content_source": {str(f): self.content_source.get(str(f)) for f in (files or [])}}
        if allowed is not None and not allowed:
            trace["ranking"], trace["selection"] = [], {"method": "topk", "decisions": []}
            trace["warning"] = "no text chunks for the selected documents"
            return [], [], trace, {"retrieval": 0.0, "rerank": 0.0}
        start = time.time()
        if mode in ("naive", "bm25"):
            # Single-channel baselines without reranking: dense only, or lexical (BM25) only.
            if mode == "naive":
                ranked = [(i, s) for i, s in self._dense(query, config.DENSE_CANDIDATES, allowed)]
            else:
                ranked = self._bm25(query, config.BM25_CANDIDATES, allowed)
            trace["channels"]["dense" if mode == "naive" else "bm25"] = [
                {"rank": r, "chunk_id": self.chunks[i]["chunk_id"], "score": round(s, 4)}
                for r, (i, s) in enumerate(ranked, start=1)]
            timings["retrieval"] = round(time.time() - start, 3)
            timings["rerank"] = 0.0
        else:
            dense = self._dense(query, 20 if mode == "dense_rerank" else config.DENSE_CANDIDATES, allowed)
            trace["channels"]["dense"] = [{"rank": r, "chunk_id": self.chunks[i]["chunk_id"], "score": round(s, 4)}
                                          for r, (i, s) in enumerate(dense, start=1)]
            pool = [i for i, _ in dense]
            if mode == "hybrid":
                lexical = self._bm25(query, config.BM25_CANDIDATES, allowed)
                trace["channels"]["bm25"] = [{"rank": r, "chunk_id": self.chunks[i]["chunk_id"], "score": round(s, 4)}
                                             for r, (i, s) in enumerate(lexical, start=1)]
                fused = rrf_fuse({"dense": pool, "bm25": [i for i, _ in lexical]}, {"dense": 1.0, "bm25": 1.0})
                pool = [i for i, _, _ in fused][:config.RERANK_CANDIDATES]
            timings["retrieval"] = round(time.time() - start, 3)
            start = time.time()
            try:
                scores = get_reranker().predict([[query, self.chunks[i]["content"]] for i in pool],
                                                show_progress_bar=False) if pool else []
                ranked = sorted(zip(pool, (float(s) for s in scores)), key=lambda x: x[1], reverse=True)
            except Exception as error:
                trace["warning"] = f"reranker failed: {error}"
                ranked = [(i, 0.0) for i in pool]
            timings["rerank"] = round(time.time() - start, 3)

        ranking = [{"rank": r, "chunk_id": self.chunks[i]["chunk_id"],
                    "file": self.chunks[i]["source_file"].replace("\\", "/").split("/")[-1],
                    "page": self.chunks[i]["page_number"], "type": "FlatChunk", "score": round(s, 4)}
                   for r, (i, s) in enumerate(ranked, start=1)]
        evidence = [self._evidence(number, i) for number, (i, _) in enumerate(ranked[:top_k], start=1)]
        trace["ranking"] = ranking
        trace["selection"] = {"method": "topk", "decisions": [
            {"chunk_id": row["chunk_id"], "decision": "kept" if row["rank"] <= top_k else "dropped",
             "reason": "top_k" if row["rank"] <= top_k else "max_items_reached"} for row in ranking]}
        return evidence, ranking, trace, timings

    def _evidence(self, number, position):
        from backend.retrieval import ChunkView, citation_for

        chunk = self.chunks[position]
        view = ChunkView(id=position, chunk_id=chunk["chunk_id"], document_id=None, source_file=chunk["source_file"],
                         page_number=chunk["page_number"], chunk_index=position, chunk_type="TextItem", section="",
                         content=chunk["content"], search_text="", title="", metadata_json={}, image_path=None)
        return {"number": number, "chunk": view, "retrieved_content": chunk["content"], "score": None,
                "rerank_score": None, "retrieval_sources": ["flat"], "relation": None, "expanded_from": None,
                "matched_rows": [], "citation": citation_for(view)}
