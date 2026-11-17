"""Retrieval, structural relationships, consistency and evidence selection."""

from types import SimpleNamespace

import pytest

from backend import element_types as m

pytestmark = pytest.mark.integration


def _chunks(result):
    return [e["chunk"] for e in result["evidence"]]


# --- Retrieval by query type -------------------------------------------------------

def test_semantic_query_with_different_wording(ingested, pdfs):
    from backend.retrieval import retrieve

    # The manual says "remove it every 500 operating hours and rinse it".
    result = retrieve("How often should the filter be cleaned?", source_files=[str(pdfs["manual"])])
    assert not result["insufficient_evidence"]
    # What the LLM receives (v2 packs neighbouring elements into structural blocks).
    top = " ".join(e["retrieved_content"] for e in result["evidence"][:3])
    assert "500 operating hours" in top
    assert "dense" in result["evidence"][0]["retrieval_sources"]


def test_exact_technical_term(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("E-1047", source_files=[str(pdfs["manual"])])
    first = result["evidence"][0]
    assert "E-1047" in first["chunk"].content
    assert "bm25" in first["retrieval_sources"]
    assert "E-1047" in result["analysis"]["identifiers"]


def test_error_code_in_natural_question_beats_similar_codes(ingested, pdfs):
    from backend.retrieval import exact_identifier_bonus, retrieve

    assert exact_identifier_bonus(["E-1047"], "Error code E-1047 indicates") > 0
    assert exact_identifier_bonus(["E-1047"], "Error code E-10470 indicates") == 0
    assert exact_identifier_bonus(["AES"], "AES is fast") == 0  # only identifiers with digits

    result = retrieve("What does error E-1047 mean?", source_files=[str(pdfs["manual"])])
    assert "E-1047" in result["evidence"][0]["chunk"].content


def test_table_query_returns_whole_table(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("What is the maximum flow rate of the PX-200 model?", source_files=[str(pdfs["manual"])])
    tables = [e for e in result["evidence"] if e["chunk"].chunk_type == m.TABLE]
    assert tables, [e["chunk"].chunk_type for e in result["evidence"]]
    content = tables[0]["retrieved_content"]
    # Full table (all models) is provided, not a single row.
    for model in ("PX-100", "PX-200", "PX-300"):
        assert model in content
    assert "240" in content


def test_image_query_returns_image_and_context(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("Explain the controller block diagram", source_files=[str(pdfs["manual"])])
    assert result["analysis"]["wants_image"]
    types = [c.chunk_type for c in _chunks(result)]
    assert m.IMAGE in types
    image = next(e for e in result["evidence"] if e["chunk"].chunk_type == m.IMAGE)
    assert "Figure 1" in image["retrieved_content"]
    assert image["citation"]["image_id"] == image["chunk"].chunk_id
    # Explanatory text accompanies the image (inside its structural block, or as its own item).
    context = " ".join(e["retrieved_content"] for e in result["evidence"])
    assert "regulates the speed" in context or "architecture is shown" in context


def test_cross_section_query(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("What must be done before restarting after a blocked impeller, and how often is the strainer maintained?",
                      source_files=[str(pdfs["manual"])])
    # Both sections must reach the LLM, as separate items or inside one structural block.
    context = " ".join(e["retrieved_content"] for e in result["evidence"])
    assert "500 operating hours" in context and "E-1047" in context


def test_specific_document_restricts_results(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("maximum flow rate of the pump", source_files=[str(pdfs["other"])])
    assert result["evidence"]
    assert {c.source_file for c in _chunks(result)} == {str(pdfs["other"].resolve())}


def test_all_documents_search_spans_corpus(ingested, pdfs):
    from backend.retrieval import retrieve

    result = retrieve("Industrial water pump service manual models HX-900 and PX-200", max_items=8)
    files = {c.filename for c in _chunks(result)}
    assert {"px200_manual.pdf", "hx900_manual.pdf"} <= files


def test_real_paper_table_and_figure_queries(ingested):
    if "paper" not in ingested:
        pytest.skip("real sample PDF not available")
    from backend.retrieval import retrieve

    files = [ingested["paper"]["document_id"]]
    table = retrieve("encryption time of RSA for a 256 KB file", document_ids=files)
    assert table["evidence"][0]["chunk"].chunk_type == m.TABLE
    assert "TABLE VII" in table["evidence"][0]["retrieved_content"]
    figure = retrieve("Explain the system architecture shown in the diagram", document_ids=files)
    assert any(e["chunk"].chunk_type == m.IMAGE and "Fig. 4" in e["retrieved_content"] for e in figure["evidence"])
    reference = retrieve("What does Table IV show?", document_ids=files)
    assert "TABLE IV" in reference["evidence"][0]["retrieved_content"]
    assert "structural" in reference["evidence"][0]["retrieval_sources"]


def test_irrelevant_query_reports_insufficient_evidence(ingested):
    from backend.rag import answer_question

    result = answer_question("Who won the football world cup in 1998?")
    assert result["insufficient_evidence"]
    assert result["citations"] == []


def test_search_documents(ingested, pdfs):
    from backend.retrieval import search_documents

    assert search_documents("px200") == [str(pdfs["manual"].resolve())]
    assert search_documents("no-such-file") == []


# --- Structural relationships --------------------------------------------------------

def _relations(chunk_id, relationship_type):
    from backend.models import Relationship, SessionLocal

    session = SessionLocal()
    try:
        return [r.target_element_id for r in session.query(Relationship).filter_by(
            source_element_id=chunk_id, relationship_type=relationship_type)]
    finally:
        session.close()


def _manual_chunks(ingested):
    from backend.models import Chunk, SessionLocal

    session = SessionLocal()
    try:
        return session.query(Chunk).filter_by(document_id=ingested["manual"]["document_id"]).order_by(Chunk.chunk_index).all()
    finally:
        session.close()


def test_next_and_previous(ingested):
    chunks = [c for c in _manual_chunks(ingested) if c.chunk_type != m.TABLE_ROW]
    first, second = chunks[0], chunks[1]
    assert second.chunk_id in _relations(first.chunk_id, m.NEXT)
    assert first.chunk_id in _relations(second.chunk_id, m.PREVIOUS)


def test_same_section_and_same_page(ingested):
    chunks = _manual_chunks(ingested)
    errors = [c for c in chunks if "Error code" in c.content]
    assert len(errors) == 2
    assert errors[1].chunk_id in _relations(errors[0].chunk_id, m.SAME_SECTION)
    assert errors[1].chunk_id in _relations(errors[0].chunk_id, m.SAME_PAGE)
    intro = next(c for c in chunks if "centrifugal" in c.content)
    assert errors[0].chunk_id not in _relations(intro.chunk_id, m.SAME_PAGE)


def test_caption_of_and_references(ingested):
    chunks = _manual_chunks(ingested)
    image = next(c for c in chunks if c.chunk_type == m.IMAGE)
    caption = next(c for c in chunks if c.chunk_type == m.CAPTION and "Figure 1" in c.content)
    assert image.chunk_id in _relations(caption.chunk_id, m.CAPTION_OF)
    intro = next(c for c in chunks if "shown in Figure 1" in c.content)
    assert image.chunk_id in _relations(intro.chunk_id, m.REFERENCES)
    assert intro.chunk_id in _relations(image.chunk_id, m.REFERENCED_BY)
    heading = next(c for c in chunks if c.content == "5. Troubleshooting")
    assert any(c.chunk_id in _relations(heading.chunk_id, m.CONTAINS) for c in chunks if "E-1047" in c.content)


# --- Consistency -------------------------------------------------------------------------

def test_faiss_mapping_postgres_consistent(ingested):
    from backend import vector_store
    from backend.models import SessionLocal

    session = SessionLocal()
    try:
        report = vector_store.diagnose(session)
    finally:
        session.close()
    assert report["ok"], report["checks"]
    store = vector_store.get_store()
    assert store.index.d == 768
    assert store.count == len(store.mapping)


def test_missing_db_rows_are_diagnosed(ingested, tmp_path, monkeypatch):
    import shutil

    import numpy as np

    from backend import config, vector_store
    from backend.models import SessionLocal

    # Copy the live test index, then corrupt the copy's mapping.
    for name in ("FAISS_INDEX_PATH", "MAPPING_PATH", "INDEX_META_PATH"):
        target = tmp_path / getattr(config, name).name
        shutil.copy(getattr(config, name), target)
        monkeypatch.setattr(config, name, target)
    mapping = np.load(str(config.MAPPING_PATH), allow_pickle=True).tolist()
    replaced = mapping[0]
    mapping[0] = "ghost_chunk_1"
    np.save(str(config.MAPPING_PATH), np.array(mapping, dtype=object), allow_pickle=True)

    session = SessionLocal()
    try:
        checks = {c["check"]: c for c in vector_store.diagnose(session)["checks"]}
    finally:
        session.close()
    assert not checks["mapping_ids_in_postgres"]["ok"] and "ghost_chunk_1" in checks["mapping_ids_in_postgres"]["detail"]
    assert not checks["postgres_chunks_indexed"]["ok"] and replaced in checks["postgres_chunks_indexed"]["detail"]
    assert checks["count_matches"]["ok"]


def test_manage_check_command(ingested, capsys):
    from backend.manage import main

    assert main(["check"]) == 0
    assert "CONSISTENT" in capsys.readouterr().out


# --- Evidence selection ---------------------------------------------------------------

def _candidate(chunk_id, chunk_type, content, score, expanded_from=None):
    from backend.retrieval import Candidate, ChunkView

    view = ChunkView(id=0, chunk_id=chunk_id, document_id="d", source_file="f.pdf", page_number=1, chunk_index=0,
                     chunk_type=chunk_type, section="S", content=content, search_text="", title="",
                     metadata_json={}, image_path=None)
    return Candidate(chunk=view, rerank_score=score, sources=["dense"], expanded_from=expanded_from)


def test_evidence_selection_removes_redundancy_and_respects_budget():
    from backend.retrieval import analyze_query, select_evidence
    from backend.retrieval_settings import RetrievalSettings

    text = "SecureGeoCrypt uses ECDH on the P-256 curve to derive shared secrets between parties."
    candidates = [
        _candidate("a", m.TEXT, text, 5.0),
        _candidate("b", m.TEXT, text + " ", 4.0),  # near duplicate
        _candidate("c", m.TEXT, "Completely different content about geo-fencing radius.", 3.0),
        _candidate("d", m.TEXT, "Weak match about something else entirely here.", -9.0),
    ]
    v1 = RetrievalSettings.v1()
    selected = select_evidence(candidates, analyze_query("which curve"), settings=v1)
    ids = [c.chunk.chunk_id for c, _ in selected]
    assert ids == ["a", "c"]

    ids = [c.chunk.chunk_id for c, _ in select_evidence(candidates, analyze_query("which curve"),
                                                         settings=v1.replace(max_context_chars=len(text) + 10))]
    assert ids == ["a"]


def test_evidence_selection_keeps_expansion_only_with_anchor():
    from backend.retrieval import analyze_query, select_evidence

    candidates = [
        _candidate("anchor", m.TEXT, "Anchor paragraph about the override secret.", 4.0),
        _candidate("ctx", m.TEXT, "Neighbouring explanatory paragraph.", -8.0, expanded_from="anchor"),
        _candidate("orphan", m.TEXT, "Context whose anchor was not selected.", 3.0, expanded_from="missing"),
    ]
    from backend.retrieval_settings import RetrievalSettings

    ids = [c.chunk.chunk_id for c, _ in select_evidence(candidates, analyze_query("override"),
                                                         settings=RetrievalSettings.v1())]
    assert ids == ["anchor", "ctx"]


def test_legacy_flattened_table_is_rendered_as_table():
    from backend.retrieval import Candidate, ChunkView, legacy_table_structure, render_content

    view = ChunkView(id=0, chunk_id="legacy_chunk_50", document_id="d", source_file="f.pdf", page_number=7,
                     chunk_index=50, chunk_type=m.TABLE, section="VI", search_text="", title="", image_path=None,
                     content="File Size: 128 KB | RSA (ms): 120\nFile Size: 256 KB | RSA (ms): 240",
                     metadata_json={"headers": ["File Size", "RSA (ms)"], "title": ""})
    assert legacy_table_structure(view)["rows"] == [["128 KB", "120"], ["256 KB", "240"]]
    rendered = render_content(Candidate(chunk=view))
    assert "| File Size | RSA (ms) |" in rendered and "| 256 KB | 240 |" in rendered


@pytest.mark.parametrize("question,pages", [
    ("How many people are in the images on the cover?", [1]),
    ("What is shown on the last page?", [-1]),
    ("Which chart is on page 12?", [12]),
    ("What does the second slide say?", [2]),
    ("How much did revenue grow?", []),
])
def test_layout_pages(question, pages):
    from backend.retrieval import layout_pages

    assert layout_pages(question) == pages


def test_gate_mode_guarantees_evidence_without_floor():
    from backend.retrieval import analyze_query, select_evidence
    from backend.retrieval_settings import RetrievalSettings

    candidates = [_candidate("a", m.TEXT, "Strong match about pumps.", -7.0),
                  _candidate("b", m.TEXT, "Second paragraph on maintenance.", -8.0),
                  _candidate("c", m.TEXT, "Third paragraph about seals.", -8.5),
                  _candidate("d", m.TEXT, "Fourth paragraph on motors.", -9.5)]
    v1 = select_evidence(candidates, analyze_query("pumps"), settings=RetrievalSettings.v1())
    assert v1 == []  # every element is below the v1 floor of -6
    decisions = []
    v2 = select_evidence(candidates, analyze_query("pumps"),
                         settings=RetrievalSettings.default().replace(relevance_mode="gate", guaranteed_evidence=3,
                                                                 rerank_relative_margin=0.5),
                         decisions=decisions)
    assert [c.chunk.chunk_id for c, _ in v2] == ["a", "b", "c"]
    assert {d["reason"] for d in decisions if d["decision"] == "kept"} >= {"guaranteed_evidence"}


def test_gate_rejects_out_of_scope_and_structural_blocks(ingested, pdfs):
    from backend.retrieval import retrieve
    from backend.retrieval_settings import RetrievalSettings

    v2 = RetrievalSettings.default().replace(relevance_mode="gate", gate_threshold=-6.0,
                                             structural_relevance="regions", evidence_packaging="blocks",
                                             rerank_context="window", layout_queries=True)
    off_topic = retrieve("Who won the football world cup in 1998?", source_files=[str(pdfs["manual"])], settings=v2)
    assert off_topic["insufficient_evidence"]
    assert off_topic["diagnostics"]["trace"]["gate"]["in_scope"] is False

    result = retrieve("What does error E-1047 mean?", source_files=[str(pdfs["manual"])], settings=v2)
    trace = result["diagnostics"]["trace"]
    assert trace["gate"]["in_scope"] and trace["structural_relevance"]["regions"]
    assert trace["rerank"]["input"] == "window"
    first = result["evidence"][0]
    assert "E-1047" in first["retrieved_content"]
    # The block carries the surrounding structure, not just one element.
    assert len(first["block_members"]) > 1 and first["citation"]["bbox"]
    ranking_regions = [r["region"] for r in trace["ranking"]]
    assert len(ranking_regions) == len(set(ranking_regions))   # one ranking entry per region


def test_heading_only_anchor_takes_following_elements(ingested, pdfs):
    from backend.models import Chunk, SessionLocal
    from backend.retrieval import Candidate, ChunkView, assemble_blocks
    from backend.retrieval_settings import RetrievalSettings

    session = SessionLocal()
    try:
        row = session.query(Chunk).filter(Chunk.content == "5. Troubleshooting").first()
        candidate = Candidate(chunk=ChunkView.from_row(row), rerank_score=2.0)
        assemble_blocks(session, [candidate], RetrievalSettings.default().replace(block_chars=2000), {})
    finally:
        session.close()
    assert "E-1047" in candidate.block_text   # the heading brings the text it introduces


def test_image_question_guarantees_image_evidence():
    from backend.retrieval import analyze_query, select_evidence

    candidates = [_candidate(f"t{i}", m.TEXT, f"Paragraph {i} about unrelated topic number {i}.", 5.0 - i * 0.1)
                  for i in range(10)]
    candidates.append(_candidate("img", m.IMAGE, "IMAGE CAPTION: Fig. 4. System architecture", -2.0))
    selected = select_evidence(candidates, analyze_query("Explain the architecture diagram"), max_items=5)
    assert "img" in [c.chunk.chunk_id for c, _ in selected]
