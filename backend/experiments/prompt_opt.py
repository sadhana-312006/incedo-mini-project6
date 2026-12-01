"""Automated prompt selection on the development split.

  python -m backend.experiments --bench fetch-documents  --dataset benchmarks/mmlongbench_dev6.json
  python -m backend.experiments --bench ingest           --dataset benchmarks/mmlongbench_dev6.json
  python -m backend.experiments --bench optimize-prompts --dataset benchmarks/mmlongbench_dev6.json --name prompt_opt_1

Every choice below was fixed before any candidate was scored.

  1. Evidence is retrieved once per question with the live application's settings
     and frozen, so candidates differ only in the prompt.
  2. General prompts answer every question. A question-type prompt answers only the
     questions of its type, and only if the split has at least `min_n` of them.
  3. Answers are scored with the benchmark's deterministic scorer. The statement
     check (grounding) and then evidence size only break ties.
  4. The current prompt (PROMPT_VERSION) is kept unless another general prompt is
     better by `general_gain` in mean score and `general_net` more wins than losses.
  5. A question-type prompt replaces the general one for its type if it is better by
     `type_gain` and `type_net` more wins than losses on those questions.
  6. Cross-check: the whole choice is repeated with each document left out and
     applied to that document. Unless this beats the current prompt on the held-out
     questions, the current prompt is kept everywhere.

The selection is valid only for the answer model it was measured with
(prompts.resolve ignores it for any other). Use the development split only. Runs
are resumable; a run whose settings changed must use a new --name.
"""

import hashlib
import json
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from backend import config, prompts
from backend.experiments import datasets, metrics, stats

DEFAULT_CANDIDATES = ("v2", "v3", "v3_table", "v3_chart", "v3_numeric", "v3_list", "v3_text")
MAX_CONSECUTIVE_FAILURES = 3
EPSILON = 1e-9


@dataclass(frozen=True)
class Rule:
    general_gain: float = 0.05
    general_net: int = 3
    type_gain: float = 0.10
    type_net: int = 2
    min_n: int = 10

    def describe(self):
        return (f"keep the current prompt unless another is better by at least {self.general_gain:.2f} mean score and "
                f"{self.general_net} net wins; use a question-type prompt only with at least {self.min_n} questions, "
                f"a gain of at least {self.type_gain:.2f} and {self.type_net} net wins; keep the current prompt "
                f"everywhere unless the choice also beats it on documents left out of the selection")


# --- Pure selection logic (no models, no files) -----------------------------------------------

def make_plan(questions, candidates, min_n):
    """questions: {id: {"type", "document"}}. Returns (plan, skipped) where plan is
    {candidate: [question ids]} and skipped is {candidate: reason}."""
    sizes = Counter(q["type"] for q in questions.values())
    plan, skipped = {}, {}
    for candidate in candidates:
        kind = prompts.get(candidate).question_type
        if kind == "any":
            plan[candidate] = list(questions)
        elif sizes[kind] < min_n:
            skipped[candidate] = f"only {sizes[kind]} {kind} question(s); at least {min_n} are needed"
        else:
            plan[candidate] = [qid for qid, q in questions.items() if q["type"] == kind]
    return plan, skipped


def make_table(records):
    """{candidate: {question id: latest successful record}}"""
    table = {}
    for record in records:
        if record.get("status") == "ok":
            table.setdefault(record["candidate"], {})[record["id"]] = record
    return table


def missing_answers(plan, table):
    return [(c, qid) for c, ids in plan.items() for qid in ids if qid not in table.get(c, {})]


def describe(table, candidate, ids):
    rows = [table[candidate][qid] for qid in ids]
    return {"accuracy": stats.mean([r["score"] for r in rows]),
            "grounding": stats.mean([r.get("grounding") for r in rows]),
            "tokens": stats.mean([r.get("prompt_tokens") for r in rows]),
            "refusals": sum(1 for r in rows if r.get("insufficient")), "n": len(rows)}


def versus(table, challenger, reference, ids):
    pairs = [(table[challenger][qid]["score"], table[reference][qid]["score"]) for qid in ids]
    wins = sum(1 for a, b in pairs if a > b + EPSILON)
    losses = sum(1 for a, b in pairs if b > a + EPSILON)
    return {"gain": sum(a - b for a, b in pairs) / len(pairs), "wins": wins, "losses": losses}


