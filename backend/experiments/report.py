"""Aggregate a run into paper-ready outputs.

Writes into <run>/report/:
  summary.json       every aggregate metric (mean, 95% bootstrap CI, n) per system,
                     breakdowns, StructRAG-vs-system paired comparisons
  tables/*.csv       machine-readable tables
  tables/*.tex       LaTeX tables (booktabs) with captions naming run, n and k
  figures/*.png      charts
  results.md         all tables and figures with captions and short notes
and appends an entry to docs/research/EXPERIMENT_LOG.md.
"""

import csv
import json
from collections import defaultdict
from datetime import datetime

from backend import config
from backend.experiments import datasets, metrics, stats
from backend.experiments.systems import BY_NAME

REFERENCE = "StructRAG"
KS = metrics.DEFAULT_KS
RETRIEVAL_METRICS = [f"{name}@{k}" for k in KS for name in ("recall", "precision", "hit", "mrr", "ndcg")]
CONTEXT_METRICS = ["context_recall", "context_precision", "context_tokens", "context_items", "recall_per_1k_tokens",
                   "context_answer_hit"]
LATENCY_METRICS = ["retrieval_seconds", "embedding_seconds", "rerank_seconds", "generation_seconds",
                   "answer_total_seconds"]
JUDGE_METRICS = ["faithfulness", "answer_relevance", "answer_completeness", "citation_correctness",
                 "context_relevance"]
ANSWER_METRICS = ["accuracy", "f1", "answer_recall", "answer_precision", "refusal_rate", "refusal_precision",
                  "refusal_recall", "citation_precision", "answered_questions"]
COMPARE_METRICS = ["recall@5", "ndcg@5", "mrr@5", "context_recall", "context_answer_hit", "context_tokens", "score"]


def _agg(values):
    values = [v for v in values if v is not None]
    low, high = stats.bootstrap_ci(values)
    return {"mean": stats.mean(values), "ci_low": low, "ci_high": high, "n": len(values)}


