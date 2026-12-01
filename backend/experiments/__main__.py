"""Experiment command line.

  python -m backend.experiments --env .env.benchmark prepare-mmlongbench
  python -m backend.experiments --env .env.benchmark ingest   --dataset benchmarks/mmlongbench_subset.json
  python -m backend.experiments --env .env.benchmark run      --dataset benchmarks/mmlongbench_subset.json \
        --name mmlb_main --stages retrieval,answers,judge
  python -m backend.experiments --env .env.benchmark report   --dataset ... --name mmlb_main
  python -m backend.experiments systems                       # list baselines and ablations
  python -m backend.experiments --bench optimize-prompts --dataset benchmarks/mmlongbench_dev6.json \\
        --name prompt_opt_1                                    # prompt selection (see prompt_opt.py; dev split only)
  python -m backend.experiments --env .env.benchmark evaluate-claims --dataset ... --name mmlb_main

--env loads an environment file BEFORE any backend module is imported, so a
benchmark can use its own database and FAISS index (see .env.benchmark.example).
Every stage is resumable: re-running the same command continues where it stopped.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m backend.experiments", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", help="environment file loaded before backend modules (overrides .env)")
    parser.add_argument("--bench", action="store_true",
                        help="use the separate benchmark database and index with the model settings of .env")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch-documents", help="download only the PDFs a dataset uses (the dataset is not changed)")
    fetch.add_argument("--dataset", required=True)

    prep = sub.add_parser("prepare-mmlongbench", help="download MMLongBench-Doc and select the subset")
    prep.add_argument("--out", default="benchmarks/mmlongbench_subset.json")
    prep.add_argument("--folder", default="benchmarks/mmlongbench")
    prep.add_argument("--docs", type=int, default=11)
    prep.add_argument("--per-doc", type=int, default=10)
    prep.add_argument("--max-pages", type=int, default=30)
    prep.add_argument("--seed", type=int, default=7)
    prep.add_argument("--exclude-from", nargs="*", default=[],
                      help="subset JSON file(s) whose documents must be excluded (disjoint splits)")

    ingest = sub.add_parser("ingest", help="ingest every document of a dataset (resumable)")
    ingest.add_argument("--dataset", required=True)
    ingest.add_argument("--ocr-mode", default="Auto Detect")

    run = sub.add_parser("run", help="run experiment stages")
    run.add_argument("--dataset", required=True)
    run.add_argument("--name", required=True, help="run name (folder under data/experiments/)")
    run.add_argument("--stages", default="retrieval", help="comma list of retrieval,answers,judge")
    run.add_argument("--systems", default="all", help="comma list of system names, 'all', or 'none'")
    run.add_argument("--variant", action="append", default=[],
                     help='ad-hoc StructRAG variant NAME=JSON_SETTINGS (repeatable), e.g. v2={"relevance_mode":"gate"}')
    run.add_argument("--answer-systems", default=None, help="systems for the answers stage")
    run.add_argument("--judge-systems", default="StructRAG,B3_hybrid")
    run.add_argument("--judge-sample", type=int, default=40)
    run.add_argument("--limit", type=int, help="first N questions only (smoke tests)")
    run.add_argument("--doc-limit", type=int, help="questions of the first N documents only")
    run.add_argument("--no-report", action="store_true")
    run.add_argument("--reuse-retrieval-from", help="run name whose retrieval records are reused (same frozen evidence)")
    run.add_argument("--reuse-answers-from", help="run name whose answer records are reused for the given systems")
    run.add_argument("--reuse-answers-systems", default="", help="comma list of systems whose answers are reused")

    rep = sub.add_parser("report", help="(re)generate the report of a run")
    rep.add_argument("--dataset", required=True)
    rep.add_argument("--name", required=True)
    rep.add_argument("--systems", default="all")
    rep.add_argument("--variant", action="append", default=[])

    res = sub.add_parser("rescore", help="re-score stored answers from raw LLM outputs (after a parser/scorer fix)")
    res.add_argument("--dataset", required=True)
    res.add_argument("--name", required=True)
    res.add_argument("--reason", required=True, help="why the re-score is needed (logged)")
    res.add_argument("--systems", default="all")

    rec = sub.add_parser("recompute-context", help="recompute context metrics from stored evidence (metric fix)")
    rec.add_argument("--dataset", required=True)
    rec.add_argument("--name", required=True)
    rec.add_argument("--reason", required=True)
    rec.add_argument("--systems", default="none")
    rec.add_argument("--variant", action="append", default=[])

    cal = sub.add_parser("calibrate", help="calibrate evidence-selection thresholds on a development split")
    cal.add_argument("--dataset", required=True, help="development split (disjoint from the test subset)")
    cal.add_argument("--name", default="calibration")
    cal.add_argument("--gate", action="store_true", help="calibrate the v2 query-level gate instead of the v1 floor")
    cal.add_argument("--base", default="{}", help="JSON settings the gate is calibrated on top of")

    opt = sub.add_parser("optimize-prompts", help="score candidate prompts on a development split and select the best")
    opt.add_argument("--dataset", required=True, help="development split (never the test split)")
    opt.add_argument("--name", required=True, help="run folder; use a new name when the model or settings change")
    opt.add_argument("--candidates", default=None, help="comma list of prompt ids (default: v2, v3 and the typed prompts)")
    opt.add_argument("--limit", type=int, help="first N questions only (smoke test; never changes the live selection)")
    opt.add_argument("--max-answers", type=int, help="stop after this many new answers (resume with the same command)")
    opt.add_argument("--select-only", action="store_true", help="only apply the rule to the stored answers")
    opt.add_argument("--dry-run", action="store_true", help="do not write data/prompts/selection.json")

    clm = sub.add_parser("evaluate-claims", help="claim-level (deterministic) evaluation of stored answers")
    clm.add_argument("--dataset", required=True)
    clm.add_argument("--name", required=True, help="run with retrieval and answers records")
    clm.add_argument("--systems", default="StructRAG,B3_hybrid")
    clm.add_argument("--limit", type=int)

    sub.add_parser("systems", help="list systems")

    args = parser.parse_args(argv)
    if args.env and args.bench:
        parser.error("use either --env or --bench")
    _stay_awake()
    if args.bench and args.command != "fetch-documents":
        from backend.experiments import benchenv

        benchenv.activate()
    if args.env:
        from dotenv import load_dotenv

        if not load_dotenv(args.env, override=True):
            parser.error(f"could not read {args.env}")
    command_line = " ".join(["python -m backend.experiments"] + (argv if argv is not None else sys.argv[1:]))
    return COMMANDS[args.command](args, command_line)


def _stay_awake():
    """Ask Windows not to idle-sleep while this experiment process runs (like a
    media player does; no setting is changed and the request ends with the
    process). Sleep interrupted an overnight run: the Ollama connection broke."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except Exception:
        pass


