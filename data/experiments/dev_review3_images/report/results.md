# Results — run `dev_review3_images`

Generated 2026-10-15T08:34:29 from `data/experiments/dev_review3_images`. Questions: 57. Errors logged: 98. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_review3_images, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_rules | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| r3_t00_nostop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.788 | 0.635 | 1077 | 0.947 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_review3_images, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_review3_images, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_rules | 0.614 | [0.491, 0.737] | 0.543 | 0.722 | 0.867 | 0.806 | – | – | – | 8.2 |
| r3_t00_nostop | 0.544 | [0.404, 0.667] | 0.521 | 0.462 | 0.800 | 0.743 | – | – | – | 7.1 |

## By Category

*Recall@5 by evidence modality of the question. Run dev_review3_images, n=57 questions.*

| Category | n | v2_rules R@5 | r3_t00_nostop R@5 |
|---|---|---|---|
| Chart | 14 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 |
| Layout | 1 | 0.500 | 0.500 |
| Pure-text | 9 | 0.906 | 0.906 |
| Table | 11 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.500 | 0.500 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run dev_review3_images, n=57 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| v2_rules | 42 | 22 (52%) | 4 (10%) | 15 (36%) | 1 (2%) | 0 (0%) |
| r3_t00_nostop | 42 | 19 (45%) | 4 (10%) | 17 (40%) | 2 (5%) | 0 (0%) |

## Latency

*Mean latency per question on CPU. Run dev_review3_images, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| v2_rules | 0.37 | 1.74 | 2.22 | 8.2 |
| r3_t00_nostop | 0.12 | 1.66 | 1.86 | 7.1 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_review3_images.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_review3_images.*
