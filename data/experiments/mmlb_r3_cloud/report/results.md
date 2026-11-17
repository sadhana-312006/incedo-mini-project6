# Results — run `mmlb_r3_cloud`

Generated 2026-10-15T08:47:54 from `data/experiments/mmlb_r3_cloud`. Questions: 109. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_r3_cloud, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| B0_bm25 | baseline | 0.709 | 0.345 | 0.674 | 0.642 | 0.788 | 0.709 | 0.359 | 1259 | 0.621 |
| B2_dense_rerank | baseline | 0.688 | 0.360 | 0.688 | 0.631 | 0.814 | 0.688 | 0.360 | 1316 | 0.561 |
| B3_hybrid | baseline | 0.676 | 0.360 | 0.699 | 0.633 | 0.808 | 0.676 | 0.360 | 1316 | 0.559 |
| A_no_adaptive | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.731 | 0.482 | 1590 | 0.539 |
| StructRAG_marginal | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.713 | 0.510 | 1077 | 1.039 |
| StructRAG_review3 | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.708 | 0.533 | 888 | 1.071 |
| R3_no_relevance | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.669 | 0.598 | 642 | 1.466 |
| R3_no_structural | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.685 | 0.549 | 715 | 1.314 |
| R3_no_coherence | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.702 | 0.527 | 850 | 1.159 |
| R3_no_modality | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.708 | 0.533 | 877 | 1.071 |
| R3_no_utility | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.692 | 0.539 | 777 | 1.159 |
| R3_no_complementarity | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.682 | 0.560 | 838 | 1.103 |
| R3_no_redundancy | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.727 | 0.505 | 1038 | 0.941 |
| R3_no_cost | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.744 | 0.456 | 1309 | 0.721 |
| R3_no_adaptive_stop | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.745 | 0.421 | 1221 | 0.701 |
| R3_plus_sufficiency_stop | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.696 | 0.538 | 864 | 1.107 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_r3_cloud, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|
| A_no_adaptive | Plain top-k instead of gate/margin/redundancy/budget selection | 0.000 | 0.000 | 0.006 | 259 | 1.000 |
| R3_no_relevance | Review 3 selector without the element relevance term | 0.000 | 0.000 | -0.057 | -688 | 1.000 |
| R3_no_structural | Review 3 selector without the structural (region) relevance term | 0.000 | 0.000 | -0.041 | -616 | 1.000 |
| R3_no_coherence | Review 3 selector without the coherence term | 0.000 | 0.000 | -0.024 | -481 | 1.000 |
| R3_no_modality | Review 3 selector without the modality fit term | 0.000 | 0.000 | -0.018 | -453 | 1.000 |
| R3_no_utility | Review 3 selector without the utility (expected answer type) term | 0.000 | 0.000 | -0.034 | -553 | 1.000 |
| R3_no_complementarity | Review 3 selector without the complementarity term | 0.000 | 0.000 | -0.044 | -492 | 1.000 |
| R3_no_redundancy | Review 3 selector without the redundancy (penalty and duplicate filter) term | 0.000 | 0.000 | 0.001 | -293 | 1.000 |
| R3_no_cost | Review 3 selector without the context cost term | 0.000 | 0.000 | 0.018 | -22 | 1.000 |
| R3_no_adaptive_stop | Review 3 selector without adaptive stopping (fills up to 5 units) | 0.000 | 0.000 | 0.019 | -109 | 1.000 |
| R3_plus_sufficiency_stop | Review 3 selector with the sufficiency stop on (rejected on dev) | 0.000 | 0.000 | -0.030 | -467 | 1.000 |

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_r3_cloud, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| StructRAG | 0.550 | [0.449, 0.642] | 0.506 | 0.500 | 0.885 | 0.759 | – | – | – | 6.7 |
| B0_bm25 | 0.503 | [0.404, 0.595] | 0.456 | 0.421 | 0.923 | 0.819 | – | – | – | 8.2 |
| B2_dense_rerank | 0.511 | [0.418, 0.610] | 0.452 | 0.446 | 0.962 | 0.717 | – | – | – | 7.0 |
| B3_hybrid | 0.527 | [0.436, 0.620] | 0.492 | 0.442 | 0.885 | 0.725 | – | – | – | 7.0 |
| A_no_adaptive | 0.550 | [0.450, 0.642] | 0.506 | 0.500 | 0.885 | 0.752 | – | – | – | 7.2 |
| StructRAG_marginal | 0.521 | [0.422, 0.613] | 0.473 | 0.469 | 0.885 | 0.787 | – | – | – | 7.0 |
| StructRAG_review3 | 0.522 | [0.430, 0.615] | 0.492 | 0.457 | 0.808 | 0.795 | – | – | – | 6.7 |

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_r3_cloud, n=109 questions.*