def summarize(run):
    retrieval = [r for r in run.records("retrieval") if r.get("status") == "ok"]
    answers = [r for r in run.records("answers") if r.get("status") == "ok"]
    judge = [r for r in run.records("judge") if r.get("status") == "ok"]
    systems = [s.name for s in run.systems]
    summary = {"run_id": run.dir.name, "generated_at": datetime.now().isoformat(timespec="seconds"),
               "questions": len(run.items), "ks": list(KS), "systems": {}, "breakdowns": {},
               "comparisons": {}, "errors": len(run.records("errors"))}

    by_system = defaultdict(list)
    for r in retrieval:
        by_system[r["system"]].append(r)
    ans_by_system = defaultdict(list)
    for r in answers:
        ans_by_system[r["system"]].append(r)
    judge_by_system = defaultdict(list)
    for r in judge:
        judge_by_system[r["system"]].append(r)

    run_systems = {s.name: s for s in run.systems}
    for name in systems:
        rows = by_system.get(name, [])
        system = run_systems.get(name) or BY_NAME.get(name)
        entry = {"group": system.group if system else None, "description": system.description if system else None,
                 "questions_retrieved": len(rows)}
        entry["retrieval"] = {m_: _agg([r["metrics"].get(m_) for r in rows]) for m_ in RETRIEVAL_METRICS}
        entry["context"] = {m_: _agg([r["metrics"].get(m_) for r in rows]) for m_ in CONTEXT_METRICS}
        entry["latency"] = {
            "retrieval_seconds": _agg([r["seconds"] for r in rows]),
            "embedding_seconds": _agg([r["timings"].get("embedding") for r in rows]),
            "rerank_seconds": _agg([r["timings"].get("rerank") for r in rows]),
        }
        arows = ans_by_system.get(name, [])
        if arows:
            scored = [{"answer": r["answer"], "pred": r["pred"], "score": r["score"]} for r in arows
                      if r["score"] is not None]
            official = metrics.answer_scores(scored)
            refusal = metrics.refusal_metrics(scored) if scored else {}
            entry["answers"] = {k: {"mean": v, "n": len(scored)} for k, v in {**official, **refusal}.items()}
            entry["answers"]["accuracy"].update(dict(zip(("ci_low", "ci_high"),
                                                         stats.bootstrap_ci([s["score"] for s in scored]))))
            entry["answers"]["citation_precision"] = _agg([r["citation_precision"] for r in arows])
            entry["answers"]["answered_questions"] = {"mean": len(arows), "n": len(arows)}
            entry["latency"]["generation_seconds"] = _agg([r["generation_seconds"] for r in arows])
            entry["latency"]["answer_total_seconds"] = _agg([r["seconds"] for r in arows])
        jrows = judge_by_system.get(name, [])
        if jrows:
            entry["judge"] = {k: _agg([r["scores"].get(k) for r in jrows]) for k in JUDGE_METRICS}
        summary["systems"][name] = entry

    # Breakdowns by question category and single/cross-page.
    for field_name in ("category", "cross_page"):
        table = defaultdict(dict)
        for name in systems:
            groups = defaultdict(list)
            for r in by_system.get(name, []):
                groups[str(r.get(field_name))].append(r)
            ans_groups = defaultdict(list)
            for r in ans_by_system.get(name, []):
                ans_groups[str(r.get(field_name))].append(r)
            for group, rows in groups.items():
                cell = {"n": len(rows),
                        "recall@5": stats.mean([r["metrics"].get("recall@5") for r in rows]),
                        "ndcg@5": stats.mean([r["metrics"].get("ndcg@5") for r in rows]),
                        "context_recall": stats.mean([r["metrics"].get("context_recall") for r in rows])}
                if ans_groups.get(group):
                    cell["accuracy"] = stats.mean([r["score"] for r in ans_groups[group]])
                table[group][name] = cell
        summary["breakdowns"][field_name] = dict(table)

    # Paired comparisons: StructRAG vs every other system, per question.
    ref_ret = {r["id"]: r for r in by_system.get(REFERENCE, [])}
    ref_ans = {r["id"]: r for r in ans_by_system.get(REFERENCE, [])}
    for name in systems:
        if name == REFERENCE:
            continue
        other_ret = {r["id"]: r for r in by_system.get(name, [])}
        other_ans = {r["id"]: r for r in ans_by_system.get(name, [])}
        comparison = {}
        for metric in COMPARE_METRICS:
            if metric == "score":
                ids = sorted(set(ref_ans) & set(other_ans))
                a = [ref_ans[i]["score"] for i in ids]
                b = [other_ans[i]["score"] for i in ids]
                key = "accuracy"
            else:
                ids = sorted(set(ref_ret) & set(other_ret))
                a = [ref_ret[i]["metrics"].get(metric) for i in ids]
                b = [other_ret[i]["metrics"].get(metric) for i in ids]
                key = metric
            if ids:
                comparison[key] = stats.compare(a, b)
        summary["comparisons"][name] = comparison
    summary["failure_analysis"] = failure_analysis(run)
    return summary


FAILURE_STAGES = ["correct", "generator_error", "answer_not_in_context", "selection_miss", "retrieval_miss"]


def classify_failure(retrieval_record, answer_record):
    """Where did an answerable question fail? Stages are checked in pipeline
    order, so each question gets exactly one label:
      retrieval_miss        no gold page among the top-10 ranked units
      selection_miss        a gold page was ranked but none reached the LLM
      answer_not_in_context gold page in the context, but the gold answer text is
                            not (computed answers, charts, paraphrases)
      generator_error       the answer was in the context, the generator got it wrong
      correct               official score >= 0.5
    Returns None for unanswerable questions (scored by the refusal metrics)."""
    if answer_record.get("answer") in (None, metrics.NOT_ANSWERABLE):
        return None
    if (answer_record.get("score") or 0) >= 0.5:
        return "correct"
    gold = {tuple(p) for p in retrieval_record.get("gold_pages") or []}
    gold = {(str(f).lower(), p) for f, p in gold}
    ranked = {tuple(p) for p in (retrieval_record.get("ranked_pages") or [])[:10]}
    context = {tuple(p) for p in retrieval_record.get("context_pages") or []}
    if gold and not gold & ranked:
        return "retrieval_miss"
    if gold and not gold & context:
        return "selection_miss"
    if retrieval_record["metrics"].get("context_answer_hit") == 1.0:
        return "generator_error"
    return "answer_not_in_context"


