"""API endpoints for the React UI (mounted by backend/api.py).

  POST   /ask/stream                 NDJSON stream: retrieval -> token* -> done
  POST   /documents                  upload + start an ingestion job
  GET    /jobs, /jobs/{id}           ingestion job progress
  GET    /documents                  library with statistics
  GET    /documents/{id}             one document
  GET    /documents/{id}/outline     headings, tables, figures
  GET    /documents/{id}/pdf         the PDF file
  DELETE /documents/{id}             remove from PostgreSQL + FAISS
  POST   /documents/{id}/reindex     remove + re-ingest (job)
  GET    /config, /status            configuration and model warm-up state
  GET    /eval/runs                  experiment runs with reports
  GET    /eval/runs/{name}           summary + manifest + subset stats
  GET    /eval/runs/{name}/questions per-question results for drill-down
  GET    /eval/runs/{name}/trace/{system}/{qid}  full pipeline trace of one question
  GET    /eval/runs/{name}/figures/{file}
"""

import json
import os
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func

from backend import config
from backend import element_types as m

router = APIRouter()
logger = config.get_logger("structrag.api")


# --- Warm-up -----------------------------------------------------------------------------

warmup = {"embedder": "pending", "reranker": "pending", "llm": "pending", "started_at": None, "errors": {}}


def start_warmup():
    def work():
        from backend.embeddings import get_embedder, get_reranker
        from backend.llm import get_client

        warmup["started_at"] = time.time()
        for name, action in (("embedder", lambda: get_embedder().encode("warm up")),
                             ("reranker", lambda: get_reranker().predict([["warm", "up"]])),
                             ("llm", lambda: get_client().chat(model=config.GENERATION_MODEL,
                                                               messages=[{"role": "user", "content": "hi"}],
                                                               options={"num_predict": 1}))):
            warmup[name] = "loading"
            try:
                action()
                warmup[name] = "ready"
            except Exception as error:
                warmup[name] = "error"
                warmup["errors"][name] = str(error)
                logger.warning("Warm-up of %s failed: %s", name, error)

    threading.Thread(target=work, daemon=True).start()


@router.get("/status")
def status():
    return warmup


@router.get("/config")
def get_config():
    return {
        "embedding_model": config.EMBEDDING_MODEL, "reranker_model": config.RERANKER_MODEL,
        "generation_model": config.GENERATION_MODEL, "judge_model": config.JUDGE_MODEL,
        "vision_model": config.VISION_MODEL, "image_descriptions": config.ENABLE_IMAGE_DESCRIPTION,
        "generation_supports_images": config.GENERATION_SUPPORTS_IMAGES,
        "budget": {"max_evidence_items": config.MAX_EVIDENCE_ITEMS, "max_context_chars": config.MAX_CONTEXT_CHARS,
                   "max_images": config.MAX_IMAGES, "max_tables": config.MAX_TABLES},
        "retrieval": {"dense_candidates": config.DENSE_CANDIDATES, "bm25_candidates": config.BM25_CANDIDATES,
                      "rerank_candidates": config.RERANK_CANDIDATES, "rerank_min_score": config.RERANK_MIN_SCORE,
                      "rrf_k": config.RRF_K, "expansion_top_n": config.EXPANSION_TOP_N},
    }


# --- Serialisation helpers ----------------------------------------------------------------

_METADATA_KEYS = ("title", "caption", "description", "ocr_text", "table", "headers", "bbox", "labels",
                  "section_path", "context_before", "context_after", "row_index", "table_title")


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


# --- Ask (streaming) ----------------------------------------------------------------------

