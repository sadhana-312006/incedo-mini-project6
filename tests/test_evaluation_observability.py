"""Claim-level evaluator and monitoring aggregation (no models, no database)."""

from datetime import datetime, timezone

from backend import evaluator, observability


def _support(pairs):
    # Supported when the hypothesis' first word appears in the premise.
    return [1.0 if h.split()[0].lower() in p.lower() else 0.0 for p, h in pairs]


def test_evaluate_answer_scores_are_deterministic():
    evidence = [{"number": 1, "retrieved_content": "Encryption uses AES with 256-bit keys."},
                {"number": 2, "retrieved_content": "Decryption takes 12 ms."}]
    answer = "Encryption uses AES with 256-bit keys [1]. Decryption takes 12 ms [1]. Signatures take 40 ms here."
    result = evaluator.evaluate_answer("How is data encrypted?", evidence, answer,
                                       relevance_fn=lambda q, texts: [0.8] * len(texts), support_fn=_support)
    scores = result["scores"]
    assert scores["citation_correctness"] == 0.5          # second sentence cites [1] but is in [2]
    assert scores["faithfulness"] == round(2 / 3, 4)       # "Signatures..." is in no block
    assert scores["citation_coverage"] == round(2 / 3, 4)
    assert scores["answer_relevance"] == 0.8 and scores["completeness"] is None
    assert result["overall"] == evaluator.overall_score(scores)
    assert result == evaluator.evaluate_answer("How is data encrypted?", evidence, answer,
                                               relevance_fn=lambda q, texts: [0.8] * len(texts), support_fn=_support)


def test_overall_score_ignores_missing_metrics():
    assert evaluator.overall_score({"faithfulness": 1.0, "citation_correctness": None}) == 1.0
    assert evaluator.overall_score({}) is None


def test_percentile():
    assert observability.percentile([], 50) is None
    assert observability.percentile([1, 2, 3, 4], 50) == 2.5
    assert observability.percentile([5], 95) == 5


def test_summarize_rows():
    now = datetime(2026, 11, 25, 10, 30, tzinfo=timezone.utc)
    rows = [
        {"created_at": now, "blocked": False, "error": None, "total_seconds": 2.0, "cache": "miss",
         "insufficient": False, "question_type": "table", "prompt_id": "v3_table", "grounding_ratio": 1.0,
         "unsupported_count": 0, "prompt_tokens": 800, "answer_tokens": 60, "feedback": 1,
         "guard_json": {"verdicts": [{"name": "prompt_injection", "action": "allow"}]}},
        {"created_at": now, "blocked": False, "error": None, "total_seconds": 0.1, "cache": "exact",
         "insufficient": False, "question_type": "table", "prompt_id": "v3_table", "grounding_ratio": 0.5,
         "unsupported_count": 1, "prompt_tokens": 0, "answer_tokens": 60, "feedback": -1,
         "guard_json": {"verdicts": [{"name": "grounding", "action": "flag"}]}},
        {"created_at": now, "blocked": True, "error": None, "total_seconds": 0.01, "cache": None,
         "insufficient": False, "question_type": None, "prompt_id": None, "grounding_ratio": None,
         "unsupported_count": None, "prompt_tokens": None, "answer_tokens": None, "feedback": None,
         "guard_json": {"verdicts": [{"name": "prompt_injection", "action": "block"}]}},
    ]
    summary = observability.summarize(rows)
    assert summary["totals"] == {"questions": 3, "answered": 2, "blocked": 1, "errors": 0, "insufficient": 0}
    assert summary["rates"]["cache_hit"] == 0.5 and summary["rates"]["blocked"] == round(1 / 3, 4)
    assert summary["latency_seconds"]["p50_uncached"] == 2.0
    assert summary["feedback"] == {"up": 1, "down": 1, "neutral": 0}
    assert summary["guard_events"] == {"grounding:flag": 1, "prompt_injection:block": 1}
    assert summary["by_question_type"]["table"]["count"] == 2
    assert summary["series"][0]["bucket"] == "2026-11-25 10:00" and summary["series"][0]["count"] == 3
