"""Fast tests of pure logic: no models or Docling. Tests marked integration
only need the database schema to import their module."""

from types import SimpleNamespace

import numpy as np
import pytest

from backend import element_types as m
from backend.evaluation import retrieval_metrics
from backend.lexical import BM25, tokenize
from backend.serializers import (caption_label, is_bare_table_label, normalize_number, roman_to_int,
                                 row_text, table_markdown, table_structure)
from backend.structural import build_relationships, extract_references, heading_label, heading_level


# --- Text utilities ---------------------------------------------------------------

def test_roman_numerals():
    assert roman_to_int("IX") == 9
    assert roman_to_int("XIV") == 14
    assert roman_to_int("ABC") is None
    assert normalize_number("VII") == "7"
    assert normalize_number("3.2") == "3.2"


@pytest.mark.parametrize("text,expected", [
    ("Fig. 4. System architecture", ("figure", "4")),
    ("Figure 12: Wiring", ("figure", "12")),
    ("TABLE IX", ("table", "9")),
    ("Table 3. Ratings", ("table", "3")),
    ("The table shows", None),
])
def test_caption_label(text, expected):
    assert caption_label(text) == expected


def test_bare_table_label():
    assert is_bare_table_label("TABLE IV")
    assert not is_bare_table_label("TABLE IV SECURITY ANALYSIS")


@pytest.mark.parametrize("text,level", [
    ("I. INTRODUCTION", 1), ("IV. SYSTEM ARCHITECTURE", 1), ("A. Key Exchange", 2),
    ("C. Encryption Algorithm", 2), ("3.2.1 Wiring", 3), ("2. Specifications", 1), ("Overview", 1),
])
def test_heading_level(text, level):
    assert heading_level(text) == level


def test_heading_label():
    assert heading_label("IV. SYSTEM ARCHITECTURE") == "section:4"
    assert heading_label("3.2 Wiring") == "section:3.2"
    assert heading_label("C. Encryption") is None


def test_extract_references():
    refs = extract_references("As shown in Fig. 2 and Table IV, see also Section 3.1 and figure 7.")
    assert {"figure:2", "table:4", "section:3.1", "figure:7"} <= refs
    assert extract_references("the table below") == set()


# --- Lexical retrieval ----------------------------------------------------------------

def test_tokenize_keeps_identifiers():
    tokens = tokenize("Error E-1047 on the P-256 curve (ChaCha20-Poly1305)")
    for expected in ("e-1047", "e1047", "1047", "p-256", "p256", "chacha20-poly1305", "poly1305"):
        assert expected in tokens
    assert "the" not in tokens


def test_bm25_exact_identifier_ranks_first():
    documents = [
        "General maintenance instructions for the pump.",
        "Error code E-2210 indicates overheating of the motor.",
        "Error code E-1047 indicates that the impeller is blocked.",
    ]
    scores = BM25(documents).scores("What does E-1047 mean?")
    assert max(scores, key=scores.get) == 2


# --- Fusion / metrics --------------------------------------------------------------

@pytest.mark.integration  # importing retrieval initialises the database schema
def test_rrf_fusion_and_provenance():
    from backend.retrieval import rrf_fuse

    fused = rrf_fuse({"dense": ["a", "b", "c"], "bm25": ["c", "a"]}, {"dense": 1.0, "bm25": 1.0}, k=60)
    order = [chunk_id for chunk_id, _, _ in fused]
    assert order[0] == "a"  # ranks 1 and 2
    assert order.index("c") < order.index("b")  # c appears in both lists
    provenance = {chunk_id: sources for chunk_id, _, sources in fused}
    assert provenance["a"] == ["dense", "bm25"]
    assert provenance["b"] == ["dense"]


