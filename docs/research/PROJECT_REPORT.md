# StructRAG — project report

Date: 2026-10-03. This document covers the whole project: what was built, how it was developed
and evaluated, every main result, and what the evidence supports. Detailed material is in the
other files of `docs/research/`; every number here traces to a `report/summary.json` in the run
folder named beside it.

## 1. Summary

- **What StructRAG is.** A retrieval-augmented question-answering system for PDFs that keeps the
  document's structure (headings, tables and rows, figures, captions, page layout) and uses it
  to rank evidence, to choose how much evidence to pass on, and to cite the exact element.
- **Main result (retrieval).** On an 11-document, 109-question subset of MMLongBench-Doc,
  StructRAG v2 ranks the correct pages significantly higher than four standard RAG baselines
  that share its embedding model, reranker and documents: Recall@5 0.817 against 0.627–0.717,
  nDCG@5 0.738 against 0.582–0.648, all p ≤ 0.001, at the same context size.
- **Main result (answers).** Answer accuracy depends mostly on the answer model. With local
  3B and 7B models every system scores 0.27–0.36. With a hosted model and a revised prompt,
  StructRAG reaches 0.550 accuracy, the highest of the three systems compared, but its margin
  over the baselines (+0.02 to +0.04) is not statistically significant.
- **What can be claimed.** Structure-aware retrieval significantly beats standard dense, hybrid
  and structured-element top-k RAG under identical conditions. It has not been compared head-to-head with
  published multimodal systems, and a significant answer-level advantage has not been shown.

## 2. What was built

| Part | Content |
|---|---|
| Ingestion (`backend/ingestion.py`) | Docling parsing into typed elements; OCR modes; batching for long PDFs; table rows as separate searchable units; figure crops with caption, OCR text and a Florence-2 description |
| Data model (`backend/models.py`) | PostgreSQL tables for documents, elements, relationships and ingestion runs; FAISS index with a NumPy position-to-id mapping and a metadata sidecar; atomic writes and consistency checks |
| Relationships (`backend/structural.py`) | Reading order, section containment, caption-to-figure/table, references ("Table 3", "Fig. 2"), and layout relations from bounding boxes (near, above/below, inside a region) |
| Retrieval (`backend/retrieval.py`) | Six candidate channels (dense, BM25, table, image, reference, layout) → reciprocal-rank fusion → cross-encoder reranking → promotion of rows and captions to their table or figure → structural region scoring → query-level gate → structural evidence blocks → budgeted selection |
| Generation (`backend/llm.py`) | Numbered evidence, answers with `[n]` markers, citations built by the application from element metadata, a `Final answer:` line for scoring; local Ollama models or a hosted OpenAI-compatible API |
| Interfaces | FastAPI backend; React web app (Ask with streamed, cited answers and PDF highlight; Library; Evaluation; System); the earlier Streamlit app still works; `backend/manage.py` for maintenance |
| Evaluation (`backend/experiments/`) | Benchmark preparation, 25 system definitions (baselines, ablations, versions), retrieval / answer / judge stages, official scoring, paired bootstrap and permutation tests, failure analysis, reports, provenance manifests; every stage is resumable |
| Tests | 168 automated tests (`tests/`), all passing on 2026-10-03 |

The method is specified in full in ARCHITECTURE.md.

## 3. Development history

1. **v1 (the original specification).** Hybrid retrieval, reranking, structural expansion and
   adaptive selection with a per-element relevance floor.
2. **First benchmark run.** v1 ranked better than the baselines (Recall@5 0.74 against 0.68)
   but lost the advantage at evidence selection: the floor discarded correctly ranked elements
   on slide and chart pages, and structural expansion had no measurable effect.
3. **v2 (structural fixes), developed only on a separate 6-document development split.**

| Fix | What it does | Kept |
|---|---|---|
| F6 | Metric: does the context contain the gold answer | yes |
| F3 | One relevance gate per question in place of the per-element floor, with 3 guaranteed evidence units | yes |
| S1 | Layout relations from Docling bounding boxes | yes |
| S2 | Elements grouped into page regions; a region's score supports its members | yes |
| S3 | Layout-aware questions ("cover", "last page", "page 3") | yes |
| F4 | Evidence delivered as a structural block (anchor plus its region, in reading order) | yes |
| F1 | Reranker sees the element with its neighbours | no (worse on development data) |
| F2 | Larger reranker (bge-reranker-base) | no (worse and 5× slower) |
| F7 | Prompt v2: prefer a supported partial answer to refusing | yes |

   Development-split progression (retrieval; 57 questions):

