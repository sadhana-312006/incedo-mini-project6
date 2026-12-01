"""Claim-level evaluation of stored benchmark answers (deterministic, no LLM by default).

Reads retrieval.jsonl and answers.jsonl of a run, scores every answer with
backend.evaluator.evaluate_answer (NLI grounding + cross-encoder relevance) and
writes claims.jsonl plus report/claims_summary.json. Resumable.
"""

import json
import time
from collections import defaultdict

from backend import config
from backend.experiments import datasets

logger = config.get_logger("structrag.experiments.claims")
SCORE_KEYS = ("faithfulness", "citation_correctness", "citation_coverage", "context_relevance",
              "answer_relevance", "completeness")


def _read(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def summarize(records):
    by_system = defaultdict(list)
    for r in records:
        if r.get("status") == "ok":
            by_system[r["system"]].append(r)
    summary = {}
    for system, rows in by_system.items():
        entry = {"n": len(rows)}
        for key in SCORE_KEYS + ("overall",):
            values = [r.get("overall") if key == "overall" else r["scores"].get(key) for r in rows]
            values = [v for v in values if v is not None]
            entry[key] = None if not values else round(sum(values) / len(values), 4)
        entry["answers_with_unsupported_claims"] = sum(1 for r in rows if r.get("unsupported_claims"))
        summary[system] = entry
    return summary


def evaluate_run(run_dir, dataset_path, systems, limit=None):
    from backend.evaluator import evaluate_answer

    items = {i["id"]: i for i in datasets.load(dataset_path)}
    retrieval = {(r["system"], r["id"]): r for r in _read(run_dir / "retrieval.jsonl") if r.get("status") == "ok"}
    answers = [r for r in _read(run_dir / "answers.jsonl")
               if r.get("status") == "ok" and r["system"] in systems and not r.get("insufficient")]
    if limit:
        answers = answers[:limit]
    out_path = run_dir / "claims.jsonl"
    done = {(r["system"], r["id"]) for r in _read(out_path) if r.get("status") == "ok"}
    with open(out_path, "a", encoding="utf-8") as out:
        for count, answer in enumerate(answers, start=1):
            key = (answer["system"], answer["id"])
            if key in done or key not in retrieval:
                continue
            start = time.time()
            record = {"system": answer["system"], "id": answer["id"], "category": answer.get("category")}
            try:
                evidence = [{"number": e["number"], "retrieved_content": e["retrieved_content"]}
                            for e in retrieval[key]["evidence"]]
                result = evaluate_answer(items[answer["id"]]["question"], evidence, answer.get("full_answer") or "")
                record.update(status="ok", scores=result["scores"], overall=result["overall"],
                              unsupported_claims=result["unsupported_claims"], method=result["grounding_method"],
                              seconds=round(time.time() - start, 2))
            except Exception as error:
                record.update(status="error", error=f"{type(error).__name__}: {error}")
            out.write(json.dumps(record, default=str) + "\n")
            out.flush()
            print(f"[claims] {count}/{len(answers)} {key} overall={record.get('overall')}", flush=True)
    summary = summarize(_read(out_path))
    (run_dir / "report").mkdir(exist_ok=True)
    with open(run_dir / "report" / "claims_summary.json", "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
    return summary
