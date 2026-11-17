"""Calibration of the evidence-selection thresholds on a development split.

The absolute rerank floor (RERANK_MIN_SCORE) and relative margin
(RERANK_RELATIVE_MARGIN) decide how much retrieved evidence reaches the LLM.
They are calibrated on development documents that are disjoint from the test
subset, never on the test subset itself.

Selection rule (fixed before looking at results):
  1. constraint: the setting must still reject (return no evidence for) at
     least MIN_OOS_REJECTION of clearly out-of-scope questions;
  2. objective: maximise mean context_recall on the answerable development
     questions;
  3. ties (within TIE of the best recall): fewer mean context tokens, then the
     higher (more conservative) floor.
"""

import functools
import itertools
import json
import math
import time

from backend import config
from backend.experiments import datasets, metrics, provenance

MIN_OOS_REJECTION = 0.9
TIE = 0.01
FLOORS = [-6.0, -7.0, -8.0, -9.0, -10.0, -12.0, -math.inf]
MARGINS = [7.0, 10.0, math.inf]

# Clearly unrelated to any benchmark document; each is asked within the scope
# of every development document.
OUT_OF_SCOPE = [
    "What is the capital of France?",
    "Who won the FIFA World Cup in 1998?",
    "How do I bake sourdough bread at home?",
    "What is the boiling point of water on Mount Everest?",
    "Who wrote the novel Pride and Prejudice?",
    "How many moons does Jupiter have?",
    "What is the best way to learn to play the guitar?",
    "Which chess opening starts with 1.e4 e5 2.Nf3 Nc6 3.Bb5?",
    "What is the recipe for a margarita cocktail?",
    "How tall is the Eiffel Tower?",
    "What is photosynthesis?",
    "Who painted the Mona Lisa?",
]


class CachingReranker:
    """Cross-encoder scores depend only on (query, text); cache them so the
    threshold grid does not recompute identical scores."""

    def __init__(self, model):
        self.model = model
        self.cache = {}

    def predict(self, pairs, **kwargs):
        missing = [tuple(p) for p in pairs if tuple(p) not in self.cache]
        if missing:
            for pair, score in zip(missing, self.model.predict([list(p) for p in missing], **kwargs)):
                self.cache[pair] = float(score)
        return [self.cache[tuple(p)] for p in pairs]


class _Cached:
    """Cache reranker scores and query embeddings while a grid is evaluated."""

    def __enter__(self):
        from backend import retrieval
        from backend.embeddings import get_reranker

        self.retrieval = retrieval
        self.original = (retrieval.get_reranker, retrieval.encode_query)
        cached = {}

        def caching_get(model_name=None):
            if model_name not in cached:
                cached[model_name] = CachingReranker(get_reranker(model_name))
            return cached[model_name]

        retrieval.get_reranker = caching_get
        retrieval.encode_query = functools.lru_cache(maxsize=None)(self.original[1])
        return self

    def __exit__(self, *exc):
        self.retrieval.get_reranker, self.retrieval.encode_query = self.original


GATES = [-4.0, -5.0, -6.0, -7.0, -8.0, -9.0, -10.0, -11.0]


