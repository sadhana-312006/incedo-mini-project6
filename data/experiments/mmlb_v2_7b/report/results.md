# Results — run `mmlb_v2_7b`

Generated 2026-10-03T10:44:58 from `data/experiments/mmlb_v2_7b`. Questions: 109. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_v2_7b, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| B3_hybrid | baseline | 0.676 | 0.360 | 0.699 | 0.633 | 0.808 | 0.676 | 0.360 | 1316 | 0.559 |
| B2_dense_rerank | baseline | 0.688 | 0.360 | 0.688 | 0.631 | 0.814 | 0.688 | 0.360 | 1316 | 0.561 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_v2_7b, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_v2_7b, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | 0.344 | [0.256, 0.435] | 0.234 | 0.312 | 0.923 | 0.864 | 4.65 | 4.40 | 5.00 | 87.2 |
| B3_hybrid | 0.348 | [0.257, 0.440] | 0.257 | 0.303 | 0.885 | 0.772 | 4.71 | 4.50 | 5.00 | 49.6 |
| B2_dense_rerank | 0.357 | [0.266, 0.449] | 0.257 | 0.316 | 0.923 | 0.813 | – | – | – | 32.1 |

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_v2_7b, n=109 questions.*

| Category | n | StructRAG R@5 | B3_hybrid R@5 | B2_dense_rerank R@5 |
|---|---|---|---|---|
| Chart | 20 | 0.838 | 0.720 | 0.770 |
| Figure | 15 | 0.711 | 0.533 | 0.567 |
| Layout | 6 | 0.675 | 0.492 | 0.492 |
| Pure-text | 22 | 0.826 | 0.701 | 0.655 |
| Table | 19 | 0.895 | 0.789 | 0.816 |
| Unanswerable | 27 | 1.000 | 0.500 | 0.500 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run mmlb_v2_7b, n=109 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| StructRAG | 83 | 14 (17%) | 30 (36%) | 27 (33%) | 7 (8%) | 5 (6%) |
| B3_hybrid | 83 | 15 (18%) | 31 (37%) | 24 (29%) | 6 (7%) | 7 (8%) |
| B2_dense_rerank | 83 | 15 (18%) | 30 (36%) | 26 (31%) | 5 (6%) | 7 (8%) |

## Latency

*Mean latency per question on CPU. Run mmlb_v2_7b, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| StructRAG | 0.11 | 1.48 | 1.67 | 87.2 |
| B3_hybrid | – | 1.85 | 1.96 | 49.6 |
| B2_dense_rerank | – | 1.39 | 1.51 | 32.1 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B3_hybrid | recall@5 | 84 | 0.141 | [0.087, 0.204] | 0.000 |
| B3_hybrid | ndcg@5 | 84 | 0.105 | [0.051, 0.166] | 0.001 |
| B3_hybrid | mrr@5 | 84 | 0.058 | [-0.006, 0.129] | 0.111 |
| B3_hybrid | context_recall | 84 | 0.050 | [-0.009, 0.112] | 0.125 |
| B3_hybrid | context_answer_hit | 83 | -0.036 | [-0.108, 0.036] | 0.506 |
| B3_hybrid | context_tokens | 109 | 15.156 | [-81.028, 117.174] | 0.778 |
| B3_hybrid | accuracy | 109 | -0.004 | [-0.064, 0.055] | 0.880 |
| B2_dense_rerank | recall@5 | 84 | 0.129 | [0.064, 0.200] | 0.001 |
| B2_dense_rerank | ndcg@5 | 84 | 0.106 | [0.048, 0.173] | 0.001 |
| B2_dense_rerank | mrr@5 | 84 | 0.070 | [0.004, 0.141] | 0.053 |
| B2_dense_rerank | context_recall | 84 | 0.038 | [-0.033, 0.109] | 0.305 |
| B2_dense_rerank | context_answer_hit | 83 | -0.024 | [-0.096, 0.048] | 0.758 |
| B2_dense_rerank | context_tokens | 109 | 14.330 | [-82.330, 116.468] | 0.781 |
| B2_dense_rerank | accuracy | 109 | -0.013 | [-0.073, 0.046] | 0.660 |

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_v2_7b.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_v2_7b.*
