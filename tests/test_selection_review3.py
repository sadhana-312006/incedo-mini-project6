"""Review 3 selection score (relevance, structural relevance, coherence, modality
fit, utility, complementarity, redundancy, cost) and adaptive stopping: pure
tests, no database."""

from backend import models as m
from backend.retrieval import (Candidate, ChunkView, analyze_query, answer_type, select_review3)
from backend.retrieval_settings import RetrievalSettings


def unit(chunk_id, text, score, kind=m.TEXT, page=1, region_score=None, section="", expanded_from=None):
    view = ChunkView(id=0, chunk_id=chunk_id, document_id="doc", source_file="doc.pdf", page_number=page,
                     chunk_index=int(chunk_id.split("_")[-1]), chunk_type=kind, section=section, content=text,
                     search_text=text, title="", metadata_json={}, image_path=None)
    candidate = Candidate(chunk=view, rerank_score=score, expanded_from=expanded_from)
    candidate.element_score = score
    candidate.region_score = score if region_score is None else region_score
    return candidate


SETTINGS = RetrievalSettings.default().replace(selection="marginal", gain_version="review3", gain_threshold=0.5)


def kept(decisions):
    return [d["chunk_id"] for d in sorted((d for d in decisions if d["decision"] == "kept"),
                                          key=lambda d: d["position"])]


def record(decisions, chunk_id):
    return next(d for d in decisions if d["chunk_id"] == chunk_id)


def test_answer_type():
    assert answer_type("What percentage of users prefer email?") == "percent"
    assert answer_type("In what year was the company founded?") == "date"
    assert answer_type("How many tables are in the report?") == "number"
    assert answer_type("List the three main contributions") == "list"
    assert answer_type("Who is the author of the report?") == "entity"


def test_irrelevant_units_are_not_added():
    query = analyze_query("What is the encryption time of RSA for a 256 KB file?")
    pool = [unit("c_1", "RSA encryption time for a 256 KB file is 240 ms", 6.0)]
    pool += [unit(f"c_{i}", f"page {i}: 120 units sold in 2024", -6.0, page=i) for i in range(2, 7)]
    decisions = []
    selected = select_review3(pool, query, {}, SETTINGS.replace(sufficiency_stop=False), decisions)
    # new page + number + coverage cannot outweigh a large relevance gap
    assert [c.chunk.chunk_id for c, _ in selected] == ["c_1"]


def test_adaptive_stop_when_evidence_is_sufficient():
    query = analyze_query("What is the RSA encryption time?")
    pool = [unit("c_1", "RSA encryption time is 240 ms", 6.0),
            unit("c_2", "RSA encryption time was measured on a laptop", 5.8)]
    decisions = []
    selected = select_review3(pool, query, {}, SETTINGS.replace(gain_threshold=-10.0), decisions)
    assert len(selected) == 1
    assert record(decisions, "c_2")["reason"] == "evidence_sufficient"


def test_no_sufficiency_stop_when_answer_kind_missing():
    query = analyze_query("How many files were encrypted with RSA?")
    first = unit("c_1", "Files were encrypted with RSA in the experiment", 6.0)
    second = unit("c_2", "In total 48 files were encrypted with RSA", 5.0)
    decisions = []
    select_review3([first, second], query, {}, SETTINGS, decisions)
    assert kept(decisions) == ["c_1", "c_2"]
    assert record(decisions, "c_2")["utility"] == 1.0


def test_structural_relevance_breaks_ties():
    query = analyze_query("What does the dashboard show about revenue?")
    weak_region = unit("c_1", "Revenue by quarter appears in the sidebar", 4.0, region_score=0.0, page=1)
    strong_region = unit("c_2", "The dashboard revenue panel lists monthly totals", 4.0, region_score=6.0, page=2)
    decisions = []
    select_review3([weak_region, strong_region], query, {}, SETTINGS.replace(sufficiency_stop=False,
                                                                             gain_threshold=-10.0), decisions)
    assert kept(decisions)[0] == "c_2"
    assert record(decisions, "c_2")["structural"] > record(decisions, "c_1")["structural"]