def calibrate_gate(dataset_path, out_dir, base_changes, gates=None, log=print):
    """v2 (F3): calibrate the query-level out-of-scope gate on top of a fixed
    base configuration. Rule (fixed in advance): out-of-scope rejection >=
    MIN_OOS_REJECTION; maximise context_answer_hit, then context_recall;
    remaining ties -> fewer context tokens, then the stricter (higher) gate."""
    from backend.llm import format_evidence
    from backend.retrieval_settings import RetrievalSettings

    gates = gates or GATES
    items = datasets.load(dataset_path)
    answerable = [i for i in items if i.get("answer") != metrics.NOT_ANSWERABLE and i["gold_pages"]]
    documents = sorted({f for i in items for f in i["doc_files"]})
    start, grid = time.time(), []
    with _Cached() as cache:
        retrieve = cache.retrieval.retrieve
        for gate in gates:
            settings = RetrievalSettings.default().replace(**dict(base_changes, relevance_mode="gate",
                                                                  gate_threshold=gate))
            recalls, hits, tokens = [], [], []
            for item in answerable:
                evidence = retrieve(item["question"], source_files=item["doc_files"], settings=settings)["evidence"]
                text = format_evidence(evidence) if evidence else ""
                pages = [datasets.page_key(e["chunk"].filename, e["chunk"].page_number) for e in evidence]
                count = metrics.count_tokens(text) if evidence else 0
                recalls.append(metrics.context_metrics(pages, datasets.gold_keys(item), count)["context_recall"])
                hit = metrics.context_answer_hit(text, item.get("answer"), item.get("answer_format"))
                if hit is not None:
                    hits.append(hit)
                tokens.append(count)
            rejected = sum(retrieve(q, source_files=[d], settings=settings)["insufficient_evidence"]
                           for q, d in itertools.product(OUT_OF_SCOPE, documents))
            row = {"gate": gate, "context_answer_hit": sum(hits) / len(hits) if hits else None,
                   "context_recall": sum(recalls) / len(recalls), "context_tokens": sum(tokens) / len(tokens),
                   "oos_rejection": rejected / (len(OUT_OF_SCOPE) * len(documents))}
            grid.append(row)
            log(f"gate={gate:>6} answer_hit={row['context_answer_hit']:.3f} ctx_recall={row['context_recall']:.3f} "
                f"tokens={row['context_tokens']:.0f} oos_rejected={row['oos_rejection']:.2f}")
    feasible = [r for r in grid if r["oos_rejection"] >= MIN_OOS_REJECTION]
    if not feasible:
        raise RuntimeError("No gate satisfies the out-of-scope rejection constraint")
    best_hit = max(r["context_answer_hit"] for r in feasible)
    tied = [r for r in feasible if r["context_answer_hit"] >= best_hit - TIE]
    best_recall = max(r["context_recall"] for r in tied)
    tied = [r for r in tied if r["context_recall"] >= best_recall - TIE]
    chosen = sorted(tied, key=lambda r: (r["context_tokens"], -r["gate"]))[0]
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"dataset": {"path": str(dataset_path), "sha256": provenance.sha256_file(dataset_path),
                          "answerable": len(answerable), "documents": documents},
              "base_settings": base_changes,
              "rule": {"min_oos_rejection": MIN_OOS_REJECTION, "tie": TIE,
                       "objective": ["max context_answer_hit", "max context_recall"],
                       "tie_break": ["fewer context tokens", "higher gate"]},
              "out_of_scope_questions": OUT_OF_SCOPE, "grid": grid, "chosen": chosen,
              "seconds": round(time.time() - start, 1)}
    provenance.write_json(out_dir / "gate_calibration.json", report)
    lines = ["# Gate calibration (development split)", "",
             f"Base settings: `{json.dumps(base_changes, sort_keys=True)}`", "",
             f"Rule: out-of-scope rejection ≥ {MIN_OOS_REJECTION}; maximise answer-in-context, then context "
             f"recall (ties within {TIE}); then fewer tokens, then the stricter gate.", "",
             "| Gate | Answer in context | Context recall | Context tokens | OOS rejected |", "|---|---|---|---|---|"]
    for r in grid:
        mark = " **(chosen)**" if r is chosen else ""
        lines.append(f"| {r['gate']:g}{mark} | {r['context_answer_hit']:.3f} | {r['context_recall']:.3f} | "
                     f"{r['context_tokens']:.0f} | {r['oos_rejection']:.2f} |")
    (out_dir / "gate_calibration.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"Chosen gate: {chosen['gate']} -> {out_dir / 'gate_calibration.md'}")
    return report


def _label(value):
    return "none" if value == -math.inf or value == math.inf else f"{value:g}"


def calibrate(dataset_path, out_dir, log=print):
    from backend import retrieval
    from backend.embeddings import get_reranker
    from backend.llm import format_evidence
    from backend.retrieval_settings import RetrievalSettings

    items = datasets.load(dataset_path)
    answerable = [i for i in items if i.get("answer") != metrics.NOT_ANSWERABLE and i["gold_pages"]]
    documents = sorted({f for i in items for f in i["doc_files"]})

    cached = {}
    original_get, original_encode = retrieval.get_reranker, retrieval.encode_query

    def caching_get(model_name=None):
        if model_name not in cached:
            cached[model_name] = CachingReranker(get_reranker(model_name))
        return cached[model_name]

    retrieval.get_reranker = caching_get
    retrieval.encode_query = functools.lru_cache(maxsize=None)(original_encode)
    start = time.time()
    grid = []
    try:
        for floor, margin in itertools.product(FLOORS, MARGINS):
            settings = RetrievalSettings.default().replace(rerank_min_score=max(floor, -1e9),
                                                          rerank_relative_margin=min(margin, 1e9))
            recalls, tokens, empty = [], [], 0
            for item in answerable:
                result = retrieval.retrieve(item["question"], source_files=item["doc_files"], settings=settings)
                evidence = result["evidence"]
                pages = [datasets.page_key(e["chunk"].filename, e["chunk"].page_number) for e in evidence]
                count = metrics.count_tokens(format_evidence(evidence)) if evidence else 0
                recalls.append(metrics.context_metrics(pages, datasets.gold_keys(item), count)["context_recall"])
                tokens.append(count)
                empty += not evidence
            rejected = 0
            for question, document in itertools.product(OUT_OF_SCOPE, documents):
                rejected += retrieval.retrieve(question, source_files=[document], settings=settings)["insufficient_evidence"]
            row = {"floor": _label(floor), "margin": _label(margin), "floor_value": floor, "margin_value": margin,
                   "context_recall": sum(recalls) / len(recalls), "context_tokens": sum(tokens) / len(tokens),
                   "empty_context_rate": empty / len(answerable),
                   "oos_rejection": rejected / (len(OUT_OF_SCOPE) * len(documents))}
            grid.append(row)
            log(f"floor={row['floor']:>5} margin={row['margin']:>4}  ctx_recall={row['context_recall']:.3f} "
                f"tokens={row['context_tokens']:.0f} empty={row['empty_context_rate']:.2f} "
                f"oos_rejected={row['oos_rejection']:.2f}")
    finally:
        retrieval.get_reranker, retrieval.encode_query = original_get, original_encode

    feasible = [r for r in grid if r["oos_rejection"] >= MIN_OOS_REJECTION]
    if not feasible:
        raise RuntimeError("No setting satisfies the out-of-scope rejection constraint")
    best = max(r["context_recall"] for r in feasible)
    tied = [r for r in feasible if r["context_recall"] >= best - TIE]
    chosen = sorted(tied, key=lambda r: (r["context_tokens"], -r["floor_value"]))[0]
    current = next(r for r in grid if r["floor_value"] == config.RERANK_MIN_SCORE
                   and r["margin_value"] == config.RERANK_RELATIVE_MARGIN)

    out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "dataset": {"path": str(dataset_path), "sha256": provenance.sha256_file(dataset_path),
                    "questions": len(items), "answerable": len(answerable), "documents": documents},
        "rule": {"min_oos_rejection": MIN_OOS_REJECTION, "tie": TIE, "objective": "max context_recall",
                 "tie_break": ["fewer context tokens", "higher floor"]},
        "out_of_scope_questions": OUT_OF_SCOPE,
        "grid": [{k: v for k, v in r.items() if not k.endswith("_value")} for r in grid],
        "previous": {k: v for k, v in current.items() if not k.endswith("_value")},
        "chosen": {k: v for k, v in chosen.items() if not k.endswith("_value")},
        "seconds": round(time.time() - start, 1),
    }
    provenance.write_json(out_dir / "calibration.json", report)
    lines = ["# Threshold calibration (development split)", "",
             f"Dataset `{dataset_path}`: {len(answerable)} answerable questions from {len(documents)} documents "
             "disjoint from the test subset. Out-of-scope check: "
             f"{len(OUT_OF_SCOPE)} unrelated questions × {len(documents)} documents.", "",
             f"Rule: out-of-scope rejection ≥ {MIN_OOS_REJECTION}; maximise context recall; ties within {TIE} → "
             "fewer tokens, then higher floor.", "",
             "| Floor | Margin | Context recall | Context tokens | Empty context (answerable) | OOS rejected |",
             "|---|---|---|---|---|---|"]
    for r in grid:
        mark = " **(chosen)**" if r is chosen else " (previous)" if r is current else ""
        lines.append(f"| {r['floor']}{mark} | {r['margin']} | {r['context_recall']:.3f} | {r['context_tokens']:.0f} | "
                     f"{r['empty_context_rate']:.2f} | {r['oos_rejection']:.2f} |")
    (out_dir / "calibration.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"Chosen: floor={chosen['floor']} margin={chosen['margin']} (previous floor={current['floor']} "
        f"margin={current['margin']}); report in {out_dir}")
    return report
