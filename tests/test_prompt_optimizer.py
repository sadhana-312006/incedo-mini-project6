"""Prompt optimiser: the selection rule, resuming and safety checks (fake answers, no models)."""

import json
from types import SimpleNamespace

import pytest

from backend import config, guardrails, pipeline, prompts
from backend.experiments import benchenv, prompt_opt
from backend.experiments.prompt_opt import PromptOptimizer, Rule, choose, cross_check, decide, make_plan

RULE = Rule()
KINDS = ["list"] * 20 + ["text"] * 20 + ["chart"] * 3


def questions(documents=4):
    return {f"q{i}": {"type": kind, "document": f"d{i % documents}.pdf"} for i, kind in enumerate(KINDS)}


def answers(plan, right, grounding=0.5):
    """right(candidate, question id, position) -> score"""
    return {c: {qid: {"score": float(right(c, qid, int(qid[1:]))), "grounding": grounding, "prompt_tokens": 100}
                for qid in ids} for c, ids in plan.items()}


def test_typed_prompts_answer_only_their_type_and_small_types_are_skipped():
    plan, skipped = make_plan(questions(), ["v2", "v3", "v3_list", "v3_chart", "v3_table"], RULE.min_n)
    assert len(plan["v2"]) == len(plan["v3"]) == 43 and len(plan["v3_list"]) == 20
    assert set(skipped) == {"v3_chart", "v3_table"} and "only 3" in skipped["v3_chart"]


def test_small_leads_do_not_replace_the_current_prompt():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v3", "v3_list"], RULE.min_n)
    # v3 wins 2 more questions than v2 (under 3 net wins); v3_list wins 1 more (under 2).
    table = answers(plan, lambda c, q, i: i % 2 == 0 or (c == "v3" and i in (21, 23)) or (c == "v3_list" and i == 1))
    result = choose(table, qs, plan, "v2", RULE)
    assert result["general"] == "v2" and set(result["by_type"].values()) == {"v2"}
    assert result["general_decision"]["reason"] == result["decisions"]["list"]["reason"] == "lead too small"
    assert "not tested" in result["decisions"]["chart"]["reason"]


def test_net_wins_are_needed_even_with_a_large_gain():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v3_list"], RULE.min_n)
    # Seven wins and six losses: big wins and tiny losses, so a large gain but one net win.
    table = answers(plan, lambda c, q, i: {"v2": 0.0 if i < 7 else 0.2, "v3_list": 1.0 if i < 7 else 0.1 if i < 13 else 0.2}[c])
    decision = choose(table, qs, plan, "v2", RULE)["decisions"]["list"]
    assert decision["gain"] > RULE.type_gain and (decision["wins"], decision["losses"]) == (7, 6)
    assert not decision["adopted"]


def test_clear_type_winner_is_adopted_after_the_left_out_check():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v3", "v3_list"], RULE.min_n)
    # v3_list also answers q1, q3 ... q11, which are spread over two documents.
    table = answers(plan, lambda c, q, i: i % 2 == 0 or (c == "v3_list" and i < 12))
    result = decide(table, qs, plan, "v2", RULE)
    assert result["adopted"] and result["general"] == "v2"
    assert result["by_type"]["list"] == "v3_list" and result["by_type"]["text"] == "v2"
    assert result["cross_check"]["mean_diff"] > 0 and result["cross_check"]["n"] == 43


def test_prompt_that_only_helps_one_document_is_rejected():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v3"], RULE.min_n)
    # v3 is right on every d0 question, and no better anywhere else.
    table = answers(plan, lambda c, q, i: c == "v3" and i % 4 == 0)
    result = decide(table, qs, plan, "v2", RULE)
    assert result["proposal"]["general"] == "v3" and result["same_questions"]["mean_diff"] > 0.2
    assert result["cross_check"]["mean_diff"] == 0
    assert not result["adopted"] and result["general"] == "v2" and set(result["by_type"].values()) == {"v2"}


