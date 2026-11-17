"""Unit tests for experiment metrics, statistics, settings and documentation
coverage. No database or models needed."""

import re
from pathlib import Path

import pytest

from backend.experiments import metrics, stats
from backend.retrieval_settings import RetrievalSettings

DOCS = Path(__file__).resolve().parent.parent / "docs" / "research"


# --- Official answer scoring --------------------------------------------------------------

@pytest.mark.parametrize("gold,pred,fmt,expected", [
    ("12", "12", "Int", 1.0),
    ("12", "12.0", "Int", 1.0),
    ("12", "13", "Int", 0.0),
    ("12", "twelve", "Int", 0.0),
    ("0.35", "35%", "Float", 1.0),        # percentage equivalence
    ("35", "0.35", "Float", 1.0),
    ("3.14", "3.1416", "Float", 1.0),     # 1% relative tolerance
    ("3.14", "3.5", "Float", 0.0),
    ("Not answerable", "Not answerable", "None", 1.0),
    ("Not answerable", "Paris", "None", 0.0),
    ("https://example.com", "https://example.com/", "Str", 0.0),  # exact-match class
    ("2019-05-01", "2019-05-01", "Str", 1.0),
    ("['a', 'b']", "['b', 'a']", "List", 1.0),
    ("['a', 'b']", "['a']", "List", 0.0),
    ("['1', '2']", "['1', '2']", "List", 1.0),
])
def test_eval_score_official_rules(gold, pred, fmt, expected):
    assert metrics.eval_score(gold, pred, fmt) == pytest.approx(expected)


def test_anls_partial_credit_and_threshold():
    assert metrics.eval_score("United States", "united states", "Str") == 1.0
    partial = metrics.eval_score("Germanwings", "Germanwing", "Str")
    assert 0.5 < partial < 1.0
    assert metrics.eval_score("Germanwings", "Lufthansa", "Str") == 0.0


@pytest.mark.parametrize("short,fmt,expected", [
    ("The total is 1,240 employees.", "Int", "1240"),
    ("About 35% of respondents", "Float", "35%"),
    ("Not answerable", "Str", "Not answerable"),
    ("", "Int", "Not answerable"),
    ("Facebook, Twitter and LinkedIn", "List", "['Facebook', 'Twitter', 'LinkedIn']"),
    ("Paris.", "Str", "Paris"),
])
def test_extract_prediction(short, fmt, expected):
    assert metrics.extract_prediction(short, fmt) == expected


def test_answer_scores_official_f1():
    samples = [
        {"answer": "a", "pred": "a", "score": 1.0},
        {"answer": "b", "pred": "x", "score": 0.0},
        {"answer": "Not answerable", "pred": "Not answerable", "score": 1.0},
        {"answer": "c", "pred": "Not answerable", "score": 0.0},
    ]
    result = metrics.answer_scores(samples)
    assert result["accuracy"] == pytest.approx(0.5)
    assert result["answer_recall"] == pytest.approx(1 / 3)       # 1 of 3 answerable
    assert result["answer_precision"] == pytest.approx(1 / 2)    # 1 correct of 2 attempted
    assert result["f1"] == pytest.approx(2 * (1 / 3) * 0.5 / (1 / 3 + 0.5))
    refusal = metrics.refusal_metrics(samples)
    assert refusal["refusal_precision"] == pytest.approx(0.5)
    assert refusal["refusal_recall"] == pytest.approx(1.0)


# --- Retrieval / context metrics -------------------------------------------------------

def test_retrieval_metrics_at_multiple_k():
    ranked = [("d", 3), ("d", 1), ("d", 5)]
    values = metrics.retrieval_metrics_at(ranked, {("d", 1), ("d", 5)}, ks=(1, 3))
    assert values["recall@1"] == 0 and values["hit@1"] == 0
    assert values["recall@3"] == 1 and values["mrr@3"] == pytest.approx(0.5)
    assert metrics.retrieval_metrics_at(ranked, set(), ks=(3,))["recall@3"] is None


def test_context_metrics():
    values = metrics.context_metrics([("d", 1), ("d", 2)], {("d", 1), ("d", 9)}, 500)
    assert values["context_recall"] == 0.5
    assert values["context_precision"] == 0.5
    assert values["recall_per_1k_tokens"] == pytest.approx(1.0)
    assert metrics.context_metrics([], {("d", 1)}, 0)["context_recall"] == 0


