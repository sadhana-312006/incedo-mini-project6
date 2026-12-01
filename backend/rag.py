"""End-to-end StructRAG question answering: retrieval + grounded generation."""

import time

from backend import config
from backend.llm import format_evidence, generate_grounded_answer
from backend.retrieval import retrieve
from backend.retrieval_settings import RetrievalSettings

logger = config.get_logger("structrag.rag")


def answer_question(query, source_files=None, document_ids=None, max_items=None, settings=None):
    start = time.time()
    retrieval = retrieve(query, source_files=source_files, document_ids=document_ids, max_items=max_items,
                         settings=settings or RetrievalSettings.live())
    evidence = retrieval["evidence"]
    generation = generate_grounded_answer(query, evidence)
    diagnostics = retrieval["diagnostics"]
    diagnostics["timings"].update(generation["timings"])
    diagnostics["timings"]["total"] = round(time.time() - start, 3)
    logger.info("Answered in %.2fs with %d evidence items (insufficient=%s)",
                diagnostics["timings"]["total"], len(evidence), generation["insufficient_evidence"])
    return {
        "query": query,
        "answer": generation["answer"],
        "short_answer": generation.get("short_answer"),
        "citations": generation["citations"],
        "insufficient_evidence": generation["insufficient_evidence"],
        "evidence": evidence,
        "context": format_evidence(evidence),
        "analysis": retrieval["analysis"],
        "diagnostics": diagnostics,
        "raw_output": generation.get("raw_output"),
        "error": generation["error"],
    }