def test_retrieval_metrics():
    ranked = [("f", 3), ("f", 1), ("f", 3), ("f", 6), ("f", 9)]
    metrics = retrieval_metrics(ranked, {("f", 3), ("f", 6)}, k=5)
    assert metrics["precision"] == pytest.approx(3 / 5)
    assert metrics["recall"] == 1.0
    assert metrics["mrr"] == 1.0
    assert 0 < metrics["ndcg"] <= 1.0
    miss = retrieval_metrics([("f", 1)], {("f", 2)}, k=5)
    assert miss["recall"] == 0 and miss["mrr"] == 0 and miss["ndcg"] == 0


# --- Tables ---------------------------------------------------------------------------

def _cell(text, header=False):
    return SimpleNamespace(text=text, column_header=header)


def test_table_structure_preserves_grid():
    grid = [[_cell("Model", True), _cell("Flow", True)],
            [_cell("PX-100"), _cell("120")],
            [_cell("PX-200"), _cell("240")]]
    table = SimpleNamespace(data=SimpleNamespace(grid=grid))
    structure = table_structure(table)
    assert structure["headers"] == ["Model", "Flow"]
    assert structure["rows"] == [["PX-100", "120"], ["PX-200", "240"]]
    assert row_text(structure["headers"], structure["rows"][1]) == "Model: PX-200 | Flow: 240"
    markdown = table_markdown(structure["headers"], structure["rows"], row_marks={1})
    assert "| Model | Flow |" in markdown and "► PX-200" in markdown


def test_table_structure_empty():
    assert table_structure(SimpleNamespace(data=None)) == {"headers": [], "rows": []}


# --- Relationships -------------------------------------------------------------------

def _element(order, chunk_type, page, section, **extra):
    element = {"chunk_id": f"c{order}", "order": order, "chunk_type": chunk_type, "page_number": page,
               "section_key": section, "parent_heading": None, "caption_of": None, "parent_id": None,
               "labels": set(), "references": set()}
    element.update(extra)
    return element


def test_build_relationships():
    elements = [
        _element(0, m.HEADING, 1, "c0"),
        _element(1, m.TEXT, 1, "c0", references={"figure:1", "table:1"}),
        _element(2, m.IMAGE, 1, "c0", labels={"figure:1"}),
        _element(3, m.CAPTION, 1, "c0", caption_of="c2"),
        _element(4, m.HEADING, 2, "c4", parent_heading="c0"),
        _element(5, m.TABLE, 2, "c4", labels={"table:1"}),
        _element(6, m.TABLE_ROW, 2, "c4", parent_id="c5"),
        _element(7, m.TEXT, 2, "c4"),
    ]
    edges = {(s, t, r) for s, t, r, _ in build_relationships(elements, window=8)}

    assert ("c1", "c2", m.NEXT) in edges and ("c2", "c1", m.PREVIOUS) in edges
    assert ("c5", "c7", m.NEXT) in edges  # the table row is not part of the reading flow
    assert not any(r in (m.NEXT, m.PREVIOUS) and "c6" in (s, t) for s, t, r in edges)
    assert ("c1", "c3", m.SAME_PAGE) in edges and ("c3", "c1", m.SAME_PAGE) in edges
    assert ("c1", "c5", m.SAME_PAGE) not in edges
    assert ("c5", "c7", m.SAME_SECTION) in edges and ("c1", "c7", m.SAME_SECTION) not in edges
    assert ("c3", "c2", m.CAPTION_OF) in edges
    assert ("c1", "c2", m.REFERENCES) in edges and ("c2", "c1", m.REFERENCED_BY) in edges
    assert ("c1", "c5", m.REFERENCES) in edges
    assert ("c0", "c1", m.CONTAINS) in edges and ("c0", "c4", m.CONTAINS) in edges
    assert ("c0", "c4", m.PARENT_OF) in edges and ("c4", "c0", m.CHILD_OF) in edges
    assert ("c5", "c6", m.PARENT_OF) in edges and ("c6", "c5", m.CHILD_OF) in edges
    assert ("c5", "c4", m.TABLE_OF_SECTION) in edges and ("c2", "c0", m.IMAGE_OF_SECTION) in edges
    # A caption does not "reference" the figure it captions.
    assert ("c3", "c2", m.REFERENCES) not in edges