def _pick(table, reference, challengers, ids, gain, net):
    """(chosen prompt, decision): the best challenger that clears the bar, else `reference`."""
    reference_accuracy = describe(table, reference, ids)["accuracy"]
    if not challengers:
        return reference, {"best": reference, "adopted": False, "n": len(ids), "gain": None, "wins": None,
                           "losses": None, "best_accuracy": reference_accuracy,
                           "general_accuracy": reference_accuracy, "reason": "no other prompt to compare"}

    def rank(candidate):
        s = describe(table, candidate, ids)
        return (-s["accuracy"], -(s["grounding"] if s["grounding"] is not None else -1.0),
                s["tokens"] if s["tokens"] is not None else float("inf"), challengers.index(candidate))

    results = {c: versus(table, c, reference, ids) for c in challengers}
    passed = [c for c in challengers if results[c]["gain"] >= gain - EPSILON
              and results[c]["wins"] - results[c]["losses"] >= net]
    best = min(passed or challengers, key=rank)
    if passed:
        reason = "clearly better"
    else:
        reason = "lead too small" if results[best]["gain"] > EPSILON else "not better"
    return (best if passed else reference), {
        "best": best, "adopted": bool(passed), "n": len(ids), **results[best],
        "best_accuracy": describe(table, best, ids)["accuracy"], "general_accuracy": reference_accuracy,
        "reason": reason}


def choose(table, questions, plan, baseline, rule):
    """Apply steps 4 and 5 to `questions`. Returns the general prompt, the prompt per type and the reasons."""
    ids = list(questions)
    general_challengers = [c for c in plan if prompts.get(c).question_type == "any" and c != baseline]
    general, general_decision = _pick(table, baseline, general_challengers, ids, rule.general_gain, rule.general_net)
    by_type, decisions = {}, {}
    for kind in prompts.QUESTION_TYPES:
        kind_ids = [qid for qid in ids if questions[qid]["type"] == kind]
        challengers = [c for c in plan if prompts.get(c).question_type == kind]
        if len(kind_ids) < rule.min_n or not challengers:
            by_type[kind] = general
            decisions[kind] = {"best": general, "adopted": False, "n": len(kind_ids), "gain": None, "wins": None,
                               "losses": None, "best_accuracy": None, "general_accuracy": None,
                               "reason": (f"not tested: needs {rule.min_n} questions" if len(kind_ids) < rule.min_n
                                          else "not tested: no prompt for this type")}
        else:
            by_type[kind], decisions[kind] = _pick(table, general, challengers, kind_ids, rule.type_gain,
                                                   rule.type_net)
    return {"general": general, "by_type": by_type, "general_decision": general_decision, "decisions": decisions}


def routed_scores(table, questions, choice, ids):
    return [table[choice["by_type"][questions[qid]["type"]]][qid]["score"] for qid in ids]


def cross_check(table, questions, plan, baseline, rule):
    """Leave one document out: choose on the others, score on it. None with one document."""
    documents = sorted({q["document"] for q in questions.values()})
    if len(documents) < 2:
        return None
    selected, reference, folds = [], [], []
    for document in documents:
        held_out = [qid for qid, q in questions.items() if q["document"] == document]
        train = {qid: q for qid, q in questions.items() if q["document"] != document}
        choice = choose(table, train, plan, baseline, rule)
        fold = routed_scores(table, questions, choice, held_out)
        base = [table[baseline][qid]["score"] for qid in held_out]
        selected += fold
        reference += base
        folds.append({"document": Path(document).name, "n": len(held_out), "selected": stats.mean(fold),
                      "current": stats.mean(base), "general": choice["general"], "by_type": choice["by_type"]})
    return {**stats.compare(selected, reference), "folds": folds}


def decide(table, questions, plan, baseline, rule):
    """The final selection, including the cross-check of step 6."""
    proposal = choose(table, questions, plan, baseline, rule)
    check = cross_check(table, questions, plan, baseline, rule)
    changed = any(prompt != baseline for prompt in (proposal["general"], *proposal["by_type"].values()))
    if not changed:
        adopted, reason = False, "no other prompt was clearly better, so the current prompt is kept"
    elif check is None or check["mean_diff"] is None or check["mean_diff"] <= EPSILON:
        adopted, reason = False, ("the proposed prompts did not beat the current prompt on documents left out of the "
                                  "selection, so the current prompt is kept")
    else:
        adopted, reason = True, "the proposed prompts also beat the current prompt on documents left out of the selection"
    final = proposal if adopted else {
        "general": baseline, "by_type": {kind: baseline for kind in prompts.QUESTION_TYPES}}
    ids = list(questions)
    return {"general": final["general"], "by_type": final["by_type"], "adopted": adopted, "reason": reason,
            "proposal": {"general": proposal["general"], "by_type": proposal["by_type"]},
            "general_decision": proposal["general_decision"], "decisions": proposal["decisions"],
            "cross_check": check,
            "same_questions": stats.compare(routed_scores(table, questions, proposal, ids),
                                            [table[baseline][qid]["score"] for qid in ids])}


