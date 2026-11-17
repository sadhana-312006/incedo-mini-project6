"""Comparative evaluation: Baseline RAG vs StructRAG.

Baseline RAG = flat fixed-size text chunks from the PDF text layer, dense BGE
retrieval, the same cross-encoder, the same LLM and prompt. StructRAG = the
full pipeline. Relevance is judged at page level so both systems (which chunk
differently) are measured against the same ground truth.

Usage:
  python -m backend.evaluation --dataset tests/data/eval_securegeocrypt.json --k 5
  python -m backend.evaluation --dataset ... --judge            # + LLM-as-judge
  python -m backend.evaluation --xlsx docs/Question_EvaluationMetrics.xlsx --file securegeocrypt
Dataset format (JSON list):
  {"id": "q1", "question": "...", "file": "securegeocrypt", "relevant_pages": [3, 6], "type": "table"}
"""

import argparse
import csv
import hashlib
import json
import math
import os
import time
from datetime import datetime

import faiss
import fitz
import numpy as np

from backend import config

logger = config.get_logger("structrag.evaluation")


# --- Retrieval metrics (page level) ---------------------------------------------

def retrieval_metrics(ranked_pages, relevant_pages, k):
    """ranked_pages: page keys in rank order (may repeat); relevant_pages: set.

    Precision@K counts retrieved items on a relevant page. Recall@K, MRR and
    nDCG use distinct pages (a page counts once, at its first occurrence)."""
    relevant_pages = set(relevant_pages)
    top = list(ranked_pages)[:k]
    if not relevant_pages:
        return {"precision": None, "recall": None, "mrr": None, "ndcg": None}
    hits = [page in relevant_pages for page in top]
    precision = sum(hits) / k
    found = {page for page in top if page in relevant_pages}
    recall = len(found) / len(relevant_pages)
    mrr = next((1.0 / (rank + 1) for rank, hit in enumerate(hits) if hit), 0.0)
    seen, dcg = set(), 0.0
    for rank, page in enumerate(top):
        if page in relevant_pages and page not in seen:
            dcg += 1.0 / math.log2(rank + 2)
        seen.add(page)
    ideal = sum(1.0 / math.log2(rank + 2) for rank in range(min(k, len(relevant_pages))))
    return {"precision": precision, "recall": recall, "mrr": mrr, "ndcg": dcg / ideal if ideal else 0.0}


def mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None


# --- Baseline RAG -------------------------------------------------------------------

class BaselineRAG:
    """Flat-chunk dense RAG used as the comparison baseline."""

    def __init__(self, pdf_paths, chunk_chars=1000, overlap=150):
        from backend.embeddings import encode_passages

        self.chunks = []
        start = time.time()
        vectors = []
        for path in pdf_paths:
            chunks = self._chunk_pdf(path, chunk_chars, overlap)
            vectors.append(self._cached_vectors(path, chunks, encode_passages))
            self.chunks.extend(chunks)
        self.index = faiss.IndexFlatIP(config.EMBEDDING_DIMENSION)
        if vectors:
            self.index.add(np.vstack(vectors).astype("float32"))
        self.build_seconds = round(time.time() - start, 2)

    @staticmethod
    def _chunk_pdf(path, chunk_chars, overlap):
        chunks = []
        with fitz.open(path) as pdf:
            for page_number, page in enumerate(pdf, start=1):
                text = " ".join(page.get_text("text").split())
                position = 0
                while position < len(text):
                    piece = text[position:position + chunk_chars]
                    if piece.strip():
                        chunks.append({"source_file": path, "page_number": page_number, "content": piece})
                    position += chunk_chars - overlap
        return chunks

    @staticmethod
    def _cached_vectors(path, chunks, encode):
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()[:16]
        cache = config.DATA_DIR / "baseline" / f"{digest}_{len(chunks)}.npy"
        cache.parent.mkdir(parents=True, exist_ok=True)
        if cache.exists():
            return np.load(cache)
        vectors = encode([c["content"] for c in chunks])
        np.save(cache, vectors)
        return vectors

    def retrieve(self, query, candidate_k=20, top_k=5):
        from backend.embeddings import encode_query, get_reranker
        from backend.retrieval import ChunkView, citation_for

        timings = {}
        start = time.time()
        _, indices = self.index.search(encode_query(query), min(candidate_k, self.index.ntotal))
        candidates = [self.chunks[i] for i in indices[0] if i >= 0]
        timings["retrieval"] = round(time.time() - start, 3)
        start = time.time()
        scores = get_reranker().predict([[query, c["content"]] for c in candidates], show_progress_bar=False)
        ranked = [c for c, _ in sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)][:top_k]
        timings["rerank"] = round(time.time() - start, 3)
        evidence = []
        for number, c in enumerate(ranked, start=1):
            view = ChunkView(id=0, chunk_id=f"baseline_{number}", document_id=None, source_file=c["source_file"],
                             page_number=c["page_number"], chunk_index=0, chunk_type="TextItem", section="",
                             content=c["content"], search_text="", title="", metadata_json={}, image_path=None)
            evidence.append({"number": number, "chunk": view, "retrieved_content": c["content"],
                             "citation": citation_for(view)})
        return evidence, timings


# --- Runner -------------------------------------------------------------------------

def _page_key(chunk):
    return (os.path.basename(chunk.source_file).lower(), chunk.page_number)


def _resolve_files(file_filter):
    from backend.retrieval import search_documents

    files = search_documents(file_filter) if file_filter else []
    return [f for f in files if os.path.exists(f)]


