"""StructRAG retrieval.

query analysis -> candidate retrieval (dense, BM25, table, image, structural)
-> reciprocal rank fusion -> cross-encoder reranking -> promotion of table
rows / captions to their parent element -> controlled structural expansion
-> adaptive evidence selection under a context budget.

FAISS positions are resolved through the mapping to chunk_ids, and chunk_ids
to PostgreSQL rows in one batched query per stage.
"""

import math
import os
import re
import time
from dataclasses import dataclass, field

from sqlalchemy import or_

from backend import config
from backend import models as m
from backend import vector_store
from backend.embeddings import encode_query, get_reranker
from backend.lexical import get_catalog, tokenize
from backend.models import Chunk, Document, Relationship, SessionLocal
from backend.retrieval_settings import RetrievalSettings
from backend.serializers import normalize_number, table_markdown

logger = config.get_logger("structrag.retrieval")


class RetrievalError(RuntimeError):
    pass


# --- Data holders ---------------------------------------------------------------

@dataclass
class ChunkView:
    """Detached, read-only copy of a chunk row (attribute-compatible with the
    ORM object the original UI code used)."""
    id: int
    chunk_id: str
    document_id: str
    source_file: str
    page_number: int
    chunk_index: int
    chunk_type: str
    section: str
    content: str
    search_text: str
    title: str
    metadata_json: dict
    image_path: str

    @classmethod
    def from_row(cls, row):
        metadata = row.metadata_json or {}
        return cls(
            id=row.id, chunk_id=row.chunk_id, document_id=row.document_id, source_file=row.source_file,
            page_number=row.page_number, chunk_index=row.chunk_index, chunk_type=row.chunk_type,
            section=row.section or metadata.get("section", "") or "", content=row.content or "",
            search_text=row.search_text or "", title=row.title or "", metadata_json=metadata,
            image_path=row.image_path,
        )

    @property
    def filename(self):
        return os.path.basename(self.source_file or "")

    @property
    def section_path(self):
        path = self.metadata_json.get("section_path") or []
        return " > ".join(path) if path else self.section


@dataclass(eq=False)  # candidates are compared by identity
class Candidate:
    chunk: ChunkView
    fused_score: float = 0.0
    sources: list = field(default_factory=list)
    rerank_score: float = None
    relation: str = None
    expanded_from: str = None
    matched_rows: set = field(default_factory=set)
    absorbed: list = field(default_factory=list)
    # v2 structural relevance / evidence packaging
    element_score: float = None      # reranker score before structural relevance
    region: str = None               # structural region id
    region_score: float = None       # log-sum-exp score of the region (S2)
    block_text: str = None           # assembled structural context block (F4)
    block_members: list = field(default_factory=list)
    block_bbox: dict = None          # union of the block members' boxes (same page)
    block_images: list = field(default_factory=list)   # image files of figures inside the block

    @property
    def score(self):
        return self.rerank_score if self.rerank_score is not None else self.fused_score


@dataclass
class QueryAnalysis:
    query: str
    wants_table: bool
    wants_image: bool
    identifiers: list
    references: list
    pages: list = field(default_factory=list)   # S3: referenced pages; -1 = last page


_TABLE_WORDS = re.compile(
    r"\b(tables?|tabular|rows?|columns?|compare|comparison|versus|vs\.?|highest|lowest|fastest|slowest|"
    r"maximum|minimum|values?|scenarios?|results?)\b", re.IGNORECASE)
_IMAGE_WORDS = re.compile(
    r"\b(fig(?:ure)?s?\.?|diagrams?|images?|pictures?|charts?|graphs?|plots?|flow\s?charts?|illustrat\w*|"
    r"architecture|shown|depicted|depicts|drawings?|schematics?|visual\w*)\b", re.IGNORECASE)
_IDENTIFIER = re.compile(r"\b(?=[\w.\-]*\d)[A-Za-z][\w.\-]*\d[\w.\-]*\b|\b\d+[A-Za-z][\w\-]*\b|\b[A-Z]{2,}[\w\-]*\b")
_QUERY_REFERENCE = [
    ("figure", re.compile(r"\bfig(?:ure)?\.?\s*(\d+)", re.IGNORECASE)),
    ("table", re.compile(r"\btable\s+([IVXLCDM]+|\d+)\b", re.IGNORECASE)),
    ("section", re.compile(r"\bsection\s+([IVXLC]+|\d+(?:\.\d+)*)\b", re.IGNORECASE)),
]


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
             "eighth": 8, "ninth": 9, "tenth": 10}
_PAGE_WORDS = r"(?:page|slide|sheet)"


def layout_pages(query):
    """S3: pages a question points at by position.
    'first page' / 'cover' / 'front page' / 'title page' -> 1; 'last page' /
    'back cover' / 'final page' -> -1 (last); 'second page' -> 2;
    'page 5' / 'slide 5' / 'p. 5' -> 5."""
    text = query.lower()
    pages = []
    if re.search(r"\b(cover|front page|title page)\b", text) and not re.search(r"\bback cover\b", text):
        pages.append(1)
    if re.search(r"\b(last|final|back)\s+(?:page|slide|cover)\b", text):
        pages.append(-1)
    for word, number in _ORDINALS.items():
        if re.search(rf"\b{word}\s+{_PAGE_WORDS}\b", text):
            pages.append(number)
    for match in re.finditer(rf"\b(?:{_PAGE_WORDS}|p\.)\s*(\d{{1,4}})\b", text):
        pages.append(int(match.group(1)))
    return sorted(set(pages))


def analyze_query(query):
    references = []
    for kind, pattern in _QUERY_REFERENCE:
        for match in pattern.finditer(query):
            number = normalize_number(match.group(1))
            if number:
                references.append(f"{kind}:{number}")
    return QueryAnalysis(
        query=query,
        wants_table=bool(_TABLE_WORDS.search(query)) or any(r.startswith("table:") for r in references),
        wants_image=bool(_IMAGE_WORDS.search(query)) or any(r.startswith("figure:") for r in references),
        identifiers=sorted(set(_IDENTIFIER.findall(query))),
        references=references,
        pages=layout_pages(query),
    )


# --- Helpers ----------------------------------------------------------------------

def fetch_chunks(session, chunk_ids):
    """One query for many chunk ids -> {chunk_id: ChunkView}."""
    chunk_ids = list(dict.fromkeys(chunk_ids))
    if not chunk_ids:
        return {}
    rows = session.query(Chunk).filter(Chunk.chunk_id.in_(chunk_ids)).all()
    return {row.chunk_id: ChunkView.from_row(row) for row in rows}


def rrf_fuse(channels, weights, k=None):
    """Reciprocal Rank Fusion: score(d) = sum_c w_c / (k + rank_c(d)).

    channels: {name: [chunk_id, ...] best first}. Returns
    [(chunk_id, score, [channel names])] best first."""
    k = k or config.RRF_K
    scores, provenance = {}, {}
    for name, ranked in channels.items():
        weight = weights.get(name, 1.0)
        for rank, chunk_id in enumerate(ranked, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k + rank)
            provenance.setdefault(chunk_id, [])
            if name not in provenance[chunk_id]:
                provenance[chunk_id].append(name)
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [(chunk_id, score, provenance[chunk_id]) for chunk_id, score in ordered]


def _token_set(text):
    return set(tokenize(text))


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def structural_windows(session, candidates, settings):
    """F1: text around each candidate for the reranker. On sparse (slide-like)
    pages the whole page; otherwise the previous and next elements in reading
    order. Returns {chunk_id: (before, after)}."""
    windows = {}
    members = _page_members(session, candidates)
    sparse = {key: views for key, views in members.items() if len(views) <= settings.sparse_page_elements}
    dense_ids = [c.chunk.chunk_id for c in candidates
                 if (c.chunk.document_id, c.chunk.page_number) not in sparse]
    edges = _relationships(session, dense_ids, [m.PREVIOUS, m.NEXT]) if dense_ids else []
    neighbours = fetch_chunks(session, {t for _, t, _ in edges})
    previous = {s: neighbours[t].content for s, t, r in edges if r == m.PREVIOUS and t in neighbours}
    following = {s: neighbours[t].content for s, t, r in edges if r == m.NEXT and t in neighbours}
    half = settings.window_chars // 2
    for candidate in candidates:
        chunk = candidate.chunk
        page = sparse.get((chunk.document_id, chunk.page_number))
        if page:
            before = " ".join(v.content for v in page if v.chunk_index < chunk.chunk_index)[-half:]
            after = " ".join(v.content for v in page if v.chunk_index > chunk.chunk_index)[:half]
        else:
            before = (previous.get(chunk.chunk_id) or "")[-half:]
            after = (following.get(chunk.chunk_id) or "")[:half]
        windows[chunk.chunk_id] = (before, after)
    return windows


