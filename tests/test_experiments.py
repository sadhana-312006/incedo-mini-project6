"""Retrieval settings/ablations, trace completeness and the experiment runner
(end to end on the synthetic manuals, with a fake LLM)."""

import json

import pytest

from backend import element_types as m

pytestmark = pytest.mark.integration

QUESTION = "What is the maximum flow rate of the PX-200 model?"


def _retrieve(pdfs, **changes):
    from backend.retrieval import retrieve
    from backend.retrieval_settings import RetrievalSettings

    settings = RetrievalSettings.default().replace(**changes)
    return retrieve(QUESTION, source_files=[str(pdfs["manual"])], settings=settings)


def _ids(result):
    return [e["chunk"].chunk_id for e in result["evidence"]]


def test_default_settings_reproduce_production_pipeline(ingested, pdfs):
    from backend.retrieval import retrieve

    implicit = retrieve(QUESTION, source_files=[str(pdfs["manual"])])
    explicit = _retrieve(pdfs)
    assert _ids(implicit) == _ids(explicit)
    assert [e["retrieved_content"] for e in implicit["evidence"]] == [e["retrieved_content"] for e in explicit["evidence"]]


def test_trace_is_complete_and_every_candidate_has_a_decision(ingested, pdfs):
    trace = _retrieve(pdfs)["diagnostics"]["trace"]
    for key in ("analysis", "settings_diff", "scope", "channels", "fusion", "rerank", "promotions", "ranking",
                "expansion", "selection", "final_evidence"):
        assert key in trace, key
    assert {"dense", "bm25"} <= set(trace["channels"])
    assert trace["fusion"]["method"] == "rrf" and trace["fusion"]["ranking"]
    assert all("cross_encoder" in s and "identifier_bonus" in s for s in trace["rerank"]["scores"])
    decisions = trace["selection"]["decisions"]
    assert decisions and all(d["decision"] in ("kept", "dropped") and d["reason"] for d in decisions)
    kept = [d["chunk_id"] for d in decisions if d["decision"] == "kept"]
    assert kept == [e["chunk_id"] for e in trace["final_evidence"]]
    ranked = {r["chunk_id"] for r in trace["ranking"]}
    assert ranked <= {d["chunk_id"] for d in decisions}  # every ranked candidate got a decision


@pytest.mark.parametrize("changes,check", [
    (dict(use_bm25=False), lambda t: "bm25" not in t["channels"]),
    (dict(use_dense=False), lambda t: "dense" not in t["channels"]),
    (dict(use_table_channel=False, use_image_channel=False),
     lambda t: not {"table", "image"} & set(t["channels"])),
    (dict(fusion="interleave"), lambda t: t["fusion"]["method"] == "interleave" and t["fusion"]["weights"] is None),
    (dict(use_reranker=False), lambda t: t["rerank"]["enabled"] is False),
    (dict(use_promotion=False), lambda t: t["promotions"] is None),
    (dict(evidence_packaging="items", use_expansion=False),
     lambda t: t["expansion"]["enabled"] is False and not t["expansion"]["added"]),
    (dict(structural_relevance="off"), lambda t: "structural_relevance" not in t),
    (dict(relevance_mode="floor"), lambda t: "gate" not in t),
    (dict(selection="topk"), lambda t: t["selection"]["method"] == "topk"),
    (dict(exclude_types={m.TABLE_ROW}),
     lambda t: all(r["type"] != m.TABLE_ROW for r in t["ranking"])),
])
def test_each_switch_changes_the_pipeline(ingested, pdfs, changes, check):
    trace = _retrieve(pdfs, **changes)["diagnostics"]["trace"]
    assert check(trace), trace.get("settings_diff")
    assert trace["settings_diff"]


def test_structural_reference_channel_switch(ingested, pdfs):
    from backend.retrieval import retrieve
    from backend.retrieval_settings import RetrievalSettings

    on = retrieve("What does Table 1 list?", source_files=[str(pdfs["manual"])])
    off = retrieve("What does Table 1 list?", source_files=[str(pdfs["manual"])],
                   settings=RetrievalSettings.default().replace(use_structural_channel=False))
    assert "structural" in on["diagnostics"]["trace"]["channels"]
    assert "structural" not in off["diagnostics"]["trace"]["channels"]


# --- Runner end to end ------------------------------------------------------------------------

class FakeLLM:
    def chat(self, stream=False, **_):
        return {"message": {"content": "The PX-200 delivers 240 L/min [1].\nFinal answer: 240"}}

    def list(self):
        return {"models": [{"model": "fake", "digest": "sha256:fake"}]}


