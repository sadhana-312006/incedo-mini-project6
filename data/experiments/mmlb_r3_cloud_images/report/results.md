# Results — run `mmlb_r3_cloud_images`

Generated 2026-10-15T09:15:16 from `data/experiments/mmlb_r3_cloud_images`. Questions: 109. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_r3_cloud_images, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| StructRAG_review3 | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.708 | 0.533 | 888 | 1.071 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_r3_cloud_images, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_r3_cloud_images, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | 0.550 | [0.458, 0.642] | 0.522 | 0.488 | 0.808 | 0.741 | – | – | – | 6.9 |
| StructRAG_review3 | 0.541 | [0.440, 0.633] | 0.519 | 0.476 | 0.769 | 0.767 | – | – | – | 6.8 |

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_r3_cloud_images, n=109 questions.*

| Category | n | StructRAG R@5 | StructRAG_review3 R@5 |
|---|---|---|---|
| Chart | 20 | 0.838 | 0.838 |
| Figure | 15 | 0.711 | 0.711 |
| Layout | 6 | 0.675 | 0.675 |
| Pure-text | 22 | 0.826 | 0.826 |
| Table | 19 | 0.895 | 0.895 |
| Unanswerable | 27 | 1.000 | 1.000 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run mmlb_r3_cloud_images, n=109 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| StructRAG | 83 | 39 (47%) | 9 (11%) | 25 (30%) | 6 (7%) | 4 (5%) |
| StructRAG_review3 | 83 | 39 (47%) | 7 (8%) | 28 (34%) | 5 (6%) | 4 (5%) |

## Latency

*Mean latency per question on CPU. Run mmlb_r3_cloud_images, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| StructRAG | 0.11 | 1.48 | 1.67 | 6.9 |
| StructRAG_review3 | 0.19 | 1.10 | 1.36 | 6.8 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| StructRAG_review3 | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | context_recall | 84 | 0.018 | [-0.020, 0.054] | 0.388 |
| StructRAG_review3 | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.062 |
| StructRAG_review3 | context_tokens | 109 | 442.505 | [348.927, 541.358] | 0.000 |
| StructRAG_review3 | accuracy | 109 | 0.009 | [-0.037, 0.055] | 1.000 |

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_r3_cloud_images.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_r3_cloud_images.*