def rerank_text(chunk, window=None):
    """Reranker input. With a structural window (F1) the element is shown with
    the text that surrounds it on the page."""
    metadata = chunk.metadata_json
    kind = chunk.chunk_type
    if window and any(window):
        before, after = window
        core = chunk.content[:1200]
        if kind == m.IMAGE:
            core = f"Figure: {metadata.get('caption', '')} {metadata.get('description', '')}"[:1200]
        elif kind == m.TABLE:
            core = f"Table: {metadata.get('title', '')}\n{chunk.content[:1000]}"
        return f"SECTION:\n{chunk.section_path}\n\nCONTENT:\n{before}\n{core}\n{after}".strip()
    if kind == m.TABLE:
        body = f"Table: {metadata.get('title', '')}\n{chunk.content[:1500]}"
    elif kind == m.TABLE_ROW:
        body = f"Table: {metadata.get('table_title', '')}\n{chunk.content}"
    elif kind == m.IMAGE:
        body = (f"Figure: {metadata.get('caption', '')}\n{metadata.get('description', '')}\n"
                f"{metadata.get('ocr_text', '')[:300]}\n{metadata.get('context_before', '')[:300]}")
        if not metadata.get("caption") and not metadata.get("description"):
            body = chunk.content[:1500]
    else:
        body = chunk.content[:2000]
        if metadata.get("context_before") and kind in (m.TEXT, m.FORMULA, m.LIST):
            body = f"(preceded by: {metadata['context_before'][:400]})\n{body}"
    return f"SECTION:\n{chunk.section_path}\n\nCONTENT:\n{body}"


# --- Pipeline stages -----------------------------------------------------------------
#
# Every stage receives the RetrievalSettings in force and appends what it did
# to diagnostics["trace"], so each experiment result can be traced back to the
# individual decisions that produced it (see docs/research/METRICS.md).

def _scope(session, catalog, source_files, document_ids):
    """Return the allowed chunk_id set, or None for the whole corpus."""
    if not source_files and not document_ids:
        return None
    def normalize(path):
        # realpath expands Windows 8.3 short names and resolves links.
        return os.path.normcase(os.path.realpath(path))

    files = set(source_files or [])
    wanted = {normalize(f) for f in files}
    docs = set(document_ids or [])
    normalized_sources = {}
    allowed = set()
    for chunk_id, info in catalog.info.items():
        source = info["source_file"] or ""
        if source not in normalized_sources:
            normalized_sources[source] = normalize(source) if source else ""
        if info["document_id"] in docs or source in files or normalized_sources[source] in wanted:
            allowed.add(chunk_id)
    return allowed


def _positions(store, chunk_ids):
    return [store.position_of[c] for c in chunk_ids if c in store.position_of]


def interleave_fuse(channels):
    """Ablation of RRF: round-robin over channels in a fixed order, keeping the
    first occurrence of each chunk. Scores are 1/position (rank only)."""
    order = ["dense", "bm25", "table", "image", "structural", "layout"]
    lists = [channels[name] for name in order if name in channels]
    fused, provenance, position = [], {}, 0
    for rank in range(max((len(l) for l in lists), default=0)):
        for name, ranked in ((n, channels[n]) for n in order if n in channels):
            if rank < len(ranked):
                chunk_id = ranked[rank]
                provenance.setdefault(chunk_id, [])
                if name not in provenance[chunk_id]:
                    provenance[chunk_id].append(name)
                if chunk_id not in {c for c, _ in fused}:
                    position += 1
                    fused.append((chunk_id, 1.0 / position))
    return [(chunk_id, score, provenance[chunk_id]) for chunk_id, score in fused]


def gather_candidates(session, analysis, allowed, diagnostics, settings):
    timings, warnings, trace = diagnostics["timings"], diagnostics["warnings"], diagnostics["trace"]
    catalog = get_catalog(session)
    excluded = settings.exclude_types

    def admissible(chunk_id):
        if allowed is not None and chunk_id not in allowed:
            return False
        return not excluded or catalog.info.get(chunk_id, {}).get("chunk_type") not in excluded

    channels, channel_scores = {}, {}

    start = time.time()
    try:
        store = vector_store.get_store()
    except vector_store.VectorStoreError as error:
        raise RetrievalError(f"Vector store inconsistent: {error}") from error
    timings["faiss_load"] = round(time.time() - start, 3)

    needs_vector = settings.use_dense or settings.use_table_channel or settings.use_image_channel
    start = time.time()
    query_vector = None
    if needs_vector:
        try:
            query_vector = encode_query(analysis.query)
        except Exception as error:
            warnings.append(f"query embedding failed, dense retrieval skipped: {error}")
            logger.error("Query embedding failed: %s", error)
    timings["embedding"] = round(time.time() - start, 3)

    def dense_channel(name, ids, k):
        scope = None if ids is None else _positions(store, ids)
        hits = store.search(query_vector, k, scope)
        hits = [(chunk_id, similarity) for _, chunk_id, similarity in hits if admissible(chunk_id)]
        channels[name] = [chunk_id for chunk_id, _ in hits]
        channel_scores[name] = hits

    start = time.time()
    if query_vector is not None and store.count:
        if settings.use_dense:
            scope_ids = None if allowed is None and not excluded else [c for c in catalog.chunk_ids if admissible(c)]
            dense_channel("dense", scope_ids, settings.dense_candidates)
        for enabled, types, name in ((settings.use_table_channel, (m.TABLE, m.TABLE_ROW), "table"),
                                     (settings.use_image_channel, (m.IMAGE, m.CAPTION), "image")):
            if enabled:
                ids = [c for t in types for c in catalog.by_type.get(t, ()) if admissible(c)]
                if ids:
                    dense_channel(name, ids, settings.modality_candidates)
    timings["dense"] = round(time.time() - start, 3)

    start = time.time()
    if settings.use_bm25:
        hits = [(c, s) for c, s in catalog.search(analysis.query, settings.bm25_candidates * 2, allowed)
                if admissible(c)][:settings.bm25_candidates]
        channels["bm25"] = [c for c, _ in hits]
        channel_scores["bm25"] = hits
    timings["bm25"] = round(time.time() - start, 3)

    if settings.use_structural_channel:
        structural = []
        for label in analysis.references:
            structural.extend(c for c in catalog.by_label.get(label, []) if admissible(c))
        if structural:
            channels["structural"] = structural
            channel_scores["structural"] = [(c, None) for c in structural]

    if settings.layout_queries and analysis.pages:
        # S3: the question points at a position in the document ("first page",
        # "cover", "page 5", "last slide"): retrieve that page's elements.
        if allowed is not None:
            documents = {catalog.info[c]["document_id"] for c in allowed if c in catalog.info}
        else:
            documents = set(catalog.last_page)
        layout = []
        for document_id in sorted(d for d in documents if d):
            for page in analysis.pages:
                number = catalog.last_page.get(document_id) if page == -1 else page
                layout.extend(c for c in catalog.by_page.get((document_id, number), [])
                              if admissible(c) and catalog.info[c]["chunk_type"] != m.TABLE_ROW)
        if layout:
            channels["layout"] = layout[:40]
            channel_scores["layout"] = [(c, None) for c in layout[:40]]

    weights = {
        "dense": 1.0,
        "bm25": 1.5 if analysis.identifiers else 1.0,
        "table": 1.2 if analysis.wants_table else 0.5,
        "image": 1.2 if analysis.wants_image else 0.5,
        "structural": 2.0,
        "layout": 2.0,
    }
    if settings.fusion == "rrf":
        fused = rrf_fuse(channels, weights, k=settings.rrf_k)
    else:
        fused = interleave_fuse(channels)
    diagnostics["channel_counts"] = {name: len(ids) for name, ids in channels.items()}
    diagnostics["fused_candidates"] = len(fused)

    trace["channels"] = {
        name: [{"rank": rank, "chunk_id": c, "score": None if s is None else round(float(s), 4)}
               for rank, (c, s) in enumerate(hits, start=1)]
        for name, hits in channel_scores.items()
    }
    trace["fusion"] = {
        "method": settings.fusion,
        "weights": weights if settings.fusion == "rrf" else None,
        "rrf_k": settings.rrf_k if settings.fusion == "rrf" else None,
        "kept_for_reranking": min(len(fused), settings.rerank_candidates),
        "ranking": [{"rank": rank, "chunk_id": c, "fused_score": round(s, 6), "sources": src}
                    for rank, (c, s, src) in enumerate(fused, start=1)],
    }
    return fused[:settings.rerank_candidates]


def exact_identifier_bonus(identifiers, text, bonus_value=None):
    """Cross-encoders treat 'E-1047' and 'E-2210' as near-identical; exact
    codes/part numbers (identifiers containing a digit) must win."""
    bonus_value = config.IDENTIFIER_MATCH_BONUS if bonus_value is None else bonus_value
    bonus = 0.0
    for identifier in identifiers:
        if any(ch.isdigit() for ch in identifier) and re.search(
                rf"(?<![\w-]){re.escape(identifier)}(?![\w-])", text, re.IGNORECASE):
            bonus += bonus_value
    return bonus


