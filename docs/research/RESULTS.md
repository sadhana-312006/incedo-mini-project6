# StructRAG — results

Retrieval numbers come from run `data/experiments/mmlb_v2`. StructRAG v2 was frozen on the
development split (V2_DEVELOPMENT.md) and then evaluated **once** on the test subset. Answer
numbers (§4) also use runs `mmlb_v2_7b` and `mmlb_v2_cloud`, which reuse the same retrieval.

- **Test subset:** MMLongBench-Doc, 11 documents, 228 pages, 109 questions (27 unanswerable,
  39 cross-page).
- **Setup shared by every system:** the same embedding model (bge-base-en-v1.5), reranker
  (ms-marco-MiniLM-L-6-v2), generator (qwen2.5:3b, prompt v2) and CPU hardware.
- **How to read the tables:**
  - Ranking metrics are macro-averaged over answerable questions with gold pages (n = 82).
  - Context metrics count what the generator actually received.
  - `context_answer_hit` is undefined for integer answers below 10 (METRICS.md).
  - Brackets are 95% paired-bootstrap confidence intervals of the difference (StructRAG v2 minus
    the other system); p-values come from a paired permutation test.

## 1. Main comparison: retrieval and evidence

| System | Recall@1 | Recall@5 | Recall@10 | nDCG@5 | MRR@5 | Context recall | Answer in context | Context tokens |
|---|---|---|---|---|---|---|---|---|
| B1 naive RAG (flat chunks, dense) | 0.407 | 0.627 | 0.777 | 0.582 | 0.640 | 0.627 | 0.406 | 1,359 |
| B2 dense + rerank | 0.424 | 0.688 | 0.814 | 0.631 | 0.688 | 0.688 | 0.449 | 1,316 |
| B3 hybrid (dense + BM25 + RRF + rerank) | 0.430 | 0.676 | 0.808 | 0.633 | 0.699 | 0.676 | 0.478 | 1,316 |
| B4 structured elements, dense + rerank | 0.444 | 0.717 | 0.814 | 0.648 | 0.701 | 0.717 | 0.362 | 903 |
| StructRAG v1 | 0.438 | 0.743 | 0.833 | 0.667 | 0.700 | 0.596 | 0.406 | 835 |
| **StructRAG v2** | **0.477** | **0.817** | **0.881** | **0.738** | **0.757** | **0.726** | **0.493** | 1,331 |

**StructRAG v2 minus each system:**

| vs | Recall@5 | nDCG@5 | Context recall | Answer in context | Context tokens |
|---|---|---|---|---|---|
| B1 naive | **+0.190** [+0.109, +0.274] p<0.001 | **+0.156** [+0.075, +0.238] p=0.001 | **+0.099** [+0.021, +0.179] p=0.016 | +0.087 [0.000, +0.188] p=0.151 | −29 (n.s.) |
| B2 dense + rerank | **+0.129** [+0.064, +0.200] p=0.001 | **+0.106** [+0.048, +0.173] p=0.001 | +0.038 [−0.033, +0.109] p=0.305 | +0.043 [−0.043, +0.130] p=0.517 | +14 (n.s.) |
| B3 hybrid | **+0.141** [+0.087, +0.204] p<0.001 | **+0.105** [+0.051, +0.166] p=0.001 | +0.050 [−0.009, +0.112] p=0.125 | +0.014 [−0.072, +0.101] p=1.000 | +15 (n.s.) |
| B4 structured top-k | **+0.100** [+0.056, +0.149] p<0.001 | **+0.090** [+0.055, +0.129] p<0.001 | +0.008 (n.s.) | **+0.130** [+0.029, +0.246] p=0.034 | +428 |
| StructRAG v1 | **+0.074** [+0.035, +0.118] p=0.001 | **+0.071** [+0.039, +0.108] p<0.001 | **+0.130** [+0.069, +0.199] p<0.001 | +0.087 [+0.014, +0.174] p=0.073 | +496 |

**Findings.**
1. **Ranking.** StructRAG v2 ranks the gold evidence significantly higher than every baseline:
   Recall@5 +0.13 to +0.19 and nDCG@5 +0.09 to +0.16, with all p ≤ 0.001.