| Category | n | StructRAG R@5 | B0_bm25 R@5 | B2_dense_rerank R@5 | B3_hybrid R@5 | StructRAG_marginal R@5 | StructRAG_review3 R@5 |
|---|---|---|---|---|---|---|---|
| Chart | 20 | 0.838 | 0.802 | 0.770 | 0.720 | 0.838 | 0.838 |
| Figure | 15 | 0.711 | 0.567 | 0.567 | 0.533 | 0.711 | 0.711 |
| Layout | 6 | 0.675 | 0.533 | 0.492 | 0.492 | 0.675 | 0.675 |
| Pure-text | 22 | 0.826 | 0.697 | 0.655 | 0.701 | 0.826 | 0.826 |
| Table | 19 | 0.895 | 0.816 | 0.816 | 0.789 | 0.895 | 0.895 |
| Unanswerable | 27 | 1.000 | 0.500 | 0.500 | 0.500 | 1.000 | 1.000 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run mmlb_r3_cloud, n=109 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| StructRAG | 83 | 37 (45%) | 9 (11%) | 27 (33%) | 6 (7%) | 4 (5%) |
| B3_hybrid | 83 | 35 (42%) | 10 (12%) | 26 (31%) | 5 (6%) | 7 (8%) |
| B2_dense_rerank | 83 | 31 (37%) | 9 (11%) | 32 (39%) | 4 (5%) | 7 (8%) |
| StructRAG_marginal | 83 | 34 (41%) | 10 (12%) | 30 (36%) | 5 (6%) | 4 (5%) |
| A_no_adaptive | 83 | 37 (45%) | 10 (12%) | 27 (33%) | 5 (6%) | 4 (5%) |
| B0_bm25 | 83 | 31 (37%) | 13 (16%) | 28 (34%) | 2 (2%) | 9 (11%) |
| StructRAG_review3 | 83 | 36 (43%) | 8 (10%) | 30 (36%) | 5 (6%) | 4 (5%) |

## Latency

