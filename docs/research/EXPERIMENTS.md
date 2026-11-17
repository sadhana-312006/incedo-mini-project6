# Experimental protocol

How the StructRAG evaluation is run, what is compared and why, and how to reproduce every
number. Metric definitions are in [METRICS.md](METRICS.md), and the method in
[ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Research questions

- **RQ1 — Retrieval:** Does structure-aware retrieval rank the gold evidence pages higher than
  flat-chunk dense and hybrid retrieval? *(Recall/nDCG/MRR@k)*
- **RQ2 — Evidence selection:** Does adaptive, structure-aware evidence selection give the LLM
  more of the gold evidence per token of context? *(context_recall, context_tokens,
  recall_per_1k_tokens)*
- **RQ3 — Answers:** Does it improve grounded answer quality, including refusing when the answer
  isn't in the document, and citation accuracy? *(accuracy, F1, refusal P/R, citation_precision,
  judge scores)*
- **RQ4 — Components:** Which components are responsible? *(ablations)*
- **RQ5 — Modality:** Where do the gains come from: tables, charts, figures, layout or text?
  *(breakdowns)*

## 2. Benchmark

**MMLongBench-Doc** (Ma et al., NeurIPS 2024 D&B; HF `yubo2333/MMLongBench-Doc`, 135 PDFs, 1,091
questions). It was chosen because it matches what StructRAG claims to handle:
- **Long native PDFs with tables, charts, figures and layout:** the same input StructRAG is
  designed for (Docling parsing).
- **Gold evidence pages:** page-level retrieval metrics are possible.
- **Evidence-source labels:** per-modality analysis tests the table and figure claims directly.
- **Unanswerable questions (about 23%):** test grounded refusal.
- **Cross-page questions (about 33%):** test structural expansion.
- **An official, deterministic answer scorer:** accuracy and F1.

**Subset (CPU budget).** Parsing costs 15–40 s per page on the laptop CPU, so a reproducible
subset is used. It is built by `python -m backend.experiments prepare-mmlongbench` with seed 7;
the protocol is in `backend/experiments/mmlongbench.py`.
1. Consider only documents with at least 6 questions and at most 30 pages.
2. Choose documents greedily, in a seeded random order, preferring those that add questions of
   modalities still under-represented.
3. Take up to 10 questions per document, round-robin across modalities.

**Resulting subset** (`benchmarks/mmlongbench_subset.json`): 11 documents, 228 pages, 109 questions.

| Breakdown | Counts |
|---|---|
| Modality | Chart 20 · Figure 15 · Layout 6 · Pure-text 22 · Table 19 · Unanswerable 27 |
| Answer format | Int 32 · Float 16 · Str 19 · List 16 · None 26 |
| Question position | 39 cross-page |
| Document types | research reports, admin/industry files, tutorials, guidebooks, financial report |

**In-domain case study.** `tests/data/eval_securegeocrypt.json`: 16 questions with hand-labelled
gold pages on a 9-page technical paper. It has no gold answers, so it supports retrieval metrics
and judge scores only.

## 2a. Threshold calibration on a disjoint development split

**Why calibrate.** The evidence-selection thresholds (absolute reranker floor `RERANK_MIN_SCORE`
and relative margin `RERANK_RELATIVE_MARGIN`) were originally set by hand on the in-domain
paper. A smoke test on the first two test documents showed that the floor sometimes discards
correctly ranked evidence on MMLongBench-style documents. To stay rigorous, the thresholds were
**calibrated on a development split and not on the test subset.**

**Development split.** `benchmarks/mmlongbench_dev.json` is built with
`prepare-mmlongbench --docs 3 --per-doc 0 --seed 11 --exclude-from benchmarks/mmlongbench_subset.json`.
- 3 MMLongBench-Doc documents that are **disjoint from the test subset**: 73 pages, 28 questions,
  19 of them answerable.
- They are ingested into the same benchmark index, which is safe because retrieval is always
  scoped to the question's own document.

**Procedure** (`python -m backend.experiments calibrate`, code in `backend/experiments/calibrate.py`):
- Grid: floor ∈ {−6, −7, −8, −9, −10, −12, none} × margin ∈ {7, 10, none}.
- For each setting, measure the mean context recall on the answerable development questions, and
  the rejection rate on 12 clearly out-of-scope questions (e.g. "What is the capital of France?")
  asked within each development document (36 probes).