| Configuration | Recall@5 | nDCG@5 | Context recall | Answer in context | Tokens |
|---|---|---|---|---|---|
| B3 hybrid RAG | 0.693 | 0.645 | 0.693 | 0.429 | 1,387 |
| StructRAG v1 | 0.771 | 0.714 | 0.695 | 0.357 | 1,050 |
| v2 before layout questions ("C") | 0.820 | 0.759 | 0.718 | 0.452 | 1,278 |
| **v2 frozen (C + S3)** | **0.845** | **0.807** | **0.793** | **0.476** | 1,353 |

   The configuration was selected by a rule fixed in advance (context no larger than the hybrid
   baseline, then the most gold-answer text in context), the gate was calibrated to −8, and v2
   was frozen on 2026-09-28. All tables are in V2_DEVELOPMENT.md.
4. **Test evaluation.** The frozen v2 was evaluated once on the test subset (§5).
5. **Answer generation (F8).** The local answer models turned out to be the bottleneck. A hosted
   model and prompt v3 were chosen on the development split and then run on the test subset as
   a clearly labelled post-hoc variant (§6).

## 4. Evaluation setup

- **Benchmark.** MMLongBench-Doc (Ma et al., NeurIPS 2024 Datasets and Benchmarks).
  - Test subset: 11 documents, 228 pages, 109 questions (39 cross-page), selected by a seeded
    protocol. 27 questions have no evidence pages; 26 of them have the gold answer "Not
    answerable" and one (`mmlb_0092`) has a list answer in the dataset. The answer tables count
    83 answerable and 26 unanswerable by gold answer.
  - Development split: 6 other documents, 136 pages, 57 questions. Used for every tuning
    decision.
- **Baselines, all with the same embedder (bge-base-en-v1.5), reranker (ms-marco-MiniLM-L-6-v2),
  extracted content and hardware:**
  - B1 naive RAG: flat chunks, dense retrieval;
  - B2: dense retrieval plus reranking;
  - B3: hybrid dense + BM25, rank fusion, reranking;
  - B4: structured elements with dense retrieval and reranking, plain top-k.
- **Metrics.** Page-level Recall, nDCG and MRR at 1, 3, 5 and 10; context recall, context
  tokens and gold-answer-in-context for what the answer model receives; official
  MMLongBench-Doc accuracy and F1; refusal precision and recall; citation precision; a failure
  breakdown. Definitions are in METRICS.md.
- **Statistics.** Paired bootstrap 95% confidence intervals and a paired permutation test over
  the same questions (seed 20260927).
- **Protocol.** Tuning on the development split only, by rules written down before the runs;
  superseded records are archived with the reason, never overwritten.
- **Hardware.** A laptop CPU with 15.5 GB of RAM. Retrieval, embedding and reranking always run
  locally.

## 5. Retrieval results (run `mmlb_v2`, test subset)

| System | Recall@1 | Recall@5 | Recall@10 | nDCG@5 | Context recall | Answer in context | Context tokens |
|---|---|---|---|---|---|---|---|
| B1 naive RAG | 0.407 | 0.627 | 0.777 | 0.582 | 0.627 | 0.406 | 1,359 |
| B2 dense + rerank | 0.424 | 0.688 | 0.814 | 0.631 | 0.688 | 0.449 | 1,316 |
| B3 hybrid | 0.430 | 0.676 | 0.808 | 0.633 | 0.676 | 0.478 | 1,316 |
| B4 structured top-k | 0.444 | 0.717 | 0.814 | 0.648 | 0.717 | 0.362 | 903 |
| StructRAG v1 | 0.438 | 0.743 | 0.833 | 0.667 | 0.596 | 0.406 | 835 |
| **StructRAG v2** | **0.477** | **0.817** | **0.881** | **0.738** | **0.726** | **0.493** | 1,331 |

- **Significance.** StructRAG v2 minus each baseline: Recall@5 +0.100 to +0.190 and nDCG@5
  +0.090 to +0.156, every p ≤ 0.001. Against v1: Recall@5 +0.074 (p = 0.001) and context recall
  +0.130 (p < 0.001).
- **Not significant.** Gold-answer-in-context against B2 and B3 (+0.043 and +0.014), and context
  recall against B2, B3 and B4.
- **By evidence type (Recall@5, v2 against B3):** chart 0.838 / 0.720, figure 0.711 / 0.533,
  layout 0.675 / 0.492, pure text 0.826 / 0.701, table 0.895 / 0.789, cross-page 0.760 / 0.584.
  The largest gains are on figures, layout and cross-page questions.
