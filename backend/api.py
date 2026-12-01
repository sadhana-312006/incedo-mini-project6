import os
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend import config, observability, vector_store
from backend.ingestion import ingest_document, persist_upload, project_relative, supported_upload
from backend.models import SessionLocal
from backend.retrieval import search_documents
from backend.security import SecurityMiddleware, check_upload_size

PROJECT_ROOT = config.PROJECT_ROOT
UPLOAD_DIR = config.UPLOAD_DIR


app = FastAPI(title="StructRAG", description="Structure-aware, verifiable document question answering.")

# Order matters: the middleware added last runs first. CORS must wrap the
# security middleware so that 401/429 responses still carry CORS headers.
app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS or ["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

from backend.api_ops import router as ops_router  # noqa: E402
from backend.api_ui import router as ui_router, start_warmup  # noqa: E402

app.include_router(ui_router)
app.include_router(ops_router)


@app.on_event("startup")
def _warm_models():
    # Load embedder, reranker and the LLM in the background so the first
    # question is not slowed by model loading (disable with WARMUP=false).
    if os.getenv("WARMUP", "true").lower() != "false":
        start_warmup()


def resolve_project_path(path_value: str) -> Path:
    """
    Resolve a relative or absolute path and ensure that it remains
    inside PROJECT_ROOT.
    """

    normalized_path = path_value.replace("\\", "/")
    candidate = Path(normalized_path)

    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate

    resolved_path = candidate.resolve()

    # Uploads and extracted images may be configured outside the project.
    allowed_roots = (PROJECT_ROOT, config.UPLOAD_DIR, config.EXTRACTED_IMAGES_DIR)
    for root in allowed_roots:
        try:
            resolved_path.relative_to(Path(root).resolve())
            return resolved_path
        except ValueError:
            continue
    raise HTTPException(
        status_code=403,
        detail="Access to this path is not allowed.",
    )


@app.post("/ingest")
async def ingest(
    file: UploadFile = File(...),
    ocr_mode: str = Form("Auto Detect"),
):
    if not supported_upload(file.filename):
        raise HTTPException(status_code=400, detail="Unsupported file type.")
    data = await file.read()
    check_upload_size(data)
    pdf_path = persist_upload(data, file.filename)
    result = ingest_document(str(pdf_path), ocr_mode=ocr_mode)

    if result["status"] == "failed":
        raise HTTPException(status_code=422, detail=result["error"])

    return {
        "status": "ok" if result["status"] == "ingested" else result["status"],
        "path": project_relative(pdf_path),
        "result": result,
    }


@app.get("/search")
def search(q: str):
    return {
        "documents": search_documents(q),
    }


@app.get("/health")
def health():
    """FAISS / mapping / PostgreSQL consistency report."""
    session = SessionLocal()
    try:
        return vector_store.diagnose(session)
    finally:
        session.close()


def run_evaluation(
    evaluation_id: str,
    question: str,
    evidence: list,
    generated_answer: str,
    request_id: str = None,
):
    """
    Runs the claim-level evaluator after the answer has already been returned
    to the frontend. The result is stored in PostgreSQL.
    """
    from backend.evaluator import evaluate_answer

    try:
        evaluation = evaluate_answer(question, evidence, generated_answer)
        observability.save_evaluation(evaluation_id, "completed", result=evaluation, request_id=request_id)
    except Exception as error:
        observability.save_evaluation(evaluation_id, "failed", error=str(error), request_id=request_id)


@app.post("/retrieve")
async def retrieve(
    body: dict,
    background_tasks: BackgroundTasks,
    request: Request,
):
    from backend.pipeline import answer as run_pipeline

    query = body["query"]
    mode = body.get("mode", "all")
    documents = body.get("documents", [])

    result = run_pipeline(
        query,
        source_files=documents if mode == "specific" else None,
        endpoint="retrieve",
        client=getattr(request.state, "client", None),
    )
    if result.get("error") and not result.get("answer"):
        raise HTTPException(status_code=503, detail=result["error"])

    evaluation_id = None
    if not result["blocked"]:
        evaluation_id = str(uuid4())
        observability.save_evaluation(evaluation_id, "pending", request_id=result.get("request_id"))
        # The evaluator sees exactly the evidence the generator saw.
        evidence = [{"number": e["number"], "retrieved_content": e["content"]} for e in result["evidence"]]
        background_tasks.add_task(run_evaluation, evaluation_id, query, evidence, result["answer"],
                                  result.get("request_id"))

    return {
        "request_id": result.get("request_id"),
        "answer": result["answer"],
        "citations": result.get("citations", []),
        "insufficient_evidence": result.get("insufficient_evidence"),
        "blocked": result["blocked"],
        "guard": result.get("guard"),
        "grounding": result.get("grounding"),
        "prompt": result.get("prompt"),
        "cache": result.get("cache"),
        "diagnostics": {"timings": result.get("timings", {}), "pipeline": result.get("pipeline")},
        "evaluation_id": evaluation_id,
        "evaluation_status": "pending" if evaluation_id else None,
        "chunks": [
            {
                "number": item["number"],
                "chunk": {
                    "chunk_id": item["chunk"]["chunk_id"],
                    "document_id": item["chunk"]["document_id"],
                    "source_file": item["chunk"]["source_file"],
                    "page_number": item["chunk"]["page_number"],
                    "chunk_type": item["chunk"]["chunk_type"],
                    "image_path": item["chunk"]["image_path"],
                    "metadata_json": item["chunk"]["metadata"],
                },
                "retrieved_content": item["content"],
                "score": item["score"],
                "retrieval_sources": item["retrieval_sources"],
                "relation": item["relation"],
            }
            for item in result["evidence"]
        ],
    }


@app.get("/evaluation/{evaluation_id}")
def get_evaluation(evaluation_id: str):
    result = observability.load_evaluation(evaluation_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation not found.",
        )

    return result


@app.get("/image")
def get_image(path: str):
    image_path = resolve_project_path(path)

    if not image_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Image not found.",
        )

    if image_path.suffix.lower() not in {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid image format.",
        )

    return FileResponse(str(image_path))


@app.get("/pdf")
def get_pdf(path: str):
    pdf_path = resolve_project_path(path)

    if not pdf_path.exists():
        raise HTTPException(
            status_code=404,
            detail="PDF not found.",
        )

    if pdf_path.suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed.",
        )

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name,
    )