- **The selection rule was fixed before looking at the results:**
  1. out-of-scope rejection ≥ 0.9;
  2. then maximise context recall;
  3. ties within 0.01 go to fewer context tokens, then the higher floor.

**Outcome** (`data/experiments/calibration/calibration.md`):

| Floor | Context recall (dev) | Out-of-scope rejected |
|---|---|---|
| −6 … −9 | 0.596 | 0.92–0.97 |
| −10 | 0.675 | 0.83 (violates the constraint) |
| −12 / none | 0.702 | 0.00 |

The rule therefore **kept floor −6 and margin 7**; the defaults were confirmed rather than changed.
The grid also documents StructRAG's precision/robustness trade-off: a looser floor passes more
gold evidence, but also answers off-topic questions from unrelated evidence. The ablation
`A_no_adaptive` (plain top-k) measures the same trade-off on the test subset.

## 2b. StructRAG v2 protocol (run `mmlb_v2`)

- **Why v2 exists:** the v1 test run (`mmlb_main`) exposed failure modes, described in
  ERROR_ANALYSIS.md and V2_DEVELOPMENT.md.
- **How v2 was developed:** only on a 6-document development split
  (`benchmarks/mmlongbench_dev6.json`: 136 pages, 57 questions), disjoint from the test subset.
  Every choice follows a rule written down before the results were seen:
  - the budget-constrained configuration grid;
  - the gate calibration;
  - the prompt comparison.
- **How it was evaluated:** v2 was then frozen and evaluated once on the same 11 test documents,
  which were already ingested and were not re-ingested. The v2 layout relationships were added
  from the stored bounding boxes (`manage build-spatial`).
- **Systems in `mmlb_v2`:**
  - baselines B1–B4;
  - `StructRAG` (v2) and `StructRAG_v1`;
  - v2 component ablations: `A_no_gate`, `A_no_regions`, `A_no_spatial`, `A_no_layout`,
    `A_no_blocks`, `A_no_structure_context`;
  - add-ons rejected on dev: `A_plus_window_rerank`, `A_plus_bge_reranker`;
  - the earlier component ablations.
- **Generation:** prompt v2 for every system, and a 512-token output limit.
- **Answers stage:** StructRAG, B3_hybrid, StructRAG_v1 and A_no_structure_context.

## 3. Systems

