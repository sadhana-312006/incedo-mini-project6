"""The live question-answering service used by every API endpoint.

  input guardrails -> prompt routing -> answer cache -> retrieval (cached)
  -> evidence guardrails -> grounded generation (hardened prompt, streamed)
  -> grounding check -> output guardrails -> cache store -> query log

`run()` yields NDJSON-ready events:
  {"type": "stage", "stage"}                     progress: checking | searching | writing | verifying
  {"type": "blocked", ...}                       a guardrail stopped the request
  {"type": "retrieval", "evidence", "pipeline", "trace", "prompt", "cache"}
  {"type": "prompt", "sent_prompt"}              the exact prompt, before the model answers (SHOW_SENT_PROMPT)
  {"type": "token", "text"}                      streamed answer text
  {"type": "answer", "answer", "citations", ...} the final answer, before the grounding check
  {"type": "done", "answer", "short_answer", "citations", "insufficient_evidence",
   "grounding", "guard", "prompt", "cache", "timings", "request_id", "error"}
  {"type": "error", "message"}
`answer()` runs the same pipeline and returns the final result as one dict.

The benchmark (backend/experiments) does not use this module: it calls
retrieval and generation directly, so published results are unaffected.
"""

import os
import re
import time

from backend import cache, config, guardrails, observability, prompt_view, prompts
from backend.element_types import HEADING

logger = config.get_logger("structrag.pipeline")

_METADATA_KEYS = ("title", "caption", "description", "ocr_text", "table", "headers", "bbox", "labels",
                  "section_path", "context_before", "context_after", "row_index", "table_title", "format")


def evidence_json(item):
    chunk = item["chunk"]
    metadata = chunk.metadata_json or {}
    return {
        "number": item["number"],
        "chunk": {"chunk_id": chunk.chunk_id, "document_id": chunk.document_id, "filename": chunk.filename,
                  "source_file": chunk.source_file, "page_number": chunk.page_number,
                  "chunk_type": chunk.chunk_type, "section": chunk.section_path, "image_path": chunk.image_path,
                  "metadata": {k: metadata.get(k) for k in _METADATA_KEYS if metadata.get(k) is not None}},
        "content": item["retrieved_content"],
        "score": item.get("score"), "rerank_score": item.get("rerank_score"),
        "retrieval_sources": item.get("retrieval_sources"), "relation": item.get("relation"),
        "expanded_from": item.get("expanded_from"), "matched_rows": item.get("matched_rows", []),
        "element_content": chunk.content,
        "block_members": item.get("block_members") or [],
        "region": item.get("region"),
        "citation": item.get("citation"),
        "scanner_review": bool(item.get("scanner_review")),
    }


def pipeline_summary(diagnostics):
    """Compact funnel for the UI's pipeline tab."""
    trace = diagnostics.get("trace", {})
    decisions = (trace.get("selection") or {}).get("decisions", [])
    dropped = {}
    for d in decisions:
        if d["decision"] == "dropped":
            dropped[d["reason"]] = dropped.get(d["reason"], 0) + 1
    return {
        "channels": {name: len(hits) for name, hits in (trace.get("channels") or {}).items()},
        "fused": len((trace.get("fusion") or {}).get("ranking", [])),
        "reranked": len((trace.get("rerank") or {}).get("scores", [])),
        "promoted": len(trace.get("promotions") or []),
        "expanded": len((trace.get("expansion") or {}).get("added", [])),
        "regions": len((trace.get("structural_relevance") or {}).get("regions", [])),
        "blocks": sum(1 for b in trace.get("blocks") or [] if len(b.get("members") or []) > 1),
        "gate": trace.get("gate"),
        "layout_pages": (trace.get("layout") or {}).get("pages"),
        "selected": len(trace.get("final_evidence") or []),
        "dropped_reasons": dropped,
        "timings": diagnostics.get("timings", {}),
        "warnings": diagnostics.get("warnings", []),
        "analysis": trace.get("analysis"),
    }


def _compact_citations(citations):
    return [{"marker": c.get("marker"), "filename": c.get("filename"), "page_number": c.get("page_number"),
             "chunk_type": c.get("chunk_type"), "cited": c.get("cited")} for c in citations or []]


def _compact_grounding(report):
    if not report:
        return None
    return {"checked": report["checked"], "supported": report["supported"],
            "supported_ratio": report["supported_ratio"], "method": report["method"], "counts": report["counts"],
            "sentences": [{"text": guardrails.check_output(s["text"])[0], "status": s["status"], "score": s["score"],
                           "found_in": s.get("found_in"),
                           "passage": guardrails.check_output(s.get("passage") or "")[0] or None}
                          for s in report["sentences"] if s.get("status") != "skipped"]}


