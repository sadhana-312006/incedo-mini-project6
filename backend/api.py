import os
from pathlib import Path
from uuid import uuid4
from typing import Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend import config
from backend.ingestion import ingest_document, persist_upload, project_relative
from backend.retrieval import RetrievalError, list_documents, search_documents
from backend.rag import answer_question
from backend.evaluator import evaluate_rag
from backend import vector_store
from backend.models import SessionLocal


PROJECT_ROOT = config.PROJECT_ROOT
UPLOAD_DIR = config.UPLOAD_DIR


app = FastAPI(title="StructRAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

from backend.api_ui import router as ui_router, start_warmup  # noqa: E402

app.include_router(ui_router)


@app.on_event("startup")
def _warm_models():
    # Load embedder, reranker and the LLM in the background so the first
    # question is not slowed by model loading (disable with WARMUP=false).
    if os.getenv("WARMUP", "true").lower() != "false":
        start_warmup()
evaluation_store: dict[str, dict[str, Any]] = {}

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
    pdf_path = persist_upload(await file.read(), file.filename)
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
    retrieved_context: str,
    generated_answer: str,
):
    """
    Runs the evaluator after the answer has already been returned
    to the frontend.
    """

    try:
        evaluation = evaluate_rag(
            question=question,
            retrieved_context=retrieved_context,
            generated_answer=generated_answer,
        )

        evaluation_store[evaluation_id] = {
            "status": "completed",
            "evaluation": evaluation,
        }

    except Exception as error:
        evaluation_store[evaluation_id] = {
            "status": "failed",
            "error": str(error),
        }

@app.post("/retrieve")
async def retrieve(
    body: dict,
    background_tasks: BackgroundTasks,
):
    query = body["query"]
    mode = body.get("mode", "all")
    documents = body.get("documents", [])

    try:
        result = answer_question(
            query,
            source_files=documents if mode == "specific" else None,
        )
    except RetrievalError as error:
        raise HTTPException(status_code=503, detail=str(error))

    # Create an ID for this evaluation task
    evaluation_id = str(uuid4())

    # Store the initial evaluation status
    evaluation_store[evaluation_id] = {
        "status": "pending",
    }

    # The judge sees exactly the evidence the generator saw.
    background_tasks.add_task(
        run_evaluation,
        evaluation_id,
        query,
        result["context"],
        result["answer"],
    )

    # Return immediately after answer generation
    return {
        "answer": result["answer"],
        "citations": result["citations"],
        "insufficient_evidence": result["insufficient_evidence"],
        "diagnostics": result["diagnostics"],
        "evaluation_id": evaluation_id,
        "evaluation_status": "pending",
        "chunks": [
            {
                "number": item["number"],
                "chunk": {
                    "chunk_id": item["chunk"].chunk_id,
                    "document_id": item["chunk"].document_id,
                    "source_file": item["chunk"].source_file,
                    "page_number": item["chunk"].page_number,
                    "chunk_type": item["chunk"].chunk_type,
                    "image_path": item["chunk"].image_path,
                    "metadata_json": item["chunk"].metadata_json,
                },
                "retrieved_content": item["retrieved_content"],
                "score": item["score"],
                "retrieval_sources": item["retrieval_sources"],
                "relation": item["relation"],
            }
            for item in result["evidence"]
        ],
    }

@app.get("/evaluation/{evaluation_id}")
def get_evaluation(evaluation_id: str):
    result = evaluation_store.get(evaluation_id)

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
            detail=f"PDF not found: {pdf_path}",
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