def rerank(query, candidates, diagnostics, identifiers=(), settings=None, session=None):
    settings = settings or RetrievalSettings.default()
    trace = diagnostics.setdefault("trace", {})
    if not candidates or not settings.use_reranker:
        trace["rerank"] = {"enabled": settings.use_reranker, "scores": []}
        diagnostics["timings"]["rerank"] = 0.0
        return candidates
    start = time.time()
    scores_trace = []
    try:
        windows = {}
        if settings.rerank_context == "window" and session is not None:
            windows = structural_windows(session, candidates, settings)
        scores = get_reranker(settings.reranker_model).predict(
            [[query, rerank_text(c.chunk, windows.get(c.chunk.chunk_id))] for c in candidates],
            batch_size=16, show_progress_bar=False)
        for candidate, score in zip(candidates, scores):
            bonus = 0.0
            if settings.use_identifier_bonus and identifiers:
                bonus = exact_identifier_bonus(identifiers, candidate.chunk.content, settings.identifier_match_bonus)
            candidate.rerank_score = float(score) + bonus
            scores_trace.append({"chunk_id": candidate.chunk.chunk_id, "cross_encoder": round(float(score), 4),
                                 "identifier_bonus": bonus, "rerank_score": round(candidate.rerank_score, 4)})
        candidates.sort(key=lambda c: c.rerank_score, reverse=True)
    except Exception as error:
        diagnostics["warnings"].append(f"reranker failed, using fused order: {error}")
        logger.error("Reranker failed: %s", error)
    diagnostics["timings"]["rerank"] = round(time.time() - start, 3)
    trace["rerank"] = {"enabled": True, "model": settings.reranker_model or config.RERANKER_MODEL,
                       "input": settings.rerank_context,
                       "scores": sorted(scores_trace, key=lambda s: s["rerank_score"], reverse=True)}
    return candidates


def _relationships(session, source_ids, types):
    if not source_ids:
        return []
    return (session.query(Relationship.source_element_id, Relationship.target_element_id, Relationship.relationship_type)
            .filter(Relationship.source_element_id.in_(list(source_ids)), Relationship.relationship_type.in_(types))
            .all())


def promote_to_parents(session, candidates, settings=None, trace=None):
    """Table rows -> their full table; captions -> the table/figure they
    caption. The parent inherits the best score and records matched rows."""
    settings = settings or RetrievalSettings.default()
    promotions = []
    if trace is not None:
        trace["promotions"] = promotions
    child_ids = [c.chunk.chunk_id for c in candidates if c.chunk.chunk_type in (m.TABLE_ROW, m.CAPTION)]
    edges = _relationships(session, child_ids, [m.CHILD_OF, m.CAPTION_OF])
    parent_of = {source: target for source, target, _ in edges}
    parents = fetch_chunks(session, set(parent_of.values()) - {c.chunk.chunk_id for c in candidates})
    by_id = {c.chunk.chunk_id: c for c in candidates}
    result = []
    for candidate in candidates:
        parent_id = parent_of.get(candidate.chunk.chunk_id)
        if not parent_id:
            if candidate.chunk.chunk_id in by_id and candidate not in result:
                result.append(candidate)
            continue
        parent = by_id.get(parent_id)
        if parent is None:
            if parent_id not in parents:
                result.append(candidate)
                continue
            parent = Candidate(chunk=parents[parent_id], fused_score=candidate.fused_score,
                               rerank_score=candidate.rerank_score, sources=list(candidate.sources),
                               relation="parent_of_match")
            by_id[parent_id] = parent
        else:
            if parent.rerank_score is None or (candidate.rerank_score or -1e9) > parent.rerank_score:
                parent.rerank_score = candidate.rerank_score
            parent.fused_score = max(parent.fused_score, candidate.fused_score)
            parent.sources = list(dict.fromkeys(parent.sources + candidate.sources))
        if candidate.chunk.chunk_type == m.TABLE_ROW and (
                candidate.rerank_score is None or candidate.rerank_score >= settings.rerank_min_score):
            row_index = candidate.chunk.metadata_json.get("row_index")
            if row_index is not None:
                parent.matched_rows.add(row_index)
        parent.absorbed.append(candidate.chunk.chunk_id)
        promotions.append({"child": candidate.chunk.chunk_id, "child_type": candidate.chunk.chunk_type,
                           "parent": parent_id, "parent_type": parent.chunk.chunk_type})
        if parent not in result:
            result.append(parent)
    result.sort(key=lambda c: c.score, reverse=True)
    return result


_EXPANSION_RULES = {
    # chunk_type: [(relationship_type, allowed target types, max targets)]
    # Images: explanatory text that references the figure, else the nearest
    # paragraphs of the same section (neighbours are often captions/tables).
    m.IMAGE: [(m.REFERENCED_BY, {m.TEXT, m.LIST}, 1), (m.SAME_SECTION, {m.TEXT, m.LIST}, 2)],
    m.TABLE: [(m.REFERENCED_BY, {m.TEXT, m.LIST}, 1), (m.PREVIOUS, {m.TEXT, m.LIST}, 1)],
    m.HEADING: [(m.CONTAINS, {m.TEXT, m.LIST, m.TABLE, m.IMAGE}, 3)],
    m.TEXT: [(m.REFERENCES, {m.TABLE, m.IMAGE}, 2), (m.NEXT, {m.TEXT, m.LIST}, 1), (m.PREVIOUS, {m.TEXT, m.LIST}, 1)],
    m.LIST: [(m.PREVIOUS, {m.TEXT}, 1), (m.REFERENCES, {m.TABLE, m.IMAGE}, 1)],
    m.FORMULA: [(m.PREVIOUS, {m.TEXT}, 1), (m.NEXT, {m.TEXT}, 1)],
}


def expand(session, primaries, diagnostics, settings=None):
    """Controlled structural expansion of the top-ranked primaries only."""
    settings = settings or RetrievalSettings.default()
    trace = diagnostics.setdefault("trace", {})
    start = time.time()
    top = primaries[:settings.expansion_top_n]
    wanted = {rule[0] for rules in _EXPANSION_RULES.values() for rule in rules}
    edges = _relationships(session, [c.chunk.chunk_id for c in top], list(wanted))
    targets = fetch_chunks(session, {target for _, target, _ in edges})
    present = {c.chunk.chunk_id for c in primaries}
    for c in primaries:
        present.update(c.absorbed)
    expansions = []
    for candidate in top:
        chunk = candidate.chunk
        added = 0
        for relationship_type, target_types, limit in _EXPANSION_RULES.get(chunk.chunk_type, []):
            # Only pull neighbours of text when it is short or split (context
            # continuity); references are always followed.
            if chunk.chunk_type == m.TEXT and relationship_type in (m.NEXT, m.PREVIOUS):
                if len(chunk.content) > 400 and not chunk.metadata_json.get("split_part"):
                    continue
            # Children in document order; other relations nearest first.
            if relationship_type == m.CONTAINS:
                order = lambda view: view.chunk_index
            else:
                order = lambda view: abs(view.chunk_index - chunk.chunk_index)
            options = sorted(
                (targets[t] for s, t, r in edges
                 if s == chunk.chunk_id and r == relationship_type and t in targets),
                key=order,
            )
            taken = 0
            for view in options:
                if taken >= limit or added >= settings.expansion_max_per_item:
                    break
                if view.chunk_type not in target_types or view.chunk_id in present:
                    continue
                if view.chunk_type in settings.exclude_types:
                    continue
                expansions.append(Candidate(
                    chunk=view, rerank_score=candidate.score - settings.expansion_penalty,
                    sources=["structural"], relation=relationship_type, expanded_from=chunk.chunk_id))
                present.add(view.chunk_id)
                taken += 1
                added += 1
    diagnostics["timings"]["expansion"] = round(time.time() - start, 3)
    diagnostics["expanded"] = len(expansions)
    trace["expansion"] = {
        "enabled": True,
        "anchors": [c.chunk.chunk_id for c in top],
        "added": [{"chunk_id": e.chunk.chunk_id, "type": e.chunk.chunk_type, "relation": e.relation,
                   "anchor": e.expanded_from, "score": round(e.score, 4)} for e in expansions],
    }
    return expansions


# --- v2: structural regions, structural relevance (S2) and context blocks (F4) ------------

_REGION_EDGES = (m.SPATIAL_NEAR, m.INSIDE_REGION, m.REGION_CONTAINS)


def _page_members(session, candidates):
    """All non-row elements on the candidates' pages, as ChunkViews, grouped by (document, page)."""
    from sqlalchemy import and_

    pages = {(c.chunk.document_id, c.chunk.page_number) for c in candidates
             if c.chunk.document_id and c.chunk.page_number is not None}
    if not pages:
        return {}
    rows = (session.query(Chunk)
            .filter(or_(*[and_(Chunk.document_id == d, Chunk.page_number == p) for d, p in pages]),
                    Chunk.chunk_type != m.TABLE_ROW)
            .order_by(Chunk.chunk_index).all())
    members = {}
    for row in rows:
        members.setdefault((row.document_id, row.page_number), []).append(ChunkView.from_row(row))
    return members