# --- Running ------------------------------------------------------------------------------------

def _read(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _append(path, record):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, default=str) + "\n")


class PromptOptimizer:
    def __init__(self, run_dir, dataset_path, candidates=DEFAULT_CANDIDATES, rule=Rule(), limit=None):
        self.dir = Path(run_dir) / "prompt_opt"
        self.dataset_path = Path(dataset_path)
        self.rule = rule
        self.limit = limit
        self.baseline = config.PROMPT_VERSION
        unknown = [c for c in (*candidates, self.baseline) if prompts.get(c) is None]
        if unknown:
            raise ValueError(f"Unknown prompt ids: {unknown}. Known: {sorted(prompts.REGISTRY)}")
        if prompts.get(self.baseline).question_type != "any":
            raise ValueError(f"PROMPT_VERSION must be a general prompt, not {self.baseline}")
        self.candidates = list(dict.fromkeys([self.baseline, *candidates]))
        items = datasets.load(self.dataset_path)
        self.items = {i["id"]: i for i in (items[:limit] if limit else items)}
        unscored = [i["id"] for i in self.items.values() if not (i.get("answer") and i.get("answer_format"))]
        if unscored:
            raise ValueError(f"{len(unscored)} question(s) have no gold answer, e.g. {unscored[0]}")
        self.questions = {qid: {"type": prompts.question_type(i["question"]), "document": i["doc_files"][0]}
                          for qid, i in self.items.items()}
        self.plan, self.skipped = make_plan(self.questions, self.candidates, rule.min_n)
        self.answers_path = self.dir / "answers.jsonl"
        self.evidence_path = self.dir / "evidence.jsonl"
        self.manifest_path = self.dir / "manifest.json"

    def manifest(self):
        """Everything that changes a score. A resumed run must match it exactly."""
        from backend.retrieval_settings import RetrievalSettings

        prompt_hashes = {c: hashlib.sha256(json.dumps(prompts.render_preview(c)).encode()).hexdigest()[:16]
                         for c in sorted(self.candidates)}
        data = {"dataset": datasets.portable_path(self.dataset_path),
                "dataset_sha256": hashlib.sha256(self.dataset_path.read_bytes()).hexdigest(), "limit": self.limit,
                "generation_model": config.GENERATION_MODEL, "provider": config.LLM_PROVIDER,
                "base_url": config.LLM_BASE_URL or config.LLM_HOST, "images": config.GENERATION_SUPPORTS_IMAGES,
                "max_tokens": config.LLM_MAX_TOKENS, "temperature": config.LLM_TEMPERATURE,
                "num_ctx": config.LLM_NUM_CTX, "reasoning_effort": config.LLM_REASONING_EFFORT,
                "baseline": self.baseline, "prompts": prompt_hashes, "rule": asdict(self.rule),
                "evidence_selector": config.EVIDENCE_SELECTOR, "retrieval": RetrievalSettings.live().to_dict(),
                "embedding_model": config.EMBEDDING_MODEL, "reranker_model": config.RERANKER_MODEL,
                "grounding": [config.GROUNDING_MODEL, config.GROUNDING_THRESHOLD],
                "guardrails": config.GUARDRAILS_ENABLED}
        return json.loads(json.dumps(data, default=str))

    def check_manifest(self):
        current = self.manifest()
        if self.manifest_path.exists():
            saved = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            changed = sorted(k for k in saved.keys() | current.keys() if saved.get(k) != current.get(k))
            if changed:
                raise RuntimeError(f"This run was started with other settings ({', '.join(changed)}). "
                                   f"Use a new --name so that results are not mixed.")
        else:
            self.dir.mkdir(parents=True, exist_ok=True)
            self.manifest_path.write_text(json.dumps(current, indent=2), encoding="utf-8")

    def table(self):
        return make_table(_read(self.answers_path))

    def evidence(self):
        """Evidence per question, retrieved once as the live application would, then frozen."""
        from backend import guardrails
        from backend.experiments.runner import deserialize_evidence, serialize_evidence
        from backend.pipeline import drop_weak_headings
        from backend.retrieval import retrieve
        from backend.retrieval_settings import RetrievalSettings

        frozen = {r["id"]: r["evidence"] for r in _read(self.evidence_path)}
        settings = RetrievalSettings.live()
        todo = [qid for qid in self.items if qid not in frozen]
        for count, qid in enumerate(todo, start=1):
            item = self.items[qid]
            result = retrieve(item["question"], source_files=item["doc_files"], settings=settings)
            if any("no chunks for the selected documents" in w for w in result["diagnostics"]["warnings"]):
                raise RuntimeError(f"{Path(item['doc_files'][0]).name} is not ingested. Run the ingest command first.")
            kept, _ = drop_weak_headings(result["evidence"], settings.gate_threshold)
            kept, _ = guardrails.filter_evidence(kept)
            frozen[qid] = json.loads(json.dumps([serialize_evidence(e) for e in kept], default=str))
            _append(self.evidence_path, {"id": qid, "evidence": frozen[qid]})
            print(f"[prompt-opt] evidence {count}/{len(todo)} {qid}: {len(kept)} items", flush=True)
        return {qid: [deserialize_evidence(e) for e in frozen[qid]] for qid in self.items}

    def _answer(self, candidate, qid, evidence):
        from backend import guardrails
        from backend.llm import generate_grounded_answer

        item, start = self.items[qid], time.time()
        suffix = guardrails.HARDENING_INSTRUCTION if config.GUARDRAILS_ENABLED else None
        generation = generate_grounded_answer(item["question"], evidence, candidate, suffix)
        if generation.get("error"):
            raise RuntimeError(generation["error"])
        generated = time.time() - start
        insufficient, answer_format = generation["insufficient_evidence"], item["answer_format"]
        pred = (metrics.NOT_ANSWERABLE if insufficient
                else metrics.extract_prediction(generation.get("short_answer"), answer_format))
        grounding = (None if insufficient
                     else guardrails.check_grounding(generation["answer"], evidence)["supported_ratio"])
        return {"candidate": candidate, "id": qid, "status": "ok", "question_type": self.questions[qid]["type"],
                "document": Path(self.questions[qid]["document"]).name, "category": item.get("category"),
                "pred": pred, "gold": item["answer"], "score": metrics.eval_score(item["answer"], pred, answer_format),
                "grounding": grounding, "insufficient": insufficient,
                "prompt_tokens": metrics.count_tokens(generation.get("context", "")),
                "raw_output": generation.get("raw_output"), "generation_seconds": round(generated, 2),
                "seconds": round(time.time() - start, 2)}

    def run(self, max_answers=None):
        """Produce the answers that are still missing. Returns how many are left."""
        self.check_manifest()
        for candidate, reason in self.skipped.items():
            print(f"[prompt-opt] {candidate} skipped: {reason}", flush=True)
        evidence = self.evidence()
        # Question by question, so an interrupted run has tried every prompt on the same questions.
        order = {qid: i for i, qid in enumerate(self.items)}
        todo = sorted(missing_answers(self.plan, self.table()), key=lambda pair: order[pair[1]])
        batch = todo[:max_answers] if max_answers else todo
        total, failures, started = sum(len(ids) for ids in self.plan.values()), 0, time.time()
        print(f"[prompt-opt] {total - len(todo)} of {total} answers done; model {config.GENERATION_MODEL}", flush=True)
        for count, (candidate, qid) in enumerate(batch, start=1):
            try:
                record = self._answer(candidate, qid, evidence[qid])
                failures, result = 0, f"score={record['score']:.2f} ({record['seconds']}s)"
            except Exception as error:
                failures += 1
                result = f"{type(error).__name__}: {error}"[:600]
                record = {"candidate": candidate, "id": qid, "status": "error", "error": result}
            _append(self.answers_path, record)
            left = (time.time() - started) / count * (len(batch) - count) / 60
            print(f"[prompt-opt] {count}/{len(batch)} {qid} {candidate} {result}; about {left:.0f} min left", flush=True)
            if failures >= MAX_CONSECUTIVE_FAILURES:
                print(f"[prompt-opt] stopped after {failures} failures in a row. Fix the cause (for example, wait for "
                      f"a daily quota to reset) and run the same command again; finished answers are kept.", flush=True)
                break
        return len(missing_answers(self.plan, self.table()))

    def select(self, write=True, run_name=None):
        """Apply the rule. Refuses to choose while any answer is missing."""
        self.check_manifest()
        table = self.table()
        missing = missing_answers(self.plan, table)
        if missing:
            raise RuntimeError(f"{len(missing)} answer(s) are still missing, so no prompt was selected. "
                               f"Run the same command again to finish.")
        selection = {
            **decide(table, self.questions, self.plan, self.baseline, self.rule),
            "baseline": self.baseline, "skipped": self.skipped,
            "candidates": {c: {"tested_on": prompts.get(c).question_type, "overall": describe(table, c, ids)}
                           for c, ids in self.plan.items()},
            "rule": self.rule.describe(), "rule_values": asdict(self.rule),
            "dataset": datasets.portable_path(self.dataset_path), "questions": len(self.questions),
            "question_types": dict(Counter(q["type"] for q in self.questions.values())),
            "documents": len({q["document"] for q in self.questions.values()}),
            "run": run_name, "system": config.EVIDENCE_SELECTOR, "images": config.GENERATION_SUPPORTS_IMAGES,
            "generation_model": config.GENERATION_MODEL, "chosen_at": datetime.now(timezone.utc).isoformat(),
        }
        (self.dir / "selection.json").write_text(json.dumps(selection, indent=2, default=str), encoding="utf-8")
        (self.dir / "report.md").write_text(report(selection), encoding="utf-8")
        if write and not self.limit:     # a smoke test on a few questions never changes the live app
            print(f"[prompt-opt] selection written to {prompts.save_selection(selection)}", flush=True)
        return selection