def drop_weak_headings(evidence, threshold):
    """Remove bare headings the reranker judged irrelevant (below the out-of-scope
    gate): they hold no facts. Live application only; the benchmark is unchanged.
    The last remaining item is never removed. Returns (evidence, number dropped)."""
    def weak(item):
        score = item.get("rerank_score")
        return (item["chunk"].chunk_type == HEADING and len(guardrails.block_member_ids(item)) <= 1
                and score is not None and score < threshold)

    kept = [item for item in evidence if not weak(item)]
    if not kept or len(kept) == len(evidence):
        return evidence, 0
    return guardrails.renumber(kept), len(evidence) - len(kept)


SHORT_ANSWER_MAX_WORDS = 12


def tidy_short_answer(short):
    return re.sub(r"\s+([.,;:])", r"\1", short).strip() if short else short


def show_short_answer(short, answer):
    """The short answer is worth showing only if it adds something: a number, name,
    date or short phrase, not a repeat of the first sentence or of the whole answer.
    (It is always generated, because the benchmark scores it.)"""
    from backend.llm import NOT_ANSWERABLE

    short_text = guardrails.normalized(short)
    if not short_text or short_text.startswith(guardrails.normalized(NOT_ANSWERABLE)):
        return False
    if len(short.split()) > SHORT_ANSWER_MAX_WORDS:
        return False
    sentences = guardrails.split_sentences(answer)
    first = guardrails.normalized(sentences[0]["text"]) if sentences else ""
    return short_text not in (first, guardrails.normalized(answer))


def models_used():
    return {"embedding": config.EMBEDDING_MODEL, "reranker": config.RERANKER_MODEL,
            "evidence_selector": config.EVIDENCE_SELECTOR,
            "generation": config.GENERATION_MODEL,
            "generation_provider": "hosted API" if config.LLM_PROVIDER == "openai_compatible" else "Ollama (local)",
            "grounding": config.GROUNDING_MODEL or "lexical overlap (no model)",
            "injection": config.GUARD_INJECTION_MODEL or "rules only"}


def _scope_json(document_ids, source_files):
    return {"document_ids": list(document_ids or []),
            "source_files": [os.path.basename(f) for f in source_files or []]}