def structural_regions(session, members, settings):
    """Map chunk_id -> region id for every element on the given pages.

    Sparse (slide-like) pages with at most `sparse_page_elements` elements form
    one region. Denser pages are split into spatial clusters: connected
    components of SPATIAL_NEAR / INSIDE_REGION / REGION_CONTAINS edges (S1)."""
    region_of, kinds = {}, {}
    dense_ids = [v.chunk_id for views in members.values()
                 if len(views) > settings.sparse_page_elements for v in views]
    if settings.use_spatial_relations:
        edges = _relationships(session, dense_ids, list(_REGION_EDGES)) if dense_ids else []
    else:
        # Ablation of S1: group dense-page elements by section instead of layout.
        views_by_id = {v.chunk_id: v for views in members.values() for v in views}
        first_in_section = {}
        edges = []
        for chunk_id in dense_ids:
            view = views_by_id[chunk_id]
            key = (view.document_id, view.page_number, view.metadata_json.get("section_id") or view.section)
            if key in first_in_section:
                edges.append((chunk_id, first_in_section[key], "SAME_SECTION_ON_PAGE"))
            else:
                first_in_section[key] = chunk_id
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for source, target, _ in edges:
        parent[find(source)] = find(target)
    for (document_id, page), views in members.items():
        if len(views) <= settings.sparse_page_elements:
            region = f"{document_id}:p{page}"
            for view in views:
                region_of[view.chunk_id] = region
            kinds[region] = "page"
        else:
            for view in views:
                region = f"{document_id}:p{page}:{find(view.chunk_id)}"
                region_of[view.chunk_id] = region
                kinds.setdefault(region, "layout region")
    return region_of, kinds


def apply_structural_relevance(session, candidates, settings, trace):
    """S2: blend each candidate's reranker score with the score of its
    structural region. Region score = log-sum-exp of member scores, i.e. about
    "best member + log(number of similarly relevant members)": a slide with
    several related hits is stronger than any single hit on it."""
    members = _page_members(session, candidates)
    region_of, kinds = structural_regions(session, members, settings)
    groups = {}
    for candidate in candidates:
        candidate.element_score = candidate.score
        region = region_of.get(candidate.chunk.chunk_id) or f"{candidate.chunk.document_id}:{candidate.chunk.chunk_id}"
        candidate.region = region
        groups.setdefault(region, []).append(candidate)
    region_scores = {}
    for region, group in groups.items():
        top = max(c.element_score for c in group)
        region_scores[region] = top + math.log(sum(math.exp(c.element_score - top) for c in group))
    alpha = settings.region_weight
    for candidate in candidates:
        candidate.region_score = region_scores[candidate.region]
        candidate.rerank_score = (1 - alpha) * candidate.element_score + alpha * region_scores[candidate.region]
    candidates.sort(key=lambda c: c.score, reverse=True)
    trace["structural_relevance"] = {
        "region_weight": alpha,
        "regions": sorted(({"region": r, "kind": kinds.get(r, "element"), "score": round(s, 4),
                            "candidates": [c.chunk.chunk_id for c in groups[r]]}
                           for r, s in region_scores.items()), key=lambda x: x["score"], reverse=True),
    }
    return candidates, members, region_of


def _union_bbox(views):
    boxes = [v.metadata_json.get("bbox") for v in views if v.metadata_json.get("bbox")]
    if not boxes:
        return None
    return {"l": min(b["l"] for b in boxes), "t": min(b["t"] for b in boxes),
            "r": max(b["r"] for b in boxes), "b": max(b["b"] for b in boxes),
            "page_width": boxes[0]["page_width"], "page_height": boxes[0]["page_height"]}


def assemble_blocks(session, candidates, settings, trace, members=None, region_of=None, limit=12):
    """F4: give the top candidates one structural context block each: the
    anchor plus the elements of its structural region (whole slide page or
    layout cluster), in reading order, capped at `block_chars` characters and
    kept centred on the anchor. A heading whose region holds nothing else takes
    the following elements of its section (fixes heading-only evidence)."""
    top = candidates[:limit]
    if members is None:
        members = _page_members(session, top)
    if region_of is None:
        region_of, _ = structural_regions(session, members, settings)
    blocks = []
    for candidate in top:
        chunk = candidate.chunk
        page_views = members.get((chunk.document_id, chunk.page_number), [])
        region = region_of.get(chunk.chunk_id)
        pool = [v for v in page_views if region_of.get(v.chunk_id) == region] if region else []
        if chunk.chunk_type == m.HEADING and len(pool) <= 1:
            # Heading without content in its region: following elements of the page.
            pool = [v for v in page_views if v.chunk_index >= chunk.chunk_index]
        if not any(v.chunk_id == chunk.chunk_id for v in pool):
            pool.append(chunk)
        # Keep the anchor, then add members nearest in reading order within the budget.
        anchor_text = render_content(candidate, settings.max_table_chars)
        chosen, used = {chunk.chunk_id: anchor_text}, len(anchor_text)
        for view in sorted(pool, key=lambda v: abs(v.chunk_index - chunk.chunk_index)):
            if view.chunk_id in chosen or view.chunk_type == m.CAPTION and view.metadata_json.get("caption_of") in chosen:
                continue
            text = render_content(Candidate(chunk=view), settings.max_table_chars)
            if used + len(text) > settings.block_chars:
                continue
            chosen[view.chunk_id] = text
            used += len(text)
        ordered = sorted((v for v in pool if v.chunk_id in chosen), key=lambda v: v.chunk_index)
        if len(ordered) > 1:
            candidate.block_text = "\n".join(chosen[v.chunk_id] for v in ordered)
            candidate.block_members = [v.chunk_id for v in ordered]
            candidate.block_bbox = _union_bbox(ordered)
            candidate.block_images = [v.image_path for v in ordered if v.chunk_type == m.IMAGE and v.image_path]
        blocks.append({"anchor": chunk.chunk_id, "region": region, "members": candidate.block_members,
                       "chars": len(candidate.block_text or anchor_text)})
    trace["blocks"] = blocks
    return candidates


def legacy_table_structure(chunk):
    """Rebuild {"headers", "rows"} from a table stored by the original
    pipeline as lines of "Header: value | Header: value"."""
    headers = chunk.metadata_json.get("headers") or []
    if not headers:
        return None
    rows = []
    for line in chunk.content.splitlines():
        cells = [cell.strip() for cell in line.split(" | ")]
        if len(cells) != len(headers):
            return None
        row = []
        for header, cell in zip(headers, cells):
            prefix = f"{header.strip()}:"
            row.append(cell[len(prefix):].strip() if cell.startswith(prefix) else cell)
        rows.append(row)
    return {"headers": headers, "rows": rows} if rows else None


def render_content(candidate, max_table_chars=None):
    """Evidence text shown to the LLM and the UI."""
    if candidate.block_text:
        return candidate.block_text
    chunk, metadata = candidate.chunk, candidate.chunk.metadata_json
    max_table_chars = max_table_chars or config.MAX_TABLE_CHARS
    if chunk.chunk_type == m.TABLE and not metadata.get("table"):
        legacy = legacy_table_structure(chunk)
        if legacy:
            metadata = dict(metadata, table=legacy)
    if chunk.chunk_type == m.TABLE and metadata.get("table"):
        headers, rows = metadata["table"].get("headers", []), metadata["table"].get("rows", [])
        title = metadata.get("title") or ""
        full = table_markdown(headers, rows, row_marks=candidate.matched_rows)
        if len(full) > max_table_chars:
            keep = sorted(candidate.matched_rows) or []
            for index in range(len(rows)):
                if len(keep) >= 1 and len(table_markdown(headers, [rows[i] for i in sorted(set(keep + [index]))])) > max_table_chars:
                    break
                if index not in keep:
                    keep.append(index)
            keep = sorted(set(keep))
            marks = {position for position, index in enumerate(keep) if index in candidate.matched_rows}
            full = table_markdown(headers, [rows[i] for i in keep], row_marks=marks)
            full += f"\n(showing {len(keep)} of {len(rows)} rows)"
        note = "\n(► marks the rows that matched the question)" if candidate.matched_rows else ""
        return (f"TABLE: {title}\n\n" if title else "") + full + note
    if chunk.chunk_type == m.IMAGE:
        parts = [f"FIGURE CAPTION: {metadata.get('caption', '') or '(none)'}"]
        if metadata.get("description"):
            parts.append(f"VISUAL DESCRIPTION (generated by a vision model): {metadata['description']}")
        if metadata.get("ocr_text"):
            parts.append(f"TEXT INSIDE IMAGE (OCR): {metadata['ocr_text'][:1200]}")
        if len(parts) == 1 and chunk.content:
            return chunk.content
        return "\n".join(parts)
    return chunk.content


def _decision(candidate, decision, reason, **details):
    record = {"chunk_id": candidate.chunk.chunk_id, "type": candidate.chunk.chunk_type,
              "page": candidate.chunk.page_number,
              "score": None if candidate.score is None else round(candidate.score, 4),
              "decision": decision, "reason": reason}
    if candidate.expanded_from:
        record["anchor"] = candidate.expanded_from
    record.update(details)
    return record


