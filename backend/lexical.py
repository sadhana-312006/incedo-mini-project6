"""Okapi BM25 lexical retrieval over the chunk corpus stored in PostgreSQL.

The tokenizer keeps technical identifiers intact ("p-256", "chacha20-poly1305",
"e-102") and additionally indexes their parts and a joined form ("p256"), so
exact model numbers, error codes and part numbers match reliably.
"""

import math
import re
import threading
from collections import Counter, defaultdict
from types import SimpleNamespace

from sqlalchemy import func

from backend import config

logger = config.get_logger("structrag.lexical")

_TOKEN = re.compile(r"[a-z0-9]+(?:[-_./:][a-z0-9]+)*")
_SEPARATORS = re.compile(r"[-_./:]")

STOPWORDS = frozenset("""
a an and are as at be by for from has have how in into is it its of on or that the
their them there these this those to was were what when where which who why will with
does do did can could should would about explain describe tell me show give list
""".split())


def tokenize(text):
    tokens = []
    for raw in _TOKEN.findall((text or "").lower()):
        if _SEPARATORS.search(raw):
            tokens.append(raw)
            tokens.append(_SEPARATORS.sub("", raw))
            tokens.extend(part for part in _SEPARATORS.split(raw) if part)
        else:
            tokens.append(raw)
    return [token for token in tokens if token not in STOPWORDS]


class BM25:
    def __init__(self, documents, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.lengths = []
        self.postings = defaultdict(list)
        for index, text in enumerate(documents):
            tokens = tokenize(text)
            self.lengths.append(len(tokens))
            for token, count in Counter(tokens).items():
                self.postings[token].append((index, count))
        self.size = len(self.lengths)
        self.average_length = (sum(self.lengths) / self.size) if self.size else 0.0

    def idf(self, token):
        frequency = len(self.postings.get(token, ()))
        return math.log(1 + (self.size - frequency + 0.5) / (frequency + 0.5))

    def scores(self, query):
        """Return {document_index: score} for documents sharing a term."""
        result = defaultdict(float)
        if not self.size:
            return result
        for token in set(tokenize(query)):
            postings = self.postings.get(token)
            if not postings:
                continue
            idf = self.idf(token)
            for index, count in postings:
                norm = self.k1 * (1 - self.b + self.b * self.lengths[index] / (self.average_length or 1))
                result[index] += idf * count * (self.k1 + 1) / (count + norm)
        return result


class Catalog:
    """In-memory view of every chunk: BM25 index plus the per-chunk facts
    retrieval needs for filtering (type, document, labels) without extra
    queries. Rebuilt only when the chunks table changes."""

    def __init__(self, rows):
        self.chunk_ids = [row.chunk_id for row in rows]
        self.info = {
            row.chunk_id: {
                "chunk_type": row.chunk_type,
                "document_id": row.document_id,
                "source_file": row.source_file,
                "labels": list(row.labels or []),
            }
            for row in rows
        }
        self.by_type = defaultdict(list)
        self.by_label = defaultdict(list)
        # (document_id, page) -> chunk ids in reading order; last page per document
        self.by_page = defaultdict(list)
        self.last_page = {}
        for row in sorted(rows, key=lambda r: (r.document_id or "", r.chunk_index or 0)):
            self.by_type[row.chunk_type].append(row.chunk_id)
            for label in row.labels or []:
                self.by_label[label].append(row.chunk_id)
            if row.page_number is not None:
                self.by_page[(row.document_id, row.page_number)].append(row.chunk_id)
                self.last_page[row.document_id] = max(self.last_page.get(row.document_id, 0), row.page_number)
        self.bm25 = BM25([row.text or "" for row in rows])

    def search(self, query, k, allowed=None):
        scored = self.bm25.scores(query)
        results = [(self.chunk_ids[i], s) for i, s in scored.items()
                   if allowed is None or self.chunk_ids[i] in allowed]
        results.sort(key=lambda item: item[1], reverse=True)
        return results[:k]


_lock = threading.Lock()
_catalog = None
_signature = None
# Experiment hook: {"name": str, "texts": {chunk_id: text}} replaces the indexed
# text of those chunks (e.g. the "no contextual text" ablation).
_text_override = None


def set_text_override(name=None, texts=None):
    global _text_override
    with _lock:
        _text_override = {"name": name, "texts": texts} if texts is not None else None


def get_catalog(session):
    from backend.models import Chunk

    global _catalog, _signature
    signature = tuple(session.query(func.count(Chunk.id), func.max(Chunk.id)).one())
    signature += ((_text_override or {}).get("name"),)
    with _lock:
        if _catalog is None or signature != _signature:
            rows = session.query(
                Chunk.chunk_id, Chunk.chunk_type, Chunk.document_id, Chunk.source_file,
                Chunk.page_number, Chunk.chunk_index,
                func.coalesce(Chunk.search_text, Chunk.content).label("text"),
                Chunk.metadata_json["labels"].label("labels"),
            ).all()
            if _text_override:
                texts = _text_override["texts"]
                rows = [SimpleNamespace(**dict(row._asdict(), text=texts.get(row.chunk_id, row.text))) for row in rows]
            _catalog = Catalog(rows)
            _signature = signature
            logger.info("Lexical catalog built over %d chunks", len(rows))
        return _catalog