2. **Evidence.** At the same context budget as the flat baselines (1,331 vs 1,316–1,359
   tokens, no significant difference), v2 delivers at least as much gold evidence and gold-answer
   text. Context recall is +0.04 to +0.10 and answer-in-context +0.01 to +0.09. The gains are
   significant against naive RAG and point in the same direction against B2 and B3.
3. **v1 → v2.** The v2 revisions, developed on the dev split, significantly improve on v1 in
   ranking and in the evidence reaching the generator. Context recall rises from 0.596 to 0.726.
   v1's per-element relevance floor had discarded correctly ranked evidence.

## 2. By question modality and position (Recall@5)

| Modality (n) | B3 hybrid | StructRAG v1 | StructRAG v2 |
|---|---|---|---|
| Chart (20) | 0.720 | 0.787 | **0.838** |
| Figure (15) | 0.533 | 0.556 | **0.711** |
| Layout (6) | 0.492 | 0.675 | **0.675** |
| Pure text (22) | 0.701 | 0.716 | **0.826** |
| Table (19) | 0.789 | 0.868 | **0.895** |
| Single-page | 0.756 | – | **0.867** |
| Cross-page (39) | 0.584 | – | **0.760** |

StructRAG v2 leads in every modality. The largest gains are on figures (+0.18), layout (+0.18)
and cross-page questions (+0.18), exactly where document structure (captions, page regions,
layout) matters most.

## 3. Ablations: what each component contributes (StructRAG v2 minus variant)

| Removed / changed | Recall@5 | nDCG@5 | Context recall | Answer in context | Tokens (variant) |
|---|---|---|---|---|---|
| Structural blocks: evidence and ranking by region (F4) | **+0.086** p<0.001 | **+0.059** p<0.001 | +0.038 p=0.058 | +0.072 p=0.065 | 892 |
| Cross-encoder reranker | **+0.085** p=0.020 | **+0.122** p=0.005 | **+0.114** p=0.011 | +0.101 p=0.066 | 1,397 |
| Promotion of rows and captions to their table or figure | **+0.048** p=0.013 | **+0.028** p=0.013 | +0.030 p=0.054 | +0.058 | 1,120 |
| Query-level gate, replaced by v1's per-element floor (F3) | 0 | 0 | **+0.081** p<0.001 | +0.029 | 976 |
| Layout-aware questions (S3) | +0.016 | +0.029 p=0.060 | **+0.060** p=0.031 | +0.014 | 1,262 |
| Bounding-box layout regions (S1) | +0.019 | **+0.012** p=0.046 | +0.003 | +0.029 | 1,249 |
| Structural region scoring (S2) | 0 | +0.005 | −0.002 | −0.014 | 1,323 |
| BM25 lexical channel | +0.012 | +0.006 | +0.003 | +0.043 | 1,327 |
| Adaptive selection, replaced by plain top-k | 0 | 0 | −0.006 | −0.014 | **1,590** (+259, p<0.001) |
| *Add-on:* context-window reranker input (F1) | +0.033 | +0.029 | **+0.085** p=0.004 | 0 | 1,202 |
| *Add-on:* bge-reranker-base (F2) | +0.020 | +0.014 | +0.011 | +0.058 | 1,423 |

Other components had no measurable effect on this subset: the modality channels, the reference
channel, RRF, the identifier bonus, table rows, contextual search text and image descriptions.
All values are in `mmlb_v2/report/tables/ablations.*`.

**Findings.**
- **Structure-based evidence units carry most of the benefit.** Retrieving and packaging whole
  structural regions (blocks) is the single largest StructRAG-specific contribution: Recall@5
  +0.086 and nDCG +0.059, both p<0.001.
- **The query-level gate** keeps significantly more gold evidence than v1's per-element floor
  (+0.081 context recall), while still rejecting 99% of off-topic questions on dev.
- **Layout awareness (S3) and bounding-box regions (S1)** give smaller but significant gains
  (context recall and nDCG respectively).
- **Region score blending (S2)** had no effect on the test subset, although it helped on dev.
  This is reported as-is.
