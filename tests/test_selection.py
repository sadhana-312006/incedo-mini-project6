"""Marginal-gain (set-aware) evidence selection: pure tests, no database."""

from backend import models as m
from backend.retrieval import Candidate, ChunkView, analyze_query, select_marginal
from backend.retrieval_settings import RetrievalSettings


def unit(chunk_id, text, score, kind=m.TEXT, page=1, expanded_from=None):
    view = ChunkView(id=0, chunk_id=chunk_id, document_id="doc", source_file="doc.pdf", page_number=page,
                     chunk_index=int(chunk_id.split("_")[-1]), chunk_type=kind, section="", content=text,
                     search_text=text, title="", metadata_json={}, image_path=None)
    candidate = Candidate(chunk=view, rerank_score=score, expanded_from=expanded_from)
    candidate.element_score = score
    return candidate


SETTINGS = RetrievalSettings.default().replace(selection="marginal")


def kept(decisions):
    return [d["chunk_id"] for d in sorted((d for d in decisions if d["decision"] == "kept"),
                                          key=lambda d: d["position"])]


def test_stops_when_nothing_adds_enough():
    query = analyze_query("What is the encryption time of RSA for a 256 KB file?")
    pool = [unit("c_1", "RSA encryption time for a 256 KB file is 240 ms", 6.0)]
    pool += [unit(f"c_{i}", f"unrelated paragraph number {i} about weather", -6.0) for i in range(2, 7)]
    decisions = []
    selected = select_marginal(pool, query, {}, SETTINGS, decisions)
    assert [c.chunk.chunk_id for c, _ in selected] == ["c_1"]
    assert sum(d["reason"] == "gain_below_threshold" for d in decisions) == 5


def test_prefers_complementary_evidence_over_a_repeat():
    query = analyze_query("Compare the encryption time and decryption time of RSA")
    first = unit("c_1", "RSA encryption time is 240 ms for 256 KB", 6.0)
    repeat = unit("c_2", "RSA encryption time is 240 ms for 256 KB", 5.5)
    complement = unit("c_3", "RSA decryption time is 310 ms for 256 KB", 4.5)
    decisions = []
    select_marginal([first, repeat, complement], query, {}, SETTINGS, decisions)
    order = kept(decisions)
    assert order[:2] == ["c_1", "c_3"]
    assert "c_2" not in order or order.index("c_2") > order.index("c_3")


def test_table_question_takes_a_table():
    query = analyze_query("Which table lists the encryption time of AES?")
    text = unit("c_1", "AES is a symmetric cipher used for encryption", 5.0)
    other_text = unit("c_2", "AES encryption is fast in software", 4.8)
    table = unit("c_3", "File size | AES (ms) | RSA (ms)\n256 KB | 8 | 240", 3.0, kind=m.TABLE)
    decisions = []
    select_marginal([text, other_text, table], query, {}, SETTINGS, decisions)
    assert kept(decisions).index("c_3") <= 1


def test_linked_element_is_coherent_with_its_anchor():
    query = analyze_query("How is the energy trend shown in Figure 7?")
    paragraph = unit("c_1", "Energy efficiency fell in 2025, as shown in Figure 7", 5.0)
    figure = unit("c_9", "Figure 7: energy efficiency trend 2023 to 2025", 2.0, kind=m.IMAGE, page=4,
                  expanded_from="c_1")
    distractor = unit("c_5", "Energy prices are reported in the appendix", 2.0)
    decisions = []
    select_marginal([paragraph, distractor, figure], query, {"c_1": {"c_9"}, "c_9": {"c_1"}}, SETTINGS, decisions)
    record = next(d for d in decisions if d["chunk_id"] == "c_9")
    assert record["decision"] == "kept" and record["coherence"] == 1.0


def test_hard_limits_hold():
    query = analyze_query("encryption time values")
    pool = [unit(f"c_{i}", f"encryption time value {i} term{i}", 5.0, kind=m.TABLE) for i in range(1, 8)]
    decisions = []
    selected = select_marginal(pool, query, {}, SETTINGS.replace(gain_threshold=-10.0), decisions)
    assert len(selected) == SETTINGS.max_tables
    assert any(d["reason"] == "type_limit" for d in decisions)