def test_complementary_evidence_beats_a_repeat():
    query = analyze_query("Compare the encryption time and decryption time of RSA")
    first = unit("c_1", "RSA encryption time is 240 ms for 256 KB", 6.0)
    repeat = unit("c_2", "RSA encryption time is 240 ms for 256 KB", 5.5)
    complement = unit("c_3", "RSA decryption time is 310 ms for 256 KB", 4.5)
    decisions = []
    select_review3([first, repeat, complement], query, {}, SETTINGS.replace(gain_threshold=0.0), decisions)
    assert kept(decisions) == ["c_1", "c_3"]
    assert record(decisions, "c_2")["reason"] == "redundant"


def test_table_question_takes_a_table():
    query = analyze_query("Which table lists the encryption time of AES?")
    text = unit("c_1", "AES is a symmetric cipher used for encryption", 5.0)
    other_text = unit("c_2", "AES encryption is fast in software", 4.8)
    table = unit("c_3", "File size | AES (ms) | RSA (ms)\n256 KB | 8 | 240", 3.0, kind=m.TABLE)
    decisions = []
    select_review3([text, other_text, table], query, {}, SETTINGS, decisions)
    assert "c_3" in kept(decisions)[:2]
    assert record(decisions, "c_3")["modality"] == 1.0


def test_graded_coherence():
    query = analyze_query("How did energy efficiency change, as shown in Figure 7?")
    paragraph = unit("c_1", "Energy efficiency fell in 2025, as shown in Figure 7", 5.0, section="Results")
    figure = unit("c_9", "Figure 7: energy efficiency trend 2023 to 2025", 3.0, kind=m.IMAGE, page=4)
    same_section = unit("c_2", "Efficiency is measured per unit of output", 3.0, section="Results", page=7)
    near_page = unit("c_3", "Output grew steadily over the period", 3.0, section="Other", page=2)
    decisions = []
    select_review3([paragraph, figure, same_section, near_page], query, {"c_1": {"c_9"}, "c_9": {"c_1"}},
                   SETTINGS.replace(gain_threshold=-10.0, sufficiency_stop=False), decisions)
    assert record(decisions, "c_9")["coherence"] == 1.0
    assert record(decisions, "c_2")["coherence"] == 0.6
    assert record(decisions, "c_3")["coherence"] == 0.3


def test_term_can_be_switched_off_for_ablation():
    query = analyze_query("Which table lists the encryption time of AES?")
    table = unit("c_3", "File size | AES (ms)\n256 KB | 8", 3.0, kind=m.TABLE)
    text = unit("c_1", "AES is a symmetric cipher used for encryption", 5.0)
    weights = (0.75, 0.25, 0.5, 0.0, 0.5, 1.0, 1.0, 1.0)     # modality fit off
    decisions_on, decisions_off = [], []
    select_review3([text, table], query, {}, SETTINGS.replace(gain_threshold=-10.0), decisions_on)
    select_review3([text, table], query, {}, SETTINGS.replace(gain_threshold=-10.0, review3_weights=weights),
                   decisions_off)
    assert record(decisions_on, "c_3")["gain"] > record(decisions_off, "c_3")["gain"]


def test_hard_limits_hold():
    query = analyze_query("encryption time values")
    pool = [unit(f"c_{i}", f"encryption time value {i} term{i}", 5.0, kind=m.TABLE, page=i) for i in range(1, 8)]
    decisions = []
    selected = select_review3(pool, query, {}, SETTINGS.replace(gain_threshold=-10.0, sufficiency_stop=False),
                              decisions)
    assert len(selected) == SETTINGS.max_tables
    assert any(d["reason"] == "type_limit" for d in decisions)