@router.post("/ask/stream")
def ask_stream(body: dict):
    from backend.llm import stream_grounded_answer
    from backend.retrieval import RetrievalError, retrieve

    query = (body.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    document_ids = body.get("document_ids") or None
    source_files = body.get("source_files") or None

    def events():
        started = time.time()
        try:
            result = retrieve(query, source_files=source_files, document_ids=document_ids)
        except RetrievalError as error:
            yield json.dumps({"type": "error", "message": str(error)}) + "\n"
            return
        evidence = result["evidence"]
        yield json.dumps({"type": "retrieval", "evidence": [evidence_json(e) for e in evidence],
                          "insufficient_evidence": result["insufficient_evidence"],
                          "pipeline": pipeline_summary(result["diagnostics"]),
                          "trace": result["diagnostics"].get("trace")}, default=str) + "\n"
        for kind, payload in stream_grounded_answer(query, evidence):
            if kind == "token":
                yield json.dumps({"type": "token", "text": payload}) + "\n"
            else:
                timings = dict(result["diagnostics"]["timings"], **payload["timings"],
                               total=round(time.time() - started, 3))
                yield json.dumps({"type": "done", "answer": payload["answer"],
                                  "short_answer": payload.get("short_answer"), "citations": payload["citations"],
                                  "insufficient_evidence": payload["insufficient_evidence"],
                                  "error": payload.get("error"), "timings": timings}, default=str) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")


# --- Ingestion jobs -------------------------------------------------------------------------

_executor = ThreadPoolExecutor(max_workers=1)  # one ingestion at a time (CPU bound)
jobs = {}
STAGE_ORDER = ["queued", "hashing", "checking", "parsing", "structuring", "embedding", "saving", "done"]


def _submit(filename, work):
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {"job_id": job_id, "filename": filename, "status": "queued", "stage": "queued",
                    "stages": [{"stage": "queued", "at": time.time(), "info": {}}], "result": None,
                    "error": None, "created_at": time.time()}

    def progress(stage, info):
        job = jobs[job_id]
        job["stage"] = stage
        job["status"] = "running"
        job["stages"].append({"stage": stage, "at": time.time(), "info": info})

    def run():
        try:
            result = work(progress)
            jobs[job_id]["result"] = result
            jobs[job_id]["status"] = result.get("status", "done")
            jobs[job_id]["error"] = result.get("error")
        except Exception as error:
            jobs[job_id]["status"] = "failed"
            jobs[job_id]["error"] = f"{type(error).__name__}: {error}"
            logger.error("Job %s failed:\n%s", job_id, traceback.format_exc())
        jobs[job_id]["finished_at"] = time.time()

    _executor.submit(run)
    return jobs[job_id]


@router.post("/documents")
async def upload_document(file: UploadFile = File(...), ocr_mode: str = Form("Auto Detect")):
    from backend.ingestion import ingest_document, persist_upload

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    path = persist_upload(await file.read(), file.filename)
    return _submit(path.name, lambda progress: ingest_document(str(path), ocr_mode=ocr_mode, progress=progress))


@router.get("/jobs")
def list_jobs():
    return {"jobs": sorted(jobs.values(), key=lambda j: j["created_at"], reverse=True)}


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found.")
    return jobs[job_id]


# --- Library ----------------------------------------------------------------------------

def _document_or_404(session, document_id):
    from backend.models import Document

    document = session.query(Document).filter(Document.document_id == document_id).first()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


def _document_json(document, counts):
    metadata = document.metadata_json or {}
    return {"document_id": document.document_id, "filename": document.filename, "status": document.status,
            "created_at": document.created_at, "file_exists": os.path.exists(document.file_path),
            "page_count": metadata.get("page_count"), "element_counts": counts,
            "relationship_count": metadata.get("relationship_count"), "ocr": metadata.get("ocr"),
            "failed_pages": metadata.get("failed_pages"), "warnings": metadata.get("parse_errors", [])}


@router.get("/documents")
def library():
    from backend.models import Chunk, Document, SessionLocal

    session = SessionLocal()
    try:
        counts = {}
        for document_id, chunk_type, count in session.query(Chunk.document_id, Chunk.chunk_type, func.count(Chunk.id)) \
                .group_by(Chunk.document_id, Chunk.chunk_type):
            counts.setdefault(document_id, {})[chunk_type] = count
        documents = session.query(Document).order_by(Document.created_at.desc()).all()
        return {"documents": [_document_json(d, counts.get(d.document_id, {})) for d in documents]}
    finally:
        session.close()


@router.get("/documents/{document_id}")
def document_detail(document_id: str):
    from backend.models import Chunk, SessionLocal

    session = SessionLocal()
    try:
        document = _document_or_404(session, document_id)
        counts = dict(session.query(Chunk.chunk_type, func.count(Chunk.id))
                      .filter(Chunk.document_id == document_id).group_by(Chunk.chunk_type).all())
        return _document_json(document, counts)
    finally:
        session.close()


@router.get("/documents/{document_id}/outline")
def document_outline(document_id: str):
    from backend.models import Chunk, SessionLocal

    session = SessionLocal()
    try:
        _document_or_404(session, document_id)
        rows = (session.query(Chunk).filter(Chunk.document_id == document_id,
                                            Chunk.chunk_type.in_([m.HEADING, m.TABLE, m.IMAGE]))
                .order_by(Chunk.chunk_index).all())
        headings, tables, figures = [], [], []
        for row in rows:
            metadata = row.metadata_json or {}
            base = {"chunk_id": row.chunk_id, "page": row.page_number, "bbox": metadata.get("bbox"),
                    "section": metadata.get("section")}
            if row.chunk_type == m.HEADING:
                headings.append({**base, "text": row.content, "level": metadata.get("heading_level", 1)})
            elif row.chunk_type == m.TABLE:
                tables.append({**base, "title": metadata.get("title") or "", "rows": metadata.get("row_count"),
                               "columns": metadata.get("column_count"), "table": metadata.get("table")})
            else:
                figures.append({**base, "caption": metadata.get("caption") or "", "image_path": row.image_path,
                                "description": metadata.get("description") or "",
                                "ocr_text": (metadata.get("ocr_text") or "")[:500]})
        return {"headings": headings, "tables": tables, "figures": figures}
    finally:
        session.close()


@router.get("/documents/{document_id}/pdf")
def document_pdf(document_id: str):
    from backend.models import SessionLocal

    session = SessionLocal()
    try:
        document = _document_or_404(session, document_id)
        path = document.file_path
    finally:
        session.close()
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"Source file missing: {path}")
    return FileResponse(path, media_type="application/pdf", filename=os.path.basename(path))


