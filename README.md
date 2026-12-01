# Incedo Mini Project 6

Structure-aware multimodal Retrieval-Augmented Generation for technical/service manuals and similar PDFs.

StructRAG parses PDFs with Docling into **structured elements** (headings, text, lists, tables and their rows,
figures, captions, formulas), stores them and their **relationships** in PostgreSQL, indexes contextualised
embeddings in **FAISS**, and answers questions with **hybrid retrieval → fusion → reranking → structural
expansion → adaptive evidence selection → grounded generation** with **application-generated citations**.

The final system selects a **minimal evidence set** with an eight-term marginal-gain score (relevance, region
relevance, structural coherence, modality fit, answer-type utility, complementarity, redundancy and cost) and
passes the selected figure images to a multimodal model.

<p align="center">
  <img src="docs/architecture.jpg" width="900">
</p>

## Enterprise additions (Verifiable StructRAG)

The live API adds the following on top of the research pipeline. Everything is local and free.

- **Guardrails:**
  - prompt-injection blocking,
  - hidden-instruction scanning of documents,
  - prompt hardening,
  - a sentence-level grounding check against the cited evidence,
  - personal-data redaction,
  - API keys and rate limits.
- **Cache:** an exact and a semantic answer cache, plus a retrieval cache.
- **Prompt optimisation:** a prompt for each question type, chosen automatically on the
  development split (`optimize-prompts`).
- **Claim-level evaluation:** deterministic scores, plus a quality gate.
- **Monitoring:** a query log, user feedback, a metrics API, and **Monitoring** and **Prompts**
  pages in the web app.
- **More formats:** DOCX, PPTX, XLSX, CSV, HTML, Markdown and TXT, in addition to PDF.

See [docs/VERIFIABLE_STRUCTRAG.md](docs/VERIFIABLE_STRUCTRAG.md) for the requirement
traceability table, settings and commands.

## Results (MMLongBench-Doc, held-out test split, 109 questions)

The selection weights were fixed before any run; only the gain threshold and the stopping rule were chosen on a
separate 57-question development split, and the test split was run once.

| System | Recall@5 | Evidence units | Context tokens | Answer accuracy |
|---|---|---|---|---|
| Baselines B0–B4 (same embedder, reranker, documents) | 0.627–0.717 | | | |
| StructRAG with plain top-k evidence | 0.817 | 4.95 | 1,590 | 0.550 |
| StructRAG v2 (rule-based selection) | 0.817 | 4.19 | 1,331 | 0.550 |
| **StructRAG final (Review 3 selector + figure images)** | **0.817** | **3.21** | **888** | **0.541** |

Retrieval beats every baseline (p ≤ 0.002). The final selector sends 44% fewer tokens than top-k and 33% fewer
than v2, with no significant change in accuracy (p = 1.00). Passing figure images raised chart questions from
0.20 to 0.40. Details: [docs/research/V2_DEVELOPMENT.md](docs/research/V2_DEVELOPMENT.md) (F11: final system),
[docs/research/RESULTS.md](docs/research/RESULTS.md) (baselines, significance tests) and the per-run reports in
`data/experiments/<run>/report/`.

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | ingestion, structure, retrieval, selection, generation, API, management CLI |
| `backend/experiments/` | benchmark framework: datasets, systems (baselines + ablations), runner, metrics, statistics, reports |
| `frontend/` | React web app (Ask, Library, Evaluation, System) |
| `streamlit/` | older Streamlit UI |
| `benchmarks/` | question splits (document paths are relative; the PDFs are downloaded, see below) |
| `data/experiments/*/report/` | published results of every run (metrics, per-question results, figures) |
| `docs/research/` | method, protocol, metrics, results, error analysis, limitations, experiment log |
| `scripts/` | the exact command chains used for the development and test runs |
| `tests/` | unit and integration tests |