@pytest.fixture
def run(ingested, pdfs, tmp_path, monkeypatch):
    from backend import config, evaluator, llm
    from backend.experiments import systems
    from backend.experiments.runner import Run

    monkeypatch.setattr(llm, "get_client", lambda: FakeLLM())
    monkeypatch.setattr(evaluator, "evaluate_rag", lambda q, c, a: {
        k: {"score": 4} for k in ("context_relevance", "faithfulness", "answer_relevance", "answer_completeness",
                                  "citation_correctness")})
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)  # experiment journal goes to tmp
    manual = str(pdfs["manual"].resolve())
    dataset = [
        {"id": "q1", "question": QUESTION, "answer": "240", "answer_format": "Int", "doc_files": [manual],
         "gold_pages": [["px200_manual.pdf", 1]], "evidence_sources": ["Table"], "category": "Table",
         "cross_page": False},
        {"id": "q2", "question": "What does error E-1047 mean?", "answer": "impeller is blocked",
         "answer_format": "Str", "doc_files": [manual], "gold_pages": [["px200_manual.pdf", 2]],
         "evidence_sources": ["Pure-text"], "category": "Pure-text", "cross_page": False},
        {"id": "q3", "question": "Who won the football world cup in 1998?", "answer": "Not answerable",
         "answer_format": "None", "doc_files": [manual], "gold_pages": [], "evidence_sources": [],
         "category": "Unanswerable", "cross_page": False},
    ]
    path = tmp_path / "dataset.json"
    path.write_text(json.dumps({"questions": dataset}), encoding="utf-8")
    chosen = systems.get(["B3_hybrid", "StructRAG", "A_no_structure_context", "A_no_context_text"])
    return Run(tmp_path / "run", path, chosen, command="pytest")


def test_runner_stages_manifest_traces_and_report(run):
    from backend.experiments.report import write_report

    run.write_manifest(["retrieval", "answers", "judge"])
    run.run_retrieval()
    retrieval = run.records("retrieval")
    assert len(retrieval) == 4 * 3 and all(r["status"] == "ok" for r in retrieval)
    q1 = next(r for r in retrieval if r["system"] == "StructRAG" and r["id"] == "q1")
    assert q1["metrics"]["recall@5"] == 1.0 and q1["metrics"]["context_tokens"] > 0
    q3 = next(r for r in retrieval if r["system"] == "StructRAG" and r["id"] == "q3")
    assert q3["metrics"]["recall@5"] is None  # unanswerable: undefined, excluded from means

    run.run_answers(["StructRAG", "B3_hybrid"])
    answers = {(r["system"], r["id"]): r for r in run.records("answers")}
    assert answers[("StructRAG", "q1")]["pred"] == "240" and answers[("StructRAG", "q1")]["score"] == 1.0
    assert answers[("StructRAG", "q3")]["pred"] == "Not answerable"  # no evidence -> controlled refusal

    run.run_judge(["StructRAG", "B3_hybrid"], sample=2)
    assert len(run.records("judge")) == 4

    manifest = json.loads((run.dir / "manifest.json").read_text(encoding="utf-8"))
    for key in ("systems", "models", "config", "libraries", "hardware", "code_sha256", "dataset"):
        assert manifest[key], key
    assert "***" in manifest["config"]["DATABASE_URL"]
    assert any(s["settings_diff_from_full"] == {"evidence_packaging": "items", "use_expansion": False}
               for s in manifest["systems"])

    trace_lines = (run.dir / "traces" / "StructRAG.jsonl").read_text(encoding="utf-8").splitlines()
    stages = {json.loads(line)["stage"] for line in trace_lines}
    assert stages == {"retrieval", "answers", "judge"}
    answer_trace = next(json.loads(l) for l in trace_lines if json.loads(l)["stage"] == "answers")
    assert answer_trace["prompt"] and answer_trace["raw_output"] and "extracted_prediction" in answer_trace

    summary = write_report(run)
    assert summary["systems"]["StructRAG"]["answers"]["accuracy"]["mean"] is not None
    assert "A_no_structure_context" in summary["comparisons"]
    for name in ("results.md", "summary.json", "tables/retrieval.tex", "tables/ablations.csv"):
        assert (run.dir / "report" / name).exists(), name
    assert (run.dir / "report" / "figures" / "efficiency.png").exists()
    journal = (run.dir.parent / "docs" / "research" / "EXPERIMENT_LOG.md").read_text(encoding="utf-8")
    assert run.dir.name in journal


def test_rescore_recomputes_from_raw_outputs(run):
    run.run_retrieval()
    run.run_answers(["StructRAG"])
    before = {r["id"]: r for r in run.records("answers")}
    changed = run.rescore("unit test")
    after = {r["id"]: r for r in run.records("answers")}
    assert changed == 0 and before.keys() == after.keys()   # same parser -> identical scores
    assert any((run.dir / "superseded").glob("answers_before_rescore_*.jsonl"))
    assert "RESCORE" in (run.dir / "run.log").read_text(encoding="utf-8")


def test_reuse_retrieval_copies_identical_records(run, tmp_path):
    from backend.experiments.runner import Run

    run.run_retrieval()
    other = Run(tmp_path / "run_7b", run.dataset_path, run.systems, command="pytest")
    assert other.reuse_retrieval(run.dir, ["StructRAG", "B3_hybrid"]) == 6
    original = [l for l in (run.dir / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()
                if '"StructRAG"' in l or '"B3_hybrid"' in l]
    assert (other.dir / "retrieval.jsonl").read_text(encoding="utf-8").splitlines() == original
    assert other.reuse_retrieval(run.dir, ["StructRAG"]) == 0   # idempotent


def test_runner_resumes_without_duplicates(run):
    run.run_retrieval()
    first = len(run.records("retrieval"))
    run.run_retrieval()
    assert len(run.records("retrieval")) == first