- **Efficiency.** 0.726 recall per 1,000 context tokens against 0.56 for B2 and B3, at 1.67 s
  retrieval time per question on CPU (B2 1.51 s, B3 1.96 s). Ingestion costs about 26 s per page
  once.

**Ablations (v2 minus the variant without the component):**

| Component | Recall@5 | nDCG@5 | Context recall |
|---|---|---|---|
| Structural blocks (F4) | **+0.086** p<0.001 | **+0.059** p<0.001 | +0.038 p=0.058 |
| Cross-encoder reranker | **+0.085** p=0.020 | **+0.122** p=0.005 | **+0.114** p=0.011 |
| Promotion of rows and captions | **+0.048** p=0.013 | **+0.028** p=0.013 | +0.030 p=0.054 |
| Query-level gate (F3) | 0 | 0 | **+0.081** p<0.001 |
| Layout-aware questions (S3) | +0.016 | +0.029 p=0.060 | **+0.060** p=0.031 |
| Bounding-box regions (S1) | +0.019 | **+0.012** p=0.046 | +0.003 |
| Region scoring (S2) | 0 | +0.005 | −0.002 |
| BM25 channel | +0.012 | +0.006 | +0.003 |

- Adaptive selection gives the same evidence quality as plain top-k with 16% fewer tokens.
- Region scoring (S2) helped on the development split but had no effect on the test subset.
- The two add-ons rejected during development (F1, F2) are also worse on the test subset.
- The modality channels, reference channel, identifier bonus, table rows, contextual search text
  and image descriptions had no measurable effect on this subset.

## 6. Answer results

All runs answer from the same frozen retrieval records; the retrieval file's SHA-256
(`60ec9896…c550`) was checked before and after. A system that always refuses scores 0.239.

| Answer model | System | Accuracy [95% CI] | F1 | Answerable (83) | Refusal rate | Citation precision |
|---|---|---|---|---|---|---|
| qwen2.5:3b, prompt v2 (pre-registered, `mmlb_v2`) | StructRAG v2 | 0.266 [0.183, 0.358] | 0.104 | 0.072 | 0.706 | 0.713 |
| | B3 hybrid | 0.272 [0.189, 0.358] | 0.124 | 0.091 | 0.642 | 0.607 |
| | StructRAG v1 | 0.220 [0.147, 0.303] | 0.056 | 0.036 | 0.771 | 0.611 |
| | v2 without structure context | 0.297 [0.210, 0.383] | 0.188 | 0.137 | 0.651 | 0.712 |
| qwen2.5:7b, prompt v2 (`mmlb_v2_7b`) | StructRAG v2 | 0.344 [0.256, 0.435] | 0.234 | 0.162 | 0.706 | 0.864 |
| | B3 hybrid | 0.348 [0.257, 0.440] | 0.257 | 0.180 | 0.697 | 0.772 |
| | B2 dense + rerank | 0.357 [0.266, 0.449] | 0.257 | 0.180 | 0.697 | 0.813 |
| gemini-3.5-flash-lite, prompt v3 (post-hoc, `mmlb_v2_cloud`) | **StructRAG v2** | **0.550** [0.449, 0.642] | **0.506** | **0.445** | 0.422 | **0.759** |
| | B3 hybrid | 0.527 [0.436, 0.620] | 0.492 | 0.415 | 0.477 | 0.725 |
| | B2 dense + rerank | 0.511 [0.418, 0.610] | 0.452 | 0.370 | 0.514 | 0.717 |

- **No answer-accuracy difference between systems is significant** with any of the three
  answer models (StructRAG minus B3: −0.005, −0.004 and +0.023; p = 1.00, 0.88 and 0.51).
- **Why the local models failed.** They answered "Not answerable" to about 70% of the questions although 24% are
  unanswerable, including questions whose answer was in the context, and the 3B model copied
  the example sentence of prompt v2 into its answers (ERROR_ANALYSIS E5, E6, E9).
- **How the fix was chosen (development split, 57 questions, `dev_cloud`).**

| Variant | Accuracy | F1 | Answerable (42) | Refused although the answer was in context |
|---|---|---|---|---|
| qwen2.5:3b, prompt v2 | 0.298 | 0.118 | – | 10 of 16 |
| hosted model, prompt v2 | 0.474 | 0.371 | 0.310 | 4 of 16 |
| **hosted model, prompt v3 (chosen)** | **0.509** | **0.436** | **0.405** | 2 of 16 |
| hosted model, prompt v3, plain evidence format | 0.509 | 0.421 | 0.381 | 2 of 16 |

  The rule (accuracy, then F1 within 0.02) selected prompt v3. The model accounts for most of
  the gain. `gemini-3.8-flash` and `gemini-3.5-flash` could not be used because their free tier
  allows 20 requests per day.
