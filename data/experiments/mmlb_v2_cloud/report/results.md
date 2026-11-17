# Results — run `mmlb_v2_cloud`

Generated 2026-10-03T13:08:32 from `data/experiments/mmlb_v2_cloud`. Questions: 109. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_v2_cloud, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| B3_hybrid | baseline | 0.676 | 0.360 | 0.699 | 0.633 | 0.808 | 0.676 | 0.360 | 1316 | 0.559 |
| B2_dense_rerank | baseline | 0.688 | 0.360 | 0.688 | 0.631 | 0.814 | 0.688 | 0.360 | 1316 | 0.561 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_v2_cloud, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_v2_cloud, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | 0.550 | [0.449, 0.642] | 0.506 | 0.500 | 0.885 | 0.759 | – | – | – | 6.7 |
| B3_hybrid | 0.527 | [0.436, 0.620] | 0.492 | 0.442 | 0.885 | 0.725 | – | – | – | 7.0 |
| B2_dense_rerank | 0.511 | [0.418, 0.610] | 0.452 | 0.446 | 0.962 | 0.717 | – | – | – | 7.0 |

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_v2_cloud, n=109 questions.*

| Category | n | StructRAG R@5 | B3_hybrid R@5 | B2_dense_rerank R@5 |
|---|---|---|---|---|
| Chart | 20 | 0.838 | 0.720 | 0.770 |
| Figure | 15 | 0.711 | 0.533 | 0.567 |
| Layout | 6 | 0.675 | 0.492 | 0.492 |
| Pure-text | 22 | 0.826 | 0.701 | 0.655 |
| Table | 19 | 0.895 | 0.789 | 0.816 |
| Unanswerable | 27 | 1.000 | 0.500 | 0.500 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run mmlb_v2_cloud, n=109 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| StructRAG | 83 | 37 (45%) | 9 (11%) | 27 (33%) | 6 (7%) | 4 (5%) |
| B3_hybrid | 83 | 35 (42%) | 10 (12%) | 26 (31%) | 5 (6%) | 7 (8%) |
| B2_dense_rerank | 83 | 31 (37%) | 9 (11%) | 32 (39%) | 4 (5%) | 7 (8%) |

## Latency

*Mean latency per question on CPU. Run mmlb_v2_cloud, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| StructRAG | 0.11 | 1.48 | 1.67 | 6.7 |
| B3_hybrid | – | 1.85 | 1.96 | 7.0 |
| B2_dense_rerank | – | 1.39 | 1.51 | 7.0 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B3_hybrid | recall@5 | 84 | 0.141 | [0.087, 0.204] | 0.000 |
| B3_hybrid | ndcg@5 | 84 | 0.105 | [0.051, 0.166] | 0.001 |
| B3_hybrid | mrr@5 | 84 | 0.058 | [-0.006, 0.129] | 0.111 |
| B3_hybrid | context_recall | 84 | 0.050 | [-0.009, 0.112] | 0.125 |
| B3_hybrid | context_answer_hit | 69 | 0.014 | [-0.072, 0.101] | 1.000 |
| B3_hybrid | context_tokens | 109 | 15.156 | [-81.028, 117.174] | 0.778 |
| B3_hybrid | accuracy | 109 | 0.023 | [-0.045, 0.092] | 0.511 |
| B2_dense_rerank | recall@5 | 84 | 0.129 | [0.064, 0.200] | 0.001 |
| B2_dense_rerank | ndcg@5 | 84 | 0.106 | [0.048, 0.173] | 0.001 |
| B2_dense_rerank | mrr@5 | 84 | 0.070 | [0.004, 0.141] | 0.053 |
| B2_dense_rerank | context_recall | 84 | 0.038 | [-0.033, 0.109] | 0.305 |
| B2_dense_rerank | context_answer_hit | 69 | 0.043 | [-0.043, 0.130] | 0.517 |
| B2_dense_rerank | context_tokens | 109 | 14.330 | [-82.330, 116.468] | 0.781 |
| B2_dense_rerank | accuracy | 109 | 0.038 | [-0.028, 0.111] | 0.241 |

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_v2_cloud.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_v2_cloud.*