def failure_analysis(run):
    retrieval = {(r["system"], r["id"]): r for r in run.records("retrieval") if r.get("status") == "ok"}
    result = {}
    for answer in run.records("answers"):
        if answer.get("status") != "ok":
            continue
        source = retrieval.get((answer["system"], answer["id"]))
        label = classify_failure(source, answer) if source else None
        if label is None:
            continue
        system = result.setdefault(answer["system"], {"overall": defaultdict(int), "by_category": {}})
        system["overall"][label] += 1
        system["by_category"].setdefault(answer.get("category") or "unknown", defaultdict(int))[label] += 1
    return {name: {"overall": dict(v["overall"]), "by_category": {c: dict(d) for c, d in v["by_category"].items()}}
            for name, v in result.items()}


# --- Outputs ------------------------------------------------------------------------------

def _v(entry, section, metric):
    value = ((entry.get(section) or {}).get(metric) or {}).get("mean")
    return value


def _f(value, digits=3):
    return "–" if value is None else f"{value:.{digits}f}"


def _caption(summary, text):
    return f"{text} Run {summary['run_id']}, n={summary['questions']} questions."


def tables(summary):
    """Returns {name: (caption, header, rows)}."""
    systems = summary["systems"]
    out = {}
    header = ["System", "Group", "Recall@5", "Precision@5", "MRR@5", "nDCG@5", "Recall@10",
              "Ctx recall", "Ctx precision", "Ctx tokens", "Recall/1k tok"]
    rows = []
    for name, e in systems.items():
        rows.append([name, e["group"], _f(_v(e, "retrieval", "recall@5")), _f(_v(e, "retrieval", "precision@5")),
                     _f(_v(e, "retrieval", "mrr@5")), _f(_v(e, "retrieval", "ndcg@5")),
                     _f(_v(e, "retrieval", "recall@10")), _f(_v(e, "context", "context_recall")),
                     _f(_v(e, "context", "context_precision")), _f(_v(e, "context", "context_tokens"), 0),
                     _f(_v(e, "context", "recall_per_1k_tokens"))])
    out["retrieval"] = (_caption(summary, "Retrieval quality (page-level, macro-averaged over answerable questions) "
                                          "and the evidence actually passed to the LLM."), header, rows)

    ref = systems.get(REFERENCE, {})
    header = ["System", "Removed component", "ΔRecall@5", "ΔnDCG@5", "ΔCtx recall", "ΔCtx tokens", "p (Recall@5)"]
    rows = []
    for name, e in systems.items():
        if e["group"] != "ablation":
            continue
        comparison = summary["comparisons"].get(name, {})

        def delta(section, metric):
            a, b = _v(e, section, metric), _v(ref, section, metric)
            return None if a is None or b is None else a - b

        p = (comparison.get("recall@5") or {}).get("p_value")
        rows.append([name, e["description"], _f(delta("retrieval", "recall@5")), _f(delta("retrieval", "ndcg@5")),
                     _f(delta("context", "context_recall")), _f(delta("context", "context_tokens"), 0),
                     _f(p)])
    out["ablations"] = (_caption(summary, "Ablations: change relative to full StructRAG (negative = the removed "
                                          "component helps). p: paired permutation test on Recall@5."), header, rows)

    header = ["System", "Accuracy", "95% CI", "F1", "Refusal P", "Refusal R", "Citation precision",
              "Faithfulness", "Completeness", "Citation corr.", "Gen. s"]
    rows = []
    for name, e in systems.items():
        if "answers" not in e:
            continue
        acc = e["answers"]["accuracy"]
        ci = "–" if acc.get("ci_low") is None else f"[{acc['ci_low']:.3f}, {acc['ci_high']:.3f}]"
        rows.append([name, _f(acc["mean"]), ci, _f(_v(e, "answers", "f1")), _f(_v(e, "answers", "refusal_precision")),
                     _f(_v(e, "answers", "refusal_recall")), _f(_v(e, "answers", "citation_precision")),
                     _f(_v(e, "judge", "faithfulness"), 2), _f(_v(e, "judge", "answer_completeness"), 2),
                     _f(_v(e, "judge", "citation_correctness"), 2), _f(_v(e, "latency", "generation_seconds"), 1)])
    out["answers"] = (_caption(summary, "Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), "
                                        "refusal behaviour, citation precision and LLM-judge scores (0-5)."),
                      header, rows)

    categories = summary["breakdowns"].get("category", {})
    names = list(systems)
    header = ["Category", "n"] + [f"{n} R@5" for n in names if systems[n]["group"] != "ablation"]
    rows = []
    for category, cells in sorted(categories.items()):
        n = next(iter(cells.values()))["n"] if cells else 0
        rows.append([category, n] + [_f((cells.get(name) or {}).get("recall@5")) for name in names
                                     if systems[name]["group"] != "ablation"])
    out["by_category"] = (_caption(summary, "Recall@5 by evidence modality of the question."), header, rows)

    analysis = summary.get("failure_analysis") or {}
    if analysis:
        header = ["System", "Answerable n"] + [s.replace("_", " ") for s in FAILURE_STAGES]
        rows = []
        for name, data in analysis.items():
            counts = data["overall"]
            n = sum(counts.values())
            rows.append([name, n] + [f"{counts.get(s, 0)} ({100 * counts.get(s, 0) / n:.0f}%)" if n else "–"
                                     for s in FAILURE_STAGES])
        out["failures"] = (_caption(summary, "Where answerable questions fail, in pipeline order: retrieval miss "
                                             "(no gold page in top-10), selection miss (ranked but not sent), answer "
                                             "not in context, generator error (answer in context but wrong), correct "
                                             "(official score ≥ 0.5)."), header, rows)

    header = ["System", "Embed s", "Rerank s", "Retrieval s", "Generation s"]
    rows = [[name, _f(_v(e, "latency", "embedding_seconds"), 2), _f(_v(e, "latency", "rerank_seconds"), 2),
             _f(_v(e, "latency", "retrieval_seconds"), 2), _f(_v(e, "latency", "generation_seconds"), 1)]
            for name, e in systems.items()]
    out["latency"] = (_caption(summary, "Mean latency per question on CPU."), header, rows)
    return out


