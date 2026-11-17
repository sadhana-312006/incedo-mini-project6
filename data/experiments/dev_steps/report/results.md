# Results — run `dev_steps`

Generated 2026-09-28T15:37:13 from `data/experiments/dev_steps`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_steps, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B3_hybrid | baseline | 0.693 | 0.375 | 0.675 | 0.645 | 0.767 | 0.693 | 0.375 | 1387 | 0.506 |
| StructRAG | structrag | 0.771 | 0.505 | 0.759 | 0.714 | 0.831 | 0.695 | 0.479 | 1050 | 0.854 |
| s2_F3 | variant | 0.771 | 0.505 | 0.759 | 0.714 | 0.831 | 0.700 | 0.442 | 1169 | 0.672 |
| s3_S2 | variant | 0.743 | 0.620 | 0.775 | 0.709 | 0.817 | 0.708 | 0.549 | 1208 | 0.675 |
| s4_S2_F4 | variant | 0.743 | 0.620 | 0.775 | 0.709 | 0.817 | 0.778 | 0.380 | 2325 | 0.475 |
| s4b_F4_only | variant | 0.771 | 0.505 | 0.759 | 0.714 | 0.831 | 0.770 | 0.360 | 2362 | 0.445 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_steps, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_steps, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run dev_steps, n=57 questions.*

| Category | n | B3_hybrid R@5 | StructRAG R@5 | s2_F3 R@5 | s3_S2 R@5 | s4_S2_F4 R@5 | s4b_F4_only R@5 |
|---|---|---|---|---|---|---|---|
| Chart | 14 | 0.821 | 0.836 | 0.836 | 0.800 | 0.800 | 0.836 |
| Figure | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.000 | 0.500 | 0.500 | 0.000 | 0.000 | 0.500 |
| Pure-text | 9 | 0.506 | 0.725 | 0.725 | 0.713 | 0.713 | 0.725 |
| Table | 11 | 0.817 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 | 0.250 |

## Latency

*Mean latency per question on CPU. Run dev_steps, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B3_hybrid | – | 1.08 | 2.50 | – |
| StructRAG | 0.07 | 1.12 | 1.23 | – |
| s2_F3 | 0.06 | 1.17 | 1.27 | – |
| s3_S2 | 0.18 | 0.82 | 1.06 | – |
| s4_S2_F4 | 0.05 | 0.86 | 0.96 | – |
| s4b_F4_only | 0.05 | 0.92 | 1.01 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B3_hybrid | recall@5 | 40 | 0.078 | [0.006, 0.166] | 0.085 |
| B3_hybrid | ndcg@5 | 40 | 0.068 | [-0.018, 0.163] | 0.159 |
| B3_hybrid | mrr@5 | 40 | 0.084 | [-0.025, 0.195] | 0.150 |
| B3_hybrid | context_recall | 40 | 0.002 | [-0.124, 0.125] | 1.000 |
| B3_hybrid | context_answer_hit | 42 | -0.071 | [-0.214, 0.048] | 0.514 |
| B3_hybrid | context_tokens | 57 | -336.526 | [-472.544, -197.561] | 0.000 |
| s2_F3 | recall@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s2_F3 | ndcg@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s2_F3 | mrr@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s2_F3 | context_recall | 40 | -0.005 | [-0.015, 0.000] | 1.000 |
| s2_F3 | context_answer_hit | 42 | -0.071 | [-0.167, 0.000] | 0.252 |
| s2_F3 | context_tokens | 57 | -118.175 | [-214.140, -39.246] | 0.002 |
| s3_S2 | recall@5 | 40 | 0.028 | [0.000, 0.068] | 0.249 |
| s3_S2 | ndcg@5 | 40 | 0.005 | [-0.028, 0.035] | 0.762 |
| s3_S2 | mrr@5 | 40 | -0.015 | [-0.059, 0.017] | 0.490 |
| s3_S2 | context_recall | 40 | -0.014 | [-0.077, 0.035] | 0.741 |
| s3_S2 | context_answer_hit | 42 | -0.071 | [-0.167, 0.000] | 0.252 |
| s3_S2 | context_tokens | 57 | -157.491 | [-266.860, -64.439] | 0.002 |
| s4_S2_F4 | recall@5 | 40 | 0.028 | [0.000, 0.068] | 0.249 |
| s4_S2_F4 | ndcg@5 | 40 | 0.005 | [-0.028, 0.035] | 0.762 |
| s4_S2_F4 | mrr@5 | 40 | -0.015 | [-0.059, 0.017] | 0.490 |
| s4_S2_F4 | context_recall | 40 | -0.083 | [-0.166, -0.022] | 0.032 |
| s4_S2_F4 | context_answer_hit | 42 | -0.095 | [-0.214, 0.000] | 0.223 |
| s4_S2_F4 | context_tokens | 57 | -1274.895 | [-1561.123, -1014.035] | 0.000 |
| s4b_F4_only | recall@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s4b_F4_only | ndcg@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s4b_F4_only | mrr@5 | 40 | 0.000 | [0.000, 0.000] | 1.000 |
| s4b_F4_only | context_recall | 40 | -0.076 | [-0.159, -0.015] | 0.062 |
| s4b_F4_only | context_answer_hit | 42 | -0.119 | [-0.238, 0.000] | 0.128 |
| s4b_F4_only | context_tokens | 57 | -1311.105 | [-1609.105, -1045.754] | 0.000 |

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_steps.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_steps.*