@pytest.mark.parametrize("context,gold,fmt,expected", [
    ("Produced by: Florida Department of Health, Tallahassee", "Florida Department of Health", "Str", 1.0),
    ("Produced by the state", "Florida Department of Health", "Str", 0.0),
    ("Total staff: 1,240 people", "1240", "Int", 1.0),
    ("Total staff: 12400 people", "1240", "Int", 0.0),      # not part of a longer number
    ("Share of respondents: 35%", "0.35", "Float", 1.0),     # ×100 equivalence
    ("Growth was 41.67 percent", "41.67", "Float", 1.0),
    ("Facebook and Twitter are listed", "['Facebook', 'Twitter']", "List", 1.0),
    ("Only Facebook is listed", "['Facebook', 'Twitter']", "List", 0.0),
    ("anything", "Not answerable", "None", None),
    ("", "12", "Int", 0.0),
    ("There are 6 figures", "6", "Int", None),                         # single digit: undefined
    ("[1] source: a.pdf | page 12 | section: x\nnothing here", "12", "Int", 0.0),   # header ignored
])
def test_context_answer_hit(context, gold, fmt, expected):
    assert metrics.context_answer_hit(context, gold, fmt) == expected


def test_citation_precision():
    assert metrics.citation_precision([("d", 1), ("d", 2)], {("d", 1)}) == 0.5
    assert metrics.citation_precision([], {("d", 1)}) is None


# --- Statistics -------------------------------------------------------------------------------

def test_bootstrap_ci_contains_mean():
    values = [0, 1] * 30
    low, high = stats.bootstrap_ci(values)
    assert low <= 0.5 <= high and high - low < 0.4


def test_permutation_test():
    assert stats.paired_permutation_test([1, 0, 1], [1, 0, 1]) == 1.0
    a, b = [1.0] * 30, [0.0] * 30
    assert stats.paired_permutation_test(a, b) < 0.01
    comparison = stats.compare(a, b)
    assert comparison["mean_diff"] == 1.0 and comparison["n"] == 30


def test_pairs_ignore_missing_values():
    result = stats.paired_bootstrap_diff([1, None, 0], [0, 1, None])
    assert result["n"] == 1 and result["mean_diff"] == 1


# --- Settings ------------------------------------------------------------------------------

def test_default_settings_match_config():
    from backend import config

    settings = RetrievalSettings.default()
    assert settings.rerank_min_score == config.RERANK_MIN_SCORE
    assert settings.diff_from_default() == {}
    # v2 defaults (frozen on the development split) and the reproducible v1
    assert (settings.relevance_mode, settings.structural_relevance, settings.evidence_packaging) == \
        ("gate", "regions", "blocks")
    assert RetrievalSettings.v1().relevance_mode == "floor" and RetrievalSettings.v1().max_evidence_items == 8


def test_settings_replace_and_diff():
    settings = RetrievalSettings.default().replace(use_bm25=False, exclude_types=["TableRowItem"])
    assert settings.diff_from_default() == {"use_bm25": False, "exclude_types": ["TableRowItem"]}
    assert settings.to_dict()["exclude_types"] == ["TableRowItem"]


def test_every_ablation_changes_exactly_what_it_says():
    from backend.experiments.systems import SYSTEMS

    for system in SYSTEMS:
        if system.group == "ablation" and not system.index_variant:
            assert len(system.settings().diff_from_default()) >= 1, system.name
        if system.name == "StructRAG":
            assert system.settings().diff_from_default() == {}
        if system.name == "StructRAG_v1":
            assert system.settings() == RetrievalSettings.v1()


@pytest.mark.parametrize("raw,body,short", [
    ("It is 240 ms [1].\nFinal answer: 240 ms", "It is 240 ms [1].", "240 ms"),
    ("The document contains 5 appendices [1]. Final answer: 5", "The document contains 5 appendices [1].", "5"),
    ("**Final answer:** Rick Scott [1]", "", "Rick Scott"),
    ("No final line here [1].", "No final line here [1].", None),
])
def test_split_final_answer(raw, body, short):
    from backend.llm import split_final_answer

    assert split_final_answer(raw) == (body, short)


# --- Streaming generation -------------------------------------------------------------------

class _StreamClient:
    def __init__(self, parts):
        self.parts = parts

    def chat(self, stream=False, **_):
        if stream:
            return iter({"message": {"content": p}} for p in self.parts)
        return {"message": {"content": "".join(self.parts)}}


def _evidence():
    from types import SimpleNamespace

    chunk = SimpleNamespace(source_file="f.pdf", page_number=1, section_path="", chunk_type="TextItem", image_path=None)
    return [{"number": 1, "chunk": chunk, "retrieved_content": "x",
             "citation": {"filename": "f.pdf", "page_number": 1, "chunk_type": "TextItem", "chunk_id": "c1"}}]