- **Adaptive selection** reaches the same evidence quality as plain top-k with 16% fewer tokens.
- **Both add-ons rejected on dev (F1 and F2) are also worse on test,** which supports the
  development decisions.

## 4. Answer quality

Every run below answers from the **same frozen retrieval records** (`mmlb_v2/retrieval.jsonl`,
SHA-256 `60ec9896…c550`, unchanged). Only the answer model and prompt differ. Scoring is the
official MMLongBench-Doc accuracy and F1, n = 109 (83 answerable, 26 unanswerable). A system
that always answers "Not answerable" scores 0.239 accuracy.

### 4.1 Three answer models

| Answer model (run) | System | Accuracy [95% CI] | F1 | Answerable (83) | Unanswerable (26) | Refusal rate | Citation precision |
|---|---|---|---|---|---|---|---|
| qwen2.5:3b, prompt v2 (`mmlb_v2`, pre-registered) | StructRAG v2 | 0.266 [0.183, 0.358] | 0.104 | 0.072 | 0.885 | 0.706 | 0.713 |
| | B3 hybrid | 0.272 [0.189, 0.358] | 0.124 | 0.091 | 0.846 | 0.642 | 0.607 |
| | StructRAG v1 | 0.220 [0.147, 0.303] | 0.056 | 0.036 | 0.808 | 0.771 | 0.611 |
| | v2 without structure context | 0.297 [0.210, 0.383] | 0.188 | 0.137 | 0.808 | 0.651 | 0.712 |
| qwen2.5:7b, prompt v2 (`mmlb_v2_7b`) | StructRAG v2 | 0.344 [0.256, 0.435] | 0.234 | 0.162 | 0.923 | 0.706 | 0.864 |
| | B3 hybrid | 0.348 [0.257, 0.440] | 0.257 | 0.180 | 0.885 | 0.697 | 0.772 |
| | B2 dense + rerank | 0.357 [0.266, 0.449] | 0.257 | 0.180 | 0.923 | 0.697 | 0.813 |
| gemini-3.5-flash-lite, prompt v3 (`mmlb_v2_cloud`, post-hoc) | **StructRAG v2** | **0.550** [0.449, 0.642] | **0.506** | **0.445** | 0.885 | 0.422 | **0.759** |
| | B3 hybrid | 0.527 [0.436, 0.620] | 0.492 | 0.415 | 0.885 | 0.477 | 0.725 |
| | B2 dense + rerank | 0.511 [0.418, 0.610] | 0.452 | 0.370 | 0.962 | 0.514 | 0.717 |

> **Correction (2026-10-11).** The "Refusal rate" column previously showed the share of answers flagged as
> insufficient evidence before answer extraction (0.52–0.74 local, 0.17–0.20 hosted). It now shows the official
> `refusal_rate` from each run's `summary.json`: the share of questions whose final answer is "Not answerable".

**StructRAG v2 minus each system (accuracy, paired tests):**

| Answer model | vs | Difference [95% CI] | p |
|---|---|---|---|
| qwen2.5:3b | B3 hybrid | −0.005 [−0.066, +0.059] | 1.00 |
| qwen2.5:3b | StructRAG v1 | +0.046 [−0.009, +0.101] | 0.17 |
| qwen2.5:3b | v2 without structure context | −0.031 [−0.089, +0.023] | 0.36 |
| qwen2.5:7b | B3 hybrid | −0.004 [−0.064, +0.055] | 0.88 |
| qwen2.5:7b | B2 dense + rerank | −0.013 [−0.073, +0.046] | 0.66 |
| gemini-3.5-flash-lite | B3 hybrid | +0.023 [−0.045, +0.092] | 0.51 |
| gemini-3.5-flash-lite | B2 dense + rerank | +0.038 [−0.028, +0.111] | 0.24 |

**Findings.**
1. **The answer model was the bottleneck.** With the same evidence, accuracy rises from 0.27
   (3B) to 0.34 (7B) to 0.55 (hosted model with prompt v3). The local models answer "Not answerable" to
   about 70% of questions although only 24% are unanswerable; the hosted model does so for 42%.