def test_left_out_document_never_influences_its_own_choice():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v3"], RULE.min_n)
    table = answers(plan, lambda c, q, i: c == "v3")
    folds = cross_check(table, qs, plan, "v2", RULE)["folds"]
    for qid in [q for q in qs if qs[q]["document"] == "d0.pdf"]:
        table["v3"][qid]["score"], table["v2"][qid]["score"] = 0.0, 1.0
    changed = cross_check(table, qs, plan, "v2", RULE)["folds"]
    assert folds[0]["document"] == "d0.pdf" and folds[0]["general"] == changed[0]["general"] == "v3"
    assert cross_check(table, {k: {**q, "document": "one"} for k, q in qs.items()}, plan, "v2", RULE) is None


def test_ties_are_broken_by_grounding():
    qs = questions()
    plan, _ = make_plan(qs, ["v2", "v1", "v3"], RULE.min_n)
    table = answers(plan, lambda c, q, i: c != "v2")
    for record in table["v3"].values():
        record["grounding"] = 0.9
    assert choose(table, qs, plan, "v2", RULE)["general"] == "v3"


# --- Running and resuming ----------------------------------------------------------------------

@pytest.fixture
def optimizer(tmp_path, monkeypatch):
    items = [{"id": f"q{i}", "question": f"question {i}", "answer": str(i), "answer_format": "Int",
              "doc_files": [f"benchmarks/d{i % 3}.pdf"], "gold_pages": [], "category": "Table"} for i in range(1, 13)]
    dataset = tmp_path / "dev.json"
    dataset.write_text(json.dumps({"questions": items}), encoding="utf-8")
    monkeypatch.setattr(config, "PROMPT_VERSION", "v2")
    monkeypatch.setattr(config, "PROMPT_SELECTION_PATH", tmp_path / "selection.json")
    monkeypatch.setattr(config, "GROUNDING_MODEL", "")
    monkeypatch.setattr(prompts, "question_type", lambda q: "list")
    monkeypatch.setattr(prompt_opt.metrics, "count_tokens", lambda text: len(text))
    monkeypatch.setattr(PromptOptimizer, "evidence", lambda self: {
        qid: [{"number": 1, "retrieved_content": f"The total number of listed items is {qid[1:]}."}] for qid in self.items})
    return lambda **kw: PromptOptimizer(tmp_path / "run", dataset, ("v3", "v3_list", "v3_chart"), **kw)


def fake_llm(monkeypatch, fail=lambda candidate, question: False):
    from backend import llm

    calls = []

    def generate(question, evidence, candidate, suffix):
        calls.append((candidate, question))
        assert suffix == (guardrails.HARDENING_INSTRUCTION if config.GUARDRAILS_ENABLED else None)
        if fail(candidate, question):
            return {"error": "429 quota"}
        right = candidate == "v3_list"
        return {"error": None, "insufficient_evidence": False, "answer": "The total number of items [1].",
                "short_answer": question.split()[-1] if right else "999", "context": "x", "raw_output": "raw"}

    monkeypatch.setattr(llm, "generate_grounded_answer", generate)
    return calls


def test_full_run_selects_reports_and_resumes_without_new_calls(optimizer, monkeypatch):
    calls = fake_llm(monkeypatch)
    run = optimizer()
    assert run.candidates == ["v2", "v3", "v3_list", "v3_chart"] and "v3_chart" in run.skipped
    assert run.run() == 0 and len(calls) == 36
    assert [c for c, _ in calls[:3]] == ["v2", "v3", "v3_list"]          # question by question
    selection = run.select(run_name="test")
    assert selection["proposal"]["by_type"]["list"] == "v3_list"
    assert selection["generation_model"] == config.GENERATION_MODEL
    # Leaving out one of three documents leaves 8 questions, fewer than the 10 a typed prompt
    # needs, so the proposal cannot be confirmed and the current prompt is kept.
    assert selection["cross_check"]["mean_diff"] == 0 and not selection["adopted"]
    assert prompts.load_selection()["general"] == "v2"
    text = (run.dir / "report.md").read_text(encoding="utf-8")
    assert "documents left out" in text and "v3_chart | not tested" in text
    assert "better here, but not adopted" in text and "clearly better" not in text
    assert optimizer().run() == 0 and len(calls) == 36