def _boxed(chunk_id, chunk_type, l, t, r, b, page=1):
    return {"chunk_id": chunk_id, "chunk_type": chunk_type, "page_number": page,
            "bbox": {"l": l, "t": t, "r": r, "b": b, "page_width": 600, "page_height": 800}}


def test_spatial_relationships_from_boxes():
    from backend.structural import build_spatial_relationships

    elements = [
        _boxed("title", m.HEADING, 50, 40, 550, 70),
        _boxed("para", m.TEXT, 50, 80, 550, 200),          # 10 pt below the title
        _boxed("chart", m.IMAGE, 50, 300, 550, 600),
        _boxed("label", m.TEXT, 100, 500, 200, 520),         # lies on the chart
        _boxed("far", m.TEXT, 50, 740, 550, 780),
        _boxed("row", m.TABLE_ROW, 0, 0, 1, 1),              # rows are skipped
        _boxed("other_page", m.TEXT, 50, 80, 550, 200, page=2),
    ]
    edges = {(s, t, r) for s, t, r, _ in build_spatial_relationships(elements)}
    assert ("title", "para", m.SPATIAL_NEAR) in edges and ("para", "title", m.SPATIAL_NEAR) in edges
    assert ("title", "para", m.ABOVE) in edges and ("para", "title", m.BELOW) in edges
    assert ("label", "chart", m.INSIDE_REGION) in edges and ("chart", "label", m.REGION_CONTAINS) in edges
    assert not any("far" in (s, t) and r == m.SPATIAL_NEAR for s, t, r in edges)   # 140 pt away
    assert not any("row" in (s, t) for s, t, _ in edges)
    assert not any("other_page" in (s, t) for s, t, _ in edges)


def test_relationship_window_limits_edges():
    elements = [_element(i, m.TEXT, 1, "s") for i in range(50)]
    edges = [e for e in build_relationships(elements, window=4) if e[2] == m.SAME_PAGE]
    assert len(edges) <= 50 * 4 * 2


# --- Chunking --------------------------------------------------------------------------

@pytest.mark.integration  # importing ingestion initialises the database schema
def test_split_text_respects_limit():
    from backend.ingestion import split_text

    text = " ".join(f"Sentence number {i} explains a detail." for i in range(200))
    parts = split_text(text, 300)
    assert len(parts) > 1 and all(len(p) <= 300 for p in parts)
    assert " ".join(parts).split() == text.split()


# --- Vector store --------------------------------------------------------------------

@pytest.fixture
def isolated_store(tmp_path, monkeypatch):
    from backend import config, vector_store

    monkeypatch.setattr(config, "FAISS_INDEX_PATH", tmp_path / "i.bin")
    monkeypatch.setattr(config, "MAPPING_PATH", tmp_path / "m.npy")
    monkeypatch.setattr(config, "INDEX_META_PATH", tmp_path / "i.bin.meta.json")
    vector_store.invalidate_cache()
    yield vector_store
    vector_store.invalidate_cache()


def _unit_vectors(n, dim=768, seed=0):
    vectors = np.random.default_rng(seed).normal(size=(n, dim)).astype("float32")
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def test_vector_store_append_search_and_consistency(isolated_store):
    vs = isolated_store
    vectors = _unit_vectors(5)
    ids = [f"doc_chunk_{i}" for i in range(5)]
    with vs.write_lock():
        assert vs.append_and_commit(vectors, ids, lambda: None) == 5
    store = vs.get_store()
    assert store.count == 5 and store.mapping == ids
    hits = store.search(vectors[3:4], 2)
    assert hits[0][1] == "doc_chunk_3" and hits[0][2] == pytest.approx(1.0, abs=1e-4)
    restricted = store.search(vectors[3:4], 2, allowed_positions=[0, 1])
    assert {h[1] for h in restricted} <= {"doc_chunk_0", "doc_chunk_1"}
    report = vs.diagnose()
    assert report["ok"], report


