# Results — run `dev_cloud`

Generated 2026-10-03T12:25:05 from `data/experiments/dev_cloud`. Questions: 57. Errors logged: 62. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_cloud, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| cloud_p2 | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| cloud_p3 | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| cloud_p3plain | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_cloud, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_cloud, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| cloud_p2 | 0.474 | [0.333, 0.596] | 0.371 | 0.483 | 0.933 | 0.780 | – | – | – | 6.7 |
| cloud_p3 | 0.509 | [0.368, 0.632] | 0.436 | 0.571 | 0.800 | 0.799 | – | – | – | 6.9 |
| cloud_p3plain | 0.509 | [0.368, 0.632] | 0.421 | 0.565 | 0.867 | 0.764 | – | – | – | 6.7 |

## By Category

*Recall@5 by evidence modality of the question. Run dev_cloud, n=57 questions.*

| Category | n | cloud_p2 R@5 | cloud_p3 R@5 | cloud_p3plain R@5 |
|---|---|---|---|---|
| Chart | 14 | 0.871 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.500 | 0.500 | 0.500 |
| Pure-text | 9 | 0.906 | 0.906 | 0.906 |
| Table | 11 | 0.883 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.500 | 0.500 | 0.500 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run dev_cloud, n=57 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| cloud_p2 | 42 | 13 (31%) | 7 (17%) | 21 (50%) | 1 (2%) | 0 (0%) |
| cloud_p3 | 42 | 17 (40%) | 4 (10%) | 20 (48%) | 1 (2%) | 0 (0%) |
| cloud_p3plain | 42 | 16 (38%) | 5 (12%) | 20 (48%) | 1 (2%) | 0 (0%) |

## Latency

*Mean latency per question on CPU. Run dev_cloud, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| cloud_p2 | 0.18 | 0.63 | 0.87 | 6.7 |
| cloud_p3 | 0.05 | 0.68 | 0.77 | 6.9 |
| cloud_p3plain | 0.05 | 0.77 | 0.87 | 6.7 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_cloud.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_cloud.*
