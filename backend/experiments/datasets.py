"""Benchmark datasets in one normalised question format:

{
  "id": str, "question": str,
  "answer": str | None,            # gold answer ("Not answerable" for unanswerable)
  "answer_format": "Int"|"Float"|"Str"|"List"|"None"|None,
  "doc_files": [pdf path],          # retrieval scope (the question's document); stored relative
                                    # to the project root, resolved to absolute paths on load
  "gold_pages": [[filename, page]], # page-level ground truth (1-based)
  "evidence_sources": [str],        # e.g. ["Table", "Chart"]
  "category": str,                  # primary modality label used in breakdowns
  "cross_page": bool,
}
"""

import json
import os
from pathlib import Path

MODALITY_ORDER = ["Table", "Chart", "Figure", "Layout", "Pure-text", "Unanswerable"]
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_path(path):
    """Benchmark files store document paths relative to the project root, so the files carry
    no machine-specific folders. The rest of the code (and the database, whose chunks store
    the resolved absolute path at ingestion) works with absolute paths."""
    p = Path(path)
    return str(p if p.is_absolute() else (PROJECT_ROOT / p).resolve())


def portable_path(path):
    """The inverse: a path under the project root becomes relative (forward slashes)."""
    p = Path(path).resolve()
    try:
        return p.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def primary_category(evidence_sources, answer):
    if answer == "Not answerable" or not evidence_sources:
        return "Unanswerable"
    normalised = []
    for source in evidence_sources:
        s = source.strip().lower()
        if "table" in s:
            normalised.append("Table")
        elif "chart" in s:
            normalised.append("Chart")
        elif "figure" in s or "image" in s:
            normalised.append("Figure")
        elif "layout" in s:
            normalised.append("Layout")
        else:
            normalised.append("Pure-text")
    return min(normalised, key=MODALITY_ORDER.index)


def load(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    items = data["questions"] if isinstance(data, dict) else data
    if items and "gold_pages" in items[0]:
        for item in items:
            item["doc_files"] = [resolve_path(f) for f in item.get("doc_files", [])]
        return items
    return [_from_simple(item) for item in items]


def _from_simple(item):
    """tests/data/eval_*.json format: {"id","question","file","relevant_pages","type"}."""
    from backend.retrieval import search_documents

    files = [f for f in search_documents(item.get("file", "")) if os.path.exists(f)] if item.get("file") else []
    pages = item.get("relevant_pages", [])
    return {
        "id": item["id"], "question": item["question"],
        "answer": item.get("answer"), "answer_format": item.get("answer_format"),
        "doc_files": files,
        "gold_pages": [[os.path.basename(f), p] for f in files for p in pages],
        "evidence_sources": [item.get("type", "")],
        "category": item.get("type") or "unknown",
        "cross_page": len(pages) > 1,
    }


def page_key(filename, page):
    return (Path(str(filename)).name.lower(), int(page) if page is not None else None)


def gold_keys(item):
    return {page_key(f, p) for f, p in item["gold_pages"]}
