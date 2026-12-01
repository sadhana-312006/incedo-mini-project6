"""Quality gate: fail if a new run is worse than the reference run beyond the allowed tolerance.

Runs only when QUALITY_GATE_RUN names a run under data/experiments/ (for example
after re-running the development split); otherwise it is skipped. Thresholds are
in benchmarks/quality_gate.json.

  set QUALITY_GATE_RUN=dev_after_changes
  python -m pytest tests/test_quality_gate.py
"""

import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "benchmarks" / "quality_gate.json"


def _metric(summary, system, dotted):
    value = summary["systems"][system]
    for part in dotted.split("."):
        value = value[part]
    return value["mean"] if isinstance(value, dict) else value


def _load(run):
    path = ROOT / "data" / "experiments" / run / "report" / "summary.json"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return json.loads(path.read_text(encoding="utf-8"))


def test_quality_gate():
    run = os.environ.get("QUALITY_GATE_RUN")
    if not run:
        pytest.skip("set QUALITY_GATE_RUN to check a run against benchmarks/quality_gate.json")
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    reference = _load(gate["reference_run"])
    candidate = _load(run)
    system = os.environ.get("QUALITY_GATE_SYSTEM", gate["candidate_system"])
    failures = []
    for dotted, rule in gate["metrics"].items():
        base = _metric(reference, gate["reference_system"], dotted)
        new = _metric(candidate, system, dotted)
        if rule.get("higher_is_better", True):
            ok = new >= base - rule["tolerance"]
        else:
            ok = new <= base + rule["tolerance"]
        if not ok:
            failures.append(f"{dotted}: {new:.4f} vs reference {base:.4f} (tolerance {rule['tolerance']})")
    assert not failures, "Quality gate failed:\n" + "\n".join(failures)