def select_topk(candidates, max_items, settings, decisions):
    """Ablation of adaptive selection: the first k distinct candidates by
    score, no threshold, redundancy, modality or budget logic."""
    ranked = sorted(candidates, key=lambda c: c.score, reverse=True)
    selected, seen = [], set()
    for candidate in ranked:
        if candidate.chunk.chunk_id in seen:
            decisions.append(_decision(candidate, "dropped", "duplicate"))
            continue
        if len(selected) >= max_items:
            decisions.append(_decision(candidate, "dropped", "max_items_reached", max_items=max_items))
            continue
        seen.add(candidate.chunk.chunk_id)
        selected.append((candidate, render_content(candidate, settings.max_table_chars)))
        decisions.append(_decision(candidate, "kept", "top_k", position=len(selected)))
    return selected


def select_evidence(candidates, analysis, max_items=None, settings=None, decisions=None):
    """Adaptive evidence selection: relevance threshold, modality needs,
    redundancy removal and the context budget.

    Every candidate receives a decision record (appended to `decisions`) with
    the reason it was kept or dropped."""
    settings = settings or RetrievalSettings.default()
    decisions = [] if decisions is None else decisions
    max_items = max_items or settings.max_evidence_items
    if settings.selection == "topk":
        return select_topk(candidates, max_items, settings, decisions)

    ranked = sorted(candidates, key=lambda c: c.score, reverse=True)
    # Absolute floor, tightened relative to the best match so weak tail
    # candidates do not consume context when strong evidence exists.
    best = max((c.rerank_score for c in ranked if c.rerank_score is not None and not c.expanded_from), default=None)
    if settings.relevance_mode == "gate":
        # v2 (F3): the out-of-scope decision was already taken for the whole
        # query in retrieve(); here only the relative margin applies, and the
        # top `guaranteed_evidence` items always go to the LLM.
        floor = -math.inf
        minimum = settings.guaranteed_evidence
    else:
        # v1: absolute floor, tightened relative to the best match.
        floor = settings.rerank_min_score
        minimum = settings.min_evidence_items
    threshold = floor if best is None else max(floor, best - settings.rerank_relative_margin)

    def passes(candidate, cutoff):
        # Structural context is judged by its anchor, not by its own score.
        return candidate.expanded_from or candidate.rerank_score is None or candidate.rerank_score >= cutoff

    relevant = [c for c in ranked if passes(c, threshold)]
    notes = {}  # id(candidate) -> reason it entered `relevant` other than the threshold
    # A very strong top hit must not starve the answer of supporting context.
    primaries = [c for c in relevant if not c.expanded_from]
    if len(primaries) < minimum:
        extra = [c for c in ranked if c not in relevant and not c.expanded_from and passes(c, floor)]
        extra = extra[:minimum - len(primaries)]
        for candidate in extra:
            notes[id(candidate)] = "guaranteed_evidence" if settings.relevance_mode == "gate" else "min_evidence_backfill"
        relevant.extend(extra)
        relevant.sort(key=lambda c: c.score, reverse=True)

    # Image/table questions must see image/table evidence when a reasonably
    # relevant one exists, even if text outranks it.
    for wanted, kind in ((analysis.wants_image, m.IMAGE), (analysis.wants_table, m.TABLE)):
        if wanted and relevant and not any(c.chunk.chunk_type == kind for c in relevant[:max_items]):
            guaranteed = next((c for c in ranked if c.chunk.chunk_type == kind
                               and (c.rerank_score is None or c.rerank_score >= threshold - 3)), None)
            if guaranteed is not None:
                if guaranteed in relevant:
                    relevant.remove(guaranteed)
                relevant.insert(min(1, len(relevant)), guaranteed)
                notes[id(guaranteed)] = "modality_guarantee"

    for candidate in ranked:
        if candidate not in relevant:
            reason = "below_floor" if (candidate.rerank_score or 0) < floor else "below_relative_margin"
            decisions.append(_decision(candidate, "dropped", reason, floor=None if floor == -math.inf else floor,
                                       threshold=None if threshold == -math.inf else round(threshold, 4)))

    selected, token_sets, used_chars = [], [], 0
    counts = {m.IMAGE: 0, m.TABLE: 0}
    selected_ids = set()
    covered = set()  # elements already inside a selected structural block (F4)
    for index, candidate in enumerate(relevant):
        chunk = candidate.chunk
        if len(selected) >= max_items:
            for rest in relevant[index:]:
                decisions.append(_decision(rest, "dropped", "max_items_reached", max_items=max_items))
            break
        if chunk.chunk_id in selected_ids:
            decisions.append(_decision(candidate, "dropped", "duplicate"))
            continue
        if candidate.expanded_from and candidate.expanded_from not in selected_ids:
            decisions.append(_decision(candidate, "dropped", "orphan_expansion"))  # anchor was not selected
            continue
        if chunk.chunk_id in covered:
            decisions.append(_decision(candidate, "dropped", "inside_selected_block"))
            continue
        if chunk.chunk_type in counts:
            limit = settings.max_images if chunk.chunk_type == m.IMAGE else settings.max_tables
            if counts[chunk.chunk_type] >= limit:
                decisions.append(_decision(candidate, "dropped", "type_limit", limit=limit))
                continue
        content = render_content(candidate, settings.max_table_chars)
        tokens = _token_set(content)
        duplicate_of = next(((selected[i][0].chunk.chunk_id, jaccard(tokens, other))
                             for i, other in enumerate(token_sets)
                             if jaccard(tokens, other) >= settings.redundancy_threshold), None)
        if duplicate_of:
            decisions.append(_decision(candidate, "dropped", "redundant", duplicate_of=duplicate_of[0],
                                       jaccard=round(duplicate_of[1], 3)))
            continue
        reason = notes.get(id(candidate), "expansion_of_selected" if candidate.expanded_from else "relevant")
        if used_chars + len(content) > settings.max_context_chars:
            if selected:
                decisions.append(_decision(candidate, "dropped", "over_budget", chars=len(content),
                                           used_chars=used_chars, budget=settings.max_context_chars))
                continue
            content = content[:settings.max_context_chars]
            reason = "truncated_to_budget"
        selected.append((candidate, content))
        selected_ids.add(chunk.chunk_id)
        covered.update(candidate.block_members)
        token_sets.append(tokens)
        used_chars += len(content)
        if chunk.chunk_type in counts:
            counts[chunk.chunk_type] += 1
        decisions.append(_decision(candidate, "kept", reason, position=len(selected), chars=len(content)))
    return selected


# --- Marginal-gain evidence selection (set-aware, Review 3 design) -------------------

_LINK_TYPES = (m.REFERENCES, m.REFERENCED_BY)
_COHERENCE_TYPES = (m.REFERENCES, m.REFERENCED_BY, m.CAPTION_OF, m.CONTAINS, m.SAME_SECTION)


def _unit_ids(candidate):
    """The element and every element inside its structural block."""
    return {candidate.chunk.chunk_id, *candidate.block_members, *candidate.absorbed}


def linked_candidates(session, query, analysis, anchors, settings, trace):
    """Elements linked to the top units by references, in both directions
    ("see Table 5" <-> Table 5), even on other pages. They are reranked against
    the question and packaged as blocks like any other unit; the selection then
    decides whether they add enough to be kept."""
    top = anchors[:settings.link_top_n]
    sources = set().union(*(_unit_ids(c) for c in top)) if top else set()
    edges = _relationships(session, sources, list(_LINK_TYPES))
    present = set().union(*(_unit_ids(c) for c in anchors)) if anchors else set()
    anchor_of = {}
    for source, target, relation in edges:
        if target not in present:
            anchor_of.setdefault(target, (source, relation))
    views = fetch_chunks(session, anchor_of)
    linked = [Candidate(chunk=view, sources=["linked"], relation=anchor_of[cid][1], expanded_from=anchor_of[cid][0])
              for cid, view in views.items()
              if view.chunk_type in (m.TEXT, m.LIST, m.TABLE, m.IMAGE) and view.chunk_type not in settings.exclude_types]
    if linked:
        scratch = {"timings": {}, "warnings": [], "trace": {}}
        linked = rerank(query, linked, scratch, analysis.identifiers, settings, session)
        for candidate in linked:
            candidate.element_score = candidate.rerank_score
        assemble_blocks(session, linked, settings, {}, limit=len(linked))
    trace["linked"] = [{"chunk_id": c.chunk.chunk_id, "type": c.chunk.chunk_type, "page": c.chunk.page_number,
                        "relation": c.relation, "anchor": c.expanded_from,
                        "score": None if c.score is None else round(c.score, 4)} for c in linked]
    return linked


def link_map(session, candidates, types=_COHERENCE_TYPES):
    """chunk_id -> ids it is structurally connected to by the given relationship
    types (default: references, captions, section containment, same section)."""
    ids = set().union(*(_unit_ids(c) for c in candidates)) if candidates else set()
    links = {}
    for source, target, _ in _relationships(session, ids, list(types)):
        links.setdefault(source, set()).add(target)
        links.setdefault(target, set()).add(source)
    return links