- **Where answerable questions still fail (hosted model, StructRAG, 83 questions):** 37 correct,
  27 answer not in the extracted evidence, 9 generator errors, 6 selection misses, 4 retrieval
  misses. Ten of the 27 are chart questions, whose values exist only in the image.
- **Judge scores** (RESULTS.md §4.3) do not separate the systems and are not used for claims.
  The judge stage of the 7B run is partial (54 of 80).

## 7. Published results for context

These figures come from the cited papers. They use the **full** benchmark, other models and, in
part, other scoring, so they are context, not a comparison.

**Page retrieval on MMLongBench-Doc** (VLD-RAG, arXiv:2607.24748, Table 1; percentages):

| Method | Recall@1 | Recall@5 | nDCG@5 |
|---|---|---|---|
| M3DocRAG | 43.31 | 72.00 | 54.06 |
| MDocAgent (image) | 43.79 | 71.45 | 54.58 |
| MoLoRAG | 45.46 | 74.13 | 57.29 |
| VLD-RAG | 48.92 | 77.96 | 71.82 |
| *StructRAG v2, this study (11-document subset)* | *47.7* | *81.7* | *73.8* |

- The StructRAG row is on a subset whose documents have at most 30 pages (the benchmark
  averages about 49), and it ranks retrieval units, not single pages. It shows that the results
  are in the range of recent systems; it does not show that StructRAG outperforms them.

**Answer accuracy on MMLongBench-Doc:**

| Method | Source | ACC | F1 |
|---|---|---|---|
| GPT-4o, page images | Benchmark paper, arXiv:2407.01523v3, Table 3 | 42.8 | 44.9 |
| GPT-4V, page images | same | 32.4 | 31.2 |
| Text RAG: ColBERTv2 + Llama-3.1-8B, top-4 | M3DocRAG, arXiv:2411.04952, Table 2 | 23.5 | 19.7 |
| M3DocRAG: ColPali + Qwen2-VL-7B, top-4 | same | 21.0 | 22.6 |
| MDocAgent, top-4 (GPT-4o-judged accuracy, different scoring) | arXiv:2503.13964, Table 1 | 31.5 | – |
| *StructRAG v2 + qwen2.5:7b, this study (subset)* | `mmlb_v2_7b` | *34.4* | *23.4* |
| *StructRAG v2 + gemini-3.5-flash-lite, this study (subset)* | `mmlb_v2_cloud` | *55.0* | *50.6* |

- The benchmark paper's first arXiv version reports 42.7 F1 for GPT-4o; the figures above are
  from version 3.
- The answer extraction here is rule-based, while the official protocol uses GPT-4o to extract
  the answer (LIMITATIONS.md). The subset is smaller and its documents are shorter.

## 8. Problems found and how they were handled

| Id | Problem | Handling |
|---|---|---|
| E1 | A heading with no content was passed as the only evidence | Fixed in v2 blocks (a heading takes the following elements) |
| E2 | Flat baselines had no text for three image-only PDFs | Baselines given the same Docling content; old records archived |
| E3 | "Final answer" written mid-line was not parsed | Parser fixed; all systems rescored from stored outputs |
| E4 | Generator looped without a length limit | `LLM_MAX_TOKENS` for every system |
| E5 | Local generators refuse although the answer is in context | Hosted model and prompt v3 (F8) |
| E6, E9 | The 3B model copies the example in prompt v2 | Prompt v3 has no content example; the live app now uses the hosted model with prompt v3 (§10) |
| E7 | Answer-in-context metric matched digits in headers | Metric corrected; every run recomputed; decisions re-verified |
| E8 | Laptop sleep and app shutdown interrupted runs | Keep-awake, LLM retry, detached launch, resumable stages |

Details are in ERROR_ANALYSIS.md.

## 9. Limitations

- **Subset.** 109 of 1,091 questions from 11 of 135 documents, each at most 30 pages. With 83
  answerable questions, small differences cannot reach significance.
- **No head-to-head with published systems.** ColPali-based and agentic systems were not run.
- **Post-hoc answer run.** The hosted model and prompt v3 were chosen after the pre-registered
  run, on the development split. They apply equally to every system.
