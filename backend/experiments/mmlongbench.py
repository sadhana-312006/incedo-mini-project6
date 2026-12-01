"""MMLongBench-Doc subset preparation.

Source: Ma et al., "MMLongBench-Doc: Benchmarking Long-context Document
Understanding with Visualizations" (NeurIPS 2024 Datasets & Benchmarks),
Hugging Face dataset yubo2333/MMLongBench-Doc (135 PDFs, 1,091 questions).

Subset protocol (reproducible, fixed seed):
 1. keep documents with >= MIN_QUESTIONS questions and at most MAX_PAGES pages
    (short documents keep CPU ingestion within a few hours);
 2. visit documents in a seeded random order, preferring documents whose
    questions cover evidence modalities (Table/Chart/Figure/Layout/Text/
    Unanswerable) still under-represented in the subset;
 3. from each chosen document take up to PER_DOC questions, round-robin
    across modalities so every modality present is sampled.
The chosen document list, per-question metadata and subset statistics are
written to the output JSON.
"""

import ast
import json
import random
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import fitz

from backend.experiments.datasets import portable_path, primary_category

REPO = "https://huggingface.co/datasets/yubo2333/MMLongBench-Doc/resolve/main"
PARQUET = "data/train-00000-of-00001.parquet"


def _download(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return target
    tmp = target.with_name(target.name + ".part")
    with urllib.request.urlopen(url, timeout=120) as response, open(tmp, "wb") as handle:
        while True:
            block = response.read(1 << 20)
            if not block:
                break
            handle.write(block)
    tmp.replace(target)
    return target


def fetch_documents(dataset_path, log=print):
    """Download the PDFs listed in an existing dataset file and check that each is a
    PDF with the recorded number of pages. The dataset file is never changed
    (`prepare` would select questions again). Returns True if all are available."""
    from backend.experiments.datasets import resolve_path

    documents = json.loads(Path(dataset_path).read_text(encoding="utf-8"))["documents"]
    ok = True
    for number, document in enumerate(documents, start=1):
        target, name = Path(resolve_path(document["file"])), document["doc_id"]
        try:
            _download(f"{REPO}/documents/{urllib.request.quote(name)}", target)
            with fitz.open(target) as handle:
                if not handle.is_pdf or len(handle) != document["pages"]:
                    raise ValueError(f"expected a PDF with {document['pages']} pages")
            log(f"[fetch] {number}/{len(documents)} {name}: {document['pages']} pages, "
                f"{target.stat().st_size / 1e6:.1f} MB")
        except Exception as error:
            ok = False
            log(f"[fetch] {number}/{len(documents)} {name}: FAILED ({type(error).__name__}: {error})")
    return ok


def _parse_list(value):
    if isinstance(value, list):
        return value
    try:
        parsed = ast.literal_eval(str(value))
        return parsed if isinstance(parsed, list) else [parsed]
    except (ValueError, SyntaxError):
        return []


def load_samples(folder):
    import pandas as pd

    path = _download(f"{REPO}/{PARQUET}", folder / "samples.parquet")
    frame = pd.read_parquet(path)
    return frame.to_dict("records")


def prepare(folder, out_path, docs=11, per_doc=10, max_pages=30, min_questions=6, seed=7, exclude=(), log=print):
    """exclude: document ids that must not be selected (e.g. the test subset,
    when building a disjoint development split). per_doc=0 keeps all questions."""
    folder = Path(folder)
    samples = load_samples(folder)
    by_doc = defaultdict(list)
    for sample in samples:
        by_doc[sample["doc_id"]].append(sample)
    excluded = set(exclude)
    candidates = [d for d, qs in by_doc.items() if len(qs) >= min_questions and d not in excluded]
    if excluded:
        log(f"Excluding {len(excluded)} documents (disjoint split)")
    random.Random(seed).shuffle(candidates)
    log(f"{len(samples)} questions over {len(by_doc)} documents; {len(candidates)} with >= {min_questions} questions")

    def categories(doc):
        return Counter(primary_category(_parse_list(q["evidence_sources"]), q["answer"]) for q in by_doc[doc])

    chosen, coverage, skipped = [], Counter(), []
    pool = list(candidates)
    while pool and len(chosen) < docs:
        # Prefer the document adding most questions in currently rarest modalities.
        def gain(doc):
            return sum(count / (1 + coverage[cat]) for cat, count in categories(doc).items())
        pool.sort(key=gain, reverse=True)
        doc = pool.pop(0)
        pdf = folder / "documents" / doc
        try:
            _download(f"{REPO}/documents/{urllib.request.quote(doc)}", pdf)
            with fitz.open(pdf) as handle:
                pages = len(handle)
        except Exception as error:
            skipped.append({"doc": doc, "reason": f"download/open failed: {error}"})
            continue
        if pages > max_pages:
            skipped.append({"doc": doc, "reason": f"{pages} pages > {max_pages}"})
            continue
        chosen.append({"doc_id": doc, "pages": pages, "file": portable_path(pdf),
                       "doc_type": by_doc[doc][0].get("doc_type")})
        coverage.update(categories(doc))
        log(f"  + {doc} ({pages} pages, {len(by_doc[doc])} questions: {dict(categories(doc))})")

    rng = random.Random(seed)
    questions = []
    for doc in chosen:
        groups = defaultdict(list)
        for q in by_doc[doc["doc_id"]]:
            groups[primary_category(_parse_list(q["evidence_sources"]), q["answer"])].append(q)
        for group in groups.values():
            rng.shuffle(group)
        picked, order = [], sorted(groups)
        limit = per_doc or len(by_doc[doc["doc_id"]])
        while len(picked) < limit and any(groups[c] for c in order):
            for c in order:
                if groups[c] and len(picked) < limit:
                    picked.append(groups[c].pop())
        for q in picked:
            pages = [int(p) for p in _parse_list(q["evidence_pages"])]
            sources = [str(s) for s in _parse_list(q["evidence_sources"])]
            questions.append({
                "id": f"mmlb_{len(questions):04d}",
                "question": q["question"], "answer": str(q["answer"]), "answer_format": q["answer_format"],
                "doc_files": [doc["file"]], "doc_id": doc["doc_id"], "doc_type": doc["doc_type"],
                "gold_pages": [[doc["doc_id"], p] for p in pages],
                "evidence_sources": sources, "category": primary_category(sources, q["answer"]),
                "cross_page": len(pages) > 1,
            })

    stats = {
        "documents": len(chosen), "questions": len(questions),
        "pages_total": sum(d["pages"] for d in chosen),
        "by_category": dict(Counter(q["category"] for q in questions)),
        "by_answer_format": dict(Counter(q["answer_format"] for q in questions)),
        "by_doc_type": dict(Counter(q["doc_type"] for q in questions)),
        "cross_page": sum(q["cross_page"] for q in questions),
        "unanswerable": sum(q["answer"] == "Not answerable" for q in questions),
    }
    data = {
        "benchmark": "MMLongBench-Doc (subset)",
        "source": "https://huggingface.co/datasets/yubo2333/MMLongBench-Doc",
        "protocol": {"docs": docs, "per_doc": per_doc, "max_pages": max_pages, "min_questions": min_questions,
                     "seed": seed, "excluded_documents": sorted(excluded)},
        "documents": chosen, "skipped_documents": skipped, "stats": stats, "questions": questions,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    log(f"Subset written to {out_path}: {json.dumps(stats)}")
    return data