def cmd_prepare(args, _command):
    from backend.experiments.mmlongbench import prepare

    exclude = []
    for path in args.exclude_from:
        with open(path, encoding="utf-8") as handle:
            exclude += [d["doc_id"] for d in json.load(handle)["documents"]]
    prepare(args.folder, args.out, docs=args.docs, per_doc=args.per_doc, max_pages=args.max_pages, seed=args.seed,
            exclude=exclude)
    return 0


def cmd_ingest(args, _command):
    from backend.experiments import datasets, provenance
    from backend.ingestion import ingest_document

    items = datasets.load(args.dataset)
    files = sorted({f for item in items for f in item["doc_files"]})
    report_path = Path(args.dataset).with_suffix(".ingestion_report.json")
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {"documents": {}}
    for index, path in enumerate(files, start=1):
        name = os.path.basename(path)
        if report["documents"].get(name, {}).get("status") in ("ingested", "duplicate"):
            print(f"[ingest] {index}/{len(files)} {name}: already done", flush=True)
            continue
        start = time.time()
        print(f"[ingest] {index}/{len(files)} {name}: parsing...", flush=True)
        try:
            result = ingest_document(path, ocr_mode=args.ocr_mode)
        except Exception as error:
            result = {"status": "failed", "error": f"{type(error).__name__}: {error}"}
        result["wall_seconds"] = round(time.time() - start, 1)
        if result.get("page_count"):
            result["seconds_per_page"] = round(result["wall_seconds"] / result["page_count"], 2)
        report["documents"][name] = result
        provenance.write_json(report_path, report)
        print(f"[ingest] {index}/{len(files)} {name}: {result['status']} in {result['wall_seconds']}s "
              f"{result.get('element_counts', '')} {result.get('error') or ''}", flush=True)
        if result.get("failed_pages"):
            print(f"[ingest] WARNING {name}: pages not read: {result['failed_pages']}", flush=True)
    done = [r for r in report["documents"].values() if r.get("status") == "ingested"]
    report["totals"] = {
        "documents": len(report["documents"]), "ingested": len(done),
        "pages": sum(r.get("page_count", 0) for r in done),
        "seconds": round(sum(r.get("wall_seconds", 0) for r in done), 1),
    }
    if report["totals"]["pages"]:
        report["totals"]["seconds_per_page"] = round(report["totals"]["seconds"] / report["totals"]["pages"], 2)
    provenance.write_json(report_path, report)
    print(f"[ingest] report: {report_path} {report['totals']}", flush=True)
    return 0


def _run(args, command):
    from backend import config
    from backend.experiments import systems as registry
    from backend.experiments.runner import Run

    if args.systems == "none":
        chosen = []
    else:
        chosen = registry.get(None if args.systems == "all" else [s.strip() for s in args.systems.split(",")])
    chosen += [registry.adhoc(spec) for spec in getattr(args, "variant", [])]
    run_dir = config.DATA_DIR / "experiments" / args.name
    return Run(run_dir, args.dataset, chosen, command=command,
               limit=getattr(args, "limit", None), doc_limit=getattr(args, "doc_limit", None))