```text
PDF → Docling → structured elements + relationships → PostgreSQL
                                   ↓
                     BGE embeddings → FAISS + chunk_mapping.npy
Query → analysis → dense | BM25 | table | image | structural → RRF → cross-encoder
      → promote rows/captions to parent → structural expansion → evidence selection (budget)
      → local LLM → answer with [n] markers → citations from metadata → Streamlit / API
```

FAISS positions are **never** PostgreSQL ids: `FAISS position → chunk_mapping[position] → chunk_id → PostgreSQL`.

## Setup

1. PostgreSQL running locally, Ollama running with the configured models
   (`ollama pull qwen2.5:3b`, `ollama pull qwen2.5:7b`), Tesseract on `PATH`.
2. `python -m venv venv` and `venv\Scripts\pip install -r requirements.txt`
3. `copy .env.example .env` and set `DATABASE_URL` (never commit `.env`).
4. Run the web app (two terminals):
   - API: `venv\Scripts\uvicorn backend.api:app --port 8000`. It pre-loads the models in the
     background; set `WARMUP=false` to skip.
   - UI: `cd frontend`, `npm install` once, then `npm run dev`. Open http://localhost:5173.

   The web app has four pages:
   - **Ask:** chat with streamed, cited answers. A side panel shows typed evidence cards (tables,
     figures, text), the PDF page with the cited element outlined, and a "how it was found" trace.
   - **Library:** upload with live progress, document outlines, tables and figures, and reindex or remove.
   - **Evaluation:** benchmark results, ablations, per-question drill-down and traces.
   - **System:** consistency checks and model status.

   The older Streamlit UI still works: `venv\Scripts\streamlit run streamlit/app.py`.

## Research and evaluation

Start with the [project report](docs/research/PROJECT_REPORT.md): what was built, all main
results and the claims they support.
See [docs/research/](docs/research/README.md) for the method description, the experimental
protocol, metric definitions, published comparison numbers, limitations and the experiment log.

The answer model can be a local Ollama model (default) or a hosted OpenAI-compatible API
(`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_API_KEY`; see `.env.cloud.example`). With
a hosted model the evidence text of each question is sent to that service.
The benchmark framework is `python -m backend.experiments` (MMLongBench-Doc subset, baselines B0–B4,
ablations of each component, retrieval, answer and judge stages, fully logged and resumable).

To reproduce, download the benchmark PDFs and build the question split (they are not stored in this repository):

```bash
python -m backend.experiments --env .env.benchmark prepare-mmlongbench
python -m backend.experiments --env .env.benchmark ingest --dataset benchmarks/mmlongbench_subset.json
```

The schema is created/extended automatically (new tables, and new nullable columns on `chunks`); existing data is
never deleted.

### Upgrading an index built by the previous pipeline

```bash
python -m backend.manage write-meta        # record the embedding model used for the existing index
python -m backend.manage migrate-legacy    # document records + NEXT/PREVIOUS/SAME_PAGE/SAME_SECTION edges, no re-embedding
python -m backend.manage check             # consistency report
```

Legacy chunks remain searchable as they are. To rebuild one document with full structure (headings, captions,
table rows, figure links), explicitly run `python -m backend.manage reindex "<filename>" --yes`.

## Maintenance commands

| Command | Purpose |
|---|---|
| `python -m backend.manage check` | FAISS exists, mapping exists, counts match, ids unique, dimension, model metadata, mapping ids in PostgreSQL, PostgreSQL chunks indexed; recent failed ingestion runs |
| `python -m backend.manage repair` | Embed PostgreSQL chunks that have no vector (e.g. crash after DB commit) |
| `python -m backend.manage runs` | Ingestion runs with per-stage status (`postgres_committed`, `faiss_persisted`, timings) |
| `python -m backend.manage list` | Indexed documents |
| `python -m backend.manage remove DOC --yes` | Remove a document from PostgreSQL and FAISS (explicit only) |

## Evaluation

The main evaluation framework is `python -m backend.experiments`; see
[docs/research/EXPERIMENTS.md](docs/research/EXPERIMENTS.md).