def load_dataset(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_xlsx_questions(path, file_filter):
    import openpyxl

    sheet = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    column = [str(c).strip().lower() if c else "" for c in rows[0]].index("question")
    return [{"id": f"x{i}", "question": str(row[column]).strip(), "file": file_filter, "relevant_pages": []}
            for i, row in enumerate(rows[1:], start=1) if row[column]]


def run_evaluation(items, k=5, judge=False, systems=("baseline", "structrag"), generate=True):
    from backend.evaluator import evaluate_rag
    from backend.llm import format_evidence, generate_grounded_answer
    from backend.retrieval import retrieve

    baselines = {}
    results = []
    for item in items:
        files = _resolve_files(item.get("file"))
        record = {"id": item.get("id"), "question": item["question"], "type": item.get("type"),
                  "relevant_pages": item.get("relevant_pages", [])}
        relevant = {(os.path.basename(f).lower(), p) for f in files for p in item.get("relevant_pages", [])}

        for system in systems:
            start = time.time()
            if system == "baseline":
                key = tuple(files)
                if key not in baselines:
                    baselines[key] = BaselineRAG(files)
                    logger.info("Baseline index over %d chunks built in %.1fs",
                                len(baselines[key].chunks), baselines[key].build_seconds)
                evidence, timings = baselines[key].retrieve(item["question"], top_k=k)
            else:
                result = retrieve(item["question"], source_files=files or None, max_items=max(k, config.MAX_EVIDENCE_ITEMS))
                evidence, timings = result["evidence"], dict(result["diagnostics"]["timings"])
            retrieval_seconds = round(time.time() - start, 3)

            metrics = retrieval_metrics([_page_key(e["chunk"]) for e in evidence], relevant, k)
            entry = {"retrieval_seconds": retrieval_seconds, "rerank_seconds": timings.get("rerank"),
                     "evidence_count": len(evidence), "pages": [e["chunk"].page_number for e in evidence],
                     "types": [e["chunk"].chunk_type for e in evidence], **metrics}
            if generate:
                generation = generate_grounded_answer(item["question"], evidence)
                entry.update(answer=generation["answer"], generation_seconds=generation["timings"]["generation"],
                             insufficient=generation["insufficient_evidence"],
                             cited_markers=[c["marker"] for c in generation["citations"] if c.get("cited")])
                if judge:
                    verdict = evaluate_rag(item["question"], format_evidence(evidence), generation["answer"])
                    entry["judge"] = {name: (verdict.get(name) or {}).get("score") for name in
                                      ("faithfulness", "answer_relevance", "answer_completeness",
                                       "citation_correctness", "context_relevance")}
            entry["total_seconds"] = round(time.time() - start, 3)
            record[system] = entry
        results.append(record)
        logger.info("Evaluated %s", item.get("id"))
    return results


def summarize(results, systems, k):
    summary = {}
    for system in systems:
        entries = [r[system] for r in results if system in r]
        summary[system] = {
            f"precision@{k}": mean(e["precision"] for e in entries),
            f"recall@{k}": mean(e["recall"] for e in entries),
            "mrr": mean(e["mrr"] for e in entries),
            f"ndcg@{k}": mean(e["ndcg"] for e in entries),
            "retrieval_seconds": mean(e["retrieval_seconds"] for e in entries),
            "rerank_seconds": mean(e.get("rerank_seconds") for e in entries),
            "generation_seconds": mean(e.get("generation_seconds") for e in entries),
            "total_seconds": mean(e["total_seconds"] for e in entries),
        }
        judged = [e["judge"] for e in entries if e.get("judge")]
        for name in ("faithfulness", "answer_relevance", "answer_completeness", "citation_correctness"):
            if judged:
                summary[system][name] = mean(j.get(name) for j in judged)
    summary["ingestion"] = ingestion_latency()
    return summary


def ingestion_latency():
    from backend.models import IngestionRun, SessionLocal

    session = SessionLocal()
    try:
        runs = session.query(IngestionRun).filter(IngestionRun.status == "ingested").all()
        seconds = [(r.stages_json or {}).get("total_seconds") for r in runs]
        return {"structrag_runs": len(runs), "structrag_mean_seconds": mean(seconds)}
    finally:
        session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset")
    parser.add_argument("--xlsx")
    parser.add_argument("--file", help="document filename filter for --xlsx questions")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--no-generate", action="store_true", help="retrieval metrics only")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--systems", default="baseline,structrag")
    args = parser.parse_args()

    if args.dataset:
        items = load_dataset(args.dataset)
    elif args.xlsx:
        items = load_xlsx_questions(args.xlsx, args.file)
    else:
        parser.error("--dataset or --xlsx is required")
    items = items[:args.limit] if args.limit else items
    systems = tuple(s.strip() for s in args.systems.split(","))

    results = run_evaluation(items, k=args.k, judge=args.judge, systems=systems, generate=not args.no_generate)
    summary = summarize(results, systems, args.k)

    out_dir = config.DATA_DIR / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with open(out_dir / f"report_{stamp}.json", "w", encoding="utf-8") as handle:
        json.dump({"summary": summary, "results": results}, handle, indent=2, default=str)
    with open(out_dir / f"report_{stamp}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "type", "system", "precision", "recall", "mrr", "ndcg", "retrieval_s", "generation_s", "pages"])
        for r in results:
            for system in systems:
                e = r[system]
                writer.writerow([r["id"], r["type"], system, e["precision"], e["recall"], e["mrr"], e["ndcg"],
                                 e["retrieval_seconds"], e.get("generation_seconds"), e["pages"]])

    print(json.dumps(summary, indent=2))
    print(f"Report written to {out_dir / f'report_{stamp}.json'}")


if __name__ == "__main__":
    main()
