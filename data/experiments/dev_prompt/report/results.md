# Results — run `dev_prompt`

Generated 2026-10-03T13:50:41 from `data/experiments/dev_prompt`. Questions: 57. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run dev_prompt, n=57 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_prompt3 | variant | 0.845 | 0.275 | 0.833 | 0.807 | 0.893 | 0.793 | 0.500 | 1353 | 0.681 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run dev_prompt, n=57 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run dev_prompt, n=57 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_prompt3 | 0.281 | [0.175, 0.404] | 0.256 | 0.385 | 0.333 | 0.676 | – | – | – | 32.6 |

## By Category

*Recall@5 by evidence modality of the question. Run dev_prompt, n=57 questions.*

| Category | n | v2_prompt3 R@5 |
|---|---|---|
| Chart | 14 | 0.871 |
| Figure | 5 | 1.000 |
| Layout | 1 | 0.500 |
| Pure-text | 9 | 0.906 |
| Table | 11 | 0.883 |
| Unanswerable | 17 | 0.500 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run dev_prompt, n=57 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| v2_prompt1 | 42 | 3 (7%) | 14 (33%) | 24 (57%) | 1 (2%) | 0 (0%) |
| v2_prompt2 | 42 | 4 (10%) | 13 (31%) | 24 (57%) | 1 (2%) | 0 (0%) |
| v2_prompt0 | 42 | 0 (0%) | 14 (33%) | 25 (60%) | 1 (2%) | 2 (5%) |
| v2_prompt3 | 42 | 11 (26%) | 9 (21%) | 21 (50%) | 1 (2%) | 0 (0%) |

## Latency

*Mean latency per question on CPU. Run dev_prompt, n=57 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| v2_prompt3 | 0.22 | 0.74 | 1.03 | 32.6 |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run dev_prompt.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run dev_prompt.*