@router.delete("/documents/{document_id}")
def delete_document(document_id: str):
    from backend.manage import remove_document
    from backend.models import SessionLocal

    session = SessionLocal()
    try:
        document = _document_or_404(session, document_id)
        filename = document.filename
    finally:
        session.close()
    chunks, vectors = remove_document(document_id)
    return {"status": "removed", "filename": filename, "chunks": chunks, "vectors": vectors}


@router.post("/documents/{document_id}/reindex")
def reindex_document(document_id: str, body: dict = None):
    from backend.ingestion import ingest_document
    from backend.manage import remove_document
    from backend.models import SessionLocal

    session = SessionLocal()
    try:
        document = _document_or_404(session, document_id)
        path, filename = document.file_path, document.filename
    finally:
        session.close()
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Source file missing; cannot reindex.")
    ocr_mode = (body or {}).get("ocr_mode", "Auto Detect")

    def work(progress):
        remove_document(document_id)
        return ingest_document(path, ocr_mode=ocr_mode, progress=progress)

    return _submit(filename, work)


# --- Evaluation runs --------------------------------------------------------------------

def _runs_dir():
    return config.DATA_DIR / "experiments"


def _run_dir(name):
    path = (_runs_dir() / name).resolve()
    if _runs_dir().resolve() not in path.parents or not path.exists():
        raise HTTPException(status_code=404, detail="Run not found.")
    return path


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _read_jsonl(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@router.get("/eval/runs")
def eval_runs():
    runs = []
    if _runs_dir().exists():
        for folder in sorted(_runs_dir().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            summary = _read_json(folder / "report" / "summary.json")
            manifest = _read_json(folder / "manifest.json") or {}
            if folder.is_dir():
                runs.append({"name": folder.name, "has_report": summary is not None,
                             "questions": (summary or {}).get("questions") or manifest.get("questions"),
                             "systems": list((summary or {}).get("systems", {})),
                             "generated_at": (summary or {}).get("generated_at"),
                             "dataset": (manifest.get("dataset") or {}).get("path")})
    return {"runs": runs}


@router.get("/eval/runs/{name}")
def eval_run(name: str):
    folder = _run_dir(name)
    manifest = _read_json(folder / "manifest.json") or {}
    dataset_stats = None
    dataset_path = (manifest.get("dataset") or {}).get("path")
    if dataset_path and dataset_path.endswith(".json") and os.path.exists(dataset_path):
        data = _read_json(Path(dataset_path))
        dataset_stats = data.get("stats") if isinstance(data, dict) else None
    figures = sorted(p.name for p in (folder / "report" / "figures").glob("*.png")) \
        if (folder / "report" / "figures").exists() else []
    return {"name": name, "summary": _read_json(folder / "report" / "summary.json"),
            "manifest": {k: manifest.get(k) for k in ("run_id", "created_at", "command", "dataset", "systems",
                                                       "models", "hardware", "libraries", "questions",
                                                       "invocations")},
            "dataset_stats": dataset_stats, "figures": figures,
            "errors": _read_jsonl(folder / "errors.jsonl")[-20:]}


@router.get("/eval/runs/{name}/questions")
def eval_questions(name: str):
    folder = _run_dir(name)
    questions = {}
    for record in _read_jsonl(folder / "retrieval.jsonl"):
        if record.get("status") != "ok":
            continue
        q = questions.setdefault(record["id"], {"id": record["id"], "category": record.get("category"),
                                                "gold_pages": record.get("gold_pages"), "systems": {}})
        q["systems"].setdefault(record["system"], {})["retrieval"] = {
            "metrics": record["metrics"], "ranked_pages": record.get("ranked_pages", [])[:10],
            "context_pages": record.get("context_pages"), "evidence_types": record.get("evidence_types")}
    for record in _read_jsonl(folder / "answers.jsonl"):
        if record.get("status") != "ok" or record["id"] not in questions:
            continue
        q = questions[record["id"]]
        q["gold_answer"] = record.get("answer")
        q["systems"].setdefault(record["system"], {})["answer"] = {
            k: record.get(k) for k in ("pred", "score", "short_answer", "full_answer", "citation_precision",
                                       "generation_seconds")}
    manifest = _read_json(folder / "manifest.json") or {}
    dataset_path = (manifest.get("dataset") or {}).get("path")
    if dataset_path and os.path.exists(dataset_path):
        from backend.experiments.datasets import load

        for item in load(dataset_path):
            if item["id"] in questions:
                questions[item["id"]].update(question=item["question"], gold_answer=item.get("answer"),
                                             answer_format=item.get("answer_format"),
                                             evidence_sources=item.get("evidence_sources"))
    return {"questions": sorted(questions.values(), key=lambda q: q["id"])}


@router.get("/eval/runs/{name}/trace/{system}/{qid}")
def eval_trace(name: str, system: str, qid: str):
    folder = _run_dir(name)
    path = (folder / "traces" / f"{system}.jsonl").resolve()
    if folder not in path.parents:
        raise HTTPException(status_code=400, detail="Invalid system name.")
    records = [r for r in _read_jsonl(path) if r.get("id") == qid]
    if not records:
        raise HTTPException(status_code=404, detail="No trace for this question.")
    return {"records": records}


@router.get("/eval/runs/{name}/figures/{filename}")
def eval_figure(name: str, filename: str):
    folder = _run_dir(name)
    path = (folder / "report" / "figures" / filename).resolve()
    if folder not in path.parents or not path.exists() or path.suffix != ".png":
        raise HTTPException(status_code=404, detail="Figure not found.")
    return FileResponse(str(path), media_type="image/png")