def marginal_gain(candidate, tokens, length, chosen, chosen_ids, covered_terms, query_terms, analysis, links,
                  best, settings, counts):
    """gain(u | E) = w1 relevance + w2 new-term coverage + w3 modality fit
    + w4 coherence - w5 redundancy - w6 cost. Returns (gain, parts)."""
    w_rel, w_cov, w_mod, w_coh, w_red, w_cost = settings.gain_weights
    score = candidate.element_score if candidate.element_score is not None else candidate.score
    relevance = math.exp(min(0.0, (score if score is not None else best) - best) / settings.relevance_temperature)
    new_terms = (query_terms & tokens) - covered_terms
    coverage = len(new_terms) / len(query_terms) if query_terms else 0.0
    kind = candidate.chunk.chunk_type
    modality = 1.0 if ((analysis.wants_table and kind == m.TABLE and counts[m.TABLE] == 0)
                       or (analysis.wants_image and kind == m.IMAGE and counts[m.IMAGE] == 0)) else 0.0
    unit = _unit_ids(candidate)
    coherence = 1.0 if chosen_ids and (candidate.expanded_from in chosen_ids
                                       or any(links.get(cid, set()) & chosen_ids for cid in unit)) else 0.0
    redundancy = max((jaccard(tokens, other) for other in chosen), default=0.0)
    cost = min(1.0, length / settings.max_context_chars)
    gain = (w_rel * relevance + w_cov * coverage + w_mod * modality + w_coh * coherence
            - w_red * redundancy - w_cost * cost)
    parts = {"relevance": round(relevance, 3), "coverage": round(coverage, 3), "modality": modality,
             "coherence": coherence, "redundancy": round(redundancy, 3), "cost": round(cost, 3)}
    return gain, parts


# --- Review 3 selection score (F11) ----------------------------------------------------