def run(query, document_ids=None, source_files=None, endpoint="ask", client=None, use_cache=True, internal=False):
    from backend.embeddings import encode_query
    from backend.llm import INSUFFICIENT_MESSAGE, build_messages, resolve_citations, stream_grounded_answer
    from backend.retrieval import RetrievalError, retrieve
    from backend.retrieval_settings import RetrievalSettings

    started = time.time()
    settings = RetrievalSettings.live()
    request_id = observability.new_request_id()
    query = (query or "").strip()
    verdicts = []
    record = {"request_id": request_id, "endpoint": endpoint, "client": client,
              "scope_json": _scope_json(document_ids, source_files), "model": config.GENERATION_MODEL}

    # 1. Input guardrails
    yield {"type": "stage", "stage": "checking", "request_id": request_id}
    step = time.time()
    checked = guardrails.check_input(query)
    input_guard_seconds = round(time.time() - step, 3)
    verdicts += checked["verdicts"]
    record["query"] = checked["logged_query"]
    if not checked["allowed"]:
        record.update(blocked=True, guard_json={"verdicts": verdicts},
                      total_seconds=round(time.time() - started, 3))
        observability.log_query(record)
        yield {"type": "blocked", "request_id": request_id, "message": checked["message"],
               "guard": {"verdicts": verdicts}}
        return

    # 2. Prompt routing (question text only, so it can be part of the cache key)
    route = prompts.resolve(query)
    record.update(question_type=route["question_type"], prompt_id=route["prompt_id"],
                  prompt_source=route["source"])

    # 3. Answer cache
    scope = cache.scope_key(document_ids, source_files)
    guard_key = guardrails.config_key()
    try:
        version = cache.index_version()
    except Exception:
        version = "unknown"
    version = cache.evidence_version(version, settings)
    query_vector, cached = None, None
    caching = use_cache and config.CACHE_ENABLED
    yield {"type": "stage", "stage": "searching", "request_id": request_id}
    step = time.time()
    if caching:
        try:
            if config.SEMANTIC_CACHE:
                query_vector = encode_query(query)[0]
            cached = cache.lookup(query, scope, version, route["prompt_id"], config.GENERATION_MODEL, guard_key,
                                  query_vector)
        except Exception as error:
            logger.warning("Cache lookup skipped: %s", error)
    cache_seconds = round(time.time() - step, 3)
    if cached:
        info = cached["cache"]
        done = dict(cached["done"])
        output_verdicts = done.pop("output_verdicts", [])
        verdicts += output_verdicts
        total = round(time.time() - started, 3)
        yield {"type": "retrieval", "request_id": request_id, "evidence": cached["evidence"],
               "insufficient_evidence": done.get("insufficient_evidence"), "pipeline": cached.get("pipeline"),
               "trace": None, "prompt": route, "cache": info}
        if config.SHOW_SENT_PROMPT:
            saved = cached.get("sent_prompt") or prompt_view.not_sent("not_saved")
            yield {"type": "prompt", "request_id": request_id, "sent_prompt": {**saved, "from_cache": True}}
        done.update(type="done", request_id=request_id, guard={"verdicts": verdicts}, prompt=route, cache=info,
                    timings={"input_guard": input_guard_seconds, "cache_lookup": cache_seconds, "total": total},
                    error=None, models=models_used())
        grounding = done.get("grounding") or {}
        record.update(cache=info["kind"], insufficient=bool(done.get("insufficient_evidence")),
                      guard_json={"verdicts": verdicts}, citations_json=_compact_citations(done.get("citations")),
                      evidence_ids=[e["chunk"]["chunk_id"] for e in cached["evidence"]],
                      grounding_ratio=grounding.get("supported_ratio"),
                      unsupported_count=(grounding.get("checked") or 0) - (grounding.get("supported") or 0),
                      timings_json=done["timings"], total_seconds=total, prompt_tokens=0,
                      answer_tokens=observability.approx_tokens(done.get("answer")))
        observability.log_query(record)
        yield done
        return

    # 4. Retrieval (in-memory cache of retrieval results)
    retrieval_key = cache.retrieval_key(cache.normalize_query(query), scope, version)
    result = cache.retrieval_get(retrieval_key) if caching else None
    retrieval_cached = result is not None
    if result is None:
        try:
            result = retrieve(query, source_files=source_files, document_ids=document_ids, settings=settings)
        except RetrievalError as error:
            record.update(error=str(error), guard_json={"verdicts": verdicts},
                          total_seconds=round(time.time() - started, 3))
            observability.log_query(record)
            yield {"type": "error", "request_id": request_id, "message": str(error)}
            return
        if caching:
            cache.retrieval_put(retrieval_key, result)

    # 5. Evidence guardrails (indirect prompt injection)
    evidence, weak_headings = drop_weak_headings(result["evidence"], settings.gate_threshold)
    evidence, evidence_verdicts = guardrails.filter_evidence(evidence)
    verdicts += evidence_verdicts
    pipeline = pipeline_summary(result["diagnostics"])
    pipeline["selected"] = len(evidence)
    if weak_headings:
        pipeline["dropped_reasons"]["irrelevant_heading"] = weak_headings
    evidence_payload = [evidence_json(e) for e in evidence]
    cache_info = {"kind": "miss" if caching else "off", "retrieval_cached": retrieval_cached}
    yield {"type": "retrieval", "request_id": request_id, "evidence": evidence_payload,
           "insufficient_evidence": not evidence, "pipeline": pipeline,
           "trace": result["diagnostics"].get("trace"), "prompt": route, "cache": cache_info}

    # 6. Generation with the hardened, routed prompt
    yield {"type": "stage", "stage": "writing", "request_id": request_id}
    suffix = guardrails.HARDENING_INSTRUCTION if config.GUARDRAILS_ENABLED else None
    # Built once: the model receives exactly the messages that are shown.
    prepared, sent_prompt = None, prompt_view.not_sent("no_evidence")
    if evidence:
        prepared = build_messages(query, evidence, route["prompt_id"], suffix)
        sent_prompt = prompt_view.describe(prepared[0], query, prepared[1], route, suffix)
    if config.SHOW_SENT_PROMPT:
        yield {"type": "prompt", "request_id": request_id, "sent_prompt": sent_prompt}
    generation = None
    for kind, payload in stream_grounded_answer(query, evidence, route["prompt_id"], suffix, prepared):
        if kind == "token":
            yield {"type": "token", "text": payload}
        else:
            generation = payload

    answer = generation["answer"]
    citations = generation["citations"]
    short_answer = tidy_short_answer(generation.get("short_answer"))
    insufficient = generation["insufficient_evidence"]
    timings = dict(result["diagnostics"]["timings"], **generation["timings"])
    timings.update(input_guard=input_guard_seconds, cache_lookup=cache_seconds)
    usage = {"prompt_tokens": observability.approx_tokens(generation.get("context")),
             "answer_tokens": observability.approx_tokens(answer), "evidence_items": len(evidence),
             "approximate": True}

    # 7. Grounding check (sentence level). The answer is sent first so the reader
    # does not wait for the check; "done" then carries the verdicts.
    will_ground = bool(evidence and not insufficient and not generation.get("error")
                       and config.GROUNDING_MODE != "off" and config.GUARDRAILS_ENABLED)
    early_answer, _ = guardrails.check_output(answer)
    early_short = guardrails.check_output(short_answer)[0] if short_answer else short_answer
    yield {"type": "answer", "request_id": request_id, "answer": early_answer, "short_answer": early_short,
           "show_short_answer": show_short_answer(early_short, early_answer),
           "citations": citations, "insufficient_evidence": insufficient, "error": generation.get("error"),
           "verifying": will_ground,
           "timings": dict(timings, total=round(time.time() - started, 3))}
    grounding = None
    if will_ground:
        yield {"type": "stage", "stage": "verifying", "request_id": request_id}
        start = time.time()
        grounding = guardrails.check_grounding(answer, evidence)
        new_answer, grounding_verdicts = guardrails.apply_grounding_policy(answer, grounding)
        verdicts += grounding_verdicts
        if new_answer != answer:
            if new_answer == INSUFFICIENT_MESSAGE:
                insufficient, citations, short_answer = True, [], None
            else:
                new_answer, citations = resolve_citations(new_answer, evidence)
                short_answer = None   # it may repeat a statement that was just removed
            answer = new_answer
        timings["grounding"] = round(time.time() - start, 3)

    # 8. Output guardrails (personal data)
    answer, output_verdicts = guardrails.check_output(answer)
    if short_answer:
        short_answer, short_verdicts = guardrails.check_output(short_answer)
        output_verdicts += [v for v in short_verdicts if v not in output_verdicts]
    verdicts += output_verdicts
    timings["total"] = round(time.time() - started, 3)

    show_short = show_short_answer(short_answer, answer)
    done = {"type": "done", "request_id": request_id, "answer": answer, "short_answer": short_answer,
            "show_short_answer": show_short, "citations": citations, "insufficient_evidence": insufficient, "error": generation.get("error"),
            "timings": timings, "grounding": _compact_grounding(grounding), "guard": {"verdicts": verdicts},
            "prompt": route, "cache": cache_info, "models": models_used(), "usage": usage}

    # 9. Cache store (never errors or requests changed by a block)
    if caching and not generation.get("error"):
        stored_verdicts = [v for v in verdicts if v["name"] in ("grounding", "pii_in_answer", "evidence_injection", "evidence_review")]
        cache.store(query, scope, version, route["prompt_id"], config.GENERATION_MODEL, guard_key,
                    {"evidence": evidence_payload, "pipeline": pipeline,
                     "sent_prompt": prompt_view.for_storage(sent_prompt) if config.SHOW_SENT_PROMPT else None,
                     "done": {"answer": answer, "short_answer": short_answer, "show_short_answer": show_short,
                              "citations": citations,
                              "insufficient_evidence": insufficient, "grounding": done["grounding"],
                              "output_verdicts": stored_verdicts}},
                    query_vector)

    # 10. Query log
    record.update(cache=cache_info["kind"], insufficient=insufficient, guard_json={"verdicts": verdicts},
                  evidence_ids=[e["chunk"].chunk_id for e in evidence],
                  citations_json=_compact_citations(citations),
                  grounding_ratio=None if grounding is None else grounding["supported_ratio"],
                  unsupported_count=None if grounding is None else len(grounding["flagged"]),
                  timings_json=timings, total_seconds=timings["total"],
                  prompt_tokens=usage["prompt_tokens"], answer_tokens=observability.approx_tokens(answer),
                  error=generation.get("error"))
    observability.log_query(record)
    if internal:
        yield {"type": "internal", "evidence": evidence, "context": generation.get("context") or ""}
    yield done


def answer(query, document_ids=None, source_files=None, endpoint="ask", client=None, use_cache=True):
    """Run the pipeline to completion. Returns the "done" event plus "evidence"
    (UI format), "raw_evidence", "context", and "blocked"/"message" when stopped."""
    final = {"blocked": False, "evidence": [], "raw_evidence": [], "context": ""}
    for event in run(query, document_ids, source_files, endpoint, client, use_cache, internal=True):
        kind = event["type"]
        if kind == "blocked":
            final.update(event, blocked=True, answer=event["message"], citations=[], insufficient_evidence=True)
        elif kind == "retrieval":
            final["evidence"] = event["evidence"]
            final["pipeline"] = event.get("pipeline")
        elif kind == "prompt":
            final["sent_prompt"] = event["sent_prompt"]
        elif kind == "answer":
            final.update({k: v for k, v in event.items() if k not in ("type",)})
        elif kind == "internal":
            final["raw_evidence"] = event["evidence"]
            final["context"] = event["context"]
        elif kind == "error":
            final.update(error=event["message"], request_id=event.get("request_id"))
        elif kind == "done":
            final.update(event)
    return final
