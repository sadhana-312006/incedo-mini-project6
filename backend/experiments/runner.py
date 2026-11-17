"""Resumable experiment runner.

A run directory holds everything a run produced:
  manifest.json          provenance (settings, models, versions, hardware, code hashes)
  run.log                timestamped log of every question/stage, warnings, tracebacks
  retrieval.jsonl        one record per (system, question): ranking + context metrics, evidence, timings
  answers.jsonl          one record per (system, question): prediction, score, citations, timings
  judge.jsonl            LLM-as-judge verdicts for a seeded sample
  traces/<system>.jsonl  full pipeline trace per (stage, question): every channel, score,
                         promotion, expansion and evidence-selection decision; prompt and raw output
  errors.jsonl           failures (not marked done, retried on the next invocation)

Records are appended and flushed immediately, so an interrupted run resumes
where it stopped.
"""

import json
import logging
import random
import re
import time
import traceback
from dataclasses import asdict

from backend import config
from backend.experiments import datasets, metrics, provenance
from backend.experiments.systems import ANSWER_SYSTEMS

logger = config.get_logger("structrag.experiments")

STAGES = ("retrieval", "answers", "judge")


class Run:
    def __init__(self, run_dir, dataset_path, systems, command="", limit=None, doc_limit=None):
        self.dir = run_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "traces").mkdir(exist_ok=True)
        self.dataset_path = dataset_path
        items = datasets.load(dataset_path)
        if doc_limit:
            docs = []
            for item in items:
                key = tuple(item["doc_files"])
                if key not in docs:
                    docs.append(key)
            keep = set(docs[:doc_limit])
            items = [i for i in items if tuple(i["doc_files"]) in keep]
        self.items = items[:limit] if limit else items
        self.systems = systems
        self.command = command
        self._flat = None
        self._variants = {}
        self._attach_log_file()

    # --- files -----------------------------------------------------------------
    def _attach_log_file(self):
        root = logging.getLogger("structrag")
        path = str(self.dir / "run.log")
        if not any(getattr(h, "baseFilename", None) == path for h in root.handlers):
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
            handler.setLevel(logging.INFO)
            root.addHandler(handler)
            if root.level > logging.INFO:
                root.setLevel(logging.INFO)
                for h in root.handlers:
                    if not getattr(h, "baseFilename", None):
                        h.setLevel(logging.WARNING)  # keep the console quiet; the file gets INFO

    def _path(self, stage):
        return self.dir / f"{stage}.jsonl"

    def records(self, stage):
        path = self._path(stage)
        if not path.exists():
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def _done(self, stage):
        return {(r["system"], r["id"]) for r in self.records(stage) if r.get("status") == "ok"}

    def _append(self, name, record):
        with open(self.dir / name, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
            handle.flush()

    def _trace(self, system, record):
        self._append(f"traces/{system}.jsonl", record)

    def write_manifest(self, stages):
        path = self.dir / "manifest.json"
        previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        manifest = provenance.build_manifest(self.dir.name, self.command, self.dataset_path, self.systems, stages)
        manifest["invocations"] = previous.get("invocations", []) + [
            {"at": manifest["created_at"], "command": self.command, "stages": stages}]
        manifest["created_at"] = previous.get("created_at", manifest["created_at"])
        # Keep systems from earlier invocations of the same run (e.g. a re-run of a subset).
        current = {s["name"] for s in manifest["systems"]}
        manifest["systems"] = [s for s in previous.get("systems", []) if s["name"] not in current] + manifest["systems"]
        manifest["questions"] = len(self.items)
        manifest["documents"] = sorted({datasets.portable_path(f) for i in self.items for f in i["doc_files"]})
        provenance.write_json(path, manifest)

    # --- retrieval ------------------------------------------------------------------
    def flat_index(self):
        if self._flat is None:
            from backend.experiments.flat import FlatIndex

            files = sorted({f for item in self.items for f in item["doc_files"]})
            self._flat = FlatIndex(files)
            logger.info("Flat baseline index: %d chunks from %d documents (%.1fs)",
                        len(self._flat.chunks), len(files), self._flat.build_seconds)
        return self._flat

    def _retrieve(self, system, item):
        if system.kind == "flat":
            evidence, ranking, trace, timings = self.flat_index().retrieve(
                item["question"], system.flat_mode, files=item["doc_files"], top_k=system.top_k)
            return evidence, ranking, trace, timings, False
        from backend.retrieval import retrieve

        with self.variant(system.index_variant):
            result = retrieve(item["question"], source_files=item["doc_files"] or None, settings=system.settings())
        trace = result["diagnostics"]["trace"]
        return (result["evidence"], trace.get("ranking", []), trace, result["diagnostics"]["timings"],
                result["insufficient_evidence"])

    def variant(self, name):
        from contextlib import nullcontext

        if not name:
            return nullcontext()
        from backend.experiments.variants import variant_context

        return variant_context(name, self.dir / "variants")

    def run_retrieval(self):
        from backend.llm import format_evidence

        done = self._done("retrieval")
        total = len(self.items) * len(self.systems)
        count = 0
        for system in self.systems:
            for item in self.items:
                count += 1
                if (system.name, item["id"]) in done:
                    continue
                start = time.time()
                try:
                    evidence, ranking, trace, timings, insufficient = self._retrieve(system, item)
                    gold = datasets.gold_keys(item)
                    ranked_pages = [datasets.page_key(r["file"], r["page"]) for r in ranking]
                    context_pages = [datasets.page_key(e["chunk"].filename, e["chunk"].page_number) for e in evidence]
                    context_text = format_evidence(evidence) if evidence else ""
                    context_tokens = metrics.count_tokens(context_text) if evidence else 0
                    values = metrics.retrieval_metrics_at(ranked_pages, gold)
                    values.update(metrics.context_metrics(context_pages, gold, context_tokens))
                    values["context_answer_hit"] = metrics.context_answer_hit(
                        context_text, item.get("answer"), item.get("answer_format"))
                    record = {
                        "stage": "retrieval", "status": "ok", "system": system.name, "id": item["id"],
                        "category": item.get("category"), "cross_page": item.get("cross_page"),
                        "answerable": item.get("answer") != metrics.NOT_ANSWERABLE,
                        "gold_pages": item["gold_pages"], "ranked_pages": ranked_pages[:20],
                        "context_pages": context_pages, "insufficient": insufficient,
                        "evidence_types": [e["chunk"].chunk_type for e in evidence],
                        "metrics": values, "timings": timings, "seconds": round(time.time() - start, 3),
                        "evidence": [serialize_evidence(e) for e in evidence],
                    }
                    self._append("retrieval.jsonl", record)
                    self._trace(system.name, {"stage": "retrieval", "id": item["id"], "question": item["question"],
                                              "gold_pages": item["gold_pages"], "trace": trace, "metrics": values,
                                              "timings": timings})
                    self._progress("retrieval", system.name, count, total, item["id"],
                                   f"R@5={_fmt(values.get('recall@5'))} ctxR={_fmt(values.get('context_recall'))} "
                                   f"tok={context_tokens} ({record['seconds']:.1f}s)")
                except Exception as error:
                    self._error("retrieval", system.name, item, error)

    def reuse_retrieval(self, source_dir, system_names):
        """Copy another run's retrieval records and traces for the given systems,
        so a new answers stage (e.g. with a different generator) uses exactly
        the same frozen evidence. Already-present systems are left untouched."""
        import shutil

        done = {r["system"] for r in self.records("retrieval")}
        copied = 0
        with open(self._path("retrieval"), "a", encoding="utf-8") as out:
            for line in open(source_dir / "retrieval.jsonl", encoding="utf-8"):
                record = json.loads(line)
                if record.get("status") == "ok" and record["system"] in system_names and record["system"] not in done:
                    out.write(line if line.endswith("\n") else line + "\n")
                    copied += 1
        for name in system_names:
            source_trace = source_dir / "traces" / f"{name}.jsonl"
            target_trace = self.dir / "traces" / f"{name}.jsonl"
            if name not in done and source_trace.exists():
                with open(target_trace, "a", encoding="utf-8") as out:
                    for line in open(source_trace, encoding="utf-8"):
                        if json.loads(line).get("stage") == "retrieval":
                            out.write(line)
        note = f"Reused {copied} retrieval records from {source_dir} for {', '.join(system_names)}"
        logger.info(note)
        with open(self.dir / "run.log", "a", encoding="utf-8") as handle:
            handle.write(note + "\n")
        print(note, flush=True)
        return copied

    def reuse_answers(self, source_dir, system_names):
        """Copy another run's answer records (and their trace lines) for the given
        systems, so a later run compares new systems against exactly the answers
        already generated, without new model calls. Already-present systems are
        left untouched."""
        done = {r["system"] for r in self.records("answers")}
        copied = 0
        source = source_dir / "answers.jsonl"
        if source.exists():
            with open(self._path("answers"), "a", encoding="utf-8") as out:
                for line in open(source, encoding="utf-8"):
                    record = json.loads(line)
                    if record.get("status") == "ok" and record["system"] in system_names and record["system"] not in done:
                        out.write(line if line.endswith("\n") else line + "\n")
                        copied += 1
        for name in system_names:
            source_trace = source_dir / "traces" / f"{name}.jsonl"
            if name not in done and source_trace.exists():
                with open(self.dir / "traces" / f"{name}.jsonl", "a", encoding="utf-8") as out:
                    for line in open(source_trace, encoding="utf-8"):
                        if json.loads(line).get("stage") == "answers":
                            out.write(line)
        note = f"Reused {copied} answer records from {source_dir} for {', '.join(system_names)}"
        logger.info(note)
        with open(self.dir / "run.log", "a", encoding="utf-8") as handle:
            handle.write(note + "\n")
        print(note, flush=True)
        return copied

    # --- answers ------------------------------------------------------------------------
    def run_answers(self, system_names=None):
        from backend.llm import generate_grounded_answer

        names = system_names or [s.name for s in self.systems if s.name in ANSWER_SYSTEMS]
        retrieval = {(r["system"], r["id"]): r for r in self.records("retrieval") if r.get("status") == "ok"}
        done = self._done("answers")
        todo = [(n, i) for n in names for i in self.items]
        for count, (name, item) in enumerate(todo, start=1):
            if (name, item["id"]) in done:
                continue
            source = retrieval.get((name, item["id"]))
            if source is None:
                logger.warning("No retrieval record for %s/%s; run the retrieval stage first", name, item["id"])
                continue
            start = time.time()
            try:
                evidence = [deserialize_evidence(e) for e in source["evidence"]]
                if config.GENERATION_SUPPORTS_IMAGES:
                    attach_image_paths(evidence)
                system = next((s for s in self.systems if s.name == name), None)
                # Baselines use the configured prompt (PROMPT_VERSION) so that, once a
                # prompt is chosen, every system is compared with the same prompt.
                # PROMPT_OVERRIDE (post-hoc generation runs) applies one prompt to all systems.
                prompt_version = config.PROMPT_OVERRIDE or (
                    system.settings().prompt_version if system and system.kind == "structrag"
                    else config.PROMPT_VERSION)
                generation = generate_grounded_answer(item["question"], evidence, prompt_version)
                if generation.get("error"):
                    raise RuntimeError(f"LLM error: {generation['error']}")
                fmt = item.get("answer_format")
                pred = (metrics.NOT_ANSWERABLE if generation["insufficient_evidence"]
                        else metrics.extract_prediction(generation.get("short_answer"), fmt))
                gold = item.get("answer")
                score = metrics.eval_score(gold, pred, fmt) if gold is not None and fmt else None
                cited = [c for c in generation["citations"] if c.get("cited")]
                cited_pages = [datasets.page_key(c["filename"], c["page_number"]) for c in cited]
                record = {
                    "stage": "answers", "status": "ok", "system": name, "id": item["id"],
                    "category": item.get("category"), "cross_page": item.get("cross_page"),
                    "answer": gold, "answer_format": fmt, "pred": pred, "score": score,
                    "short_answer": generation.get("short_answer"), "full_answer": generation["answer"],
                    "insufficient": generation["insufficient_evidence"],
                    "cited_markers": [c["marker"] for c in cited],
                    "citation_precision": metrics.citation_precision(cited_pages, datasets.gold_keys(item)),
                    "prompt_tokens": metrics.count_tokens(generation.get("context", "")),
                    "generation_seconds": generation["timings"]["generation"],
                    "seconds": round(time.time() - start, 3),
                }
                self._append("answers.jsonl", record)
                self._trace(name, {"stage": "answers", "id": item["id"], "question": item["question"],
                                   "prompt": generation.get("prompt"), "raw_output": generation.get("raw_output"),
                                   "short_answer": generation.get("short_answer"), "extracted_prediction": pred,
                                   "gold_answer": gold, "answer_format": fmt, "score": score,
                                   "citations": generation["citations"]})
                self._progress("answers", name, count, len(todo), item["id"],
                               f"pred={pred!r:.40} gold={gold!r:.40} score={_fmt(score)} ({record['seconds']:.1f}s)")
            except Exception as error:
                self._error("answers", name, item, error)

    def recompute_context(self, reason):
        """Recompute `context_answer_hit` for every retrieval record from the
        evidence stored in it (after a metric correction). The previous file is
        archived in superseded/ and the reason is logged."""
        from datetime import datetime

        from backend.llm import format_evidence

        items = {i["id"]: i for i in self.items}
        old = self.records("retrieval")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        (self.dir / "superseded").mkdir(exist_ok=True)
        with open(self.dir / "superseded" / f"retrieval_before_recompute_{stamp}.jsonl", "w", encoding="utf-8") as h:
            h.writelines(json.dumps(r) + "\n" for r in old)
        changed, updated = 0, []
        for record in old:
            item = items.get(record.get("id"))
            if record.get("status") == "ok" and item is not None:
                evidence = [deserialize_evidence(e) for e in record.get("evidence", [])]
                text = format_evidence(evidence) if evidence else ""
                value = metrics.context_answer_hit(text, item.get("answer"), item.get("answer_format"))
                if value != record["metrics"].get("context_answer_hit"):
                    changed += 1
                record = dict(record, metrics=dict(record["metrics"], context_answer_hit=value))
            updated.append(record)
        with open(self._path("retrieval"), "w", encoding="utf-8") as h:
            h.writelines(json.dumps(r, default=str) + "\n" for r in updated)
        note = (f"{datetime.now().isoformat(timespec='seconds')} RECOMPUTE context_answer_hit: {changed} of "
                f"{len(old)} records changed. Reason: {reason}")
        with open(self.dir / "run.log", "a", encoding="utf-8") as h:
            h.write(note + "\n")
        print(note, flush=True)
        return changed

    def rescore(self, reason):
        """Recompute predictions and scores of every answer record from the raw
        LLM outputs stored in the traces, with the current parser/scorer.
        Previous records are archived in superseded/; the reason is logged."""
        from datetime import datetime

        from backend.llm import INSUFFICIENT_MARKER, is_insufficient, split_final_answer

        raw = {}
        for system in {r["system"] for r in self.records("answers")}:
            path = self.dir / "traces" / f"{system}.jsonl"
            if path.exists():
                for line in open(path, encoding="utf-8"):
                    record = json.loads(line)
                    if record.get("stage") == "answers":
                        raw[(system, record["id"])] = record
        old = self.records("answers")
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        (self.dir / "superseded").mkdir(exist_ok=True)
        with open(self.dir / "superseded" / f"answers_before_rescore_{stamp}.jsonl", "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(r) + "\n" for r in old)
        changed, updated = 0, []
        for record in old:
            trace = raw.get((record["system"], record["id"]))
            if record.get("status") == "ok" and trace and trace.get("raw_output") is not None:
                text = trace["raw_output"].strip()
                if is_insufficient(text):
                    short, pred = "Not answerable", metrics.NOT_ANSWERABLE
                else:
                    body, short = split_final_answer(text.replace(INSUFFICIENT_MARKER, "").strip())
                    if short is None:
                        short = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", "", re.split(r"(?<=[.!?])\s", body, maxsplit=1)[0]).strip()
                    pred = metrics.extract_prediction(short, record.get("answer_format"))
                score = (metrics.eval_score(record["answer"], pred, record["answer_format"])
                         if record.get("answer") is not None and record.get("answer_format") else None)
                if pred != record.get("pred") or score != record.get("score"):
                    changed += 1
                record = dict(record, pred=pred, score=score, short_answer=short)
            updated.append(record)
        with open(self._path("answers"), "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(r, default=str) + "\n" for r in updated)
        note = f"{datetime.now().isoformat(timespec='seconds')} RESCORE: {changed} of {len(old)} answer records changed. Reason: {reason}"
        logger.info(note)
        with open(self.dir / "run.log", "a", encoding="utf-8") as handle:
            handle.write(note + "\n")
        print(note, flush=True)
        return changed

    # --- judge ------------------------------------------------------------------------
    def run_judge(self, system_names=None, sample=40, seed=13):
        from backend.evaluator import evaluate_rag
        from backend.llm import format_evidence

        names = system_names or ["StructRAG", "B3_hybrid"]
        answers = {(r["system"], r["id"]): r for r in self.records("answers") if r.get("status") == "ok"}
        retrieval = {(r["system"], r["id"]): r for r in self.records("retrieval") if r.get("status") == "ok"}
        ids = [i["id"] for i in self.items if all((n, i["id"]) in answers for n in names)]
        chosen = sorted(random.Random(seed).sample(ids, min(sample, len(ids))))
        done = self._done("judge")
        todo = [(n, i) for n in names for i in chosen]
        by_id = {i["id"]: i for i in self.items}
        for count, (name, qid) in enumerate(todo, start=1):
            if (name, qid) in done:
                continue
            start = time.time()
            try:
                evidence = [deserialize_evidence(e) for e in retrieval[(name, qid)]["evidence"]]
                context = format_evidence(evidence)
                verdict = evaluate_rag(by_id[qid]["question"], context, answers[(name, qid)]["full_answer"])
                if "error" in verdict:
                    raise RuntimeError(f"judge error: {verdict}")
                scores = {k: (verdict.get(k) or {}).get("score") for k in
                          ("context_relevance", "faithfulness", "answer_relevance", "answer_completeness",
                           "citation_correctness")}
                record = {"stage": "judge", "status": "ok", "system": name, "id": qid, "scores": scores,
                          "unsupported_claims": verdict.get("unsupported_claims", []),
                          "seconds": round(time.time() - start, 3)}
                self._append("judge.jsonl", record)
                self._trace(name, {"stage": "judge", "id": qid, "verdict": verdict})
                self._progress("judge", name, count, len(todo), qid, f"{scores} ({record['seconds']:.1f}s)")
            except Exception as error:
                self._error("judge", name, by_id[qid], error)

    # --- logging helpers -----------------------------------------------------------------
    def _progress(self, stage, system, count, total, qid, message):
        line = f"[{stage}] {count}/{total} {system} {qid}: {message}"
        print(line, flush=True)
        logger.info(line)

    def _error(self, stage, system, item, error):
        record = {"stage": stage, "system": system, "id": item["id"], "error": f"{type(error).__name__}: {error}",
                  "traceback": traceback.format_exc()}
        self._append("errors.jsonl", record)
        logger.error("[%s] %s %s failed: %s\n%s", stage, system, item["id"], error, record["traceback"])
        print(f"[{stage}] {system} {item['id']}: ERROR {error} (logged; will retry on resume)", flush=True)


def _fmt(value):
    return "n/a" if value is None else f"{value:.2f}"


def serialize_evidence(item):
    return {
        "number": item["number"], "retrieved_content": item["retrieved_content"],
        "chunk": asdict(item["chunk"]), "citation": item["citation"],
        "score": item.get("score"), "rerank_score": item.get("rerank_score"),
        "retrieval_sources": item.get("retrieval_sources"), "relation": item.get("relation"),
        "expanded_from": item.get("expanded_from"), "matched_rows": item.get("matched_rows", []),
        "image_paths": item.get("image_paths", []),
    }


def attach_image_paths(evidence):
    """Image files of the figures in each evidence item (the anchor and the
    members of its structural block), looked up for records written before
    retrieval stored them. Used when the answer model is sent images."""
    from backend import models as m

    missing = [e for e in evidence if "image_paths" not in e]
    if not missing:
        return evidence
    ids = {e["chunk"].chunk_id for e in missing}
    for e in missing:
        ids.update(e.get("citation", {}).get("block_members") or [])
    session = m.SessionLocal()
    try:
        rows = session.query(m.Chunk.chunk_id, m.Chunk.image_path).filter(
            m.Chunk.chunk_id.in_(ids), m.Chunk.chunk_type == m.IMAGE, m.Chunk.image_path.isnot(None)).all()
    finally:
        session.close()
    path_of = dict(rows)
    for e in missing:
        members = [e["chunk"].chunk_id] + list(e.get("citation", {}).get("block_members") or [])
        e["image_paths"] = list(dict.fromkeys(path_of[c] for c in members if c in path_of))
    return evidence


def deserialize_evidence(data):
    from backend.retrieval import ChunkView

    item = dict(data)
    item["chunk"] = ChunkView(**data["chunk"])
    return item
