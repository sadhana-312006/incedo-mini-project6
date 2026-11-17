# Results — run `dev_marginal`

Generated 2026-10-14T12:41:31 from `data/experiments/dev_marginal`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_marginal, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_rules | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |
| m_t00_link | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.778 | 0.541 | 1306 | 0.680 |
| m_t00_nolink | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.778 | 0.541 | 1306 | 0.680 |
| m_t01_link | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.778 | 0.568 | 1232 | 0.789 |
| m_t01_nolink | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.778 | 0.568 | 1232 | 0.789 |
| m_t02_link | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.766 | 0.622 | 1120 | 0.945 |
| m_t02_nolink | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.766 | 0.622 | 1120 | 0.945 |
| m_t03_link | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.741 | 0.653 | 1043 | 1.090 |
| m_t03_nolink | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.741 | 0.653 | 1043 | 1.090 |
| m_t04_link | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.728 | 0.693 | 908 | 1.277 |
| m_t04_nolink | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.728 | 0.693 | 908 | 1.277 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_marginal, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_marginal, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run dev_marginal, n=57 questions.*

| Category | n | v2_rules R@5 | m_t00_link R@5 | m_t00_nolink R@5 | m_t01_link R@5 | m_t01_nolink R@5 | m_t02_link R@5 | m_t02_nolink R@5 | m_t03_link R@5 | m_t03_nolink R@5 | m_t04_link R@5 | m_t04_nolink R@5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Chart | 14 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 | 0.871 |
| Figure | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| Layout | 1 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |
| Pure-text | 9 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 | 0.906 |
| Table | 11 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 | 0.883 |
| Unanswerable | 17 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |

## Latency

*Mean latency per question on CPU. Run dev_marginal, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| v2_rules | 0.22 | 0.82 | 1.10 | – |
| m_t00_link | 0.08 | 1.07 | 1.20 | – |
| m_t00_nolink | 0.10 | 1.30 | 1.46 | – |
| m_t01_link | 0.10 | 1.41 | 1.57 | – |
| m_t01_nolink | 0.11 | 1.45 | 1.61 | – |
| m_t02_link | 0.11 | 1.51 | 1.68 | – |
| m_t02_nolink | 0.12 | 1.49 | 1.67 | – |
| m_t03_link | 0.11 | 1.48 | 1.66 | – |
| m_t03_nolink | 0.11 | 1.44 | 1.61 | – |
| m_t04_link | 0.11 | 1.51 | 1.68 | – |
| m_t04_nolink | 0.11 | 1.51 | 1.68 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_marginal.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_marginal.*