def test_stream_answer_tokens_and_final_answer(monkeypatch):
    from backend import llm

    monkeypatch.setattr(llm, "get_client", lambda: _StreamClient(["It is ", "240 ms [1].", "\nFinal answer: 240 ms"]))
    events = list(llm.stream_grounded_answer("q", _evidence()))
    tokens = "".join(text for kind, text in events if kind == "token")
    done = events[-1][1]
    assert tokens.startswith("It is 240 ms [1].")
    assert done["answer"] == "It is 240 ms [1]." and done["short_answer"] == "240 ms"
    assert done["citations"][0]["cited"]


def test_prompt_v0_is_the_original_prompt(monkeypatch):
    from backend import llm

    messages, _ = llm.build_messages("Which curve?", _evidence(), "v0")
    assert len(messages) == 1 and messages[0]["role"] == "user"          # no system prompt
    text = messages[0]["content"]
    assert "Use all the information provided to give the best answer you can" in text
    assert "INSUFFICIENT_EVIDENCE" not in text and "P-256" not in text
    assert text.index("QUESTION:") < text.index("CONTEXT:") < text.index("ANSWER:")
    monkeypatch.setattr(llm, "get_client", lambda: _StreamClient(["It uses P-256 [1].\nFinal answer: P-256"]))
    result = llm.generate_grounded_answer("Which curve?", _evidence(), "v0")
    assert result["short_answer"] == "P-256" and result["citations"][0]["cited"]


def test_prompt_v3_has_no_copyable_example(monkeypatch):
    from backend import llm

    messages, _ = llm.build_messages("Which curve?", _evidence(), "v3")
    text = messages[0]["content"] + messages[1]["content"]
    assert messages[0]["role"] == "system"
    assert "P-256" not in text and "may be incomplete or wrong" not in text and "INSUFFICIENT_EVIDENCE" not in text
    assert "Final answer: <answer>" in text
    monkeypatch.setattr(llm, "get_client", lambda: _StreamClient(["It uses P-256 [1].\nFinal answer: P-256"]))
    assert llm.generate_grounded_answer("Which curve?", _evidence(), "v3")["short_answer"] == "P-256"


def test_plain_evidence_format_keeps_content_and_drops_metadata():
    from backend import llm

    evidence = _evidence()
    full, _ = llm.build_messages("q", evidence, "v3")
    plain, context = llm.build_messages("q", evidence, "v3p")
    assert "source:" in full[1]["content"] and "source:" not in plain[1]["content"]
    assert context.startswith("[1] (page ")
    assert evidence[0]["retrieved_content"].strip() in context