def test_unfinished_run_selects_nothing_and_can_be_continued(optimizer, monkeypatch):
    calls = fake_llm(monkeypatch)
    run = optimizer()
    assert run.run(max_answers=5) == 31 and len(calls) == 5
    with pytest.raises(RuntimeError, match="31 answer"):
        run.select()
    assert prompts.load_selection() is None
    assert run.run() == 0 and len(calls) == 36 and len(set(calls)) == 36


def test_run_stops_after_repeated_failures_and_retries_them_later(optimizer, monkeypatch):
    calls = fake_llm(monkeypatch, fail=lambda candidate, question: True)
    run = optimizer()
    assert run.run() == 36 and len(calls) == prompt_opt.MAX_CONSECUTIVE_FAILURES
    fake_llm(monkeypatch)
    assert run.run() == 0


def test_results_of_different_models_are_never_mixed(optimizer, monkeypatch):
    fake_llm(monkeypatch)
    optimizer().run(max_answers=2)
    monkeypatch.setattr(config, "GENERATION_MODEL", "another-model")
    with pytest.raises(RuntimeError, match="generation_model"):
        optimizer().run()
    with pytest.raises(RuntimeError, match="generation_model"):
        optimizer().select()


def test_smoke_test_never_changes_the_live_selection(optimizer, monkeypatch):
    fake_llm(monkeypatch)
    run = optimizer(limit=4)
    assert run.run() == 0
    run.select()
    assert prompts.load_selection() is None and (run.dir / "selection.json").exists()


def test_unknown_prompt_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="nope"):
        PromptOptimizer(tmp_path, tmp_path / "missing.json", ("nope",))


def test_test_split_is_refused(capsys):
    from backend.experiments.__main__ import cmd_optimize_prompts

    args = SimpleNamespace(dataset="benchmarks/mmlongbench_subset.json", name="x", candidates=None, limit=None)
    assert cmd_optimize_prompts(args, "") == 2 and "test split" in capsys.readouterr().out


def test_saved_evidence_keeps_headings_that_carry_a_block():
    item = {"number": 1, "chunk": SimpleNamespace(chunk_type="SectionHeaderItem"), "rerank_score": -10.0,
            "citation": {"block_members": ["h", "text"]}}
    other = {"number": 2, "chunk": SimpleNamespace(chunk_type="TextItem"), "rerank_score": 1.0}
    assert pipeline.drop_weak_headings([item, other], -8.0)[1] == 0


# --- Benchmark database and downloads ------------------------------------------------------------

def test_bench_settings_use_another_database_and_index():
    settings = benchenv.bench_settings("postgresql://user:p%40ss@localhost/rag2_db")
    assert settings["DATABASE_URL"] == "postgresql://user:p%40ss@localhost/rag2_bench_db"
    assert all(settings[k].startswith("data/bench/") for k in benchenv.BENCH_PATHS)
    with pytest.raises(RuntimeError, match="refusing"):
        benchenv.bench_settings("postgresql://user:x@localhost/rag2_bench_db")
    with pytest.raises(RuntimeError, match="not set"):
        benchenv.bench_settings("")


def test_fetch_documents_checks_files_and_never_changes_the_dataset(tmp_path, monkeypatch):
    import fitz

    from backend.experiments import mmlongbench

    target = tmp_path / "a.pdf"
    dataset = tmp_path / "set.json"
    dataset.write_text(json.dumps({"documents": [{"doc_id": "a b.pdf", "pages": 2, "file": str(target)}]}), encoding="utf-8")
    before = dataset.read_bytes()
    urls = []

    def download(url, path):
        urls.append(url)
        with fitz.open() as pdf:
            for _ in range(2):
                pdf.new_page()
            pdf.save(str(path))

    monkeypatch.setattr(mmlongbench, "_download", download)
    assert mmlongbench.fetch_documents(dataset, log=lambda *_: None)
    assert urls == [f"{mmlongbench.REPO}/documents/a%20b.pdf"] and dataset.read_bytes() == before
    monkeypatch.setattr(mmlongbench, "_download", lambda url, path: path.write_bytes(b"not a pdf"))
    assert not mmlongbench.fetch_documents(dataset, log=lambda *_: None)