2. **With a capable answer model StructRAG v2 has the highest accuracy, F1 and citation
   precision of the three systems, but the differences are not statistically significant**
   (+0.023 and +0.038 accuracy, p = 0.51 and 0.24, n = 109). The significant retrieval
   advantage (§1) therefore shows up at answer level only as a consistent direction.
3. **With the local models no system is distinguishable from another** at answer level.
4. **The hosted-model run is post-hoc.** The model and prompt v3 were chosen on the
   development split after the pre-registered run (V2_DEVELOPMENT F8); they apply equally to
   every system.

### 4.2 Where answerable questions fail (count of 83)

| Answer model | System | Correct | Generator error (answer was in context) | Answer not in context | Selection miss | Retrieval miss |
|---|---|---|---|---|---|---|
| qwen2.5:3b | StructRAG v2 | 6 | 26 | 39 | 7 | 5 |
| qwen2.5:3b | B3 hybrid | 8 | 24 | 38 | 6 | 7 |
| qwen2.5:7b | StructRAG v2 | 14 | 30 | 27 | 7 | 5 |
| qwen2.5:7b | B3 hybrid | 15 | 31 | 24 | 6 | 7 |
| gemini-3.5-flash-lite | StructRAG v2 | 37 | 9 | 27 | 6 | 4 |
| gemini-3.5-flash-lite | B3 hybrid | 35 | 10 | 26 | 5 | 7 |
| gemini-3.5-flash-lite | B2 dense + rerank | 31 | 9 | 32 | 4 | 7 |

Categories are defined in METRICS.md (failure analysis). With the hosted model, generator
errors fall from about 30 to 9. The largest remaining class is "answer not in context": the
gold pages were retrieved but the answer text is not in the extracted evidence. This is most
frequent for charts (10 of 20 chart questions for StructRAG), where the values exist only in
the image.

### 4.3 LLM-judge scores (0–5, 40-question sample)

| Generator / judge | System | n | Faithfulness | Completeness | Citation correctness |
|---|---|---|---|---|---|
| qwen2.5:3b / qwen2.5:7b | StructRAG v2 | 40 | 3.38 | 3.35 | 4.33 |
| qwen2.5:3b / qwen2.5:7b | B3 hybrid | 40 | 3.33 | 3.48 | 4.30 |
| qwen2.5:7b / llama3.1:8b | StructRAG v2 | 40 | 4.65 | 4.40 | 5.00 |
| qwen2.5:7b / llama3.1:8b | B3 hybrid | 14 (partial) | 4.71 | 4.50 | 5.00 |

- The 7B judge stage stopped at 54 of 80 judgments and was not resumed; the B3 row is partial.
- The judge scores do not separate the systems, and the llama3.1:8b judge gives near-maximum
  scores to answers whose official accuracy is 0.34. The judge scores are reported for
  completeness and are not used for any claim.
- The hosted-model run was not judged.

## 5. Efficiency

| System | Context tokens | Recall per 1k tokens | Retrieval s / question (CPU) |
|---|---|---|---|
| B2 dense + rerank | 1,316 | 0.561 | 1.51 |
| B3 hybrid | 1,316 | 0.559 | 1.96 |
| StructRAG v2 | 1,331 | 0.726 | 1.67 |
| StructRAG v2, plain top-k selection | 1,590 | – | – |

StructRAG v2 obtains about 30% more gold evidence per 1,000 context tokens than the flat
baselines, with comparable retrieval latency. Ingestion is a one-time cost of about 26 s per page
on CPU (Docling layout, tables, OCR and figure description), recorded in
`benchmarks/mmlongbench_subset.ingestion_report.json`.

## 6. Context: published MMLongBench-Doc results
See RELATED_WORK_NOTES.md. Those systems use 7–8B GPU models or GPT-4o on the full benchmark, so
they are not directly comparable with this CPU / 3B study on a subset.

## 7. Limitations
See LIMITATIONS.md, in particular:
- the subset size;
- the small CPU generator;
- deterministic answer extraction in place of GPT-4o extraction;
- the metric correction E7, applied to every run;
- the fact that the development split, not the test set, was used for every decision.