def test_vector_store_rolls_back_when_db_commit_fails(isolated_store):
    vs = isolated_store
    with vs.write_lock():
        vs.append_and_commit(_unit_vectors(2), ["a", "b"], lambda: None)

    def failing_commit():
        raise RuntimeError("database down")

    with vs.write_lock(), pytest.raises(RuntimeError):
        vs.append_and_commit(_unit_vectors(2, seed=1), ["c", "d"], failing_commit)
    store = vs.load_from_disk()
    assert store.mapping == ["a", "b"] and store.count == 2


def test_vector_store_rejects_duplicates_and_detects_mismatch(isolated_store):
    from backend import config

    vs = isolated_store
    with vs.write_lock():
        vs.append_and_commit(_unit_vectors(2), ["a", "b"], lambda: None)
        with pytest.raises(vs.VectorStoreError):
            vs.append_and_commit(_unit_vectors(1), ["a"], lambda: None)
    np.save(str(config.MAPPING_PATH), np.array(["a"], dtype=object), allow_pickle=True)
    with pytest.raises(vs.VectorStoreError, match="mapping has 1"):
        vs.load_from_disk()
    report = vs.diagnose()
    assert not report["ok"]
    assert next(c for c in report["checks"] if c["check"] == "count_matches")["ok"] is False


def test_vector_store_missing_mapping_is_an_error(isolated_store):
    from backend import config

    vs = isolated_store
    with vs.write_lock():
        vs.append_and_commit(_unit_vectors(1), ["a"], lambda: None)
    config.MAPPING_PATH.unlink()
    with pytest.raises(vs.VectorStoreError, match="Missing"):
        vs.load_from_disk()


def test_vector_store_detects_model_mismatch(isolated_store, monkeypatch):
    from backend import config

    vs = isolated_store
    with vs.write_lock():
        vs.append_and_commit(_unit_vectors(1), ["a"], lambda: None)
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "some/other-model")
    with pytest.raises(vs.VectorStoreError, match="mismatch"):
        vs.load_from_disk()


# --- Citations -----------------------------------------------------------------------

def _evidence(number):
    return {"number": number, "citation": {"filename": "f.pdf", "page_number": number, "chunk_type": "TextItem",
                                           "chunk_id": f"c{number}"}}


def test_resolve_citations_drops_invented_markers():
    from backend.llm import format_sources, resolve_citations

    answer, citations = resolve_citations("A is 5 [2]. B is 7 [1, 9]. C [7].", [_evidence(1), _evidence(2)])
    assert answer == "A is 5 [2]. B is 7 [1]. C."
    assert [c["marker"] for c in citations] == [2, 1]
    assert all(c["cited"] for c in citations)
    assert format_sources(citations)[0] == "[2] f.pdf — Page 2"


def test_resolve_citations_lists_all_evidence_when_uncited():
    from backend.llm import resolve_citations

    _, citations = resolve_citations("No markers here.", [_evidence(1), _evidence(2)])
    assert [c["marker"] for c in citations] == [1, 2]
    assert not any(c["cited"] for c in citations)


def test_generation_without_evidence_is_controlled():
    from backend.llm import INSUFFICIENT_MESSAGE, generate_grounded_answer

    result = generate_grounded_answer("anything", [])
    assert result["insufficient_evidence"] and result["answer"] == INSUFFICIENT_MESSAGE
    assert result["citations"] == []


def test_llm_failure_is_reported(monkeypatch):
    from backend import llm

    class Broken:
        def chat(self, **_):
            raise ConnectionError("ollama not running")

    monkeypatch.setattr(llm, "get_client", lambda: Broken())
    chunk = SimpleNamespace(source_file="f.pdf", page_number=1, section_path="", chunk_type="TextItem", image_path=None)
    result = llm.generate_grounded_answer("q", [{"number": 1, "chunk": chunk, "retrieved_content": "x",
                                                 "citation": {}}])
    assert result["error"] and "ollama not running" in result["answer"]