def report(selection):
    def f(value, digits=3):
        return "–" if value is None else f"{value:.{digits}f}"

    def count(value):
        return "–" if value is None else value

    lines = [f"# Prompt selection: {selection['run']}", "",
             f"{selection['questions']} questions from {selection['documents']} documents "
             f"(`{selection['dataset']}`), model `{selection['generation_model']}`, evidence selector "
             f"`{selection['system']}`, figure images {'on' if selection['images'] else 'off'}.", "",
             f"Rule, fixed before scoring: {selection['rule']}.", "",
             f"**Result:** {selection['reason']}. General prompt: `{selection['general']}`.", "",
             "| Prompt | Tested on | Score | Confirmed statements | Evidence tokens | Refusals | n |",
             "|---|---|---|---|---|---|---|"]
    for candidate, entry in selection["candidates"].items():
        s = entry["overall"]
        tested = "all questions" if entry["tested_on"] == "any" else f"{entry['tested_on']} questions"
        lines.append(f"| {candidate} | {tested} | {f(s['accuracy'])} | {f(s['grounding'])} | {f(s['tokens'], 0)} | "
                     f"{s['refusals']} | {s['n']} |")
    lines += [f"| {c} | not tested: {reason} | | | | | |" for c, reason in selection["skipped"].items()]
    lines += ["", "| Question type | Used | Best candidate | Gain | Wins / losses | n | Reason |",
              "|---|---|---|---|---|---|---|"]
    for kind, d in [("general", selection["general_decision"]), *selection["decisions"].items()]:
        used = selection["general"] if kind == "general" else selection["by_type"][kind]
        rejected = d["adopted"] and not selection["adopted"]
        reason = "better here, but not adopted: the left-out check failed" if rejected else d["reason"]
        lines.append(f"| {kind} | {used} | {d['best']} | {f(d['gain'])} | {count(d['wins'])} / {count(d['losses'])} | "
                     f"{d['n']} | {reason} |")
    for title, key in (("On the questions used to choose (optimistic)", "same_questions"),
                       ("On documents left out of the choice", "cross_check")):
        c = selection[key]
        if c and c.get("mean_diff") is not None:
            lines += ["", f"**{title}:** proposed {f(c['mean_a'])} against current {f(c['mean_b'])}, difference "
                          f"{c['mean_diff']:+.3f} [{f(c['ci_low'])}, {f(c['ci_high'])}], p = {f(c['p_value'])}, "
                          f"n = {c['n']}."]
    return "\n".join(lines) + "\n"