def cmd_run(args, command):
    from backend.experiments.report import write_report

    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    run = _run(args, command)
    run.write_manifest(stages)
    print(f"Run {run.dir} — {len(run.items)} questions, {len(run.systems)} systems, stages {stages}", flush=True)
    if args.reuse_retrieval_from:
        from backend import config

        source = config.DATA_DIR / "experiments" / args.reuse_retrieval_from
        run.reuse_retrieval(source, [s.name for s in run.systems])
    if args.reuse_answers_from and args.reuse_answers_systems:
        from backend import config

        run.reuse_answers(config.DATA_DIR / "experiments" / args.reuse_answers_from,
                          [s.strip() for s in args.reuse_answers_systems.split(",") if s.strip()])
    if "retrieval" in stages:
        run.run_retrieval()
    if "answers" in stages:
        names = [s.strip() for s in args.answer_systems.split(",")] if args.answer_systems else None
        run.run_answers(names)
    if "judge" in stages:
        run.run_judge([s.strip() for s in args.judge_systems.split(",")], sample=args.judge_sample)
    run.write_manifest(stages)
    if not args.no_report:
        summary = write_report(run)
        print(f"Report: {run.dir / 'report' / 'results.md'} (errors logged: {summary['errors']})", flush=True)
    return 0


def cmd_report(args, command):
    from backend.experiments.report import write_report

    run = _run(args, command)
    write_report(run)
    print(f"Report: {run.dir / 'report' / 'results.md'}")
    return 0


def cmd_rescore(args, command):
    from backend.experiments.report import write_report

    run = _run(args, command)
    run.rescore(args.reason)
    write_report(run)
    print(f"Report: {run.dir / 'report' / 'results.md'}")
    return 0


def cmd_recompute_context(args, command):
    run = _run(args, command)
    run.recompute_context(args.reason)
    return 0


def cmd_calibrate(args, _command):
    from backend import config
    from backend.experiments.calibrate import calibrate, calibrate_gate

    if args.gate:
        calibrate_gate(Path(args.dataset), config.DATA_DIR / "experiments" / args.name, json.loads(args.base))
    else:
        calibrate(Path(args.dataset), config.DATA_DIR / "experiments" / args.name)
    return 0


def cmd_systems(_args, _command):
    from backend.experiments.systems import ANSWER_SYSTEMS, SYSTEMS

    for s in SYSTEMS:
        marker = "*" if s.name in ANSWER_SYSTEMS else " "
        print(f"{marker} {s.name:<24} {s.group:<9} {s.description}")
    print("\n* = included in the default answers stage")
    return 0


def cmd_fetch_documents(args, _command):
    from backend.experiments.mmlongbench import fetch_documents

    return 0 if fetch_documents(args.dataset) else 1


def cmd_optimize_prompts(args, command):
    from backend import config
    from backend.experiments.prompt_opt import DEFAULT_CANDIDATES, PromptOptimizer

    if Path(args.dataset).stem == "mmlongbench_subset":
        print("This is the test split. Prompts must be chosen on the development split "
              "(benchmarks/mmlongbench_dev6.json).", flush=True)
        return 2
    candidates = ([c.strip() for c in args.candidates.split(",") if c.strip()] if args.candidates
                  else DEFAULT_CANDIDATES)
    optimizer = PromptOptimizer(config.DATA_DIR / "experiments" / args.name, args.dataset, candidates,
                                limit=args.limit)
    try:
        left = 0 if args.select_only else optimizer.run(args.max_answers)
        if left:
            print(f"{left} answers left. Run the same command again to continue; no prompt was selected.", flush=True)
            return 3
        selection = optimizer.select(write=not args.dry_run, run_name=args.name)
    except RuntimeError as error:
        print(f"Stopped: {error}", flush=True)
        return 1
    print(f"Result: {selection['reason']}", flush=True)
    print(f"General prompt: {selection['general']}; by type: {selection['by_type']}", flush=True)
    print(f"Report: {optimizer.dir / 'report.md'}", flush=True)
    return 0


def cmd_evaluate_claims(args, command):
    from backend import config
    from backend.experiments.claims import evaluate_run

    summary = evaluate_run(config.DATA_DIR / "experiments" / args.name, args.dataset,
                           [s.strip() for s in args.systems.split(",") if s.strip()], limit=args.limit)
    print(json.dumps(summary, indent=2), flush=True)
    return 0


COMMANDS = {"fetch-documents": cmd_fetch_documents, "optimize-prompts": cmd_optimize_prompts, "evaluate-claims": cmd_evaluate_claims,
            "prepare-mmlongbench": cmd_prepare, "ingest": cmd_ingest, "run": cmd_run, "report": cmd_report,
            "calibrate": cmd_calibrate, "rescore": cmd_rescore, "recompute-context": cmd_recompute_context,
            "systems": cmd_systems}

if __name__ == "__main__":
    sys.exit(main())