def _latex(caption, header, rows, label):
    escape = lambda s: str(s).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("Δ", r"$\Delta$")
    lines = [r"\begin{table}[t]", r"\centering", r"\small",
             r"\begin{tabular}{" + "l" * 2 + "r" * (len(header) - 2) + "}", r"\toprule",
             " & ".join(escape(h) for h in header) + r" \\", r"\midrule"]
    lines += [" & ".join(escape(c) for c in row) + r" \\" for row in rows]
    lines += [r"\bottomrule", r"\end{tabular}", rf"\caption{{{escape(caption)}}}", rf"\label{{tab:{label}}}",
              r"\end{table}"]
    return "\n".join(lines)


def _markdown(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def figures(summary, folder):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    folder.mkdir(parents=True, exist_ok=True)
    systems = summary["systems"]
    made = {}
    ref = systems.get(REFERENCE)

    ablations = [(n, e) for n, e in systems.items() if e["group"] == "ablation"]
    if ref and ablations:
        fig, ax = plt.subplots(figsize=(8, 0.45 * len(ablations) + 1.5))
        labels = [n for n, _ in ablations]
        for offset, (section, metric, color) in enumerate((("retrieval", "recall@5", "#4C72B0"),
                                                           ("context", "context_recall", "#DD8452"))):
            deltas = [(_v(e, section, metric) or 0) - (_v(ref, section, metric) or 0) for _, e in ablations]
            ax.barh([i + offset * 0.4 for i in range(len(labels))], deltas, height=0.4, color=color, label=metric)
        ax.set_yticks([i + 0.2 for i in range(len(labels))], labels)
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_xlabel("Change vs full StructRAG")
        ax.legend()
        ax.set_title("Ablations")
        fig.tight_layout()
        fig.savefig(folder / "ablations.png", dpi=160)
        plt.close(fig)
        made["ablations"] = "Change in Recall@5 and context recall when each component is removed."

    points = [(n, _v(e, "context", "context_tokens"), _v(e, "context", "context_recall"), e["group"])
              for n, e in systems.items() if _v(e, "context", "context_tokens") is not None]
    if points:
        fig, ax = plt.subplots(figsize=(7, 5))
        colors = {"baseline": "#C44E52", "structrag": "#55A868", "ablation": "#8172B2"}
        for name, tokens, recall, group in points:
            ax.scatter(tokens, recall or 0, color=colors.get(group, "gray"), s=60)
            ax.annotate(name, (tokens, recall or 0), fontsize=7, xytext=(4, 3), textcoords="offset points")
        ax.set_xlabel("Mean context tokens sent to the LLM")
        ax.set_ylabel("Context recall (gold pages in context)")
        ax.set_title("Evidence efficiency")
        fig.tight_layout()
        fig.savefig(folder / "efficiency.png", dpi=160)
        plt.close(fig)
        made["efficiency"] = "Context recall versus context size; up and to the left is better."

    categories = summary["breakdowns"].get("category", {})
    main = [n for n, e in systems.items() if e["group"] != "ablation"]
    if categories and main:
        fig, ax = plt.subplots(figsize=(9, 4.5))
        cats = sorted(categories)
        width = 0.8 / len(main)
        for j, name in enumerate(main):
            values = [(categories[c].get(name) or {}).get("recall@5") or 0 for c in cats]
            ax.bar([i + j * width for i in range(len(cats))], values, width=width, label=name)
        ax.set_xticks([i + 0.4 - width / 2 for i in range(len(cats))], cats)
        ax.set_ylabel("Recall@5")
        ax.set_ylim(0, 1)
        ax.legend(fontsize=7)
        ax.set_title("Recall@5 by question modality")
        fig.tight_layout()
        fig.savefig(folder / "by_category.png", dpi=160)
        plt.close(fig)
        made["by_category"] = "Recall@5 per evidence modality (baselines and full StructRAG)."
    return made


def write_report(run):
    summary = summarize(run)
    folder = run.dir / "report"
    (folder / "tables").mkdir(parents=True, exist_ok=True)
    with open(folder / "summary.json", "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
    produced = tables(summary)
    for name, (caption, header, rows) in produced.items():
        with open(folder / "tables" / f"{name}.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        (folder / "tables" / f"{name}.tex").write_text(_latex(caption, header, rows, name), encoding="utf-8")
    made = figures(summary, folder / "figures")

    lines = [f"# Results — run `{summary['run_id']}`", "",
             f"Generated {summary['generated_at']} from `{datasets.portable_path(run.dir)}`. Questions: {summary['questions']}. "
             f"Errors logged: {summary['errors']}. Metric definitions: docs/research/METRICS.md.", ""]
    for name, (caption, header, rows) in produced.items():
        lines += [f"## {name.replace('_', ' ').title()}", "", f"*{caption}*", "", _markdown(header, rows), ""]
    if summary["comparisons"]:
        lines += ["## StructRAG vs each system (paired)", "",
                  "*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*", ""]
        header = ["System", "Metric", "n", "Diff", "95% CI", "p"]
        rows = []
        for name, comparison in summary["comparisons"].items():
            for metric, c in comparison.items():
                ci = "–" if c["ci_low"] is None else f"[{c['ci_low']:.3f}, {c['ci_high']:.3f}]"
                rows.append([name, metric, c["n"], _f(c["mean_diff"]), ci, _f(c["p_value"])])
        lines += [_markdown(header, rows), ""]
    for name, caption in made.items():
        lines += [f"![{name}](figures/{name}.png)", "", f"*{caption} Run {summary['run_id']}.*", ""]
    (folder / "results.md").write_text("\n".join(lines), encoding="utf-8")
    append_journal(run, summary)
    return summary


def append_journal(run, summary):
    path = config.PROJECT_ROOT / "docs" / "research" / "EXPERIMENT_LOG.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("# Experiment log\n\nOne entry per report generation (appended automatically by "
                        "`backend.experiments.report`). Add observations under *Notes*.\n", encoding="utf-8")
    systems = summary["systems"]
    rows = []
    for name, e in systems.items():
        if e["group"] in ("baseline", "structrag"):
            rows.append([name, _f(_v(e, "retrieval", "recall@5")), _f(_v(e, "retrieval", "ndcg@5")),
                         _f(_v(e, "context", "context_recall")), _f(_v(e, "context", "context_tokens"), 0),
                         _f(_v(e, "answers", "accuracy"))])
    manifest_path = run.dir / "manifest.json"
    command = json.loads(manifest_path.read_text(encoding="utf-8")).get("command") if manifest_path.exists() else ""
    entry = [f"\n## {summary['generated_at']} — `{summary['run_id']}`", "",
             f"- Command: `{command}`", f"- Dataset: `{run.dataset_path}` ({summary['questions']} questions)",
             f"- Systems: {', '.join(systems)}", f"- Output: `{datasets.portable_path(run.dir / 'report')}`",
             f"- Errors: {summary['errors']}", "",
             _markdown(["System", "Recall@5", "nDCG@5", "Ctx recall", "Ctx tokens", "Accuracy"], rows), "",
             "**Notes:** _(add observations here)_", ""]
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(entry))