def test_openai_compatible_client(monkeypatch):
    import json

    import httpx

    from backend import config, llm

    seen = []

    def handler(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(429, text="rate limit exceeded")
        return httpx.Response(200, json={"choices": [{"message": {"content": "It is P-256 [1].\nFinal answer: P-256"}}]})

    client = llm.OpenAICompatClient("https://api.example.test/v1", "test-key", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(llm, "get_client", lambda: client)
    monkeypatch.setattr(llm, "RETRY_DELAYS", (0, 0))
    monkeypatch.setattr(config, "GENERATION_SUPPORTS_IMAGES", False)
    result = llm.generate_grounded_answer("Which curve?", _evidence(), "v3")
    assert result["short_answer"] == "P-256" and result["error"] is None
    assert len(seen) == 2  # the 429 was retried
    body = json.loads(seen[1].content)
    assert seen[1].url.path == "/v1/chat/completions"
    assert seen[1].headers["authorization"] == "Bearer test-key"
    assert body["max_tokens"] == config.LLM_MAX_TOKENS and [m["role"] for m in body["messages"]] == ["system", "user"]


def test_openai_compatible_client_sends_labelled_figure_images(monkeypatch, tmp_path):
    import json

    import httpx
    from PIL import Image

    from backend import config, llm

    figure = tmp_path / "figure.png"
    Image.new("RGB", (2400, 1200), "white").save(figure)
    evidence = _evidence()
    evidence.append({"number": 2, "chunk": evidence[0]["chunk"], "retrieved_content": "Figure 3: trend",
                     "image_paths": [str(figure), str(tmp_path / "missing.png")],
                     "citation": {"filename": "f.pdf", "page_number": 1, "chunk_type": "PictureItem",
                                  "chunk_id": "c2"}})
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "Rising [2].\nFinal answer: rising"}}]})

    client = llm.OpenAICompatClient("https://api.example.test/v1", "test-key", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(llm, "get_client", lambda: client)
    monkeypatch.setattr(config, "GENERATION_SUPPORTS_IMAGES", True)
    monkeypatch.setattr(config, "LLM_PROVIDER", "openai_compatible")
    result = llm.generate_grounded_answer("What trend does Figure 3 show?", evidence, "v3")
    assert result["short_answer"] == "rising"
    parts = seen[0]["messages"][1]["content"]
    assert [p["type"] for p in parts] == ["text", "text", "text", "image_url"]
    assert parts[2]["text"] == "Figure image for evidence [2]:"
    assert parts[3]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_daily_quota_error_is_not_retried(monkeypatch):
    from backend import llm

    calls = []

    class _Quota:
        def chat(self, **kwargs):
            calls.append(1)
            raise RuntimeError('LLM API error 429: "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"')

    monkeypatch.setattr(llm, "get_client", lambda: _Quota())
    monkeypatch.setattr(llm, "RETRY_DELAYS", (0, 0))
    with pytest.raises(RuntimeError):
        llm.chat_with_retry(model="m", messages=[])
    assert len(calls) == 1


def test_manifest_config_masks_api_key(monkeypatch):
    from backend import config
    from backend.experiments import provenance

    monkeypatch.setattr(config, "LLM_API_KEY", "secret-value", raising=False)
    assert provenance.config_snapshot()["LLM_API_KEY"] == "***"


def test_chat_retries_transient_errors_only(monkeypatch):
    from backend import llm

    calls = []

    class Flaky:
        def chat(self, **_):
            calls.append(1)
            if len(calls) < 3:
                raise ConnectionError("An existing connection was forcibly closed by the remote host")
            return {"message": {"content": "ok"}}

    monkeypatch.setattr(llm, "get_client", lambda: Flaky())
    monkeypatch.setattr(llm, "RETRY_DELAYS", (0, 0, 0))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.chat_with_retry(model="m", messages=[])["message"]["content"] == "ok" and len(calls) == 3

    class Broken:
        def chat(self, **_):
            raise ValueError("model 'x' not found")

    monkeypatch.setattr(llm, "get_client", lambda: Broken())
    with pytest.raises(ValueError):
        llm.chat_with_retry(model="x", messages=[])


def test_stream_hides_insufficient_marker(monkeypatch):
    from backend import llm

    monkeypatch.setattr(llm, "get_client", lambda: _StreamClient(["INSUFF", "ICIENT_EVIDENCE"]))
    events = list(llm.stream_grounded_answer("q", _evidence()))
    assert [kind for kind, _ in events] == ["done"]
    assert events[0][1]["insufficient_evidence"] and events[0][1]["short_answer"] == "Not answerable"


@pytest.mark.parametrize("retrieval,answer,label", [
    ({"gold_pages": [["d.pdf", 3]], "ranked_pages": [["d.pdf", 3]], "context_pages": [["d.pdf", 3]],
      "metrics": {"context_answer_hit": 1.0}}, {"answer": "12", "score": 1.0}, "correct"),
    ({"gold_pages": [["d.pdf", 3]], "ranked_pages": [["d.pdf", 3]], "context_pages": [["d.pdf", 3]],
      "metrics": {"context_answer_hit": 1.0}}, {"answer": "12", "score": 0.0}, "generator_error"),
    ({"gold_pages": [["d.pdf", 3]], "ranked_pages": [["d.pdf", 3]], "context_pages": [["d.pdf", 3]],
      "metrics": {"context_answer_hit": 0.0}}, {"answer": "12", "score": 0.0}, "answer_not_in_context"),
    ({"gold_pages": [["d.pdf", 3]], "ranked_pages": [["d.pdf", 3]], "context_pages": [["d.pdf", 5]],
      "metrics": {}}, {"answer": "12", "score": 0.0}, "selection_miss"),
    ({"gold_pages": [["D.pdf", 3]], "ranked_pages": [["d.pdf", 9]], "context_pages": [],
      "metrics": {}}, {"answer": "12", "score": 0.0}, "retrieval_miss"),
    ({"gold_pages": [], "ranked_pages": [], "context_pages": [], "metrics": {}},
     {"answer": "Not answerable", "score": 1.0}, None),
])
def test_classify_failure(retrieval, answer, label):
    from backend.experiments.report import classify_failure

    assert classify_failure(retrieval, answer) == label


# --- Documentation coverage -----------------------------------------------------------------

def test_every_reported_metric_is_documented():
    from backend.experiments import report

    text = (DOCS / "METRICS.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"`([a-z0-9_@]+)`", text))
    names = set(report.CONTEXT_METRICS + report.LATENCY_METRICS + report.JUDGE_METRICS + report.ANSWER_METRICS)
    names |= {re.sub(r"@\d+$", "@k", m) for m in report.RETRIEVAL_METRICS}
    missing = sorted(n for n in names if n not in documented)
    assert not missing, f"undocumented metrics: {missing}"