_STRONG_LINKS = (m.REFERENCES, m.REFERENCED_BY, m.CAPTION_OF, m.CHILD_OF, m.PARENT_OF)
_NUMBER = re.compile(r"(?<![a-z])\d[\d,.]*\s*%?|\b\d+(?:\.\d+)?\s*(?:percent|per cent)\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


def answer_type(query):
    """The kind of answer a question expects, from its wording."""
    text = query.lower()
    if re.search(r"\b(percent|percentage|proportion|share of|what fraction)\b|%", text):
        return "percent"
    if re.search(r"\b(what year|which year|when (?:was|did|were|is)|in what year|date)\b", text):
        return "date"
    if re.search(r"\b(how many|how much|number of|total|sum|average|mean|difference|ratio|rate|how long|how old|"
                 r"how far|count)\b", text):
        return "number"
    if re.search(r"\b(list|name all|enumerate|which (?:\w+ )?(?:are|were)|what are the)\b", text):
        return "list"
    if re.search(r"^\s*(who|which|what is the name|whose)\b", text):
        return "entity"
    return "other"


def answer_utility(kind, candidate, content):
    """Does this unit contain content of the kind the question asks for? 0..1."""
    chunk_type = candidate.chunk.chunk_type
    if kind == "percent":
        return 1.0 if re.search(r"%|\bpercent\b", content, re.IGNORECASE) else (0.5 if _NUMBER.search(content) else 0.0)
    if kind == "date":
        return 1.0 if _YEAR.search(content) else 0.0
    if kind == "number":
        return 1.0 if chunk_type == m.TABLE or len(_NUMBER.findall(content)) >= 1 else 0.0
    if kind == "list":
        items = len(re.findall(r"\n|;|•|, ", content))
        return 1.0 if chunk_type in (m.LIST, m.TABLE) or items >= 3 else 0.3
    return 0.0   # entity / other: not judged from the text alone (neutral)


def review3_gain(candidate, content, tokens, state, analysis, links, settings, best_element, best_region):
    """Review 3 selection score of adding `candidate` to the chosen set E:

        Score = w1*R + w2*SR + g*(w3*Coh + w4*Mod + w5*Util + w6*Comp) - w7*Red - w8*Cost,
        g = max(R, SR)

    R and SR are the unit's element and region scores relative to the best
    anchor (exp(-gap / T)), so 1 for the best unit and near 0 for weak ones. The
    support terms (coherence, modality fit, utility, complementarity) are gated
    by g: they decide between relevant units, but cannot make an irrelevant unit
    worth adding just because it is on a new page or holds a number. Every term
    lies in [0, 1] except complementarity (up to 1 + page bonus) and cost.
    Returns (score, parts)."""
    w = settings.review3_weights
    temperature = settings.relevance_temperature
    element = candidate.element_score if candidate.element_score is not None else candidate.score
    element = best_element if element is None else element
    relevance = math.exp(min(0.0, element - best_element) / temperature)
    region = candidate.region_score if candidate.region_score is not None else element
    structural = math.exp(min(0.0, region - best_region) / temperature)
    chunk = candidate.chunk
    unit = _unit_ids(candidate)
    # Coherence: explicit structural link (reference, caption, table row) to a chosen unit,
    # else the same section, else the same or an adjacent page of the same document.
    coherence = 0.0
    if state["ids"]:
        if candidate.expanded_from in state["ids"] or any(links.get(cid, set()) & state["ids"] for cid in unit):
            coherence = 1.0
        elif (chunk.document_id, chunk.metadata_json.get("section_id") or chunk.section) in state["sections"]:
            coherence = 0.6
        elif any(doc == chunk.document_id and abs(page - (chunk.page_number or 0)) <= 1 for doc, page in state["pages"]):
            coherence = 0.3
    # Modality fit: the question asks for a table / figure that the set does not have yet.
    needed = ({m.TABLE} if analysis.wants_table else set()) | ({m.IMAGE} if analysis.wants_image else set())
    if chunk.chunk_type in needed:
        modality = 1.0 if chunk.chunk_type not in state["types"] else 0.5
    else:
        modality = 0.0
    utility = answer_utility(state["answer_type"], candidate, content)
    new_terms = (state["query_terms"] & tokens) - state["covered"]
    coverage = len(new_terms) / len(state["query_terms"]) if state["query_terms"] else 0.0
    new_page = (chunk.document_id, chunk.page_number) not in state["pages"]
    complementarity = coverage + (settings.page_bonus if new_page and state["ids"] else 0.0)
    redundancy = max((jaccard(tokens, other) for other in state["tokens"]), default=0.0)
    cost = len(content) / settings.cost_scale
    terms = (relevance, structural, coherence, modality, utility, complementarity, redundancy, cost)
    gate = max(relevance if w[0] else 0.0, structural if w[1] else 0.0) if (w[0] or w[1]) else 1.0
    # coherent context helps only as far as it is not a repeat of what E already holds
    support = (w[2] * coherence * (1.0 - redundancy) + w[3] * modality + w[4] * utility + w[5] * complementarity)
    score = w[0] * relevance + w[1] * structural + gate * support - w[6] * redundancy - w[7] * cost
    names = ("relevance", "structural", "coherence", "modality", "utility", "complementarity", "redundancy", "cost")
    parts = {name: round(value, 3) for name, value in zip(names, terms)}
    parts["gate"] = round(gate, 3)
    return score, parts


def sufficient(state, analysis):
    """Adaptive stopping: the chosen set already covers the question terms, the
    modality the question asks for and the kind of answer it expects."""
    terms_done = not state["query_terms"] or len(state["covered"]) / len(state["query_terms"]) >= 0.9
    needed = ({m.TABLE} if analysis.wants_table else set()) | ({m.IMAGE} if analysis.wants_image else set())
    return terms_done and needed <= state["types"] and state["utility_met"]


def select_review3(candidates, analysis, links, settings, decisions, max_items=None):
    """Set-aware greedy selection with the full Review 3 score. E starts empty;
    the unit with the best score given E is added; every remaining unit is
    re-scored against the new E; selection stops when the best score falls below
    `gain_threshold`, when the set is sufficient (adaptive stopping), or at a hard
    limit (units, characters, tables, figures)."""
    max_items = max_items or settings.max_evidence_items
    pool, seen = [], set()
    for candidate in sorted(candidates, key=lambda c: (c.score if c.score is not None else -math.inf), reverse=True):
        if candidate.chunk.chunk_id in seen:
            decisions.append(_decision(candidate, "dropped", "duplicate"))
            continue
        seen.add(candidate.chunk.chunk_id)
        pool.append(candidate)
    anchors = [c for c in pool if not c.expanded_from]
    best_element = max((c.element_score if c.element_score is not None else c.score for c in anchors
                        if (c.element_score if c.element_score is not None else c.score) is not None), default=0.0)
    best_region = max((c.region_score for c in anchors if c.region_score is not None), default=best_element)
    rendered = {id(c): render_content(c, settings.max_table_chars) for c in pool}
    token_of = {id(c): _token_set(rendered[id(c)]) for c in pool}
    state = {"ids": set(), "tokens": [], "covered": set(), "pages": set(), "sections": set(), "types": set(),
             "query_terms": set(tokenize(analysis.query)), "answer_type": answer_type(analysis.query),
             "utility_met": answer_type(analysis.query) in ("entity", "other")}
    selected, used = [], 0
    counts = {m.IMAGE: 0, m.TABLE: 0}
    remaining = list(pool)
    stop_reason = None
    while remaining and len(selected) < max_items:
        scored, still = [], []
        for candidate in remaining:
            kind, content = candidate.chunk.chunk_type, rendered[id(candidate)]
            if candidate.chunk.chunk_id in state["ids"]:
                decisions.append(_decision(candidate, "dropped", "inside_selected_block"))
                continue
            if kind in counts and counts[kind] >= (settings.max_images if kind == m.IMAGE else settings.max_tables):
                decisions.append(_decision(candidate, "dropped", "type_limit"))
                continue
            if selected and used + len(content) > settings.max_context_chars:
                decisions.append(_decision(candidate, "dropped", "over_budget", chars=len(content), used_chars=used))
                continue
            near = max((jaccard(token_of[id(candidate)], other) for other in state["tokens"]), default=0.0)
            if near >= settings.redundancy_threshold:
                decisions.append(_decision(candidate, "dropped", "redundant", similarity=round(near, 3)))
                continue
            score, parts = review3_gain(candidate, content, token_of[id(candidate)], state, analysis, links, settings,
                                        best_element, best_region)
            scored.append((score, candidate, parts))
            still.append(candidate)
        if not scored:
            break
        score, candidate, parts = max(scored, key=lambda item: item[0])
        if len(selected) >= settings.min_selected and score < settings.gain_threshold:
            stop_reason = "gain_below_threshold"
            for s, rest, p in scored:
                decisions.append(_decision(rest, "dropped", "gain_below_threshold", gain=round(s, 3),
                                           threshold=settings.gain_threshold, **p))
            remaining = []
            break
        content = rendered[id(candidate)][:settings.max_context_chars]
        tokens = token_of[id(candidate)]
        chunk = candidate.chunk
        selected.append((candidate, content))
        state["ids"] |= _unit_ids(candidate)
        state["tokens"].append(tokens)
        state["covered"] |= state["query_terms"] & tokens
        state["pages"].add((chunk.document_id, chunk.page_number))
        state["sections"].add((chunk.document_id, chunk.metadata_json.get("section_id") or chunk.section))
        state["types"].add(chunk.chunk_type)
        state["utility_met"] = state["utility_met"] or parts["utility"] >= 1.0
        used += len(content)
        if chunk.chunk_type in counts:
            counts[chunk.chunk_type] += 1
        decisions.append(_decision(candidate, "kept", "review3_score", position=len(selected), gain=round(score, 3),
                                   chars=len(content), **parts))
        remaining = [c for c in still if c is not candidate]
        if settings.sufficiency_stop and len(selected) >= settings.min_selected and sufficient(state, analysis):
            stop_reason = "sufficient"
            for rest in remaining:
                decisions.append(_decision(rest, "dropped", "evidence_sufficient"))
            remaining = []
            break
    for rest in remaining:
        decisions.append(_decision(rest, "dropped", "max_items_reached", max_items=max_items))
    return selected


def select_marginal(candidates, analysis, links, settings, decisions, max_items=None):
    """Set-aware greedy selection. E starts empty and takes the best unit; then,
    repeatedly, every remaining unit is re-scored against E and the one with the
    largest marginal gain is added, until the best gain falls below
    `gain_threshold` or a hard limit (units, characters, tables, figures) is hit."""
    max_items = max_items or settings.max_evidence_items
    pool, seen = [], set()
    for candidate in sorted(candidates, key=lambda c: (c.score if c.score is not None else -math.inf), reverse=True):
        if candidate.chunk.chunk_id in seen:
            decisions.append(_decision(candidate, "dropped", "duplicate"))
            continue
        seen.add(candidate.chunk.chunk_id)
        pool.append(candidate)
    scores = [c.element_score if c.element_score is not None else c.score for c in pool if not c.expanded_from]
    best = max((s for s in scores if s is not None), default=0.0)
    query_terms = set(tokenize(analysis.query))
    rendered = {id(c): render_content(c, settings.max_table_chars) for c in pool}
    token_of = {id(c): _token_set(rendered[id(c)]) for c in pool}
    selected, chosen_tokens, chosen_ids, covered_terms = [], [], set(), set()
    counts, used = {m.IMAGE: 0, m.TABLE: 0}, 0
    remaining = list(pool)
    while remaining and len(selected) < max_items:
        scored, still = [], []
        for candidate in remaining:
            kind, content = candidate.chunk.chunk_type, rendered[id(candidate)]
            if candidate.chunk.chunk_id in chosen_ids:
                decisions.append(_decision(candidate, "dropped", "inside_selected_block"))
                continue
            if kind in counts and counts[kind] >= (settings.max_images if kind == m.IMAGE else settings.max_tables):
                decisions.append(_decision(candidate, "dropped", "type_limit"))
                continue
            if selected and used + len(content) > settings.max_context_chars:
                decisions.append(_decision(candidate, "dropped", "over_budget", chars=len(content), used_chars=used))
                continue
            gain, parts = marginal_gain(candidate, token_of[id(candidate)], len(content), chosen_tokens, chosen_ids,
                                        covered_terms, query_terms, analysis, links, best, settings, counts)
            scored.append((gain, candidate, parts))
            still.append(candidate)
        if not scored:
            break
        gain, candidate, parts = max(scored, key=lambda item: item[0])
        if selected and gain < settings.gain_threshold:
            for g, rest, p in scored:
                decisions.append(_decision(rest, "dropped", "gain_below_threshold", gain=round(g, 3),
                                           threshold=settings.gain_threshold, **p))
            remaining = []
            break
        content = rendered[id(candidate)][:settings.max_context_chars]
        selected.append((candidate, content))
        chosen_tokens.append(token_of[id(candidate)])
        chosen_ids |= _unit_ids(candidate)
        covered_terms |= query_terms & token_of[id(candidate)]
        used += len(content)
        if candidate.chunk.chunk_type in counts:
            counts[candidate.chunk.chunk_type] += 1
        decisions.append(_decision(candidate, "kept", "marginal_gain", position=len(selected), gain=round(gain, 3),
                                   chars=len(content), **parts))
        remaining = [c for c in still if c is not candidate]
    for rest in remaining:
        decisions.append(_decision(rest, "dropped", "max_items_reached", max_items=max_items))
    return selected


def citation_for(chunk):
    metadata = chunk.metadata_json
    return {
        "source_file": chunk.source_file,
        "filename": chunk.filename,
        "document_id": chunk.document_id,
        "page_number": chunk.page_number,
        "chunk_id": chunk.chunk_id,
        "chunk_type": chunk.chunk_type,
        "section": chunk.section_path,
        "table_id": metadata.get("table_id"),
        "image_id": metadata.get("image_id"),
        "image_path": chunk.image_path,
        "bbox": metadata.get("bbox"),
    }


def retrieve(query, source_files=None, document_ids=None, max_items=None, settings=None):
    """Run the full StructRAG retrieval pipeline.

    Returns {"evidence": [...], "insufficient_evidence": bool,
             "analysis": {...}, "diagnostics": {...}}. diagnostics["trace"]
    records every stage and every evidence-selection decision."""
    settings = settings or RetrievalSettings.default()
    total_start = time.time()
    diagnostics = {"timings": {}, "warnings": [], "trace": {}}
    trace = diagnostics["trace"]
    analysis = analyze_query(query)
    trace["analysis"] = analysis.__dict__
    trace["settings_diff"] = settings.diff_from_default()
    session = SessionLocal()
    try:
        catalog = get_catalog(session)
        allowed = _scope(session, catalog, source_files, document_ids)
        trace["scope"] = {"source_files": list(source_files or []), "document_ids": list(document_ids or []),
                          "allowed_chunks": None if allowed is None else len(allowed)}
        if allowed is not None and not allowed:
            diagnostics["warnings"].append("no chunks for the selected documents")
            return _result([], analysis, diagnostics, total_start)

        fused = gather_candidates(session, analysis, allowed, diagnostics, settings)
        start = time.time()
        views = fetch_chunks(session, [chunk_id for chunk_id, _, _ in fused])
        diagnostics["timings"]["db_fetch"] = round(time.time() - start, 3)
        missing = [chunk_id for chunk_id, _, _ in fused if chunk_id not in views]
        if missing:
            diagnostics["warnings"].append(f"{len(missing)} FAISS ids missing in PostgreSQL, e.g. {missing[:2]}")
            logger.error("Mapping/DB mismatch: %d chunk ids missing from PostgreSQL", len(missing))
        candidates = [Candidate(chunk=views[c], fused_score=s, sources=src) for c, s, src in fused if c in views]

        candidates = rerank(query, candidates, diagnostics, analysis.identifiers, settings, session)
        if settings.layout_queries and analysis.pages:
            # S3: text-only rerankers cannot see "on the cover" / "page 5"; add
            # the same bonus as for exact identifiers to elements on those pages.
            boosted = []
            for c in candidates:
                last = catalog.last_page.get(c.chunk.document_id)
                wanted = {last if p == -1 else p for p in analysis.pages}
                if c.chunk.page_number in wanted and c.rerank_score is not None:
                    c.rerank_score += settings.identifier_match_bonus
                    boosted.append(c.chunk.chunk_id)
            candidates.sort(key=lambda c: c.score, reverse=True)
            trace["layout"] = {"pages": analysis.pages, "bonus": settings.identifier_match_bonus, "boosted": boosted}
        if settings.use_promotion:
            candidates = promote_to_parents(session, candidates, settings, trace)
        else:
            trace["promotions"] = None
        members = region_of = None
        if settings.structural_relevance == "regions" and candidates:
            start = time.time()
            candidates, members, region_of = apply_structural_relevance(session, candidates, settings, trace)
            diagnostics["timings"]["structural_relevance"] = round(time.time() - start, 3)
        elif settings.evidence_packaging == "blocks" and candidates:
            # Regions are still needed to build blocks, without re-scoring.
            members = _page_members(session, candidates)
            region_of, _ = structural_regions(session, members, settings)
            for c in candidates:
                c.region = region_of.get(c.chunk.chunk_id)
        # Final ranking before evidence selection (used for ranking metrics).
        # The ranking lists the system's retrieval units: elements, or - when
        # evidence is packaged as structural blocks - one entry per region,
        # because a region is then retrieved and sent as a single unit.
        ranked_units, seen_regions = [], set()
        for c in sorted(candidates, key=lambda c: c.score, reverse=True):
            if settings.evidence_packaging == "blocks" and c.region:
                if c.region in seen_regions:
                    continue
                seen_regions.add(c.region)
            ranked_units.append(c)
        trace["ranking"] = [
            {"rank": rank, "chunk_id": c.chunk.chunk_id, "file": c.chunk.filename, "page": c.chunk.page_number,
             "type": c.chunk.chunk_type, "region": c.region, "score": None if c.score is None else round(c.score, 4)}
            for rank, c in enumerate(ranked_units, start=1)
        ]
        diagnostics["top_candidates"] = [
            {"chunk_id": c.chunk.chunk_id, "type": c.chunk.chunk_type, "page": c.chunk.page_number,
             "rerank": None if c.rerank_score is None else round(c.rerank_score, 3), "sources": c.sources}
            for c in candidates[:8]
        ]
        if settings.relevance_mode == "gate" and settings.selection != "topk":
            # F3: one decision per query. If even the best candidate is weak,
            # the question is not about these documents.
            # Gate on the reranker's own judgement (before structural blending).
            best = max((c.element_score if c.element_score is not None else c.rerank_score
                        for c in candidates if c.rerank_score is not None), default=None)
            trace["gate"] = {"best_score": None if best is None else round(best, 4),
                             "threshold": settings.gate_threshold,
                             "in_scope": best is None or best >= settings.gate_threshold}
            if best is not None and best < settings.gate_threshold:
                trace["selection"] = {"method": settings.selection, "insufficient": True,
                                      "decisions": [_decision(c, "dropped", "out_of_scope_gate",
                                                              gate=settings.gate_threshold) for c in candidates]}
                logger.info("Out-of-scope query %r (best score %.2f < gate %.2f)", query, best, settings.gate_threshold)
                return _result([], analysis, diagnostics, total_start)
            primaries = list(candidates)
        else:
            primaries = [c for c in candidates
                         if c.rerank_score is None or c.rerank_score >= settings.rerank_min_score
                         or settings.selection == "topk"]
        if not primaries:
            trace["selection"] = {"method": settings.selection, "insufficient": True,
                                  "decisions": [_decision(c, "dropped", "below_floor", floor=settings.rerank_min_score)
                                                for c in candidates]}
            logger.info("Insufficient evidence for %r; best candidates: %s", query, diagnostics["top_candidates"][:3])
            return _result([], analysis, diagnostics, total_start)

        if settings.evidence_packaging == "blocks":
            # F4: structural context travels inside each evidence block instead
            # of as separate expansion items.
            start = time.time()
            primaries.sort(key=lambda c: c.score, reverse=True)
            assemble_blocks(session, primaries, settings, trace, members, region_of)
            diagnostics["timings"]["expansion"] = round(time.time() - start, 3)
            expansions = []
            trace["expansion"] = {"enabled": True, "mode": "blocks", "anchors": [], "added": []}
        elif settings.use_expansion:
            expansions = expand(session, primaries, diagnostics, settings)
        else:
            expansions = []
            trace["expansion"] = {"enabled": False, "anchors": [], "added": []}
        start = time.time()
        below_threshold = [c for c in candidates if c not in primaries]
        decisions = []
        if settings.selection == "marginal":
            # The units that received structural blocks, plus elements linked to the
            # top units by references; the marginal-gain loop chooses among them.
            pool = primaries[:12]
            linked = (linked_candidates(session, query, analysis, pool, settings, trace)
                      if settings.link_evidence else [])
            if settings.gain_version == "review3":
                selected = select_review3(pool + linked, analysis,
                                          link_map(session, pool + linked, _STRONG_LINKS), settings, decisions,
                                          max_items)
            else:
                selected = select_marginal(pool + linked, analysis, link_map(session, pool + linked), settings,
                                           decisions, max_items)
        else:
            selected = select_evidence(primaries + expansions + below_threshold, analysis, max_items, settings,
                                       decisions)
        diagnostics["timings"]["selection"] = round(time.time() - start, 3)
        trace["selection"] = {"method": settings.selection, "insufficient": False, "decisions": decisions}
        evidence = []
        for number, (candidate, content) in enumerate(selected, start=1):
            citation = citation_for(candidate.chunk)
            if candidate.block_bbox:
                citation["bbox"] = candidate.block_bbox   # highlight the whole structural block
                citation["block_members"] = candidate.block_members
            evidence.append({
                "number": number,
                "chunk": candidate.chunk,
                "retrieved_content": content,
                "score": round(candidate.score, 4),
                "rerank_score": None if candidate.rerank_score is None else round(candidate.rerank_score, 4),
                "retrieval_sources": candidate.sources,
                "relation": candidate.relation,
                "expanded_from": candidate.expanded_from,
                "matched_rows": sorted(candidate.matched_rows),
                "element_score": None if candidate.element_score is None else round(candidate.element_score, 4),
                "region": candidate.region,
                "block_members": candidate.block_members,
                "image_paths": list(dict.fromkeys(([candidate.chunk.image_path] if candidate.chunk.image_path else [])
                                                  + candidate.block_images)),
                "citation": citation,
            })
        return _result(evidence, analysis, diagnostics, total_start)
    finally:
        session.close()


def _result(evidence, analysis, diagnostics, total_start):
    diagnostics["timings"]["retrieval_total"] = round(time.time() - total_start, 3)
    diagnostics["evidence_count"] = len(evidence)
    diagnostics["trace"]["final_evidence"] = [
        {"number": e["number"], "chunk_id": e["chunk"].chunk_id, "type": e["chunk"].chunk_type,
         "page": e["chunk"].page_number, "chars": len(e["retrieved_content"])} for e in evidence]
    logger.info("Retrieval: %d evidence items, timings=%s", len(evidence), diagnostics["timings"])
    return {
        "evidence": evidence,
        "insufficient_evidence": not evidence,
        "analysis": analysis.__dict__,
        "diagnostics": diagnostics,
    }


# --- [EXISTING] public interface, preserved for streamlit/app.py and api.py ----

def load_vector_store():
    """Reload the FAISS index/mapping if they changed on disk."""
    return vector_store.get_store()


def search_documents(keyword):
    """Search PostgreSQL for documents whose filename matches keyword.
    Returns source file paths (as stored on chunks)."""
    session = SessionLocal()
    try:
        pattern = f"%{keyword}%"
        documents = session.query(Document.file_path).filter(
            or_(Document.filename.ilike(pattern), Document.file_path.ilike(pattern))).all()
        legacy = session.query(Chunk.source_file).distinct().filter(Chunk.source_file.ilike(pattern)).all()
        return sorted({row[0] for row in documents} | {row[0] for row in legacy})
    finally:
        session.close()


def list_documents():
    session = SessionLocal()
    try:
        return [
            {"document_id": d.document_id, "filename": d.filename, "file_path": d.file_path,
             "created_at": d.created_at, "status": d.status, "metadata": d.metadata_json or {}}
            for d in session.query(Document).order_by(Document.created_at.desc()).all()
        ]
    finally:
        session.close()


def retrieve_all_documents(query, candidate_k=None, top_k=None):
    return retrieve(query, max_items=top_k)["evidence"]


def retrieve_document(query, source_files, candidate_k=None, top_k=None):
    return retrieve(query, source_files=source_files, max_items=top_k)["evidence"]