The earlier single-comparison script is kept for quick checks:

```bash
python -m backend.evaluation --dataset tests/data/eval_securegeocrypt.json --k 5 --no-generate
```

Early pilot (16 hand-written questions on one 9-page paper, K=5; **not** a benchmark result):

| System | Precision@5 | Recall@5 | MRR | nDCG@5 | Retrieval (s) |
|---|---|---|---|---|---|
| Baseline RAG | 0.49 | 0.90 | 0.95 | 0.87 | 4.3 |
| StructRAG | 0.61 | 0.92 | 1.00 | 0.92 | 2.3 |

## Tests

```bash
python -m pytest                       # everything (uses a separate test database, default rag2_test_db)
python -m pytest -m "not integration"  # fast unit tests only
```

Set `TEST_DATABASE_URL` to use another test database; the suite refuses database names without `test`.

## Components

| Module | Status | Responsibility |
|---|---|---|
| `backend/config.py` | NEW | `.env` configuration, logging |
| `backend/models.py` | MODIFY | `documents`, `chunks` (+document_id, section, search_text), `relationships`, `ingestion_runs`; additive migration |
| `backend/element_types.py` | NEW | element / relationship type names |
| `backend/ingestion.py` | MODIFY | hashing, dedup, safe uploads, OCR plan with fallback, small page groups with a check for missing pages, safe reindexing, structured element builder |
| `backend/serializers.py` | MODIFY | table grid/markdown/rows, picture OCR + description with per-image failure isolation |
| `backend/vision_model.py` | MODIFY | Florence-2, now lazily loaded once |
| `backend/structural.py` | NEW | heading hierarchy, cross-references, relationships |
| `backend/embeddings.py` | NEW | single embedder / reranker per process, dimension check |
| `backend/vector_store.py` | NEW | FAISS + mapping: locking, staged atomic writes, diagnostics |
| `backend/lexical.py` | NEW | BM25 with identifier-aware tokenizer |
| `backend/retrieval.py` | MODIFY | full retrieval pipeline; `retrieve_document` / `retrieve_all_documents` / `search_documents` interfaces kept |
| `backend/llm.py` | MODIFY | grounded prompt, `[n]` citation validation, configurable model, multimodal images when supported |
| `backend/rag.py` | NEW | retrieval + generation orchestration |
| `backend/evaluator.py` | MODIFY | judge model from config, citation-correctness criterion |
| `backend/evaluation.py` | NEW | baseline vs StructRAG harness |
| `backend/manage.py` | NEW | diagnostics and explicit admin commands |
| `backend/api.py` | MODIFY | same endpoints (+ `/documents`, `/health`), citations in `/retrieve` |
| `streamlit/app.py` | MODIFY | ingestion results, table/figure rendering, citations with page + bbox navigation, diagnostics |

## Key configuration (`.env`)

`DATABASE_URL`, `EMBEDDING_MODEL`, `RERANKER_MODEL`, `GENERATION_MODEL`, `JUDGE_MODEL`, `FAISS_INDEX_PATH`,
`MAPPING_PATH`, `UPLOAD_DIR`, plus retrieval/budget knobs (`RERANK_MIN_SCORE`, `MAX_EVIDENCE_ITEMS`,
`MAX_CONTEXT_CHARS`, `MAX_IMAGES`, `MAX_TABLES`, ...). See `.env.example`.

`EVIDENCE_SELECTOR` picks the live app's evidence selector: `review3` (default) or `v2`. The published final
result also used figure images and a hosted model; see
[docs/VERIFIABLE_STRUCTRAG.md](docs/VERIFIABLE_STRUCTRAG.md#evidence-selector).

Set `GENERATION_SUPPORTS_IMAGES=true` with a multimodal Ollama model (e.g. `qwen2.5vl`) to pass the retrieved
figure images themselves to the LLM; otherwise figures are represented by caption, vision description and OCR.