- **Hosted model.** `gemini-3.5-flash-lite` is a proprietary model that may change; its outputs
  at temperature 0.1 are not exactly repeatable. Evidence text is sent to the provider.
- **Charts.** Chart values that exist only in the image are not extracted, which is the largest
  remaining source of wrong answers.
- **Answer extraction** is rule-based, not the official GPT-4o extraction.
- **Judge.** Local LLM judges were lenient and are not used for claims.

## 10. Completion against the project goals

| Goal | 2026-09-30 | Now | Note |
|---|---|---|---|
| G1 Core system | 100% | 100% | |
| G2 React UI | 90% | 100% | Evaluation page checked in the browser with the finished runs |
| G3 Benchmark setup | 100% | 100% | |
| G4 v2 structural fixes | 100% | 100% | |
| G5 Retrieval evaluation | 100% | 100% | |
| G6 Answer evaluation | 25% | 100% | Three answer models; the 7B judge stage is partial by decision |
| G7 Documentation | 85% | 100% | This report; RESULTS.md §4; V2_DEVELOPMENT F8 |
| G8 Tests and reliability | 95% | 100% | 168 tests pass |
| G9 Answer-generation quality | 15% | 100% | Hosted model and prompt v3, for the benchmark and for the live app (see below) |

**Last item closed (G9).** In the browser check on 2026-10-03 the live app, which uses qwen2.5:3b with
prompt v2, answered "What is the encryption time of RSA for a 256 KB file?" by repeating the
prompt's example sentence. Retrieval was correct (Table VII). Prompt v3 with the local 3B model
was then compared on the development split (V2_DEVELOPMENT F9): accuracy 0.281 against 0.298,
F1 0.256 against 0.118, no copied example, but only 5 of 15 unanswerable questions refused
against 13 of 15. By the pre-set rule v3 wins, but an F1 of 0.256 is still low.

**Resolution.** The live app now uses the hosted model (gemini-3.5-flash-lite, free tier) with
prompt v3, set in the local `.env`; the code defaults (Ollama, prompt v2) are unchanged, so the
benchmark runs stay reproducible. The same question is now answered "240 ms [1]" from Table VII
in 2.4 s (browser check, 2026-10-03). G9 is complete with this change.

Optional work not done, by decision: chart value extraction (F5) and a time/benefit
optimization pass.

## 11. Claims the evidence supports

| Claim | Evidence | Status |
|---|---|---|
| StructRAG v2 retrieves the right pages more often than naive, dense + rerank, hybrid and structured-element top-k RAG under identical conditions | §5, Recall@5 and nDCG@5, p ≤ 0.001 | Supported |
| It does so without a larger context | §5, context tokens not significantly different from B1–B3 | Supported |
| Structure-based evidence units, the query-level gate, layout-aware questions and bounding-box regions each contribute | §5 ablations | Supported; region scoring (S2) is not |
| The gains are largest on figures, layout and cross-page questions | §5 by evidence type | Supported descriptively (small groups) |
| StructRAG gives better final answers than the baselines | §6 | Not shown: highest score with the hosted model, not significant |
| StructRAG outperforms published multimodal RAG systems | §7 | Not shown: no head-to-head |

## 12. Reproducing the numbers

```text
python -m backend.experiments --env .env.benchmark run    --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2 --stages retrieval,answers,judge
python -m backend.experiments --env .env.benchmark report --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2
powershell -File scripts\run_final_eval.ps1     # 3B answers, judge, 7B answers (mmlb_v2_7b), reports
powershell -File scripts\run_dev_cloud.ps1      # development comparison with the hosted model (dev_cloud)
powershell -File scripts\run_test_cloud.ps1     # test answers with the hosted model (mmlb_v2_cloud)
```

| Run folder (`data/experiments/`) | Content |
|---|---|
| `mmlb_v2` | Frozen test run: retrieval for 25 systems, 3B answers, judge |
| `mmlb_v2_7b` | 7B answers on the same retrieval |
| `mmlb_v2_cloud` | Hosted-model answers on the same retrieval |
| `dev_steps`, `dev_tune`, `dev_tune2`, `dev_tune3`, `calibration_v2` | v2 development |
| `dev_prompt`, `dev_cloud` | Prompt and answer-model comparisons on the development split |
| `mmlb_main` | v1 test run |

Each run folder holds `manifest.json` (settings, model versions, code hashes), the raw records,
per-question traces and `report/` (tables as CSV and LaTeX, figures, `summary.json`).