All systems share the embedding model (bge-base-en-v1.5), the reranker (ms-marco-MiniLM-L-6-v2),
the generator (qwen2.5:3b via Ollama, temperature 0.1), the prompt, the document scope (the
question's own document) and the hardware. Differences are due only to the listed components.

### Baselines

| Name | Description |
|---|---|
| B1_naive | Flat 1,000-character chunks (150 overlap) from the PDF text layer; dense top-5. The standard "naive RAG". |
| B2_dense_rerank | Flat chunks; dense top-20 → cross-encoder → top-5. |
| B3_hybrid | Flat chunks; dense top-30 + BM25 top-30 → RRF → cross-encoder → top-5. **The strongest conventional baseline.** |
| B4_structured_topk | StructRAG's structured elements; dense + rerank only, top-5. Isolates the effect of the element model from the retrieval and selection logic. |
| StructRAG | Full pipeline. |

### Ablations (one component removed at a time from full StructRAG)

| Name | Removed component | Tests |
|---|---|---|
| A_no_bm25 | BM25 channel | value of lexical matching (identifiers, exact terms) |
| A_no_modality | table and image channels | value of modality-specific candidate generation |
| A_no_structural_ref | "Table N / Fig. N" reference lookup | value of explicit structural references |
| A_no_rrf | RRF replaced by round-robin interleaving | value of score fusion |
| A_no_rerank | cross-encoder | value of reranking |
| A_no_id_bonus | exact-identifier bonus | value of exact code/part-number matching |
| A_no_promotion | row → table and caption → figure promotion | value of returning whole structured objects |
| A_no_expansion | structural expansion | value of following relationships |
| A_no_adaptive | adaptive selection replaced by plain top-8 | value of threshold, modality, redundancy and budget logic |
| A_no_table_rows | TableRow elements | value of row-level retrieval units |
| A_no_context_text | contextual search text (the raw content is embedded and indexed instead) | value of contextual representations |
| A_no_image_description | vision-model descriptions in figure representations | value of figure descriptions for retrieval |

`python -m backend.experiments systems` prints this list. `manifest.json` records every system's
exact settings and their difference from full StructRAG.

## 4. Stages and what is measured

| Stage | Systems (default) | Measures | Cost on CPU |
|---|---|---|---|
| `retrieval` | all 17 | ranking metrics @1/3/5/10, context metrics, retrieval latency | about 1–3 s per system and question |
| `answers` | B1_naive, B3_hybrid, StructRAG, A_no_expansion, A_no_adaptive | accuracy, F1, refusal, citation precision, generation latency | about 15–30 s per answer |
| `judge` | StructRAG, B3_hybrid, on a seeded 40-question sample | faithfulness, relevance, completeness, citation correctness | about 30–60 s per verdict |

Answers reuse the evidence stored by the retrieval stage, so the LLM sees exactly what was
evaluated. Judge prompts contain only the question, that same evidence and the answer.

## 5. Reproducing

```bash
# once: separate database/index for benchmark documents
copy .env.benchmark.example .env.benchmark        # set the password
python -m backend.experiments --env .env.benchmark prepare-mmlongbench
python -m backend.experiments --env .env.benchmark ingest --dataset benchmarks/mmlongbench_subset.json

# experiments (each command is resumable; re-run to continue after an interruption)
python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages retrieval
python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages answers
python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages judge
python -m backend.experiments --env .env.benchmark report --dataset benchmarks/mmlongbench_subset.json --name mmlb_main

# after changing the answer parser or scorer: re-score from stored raw outputs (no new LLM calls)
python -m backend.experiments --env .env.benchmark rescore --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --reason "..."

# quick smoke test on two documents
python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name smoke --doc-limit 2 --stages retrieval
```

## 6. Outputs and logging

Everything a run produces is under `data/experiments/<name>/`:

| File | Contents |
|---|---|
| `manifest.json` | Run id, commands (every invocation), dataset path and SHA-256, the resolved settings and settings-diff of every system, the full configuration (password masked), model names with Hugging Face revisions and Ollama digests, the token counter used, library versions, hardware, and a SHA-256 of every `backend/*.py` file. |
| `run.log` | A timestamped line per question and stage, warnings (OCR fallback, reranker fallback, DB/FAISS mismatch), full tracebacks. |
| `retrieval.jsonl` / `answers.jsonl` / `judge.jsonl` | One record per system and question, including every metric value. |
| `traces/<system>.jsonl` | Per question: query analysis; each channel's ranked candidates with scores; RRF ranking and weights; cross-encoder score and identifier bonus per candidate; promotions; expansions with relation and anchor; every evidence-selection decision with its reason; the final evidence; the full prompt, raw LLM output, final-answer line, extracted prediction, gold answer and score; judge verdicts. |
| `errors.jsonl` | Failures, which are not marked done and are retried on the next invocation. |
| `superseded/` | Earlier records replaced by a documented correction, with a `README.txt` and a `run.log` entry giving the reason. Two corrections exist: (1) the flat baselines were re-run from Docling-extracted content, because the PDF text layer is empty for 3 image-based documents; (2) `rescore` recomputes predictions from the stored raw outputs after a parser fix. Nothing is overwritten without being archived. |
| `report/` | `summary.json` (means with 95% CIs, breakdowns, paired comparisons), `tables/*.csv` and `*.tex`, `figures/*.png`, `results.md`. |

Ingestion cost per document and page is in `benchmarks/mmlongbench_subset.ingestion_report.json`.
Each report generation appends an entry to [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).

The Evaluation page of the web UI reads the same files: tables, ablation and modality charts, a
per-question drill-down and the full trace of any question.

## 7. Statistical reporting

- Every mean has a 95% percentile-bootstrap CI (2,000 resamples).
- StructRAG vs each other system: paired bootstrap CI of the mean difference, plus a two-sided
  paired sign-flip permutation test (5,000 permutations).
- All statistics use the fixed seed 20260927.
- A difference is called reliable only if its CI excludes 0.
- With about 80 answerable questions, only differences of roughly 0.08–0.10 in recall are likely
  to reach significance. Report effect sizes and CIs, not only p-values.
