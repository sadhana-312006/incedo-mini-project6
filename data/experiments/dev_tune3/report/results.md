# Results — run `dev_tune3`

Generated 2026-09-28T16:22:42 from `data/experiments/dev_tune3`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_tune3, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B3_hybrid | baseline | 0.693 | 0.375 | 0.675 | 0.645 | 0.767 | 0.693 | 0.375 | 1387 | 0.506 |
| C | variant | 0.820 | 0.270 | 0.775 | 0.759 | 0.868 | 0.718 | 0.450 | 1278 | 0.648 |
| C_S3 | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| C_S3_F1 | variant | 0.818 | 0.275 | 0.800 | 0.779 | 0.880 | 0.773 | 0.521 | 1363 | 0.610 |
| C_S3_F2 | variant | 0.792 | 0.280 | 0.792 | 0.761 | 0.902 | 0.764 | 0.475 | 1514 | 0.548 |
| C_S3_F1_F2 | variant | 0.772 | 0.270 | 0.776 | 0.742 | 0.890 | 0.752 | 0.485 | 1521 | 0.535 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_tune3, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_tune3, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run dev_tune3, n=57 questions.*

| Category | n | B3_hybrid R@5 | C R@5 | C_S3 R@5 | C_S3_F1 R@5 | C_S3_F2 R@5 | C_S3_F1_F2 R@5 |
|---|---|---|---|---|---|---|---|
| Chart | 14 | 0.821 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.000 | 0.500 | 0.500 | 0.000 | 0.500 | 0.000 |
| Pure-text | 9 | 0.506 | 0.906 | 0.906 | 0.938 | 0.938 | 0.938 |
| Table | 11 | 0.817 | 0.883 | 0.883 | 0.800 | 0.750 | 0.717 |
| Unanswerable | 17 | 0.250 | 0.250 | 0.500 | 0.500 | 0.250 | 0.250 |

## Latency

*Mean latency per question on CPU. Run dev_tune3, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B3_hybrid | – | 0.84 | 1.05 | – |
| C | 0.06 | 0.85 | 0.97 | – |
| C_S3 | 0.06 | 0.85 | 0.96 | – |
| C_S3_F1 | 0.06 | 1.24 | 1.34 | – |
| C_S3_F2 | 0.05 | 5.19 | 5.29 | – |
| C_S3_F1_F2 | 0.05 | 6.94 | 7.04 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_tune3.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_tune3.*
