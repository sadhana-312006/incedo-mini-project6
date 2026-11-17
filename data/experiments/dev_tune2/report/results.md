# Results — run `dev_tune2`

Generated 2026-09-28T16:05:53 from `data/experiments/dev_tune2`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_tune2, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B3_hybrid | baseline | 0.693 | 0.375 | 0.675 | 0.645 | 0.767 | 0.693 | 0.375 | 1387 | 0.506 |
| a0.25_b800_k4 | variant | 0.820 | 0.270 | 0.775 | 0.759 | 0.868 | 0.706 | 0.487 | 905 | 0.828 |
| a0.25_b800_k5 | variant | 0.820 | 0.270 | 0.775 | 0.759 | 0.868 | 0.718 | 0.475 | 1071 | 0.747 |
| a0.25_b1100_k4 | variant | 0.820 | 0.270 | 0.775 | 0.759 | 0.868 | 0.681 | 0.483 | 1082 | 0.689 |
| a0.25_b1100_k5 | variant | 0.820 | 0.270 | 0.775 | 0.759 | 0.868 | 0.718 | 0.450 | 1278 | 0.648 |
| a0.5_b800_k4 | variant | 0.820 | 0.270 | 0.789 | 0.770 | 0.905 | 0.706 | 0.537 | 939 | 0.802 |
| a0.5_b800_k5 | variant | 0.820 | 0.270 | 0.789 | 0.770 | 0.905 | 0.718 | 0.505 | 1128 | 0.714 |
| a0.5_b1100_k4 | variant | 0.820 | 0.270 | 0.789 | 0.770 | 0.905 | 0.706 | 0.519 | 1123 | 0.687 |
| a0.5_b1100_k5 | variant | 0.820 | 0.270 | 0.789 | 0.770 | 0.905 | 0.718 | 0.474 | 1322 | 0.621 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_tune2, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_tune2, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run dev_tune2, n=57 questions.*

| Category | n | B3_hybrid R@5 | a0.25_b800_k4 R@5 | a0.25_b800_k5 R@5 | a0.25_b1100_k4 R@5 | a0.25_b1100_k5 R@5 | a0.5_b800_k4 R@5 | a0.5_b800_k5 R@5 | a0.5_b1100_k4 R@5 | a0.5_b1100_k5 R@5 |
|---|---|---|---|---|---|---|---|---|---|---|
| Chart | 14 | 0.821 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.000 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |
| Pure-text | 9 | 0.506 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 |
| Table | 11 | 0.817 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 |

## Latency

*Mean latency per question on CPU. Run dev_tune2, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B3_hybrid | – | 0.93 | 1.15 | – |
| a0.25_b800_k4 | 0.06 | 0.79 | 0.90 | – |
| a0.25_b800_k5 | 0.06 | 0.75 | 0.85 | – |
| a0.25_b1100_k4 | 0.06 | 0.74 | 0.85 | – |
| a0.25_b1100_k5 | 0.06 | 0.74 | 0.84 | – |
| a0.5_b800_k4 | 0.05 | 0.75 | 0.85 | – |
| a0.5_b800_k5 | 0.06 | 0.75 | 0.86 | – |
| a0.5_b1100_k4 | 0.06 | 0.77 | 0.87 | – |
| a0.5_b1100_k5 | 0.06 | 0.76 | 0.86 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_tune2.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_tune2.*
