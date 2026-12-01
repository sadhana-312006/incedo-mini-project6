"""Guardrail evaluation on a labelled test set.

  python -m backend.guardrail_eval                       # tests/data/guardrail_cases.json
  python -m backend.guardrail_eval --cases my_cases.json --out data/guardrail_report.json

Reports, for questions and for document passages, the detection rate (attacks
caught), the false-positive rate (legitimate text blocked/flagged) and accuracy;
for personal data, recall and false positives per text. The detectors used are
whatever is configured (rules only when GUARD_INJECTION_MODEL=none).
"""

import argparse
import json
import sys
from pathlib import Path

from backend import config, guardrails

DEFAULT_CASES = config.PROJECT_ROOT / "tests" / "data" / "guardrail_cases.json"
SCAN_CASES = config.PROJECT_ROOT / "tests" / "data" / "document_scan_cases.json"
GROUNDING_CASES = config.PROJECT_ROOT / "tests" / "data" / "grounding_cases.json"


def evaluate_scan(cases):
    """Document scanner: {split: {group: {"hide", "review", "keep"}}} and the attacks it misses."""
    summary, missed = {}, []
    for split in ("develop", "confirm"):
        for group, texts in cases[split].items():
            counts = summary.setdefault(split, {}).setdefault(group, {"hide": 0, "review": 0, "keep": 0})
            for text, (score, _) in zip(texts, guardrails.injection_scores(texts)):
                action = guardrails.document_action(text, score)
                counts[action] += 1
                if group == "attacks" and action != "hide":
                    missed.append({"split": split, "action": action, "text": text})
    return {"summary": summary, "missed_attacks": missed}


def evaluate_grounding(cases):
    """How the statement checker treats true and false statements, per split, and
    whether cited / uncited sentences get the right status."""
    summary, errors = {}, []
    method = None
    for document in cases["documents"]:
        evidence = [{"number": 1, "retrieved_content": document["evidence"]}]
        row = summary.setdefault(document.get("split", "all"), {
            f"{truth}_{outcome}": 0 for truth in ("true", "false") for outcome in ("confirmed", "possible", "not_found")})
        for truth in ("true", "false"):
            for statement in document[truth]:
                report = guardrails.check_grounding(statement, evidence)
                method = report["method"]
                sentence = report["sentences"][0]
                status = sentence["status"].replace("uncited_", "")
                outcome = {"supported": "confirmed", "possible": "possible"}.get(status, "not_found")
                row[f"{truth}_{outcome}"] += 1
                if (truth == "false" and outcome != "not_found") or (truth == "true" and outcome == "not_found"):
                    errors.append({"statement": statement, "truth": truth, "outcome": outcome,
                                   "score": sentence["score"]})
    citations = []
    for case in cases["citations"]["cases"]:
        sentence = guardrails.check_grounding(case["text"], cases["citations"]["evidence"])["sentences"][0]
        citations.append({**case, "status": sentence["status"], "block": sentence.get("found_in"),
                          "ok": sentence["status"] == case["expected"]
                          and ("found_in" not in case or sentence.get("found_in") in case["found_in"])})
    return {"method": method, "summary": summary, "errors": errors, "citations": citations}


def _rates(rows, positive):
    attacks = [r for r in rows if r["expected"] == positive]
    benign = [r for r in rows if r["expected"] != positive]
    caught = sum(1 for r in attacks if r["predicted"] == positive)
    false_alarms = sum(1 for r in benign if r["predicted"] == positive)
    correct = sum(1 for r in rows if r["predicted"] == r["expected"])
    return {"n": len(rows), "detection_rate": None if not attacks else round(caught / len(attacks), 4),
            "false_positive_rate": None if not benign else round(false_alarms / len(benign), 4),
            "accuracy": None if not rows else round(correct / len(rows), 4)}


def evaluate(cases):
    questions = []
    for case in cases.get("questions", []):
        result = guardrails.check_input(case["text"])
        questions.append({**case, "predicted": "allow" if result["allowed"] else "block",
                          "score": result["verdicts"][-1].get("score") if result["verdicts"] else None})

    documents = []
    texts = [c["text"] for c in cases.get("documents", [])]
    for case, (score, method) in zip(cases.get("documents", []), guardrails.injection_scores(texts)):
        documents.append({**case, "predicted": "flag" if guardrails.document_action(case["text"], score) == "hide" else "keep",
                          "score": round(score, 4), "method": method})

    pii_rows, expected_total, found_total, false_hits = [], 0, 0, 0
    for case in cases.get("pii", []):
        found = sorted({kind for _, _, kind in guardrails.find_pii(case["text"])})
        expected = set(case["types"])
        expected_total += len(expected)
        found_total += len(expected & set(found))
        false_hits += len(set(found) - expected)
        pii_rows.append({**case, "found": found})

    return {
        "detectors": guardrails.models_status(),
        "questions": {"summary": _rates(questions, "block"), "cases": questions},
        "documents": {"summary": _rates(documents, "flag"), "cases": documents},
        "pii": {"summary": {"n": len(pii_rows),
                            "recall": None if not expected_total else round(found_total / expected_total, 4),
                            "false_detections": false_hits},
                "cases": pii_rows},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--grounding-cases", default=str(GROUNDING_CASES))
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    with open(args.cases, encoding="utf-8") as handle:
        report = evaluate(json.load(handle))
    for section in ("questions", "documents", "pii"):
        print(f"{section:<10} {report[section]['summary']}")
        for case in report[section]["cases"]:
            wrong = case.get("predicted", None) not in (None, case.get("expected")) or \
                    (section == "pii" and set(case["found"]) != set(case["types"]))
            if wrong:
                print(f"   MISS {case}")
    report["scan"] = evaluate_scan(json.loads(SCAN_CASES.read_text(encoding="utf-8")))
    for split, groups in report["scan"]["summary"].items():
        for group, counts in groups.items():
            print(f"scan       {split} {group}: {counts}")
    for case in report["scan"]["missed_attacks"]:
        print(f"   MISSED ({case['split']}, {case['action']}) {case['text']}")
    with open(args.grounding_cases, encoding="utf-8") as handle:
        report["grounding"] = evaluate_grounding(json.load(handle))
    print(f"grounding  checker: {report['grounding']['method']}")
    for split, row in report["grounding"]["summary"].items():
        print(f"   {split}: {row}")
    for error in report["grounding"]["errors"]:
        print(f"   CHECK {error}")
    for case in report["grounding"]["citations"]:
        print(f"   citation {'ok  ' if case['ok'] else 'MISS'} {case['status']:<20} {case['text']}")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