*Mean latency per question on CPU. Run mmlb_r3_cloud, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| StructRAG | 0.11 | 1.48 | 1.67 | 6.7 |
| B0_bm25 | – | 0.00 | 0.01 | 8.2 |
| B2_dense_rerank | – | 1.39 | 1.51 | 7.0 |
| B3_hybrid | – | 1.85 | 1.96 | 7.0 |
| A_no_adaptive | 0.10 | 1.47 | 1.64 | 7.2 |
| StructRAG_marginal | 0.25 | 1.50 | 1.83 | 7.0 |
| StructRAG_review3 | 0.19 | 1.10 | 1.36 | 6.7 |
| R3_no_relevance | 0.09 | 1.46 | 1.61 | – |
| R3_no_structural | 0.09 | 1.54 | 1.70 | – |
| R3_no_coherence | 0.11 | 1.63 | 1.80 | – |
| R3_no_modality | 0.10 | 1.58 | 1.75 | – |
| R3_no_utility | 0.10 | 1.63 | 1.80 | – |
| R3_no_complementarity | 0.10 | 1.61 | 1.79 | – |
| R3_no_redundancy | 0.11 | 1.68 | 1.85 | – |
| R3_no_cost | 0.09 | 1.60 | 1.76 | – |
| R3_no_adaptive_stop | 0.09 | 1.58 | 1.73 | – |
| R3_plus_sufficiency_stop | 0.09 | 1.54 | 1.69 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B0_bm25 | recall@5 | 84 | 0.108 | [0.044, 0.178] | 0.002 |
| B0_bm25 | ndcg@5 | 84 | 0.096 | [0.033, 0.163] | 0.004 |
| B0_bm25 | mrr@5 | 84 | 0.083 | [0.008, 0.162] | 0.038 |
| B0_bm25 | context_recall | 84 | 0.016 | [-0.046, 0.081] | 0.623 |
| B0_bm25 | context_answer_hit | 69 | 0.000 | [-0.087, 0.087] | 1.000 |
| B0_bm25 | context_tokens | 109 | 72.083 | [-28.890, 181.972] | 0.208 |
| B0_bm25 | accuracy | 109 | 0.047 | [-0.017, 0.112] | 0.184 |
| B2_dense_rerank | recall@5 | 84 | 0.129 | [0.064, 0.200] | 0.001 |
| B2_dense_rerank | ndcg@5 | 84 | 0.106 | [0.048, 0.173] | 0.001 |
| B2_dense_rerank | mrr@5 | 84 | 0.070 | [0.004, 0.141] | 0.053 |
| B2_dense_rerank | context_recall | 84 | 0.038 | [-0.033, 0.109] | 0.305 |
| B2_dense_rerank | context_answer_hit | 69 | 0.043 | [-0.043, 0.130] | 0.517 |
| B2_dense_rerank | context_tokens | 109 | 14.330 | [-82.330, 116.468] | 0.781 |
| B2_dense_rerank | accuracy | 109 | 0.038 | [-0.028, 0.111] | 0.241 |
| B3_hybrid | recall@5 | 84 | 0.141 | [0.087, 0.204] | 0.000 |
| B3_hybrid | ndcg@5 | 84 | 0.105 | [0.051, 0.166] | 0.001 |
| B3_hybrid | mrr@5 | 84 | 0.058 | [-0.006, 0.129] | 0.111 |
| B3_hybrid | context_recall | 84 | 0.050 | [-0.009, 0.112] | 0.125 |
| B3_hybrid | context_answer_hit | 69 | 0.014 | [-0.072, 0.101] | 1.000 |
| B3_hybrid | context_tokens | 109 | 15.156 | [-81.028, 117.174] | 0.778 |
| B3_hybrid | accuracy | 109 | 0.023 | [-0.045, 0.092] | 0.511 |
| A_no_adaptive | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | context_recall | 84 | -0.006 | [-0.055, 0.042] | 0.872 |
| A_no_adaptive | context_answer_hit | 69 | -0.014 | [-0.072, 0.029] | 1.000 |
| A_no_adaptive | context_tokens | 109 | -258.872 | [-352.817, -169.183] | 0.000 |
| A_no_adaptive | accuracy | 109 | 0.000 | [-0.055, 0.055] | 1.000 |
| StructRAG_marginal | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_marginal | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_marginal | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_marginal | context_recall | 84 | 0.013 | [-0.023, 0.041] | 0.533 |
| StructRAG_marginal | context_answer_hit | 69 | 0.043 | [0.000, 0.101] | 0.245 |
| StructRAG_marginal | context_tokens | 109 | 253.450 | [189.587, 323.257] | 0.000 |
| StructRAG_marginal | accuracy | 109 | 0.029 | [0.001, 0.065] | 0.132 |
| StructRAG_review3 | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| StructRAG_review3 | context_recall | 84 | 0.018 | [-0.020, 0.054] | 0.388 |
| StructRAG_review3 | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.062 |
| StructRAG_review3 | context_tokens | 109 | 442.505 | [348.927, 541.358] | 0.000 |
| StructRAG_review3 | accuracy | 109 | 0.028 | [-0.009, 0.073] | 0.387 |
| R3_no_relevance | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_relevance | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_relevance | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_relevance | context_recall | 84 | 0.057 | [0.007, 0.106] | 0.038 |
| R3_no_relevance | context_answer_hit | 69 | 0.145 | [0.072, 0.232] | 0.002 |
| R3_no_relevance | context_tokens | 109 | 688.165 | [570.743, 807.486] | 0.000 |
| R3_no_structural | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_structural | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_structural | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_structural | context_recall | 84 | 0.041 | [-0.002, 0.082] | 0.074 |
| R3_no_structural | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.062 |
| R3_no_structural | context_tokens | 109 | 616.110 | [505.624, 732.872] | 0.000 |
| R3_no_coherence | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_coherence | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_coherence | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_coherence | context_recall | 84 | 0.024 | [-0.014, 0.062] | 0.267 |
| R3_no_coherence | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.062 |
| R3_no_coherence | context_tokens | 109 | 480.780 | [386.358, 580.266] | 0.000 |
| R3_no_modality | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_modality | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_modality | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_modality | context_recall | 84 | 0.018 | [-0.020, 0.054] | 0.388 |
| R3_no_modality | context_answer_hit | 69 | 0.087 | [0.029, 0.159] | 0.032 |
| R3_no_modality | context_tokens | 109 | 453.330 | [351.321, 561.688] | 0.000 |
| R3_no_utility | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_utility | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_utility | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_utility | context_recall | 84 | 0.034 | [-0.008, 0.076] | 0.134 |
| R3_no_utility | context_answer_hit | 69 | 0.087 | [0.029, 0.159] | 0.029 |
| R3_no_utility | context_tokens | 109 | 553.367 | [454.165, 658.422] | 0.000 |
| R3_no_complementarity | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_complementarity | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_complementarity | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_complementarity | context_recall | 84 | 0.044 | [-0.001, 0.087] | 0.053 |
| R3_no_complementarity | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.062 |
| R3_no_complementarity | context_tokens | 109 | 492.376 | [387.248, 599.284] | 0.000 |
| R3_no_redundancy | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_redundancy | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_redundancy | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_redundancy | context_recall | 84 | -0.001 | [-0.045, 0.040] | 1.000 |
| R3_no_redundancy | context_answer_hit | 69 | 0.058 | [0.014, 0.116] | 0.123 |
| R3_no_redundancy | context_tokens | 109 | 292.642 | [208.339, 387.550] | 0.000 |
| R3_no_cost | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_cost | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_cost | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_cost | context_recall | 84 | -0.018 | [-0.052, 0.008] | 0.287 |
| R3_no_cost | context_answer_hit | 69 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_cost | context_tokens | 109 | 22.055 | [-31.028, 84.046] | 0.470 |
| R3_no_adaptive_stop | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_adaptive_stop | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_adaptive_stop | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_no_adaptive_stop | context_recall | 84 | -0.019 | [-0.051, 0.004] | 0.245 |
| R3_no_adaptive_stop | context_answer_hit | 69 | 0.029 | [0.000, 0.072] | 0.495 |
| R3_no_adaptive_stop | context_tokens | 109 | 109.413 | [36.294, 187.541] | 0.004 |
| R3_plus_sufficiency_stop | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_plus_sufficiency_stop | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_plus_sufficiency_stop | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| R3_plus_sufficiency_stop | context_recall | 84 | 0.030 | [-0.012, 0.072] | 0.200 |
| R3_plus_sufficiency_stop | context_answer_hit | 69 | 0.087 | [0.029, 0.159] | 0.031 |
| R3_plus_sufficiency_stop | context_tokens | 109 | 466.569 | [373.202, 567.743] | 0.000 |

![ablations](figures/ablations.png)

*Change in Recall@5 and context recall when each component is removed. Run mmlb_r3_cloud.*

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_r3_cloud.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_r3_cloud.*
