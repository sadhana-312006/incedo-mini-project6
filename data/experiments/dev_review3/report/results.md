# Results — run `dev_review3`

Generated 2026-10-14T20:34:20 from `data/experiments/dev_review3`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_review3, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_rules | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| f10_t01 | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.778 | 0.568 | 1232 | 0.789 |
| r3_t00_stop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.776 | 0.656 | 991 | 1.042 |
| r3_t00_nostop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.788 | 0.635 | 1077 | 0.947 |
| r3_t025_stop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.751 | 0.719 | 873 | 1.215 |
| r3_t025_nostop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.763 | 0.700 | 942 | 1.129 |
| r3_t05_stop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.707 | 0.750 | 696 | 1.588 |
| r3_t05_nostop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.720 | 0.740 | 731 | 1.530 |
| r3_t075_stop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.645 | 0.767 | 494 | 1.881 |
| r3_t075_nostop | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.645 | 0.767 | 494 | 1.881 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_review3, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_review3, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run dev_review3, n=57 questions.*

| Category | n | v2_rules R@5 | f10_t01 R@5 | r3_t00_stop R@5 | r3_t00_nostop R@5 | r3_t025_stop R@5 | r3_t025_nostop R@5 | r3_t05_stop R@5 | r3_t05_nostop R@5 | r3_t075_stop R@5 | r3_t075_nostop R@5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Chart | 14 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |
| Pure-text | 9 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 |
| Table | 11 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |

## Latency

*Mean latency per question on CPU. Run dev_review3, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| v2_rules | 0.37 | 1.74 | 2.22 | – |
| f10_t01 | 0.11 | 1.59 | 1.78 | – |
| r3_t00_stop | 0.11 | 1.62 | 1.82 | – |
| r3_t00_nostop | 0.12 | 1.66 | 1.86 | – |
| r3_t025_stop | 0.05 | 0.65 | 0.73 | – |
| r3_t025_nostop | 0.05 | 0.78 | 0.87 | – |
| r3_t05_stop | 0.06 | 0.90 | 1.01 | – |
| r3_t05_nostop | 0.08 | 1.15 | 1.29 | – |
| r3_t075_stop | 0.09 | 1.24 | 1.39 | – |
| r3_t075_nostop | 0.10 | 1.36 | 1.51 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_review3.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_review3.*
