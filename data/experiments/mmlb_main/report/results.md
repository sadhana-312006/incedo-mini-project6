# Results — run `mmlb_main`

Generated 2026-09-28T18:08:56 from `data/experiments/mmlb_main`. Questions: 109. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_main, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B1_naive | baseline | 0.627 | 0.336 | 0.640 | 0.582 | 0.777 | 0.627 | 0.336 | 1359 | 0.485 |
| B2_dense_rerank | baseline | 0.688 | 0.360 | 0.688 | 0.631 | 0.814 | 0.688 | 0.360 | 1316 | 0.561 |
| B3_hybrid | baseline | 0.676 | 0.360 | 0.699 | 0.633 | 0.808 | 0.676 | 0.360 | 1316 | 0.559 |
| B4_structured_topk | baseline | 0.712 | 0.474 | 0.701 | 0.645 | 0.814 | 0.712 | 0.474 | 903 | 0.952 |
| StructRAG | structrag | 0.739 | 0.412 | 0.700 | 0.665 | 0.833 | 0.596 | 0.400 | 841 | 0.880 |
| A_no_bm25 | ablation | 0.742 | 0.431 | 0.694 | 0.661 | 0.839 | 0.602 | 0.408 | 835 | 0.873 |
| A_no_modality | ablation | 0.739 | 0.410 | 0.700 | 0.665 | 0.821 | 0.596 | 0.398 | 837 | 0.880 |
| A_no_structural_ref | ablation | 0.739 | 0.412 | 0.700 | 0.665 | 0.833 | 0.596 | 0.400 | 841 | 0.880 |
| A_no_rrf | ablation | 0.725 | 0.421 | 0.684 | 0.648 | 0.839 | 0.590 | 0.408 | 853 | 0.874 |
| A_no_rerank | ablation | 0.697 | 0.364 | 0.646 | 0.618 | 0.812 | 0.774 | 0.328 | 1439 | 0.654 |
| A_no_id_bonus | ablation | 0.727 | 0.407 | 0.688 | 0.653 | 0.821 | 0.596 | 0.399 | 842 | 0.880 |
| A_no_promotion | ablation | 0.709 | 0.471 | 0.701 | 0.650 | 0.801 | 0.578 | 0.451 | 786 | 0.872 |
| A_no_expansion | ablation | 0.739 | 0.412 | 0.700 | 0.665 | 0.833 | 0.613 | 0.410 | 799 | 0.977 |
| A_no_adaptive | ablation | 0.739 | 0.412 | 0.700 | 0.665 | 0.833 | 0.773 | 0.371 | 1652 | 0.594 |
| A_no_table_rows | ablation | 0.737 | 0.424 | 0.691 | 0.660 | 0.833 | 0.600 | 0.399 | 816 | 0.890 |
| A_no_context_text | ablation | 0.762 | 0.398 | 0.721 | 0.690 | 0.841 | 0.596 | 0.398 | 864 | 0.849 |
| A_no_image_description | ablation | 0.719 | 0.407 | 0.684 | 0.649 | 0.808 | 0.584 | 0.398 | 839 | 0.873 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_main, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|
| A_no_bm25 | Without BM25 lexical channel | 0.003 | -0.004 | 0.006 | -6 | 1.000 |
| A_no_modality | Without table and image candidate channels | 0.000 | 0.000 | 0.000 | -4 | 1.000 |
| A_no_structural_ref | Without structural reference channel (Table N / Fig. N lookup) | 0.000 | 0.000 | 0.000 | 0 | 1.000 |
| A_no_rrf | Round-robin interleaving instead of reciprocal rank fusion | -0.014 | -0.017 | -0.006 | 12 | 0.506 |
| A_no_rerank | Without cross-encoder reranking (fused order) | -0.041 | -0.047 | 0.179 | 598 | 0.271 |
| A_no_id_bonus | Without exact-identifier rerank bonus | -0.012 | -0.012 | 0.000 | 1 | 1.000 |
| A_no_promotion | Without row/caption promotion to parent table/figure | -0.030 | -0.014 | -0.018 | -55 | 0.054 |
| A_no_expansion | Without structural expansion | 0.000 | 0.000 | 0.018 | -42 | 1.000 |
| A_no_adaptive | Plain top-8 instead of adaptive evidence selection | 0.000 | 0.000 | 0.177 | 811 | 1.000 |
| A_no_table_rows | Without table-row elements | -0.002 | -0.005 | 0.004 | -25 | 1.000 |
| A_no_context_text | Elements embedded and BM25-indexed as raw content (no section path / caption / context prefix) | 0.023 | 0.025 | 0.000 | 23 | 0.185 |
| A_no_image_description | Figures indexed without the vision-model description (caption + OCR + context only) | -0.020 | -0.016 | -0.012 | -2 | 0.517 |

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_main, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_main, n=109 questions.*

| Category | n | B1_naive R@5 | B2_dense_rerank R@5 | B3_hybrid R@5 | B4_structured_topk R@5 | StructRAG R@5 |
|---|---|---|---|---|---|---|
| Chart | 20 | 0.775 | 0.770 | 0.720 | 0.787 | 0.787 |
| Figure | 15 | 0.389 | 0.567 | 0.533 | 0.444 | 0.533 |
| Layout | 6 | 0.400 | 0.492 | 0.492 | 0.600 | 0.675 |
| Pure-text | 22 | 0.496 | 0.655 | 0.701 | 0.716 | 0.716 |
| Table | 19 | 0.842 | 0.816 | 0.789 | 0.842 | 0.868 |
| Unanswerable | 27 | 1.000 | 0.500 | 0.500 | 1.000 | 1.000 |

## Latency

*Mean latency per question on CPU. Run mmlb_main, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B1_naive | – | 0.00 | 3.28 | – |
| B2_dense_rerank | – | 1.51 | 1.64 | – |
| B3_hybrid | – | 2.02 | 2.14 | – |
| B4_structured_topk | 0.05 | 1.15 | 1.23 | – |
| StructRAG | 0.05 | 1.19 | 1.27 | – |
| A_no_bm25 | 0.07 | 1.32 | 1.42 | – |
| A_no_modality | 0.08 | 1.66 | 1.78 | – |
| A_no_structural_ref | 0.12 | 2.20 | 2.36 | – |
| A_no_rrf | 0.12 | 2.30 | 2.47 | – |
| A_no_rerank | 0.11 | 0.00 | 0.16 | – |
| A_no_id_bonus | 0.12 | 2.21 | 2.38 | – |
| A_no_promotion | 0.12 | 2.19 | 2.35 | – |
| A_no_expansion | 0.12 | 2.19 | 2.36 | – |
| A_no_adaptive | 0.12 | 2.21 | 2.38 | – |
| A_no_table_rows | 0.14 | 2.34 | 2.53 | – |
| A_no_context_text | 0.12 | 2.24 | 7.34 | – |
| A_no_image_description | 0.11 | 2.15 | 3.23 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B1_naive | recall@5 | 84 | 0.112 | [0.036, 0.190] | 0.005 |
| B1_naive | ndcg@5 | 84 | 0.083 | [0.004, 0.160] | 0.038 |
| B1_naive | mrr@5 | 84 | 0.060 | [-0.023, 0.143] | 0.159 |
| B1_naive | context_recall | 84 | -0.031 | [-0.116, 0.056] | 0.487 |
| B1_naive | context_answer_hit | 0 | – | – | – |
| B1_naive | context_tokens | 109 | -518.193 | [-629.055, -407.404] | 0.000 |
| B2_dense_rerank | recall@5 | 84 | 0.051 | [-0.014, 0.117] | 0.113 |
| B2_dense_rerank | ndcg@5 | 84 | 0.033 | [-0.023, 0.094] | 0.246 |
| B2_dense_rerank | mrr@5 | 84 | 0.013 | [-0.051, 0.078] | 0.708 |
| B2_dense_rerank | context_recall | 84 | -0.092 | [-0.172, -0.014] | 0.022 |
| B2_dense_rerank | context_answer_hit | 0 | – | – | – |
| B2_dense_rerank | context_tokens | 109 | -475.303 | [-581.083, -376.468] | 0.000 |
| B3_hybrid | recall@5 | 84 | 0.063 | [0.013, 0.119] | 0.022 |
| B3_hybrid | ndcg@5 | 84 | 0.032 | [-0.020, 0.088] | 0.244 |
| B3_hybrid | mrr@5 | 84 | 0.001 | [-0.061, 0.066] | 0.973 |
| B3_hybrid | context_recall | 84 | -0.080 | [-0.159, -0.003] | 0.047 |
| B3_hybrid | context_answer_hit | 0 | – | – | – |
| B3_hybrid | context_tokens | 109 | -474.477 | [-579.817, -375.376] | 0.000 |
| B4_structured_topk | recall@5 | 84 | 0.027 | [-0.006, 0.065] | 0.173 |
| B4_structured_topk | ndcg@5 | 84 | 0.020 | [-0.008, 0.053] | 0.247 |
| B4_structured_topk | mrr@5 | 84 | -0.000 | [-0.036, 0.038] | 1.000 |
| B4_structured_topk | context_recall | 84 | -0.116 | [-0.188, -0.052] | 0.002 |
| B4_structured_topk | context_answer_hit | 0 | – | – | – |
| B4_structured_topk | context_tokens | 109 | -61.642 | [-199.532, 73.211] | 0.387 |
| A_no_bm25 | recall@5 | 84 | -0.003 | [-0.042, 0.036] | 1.000 |
| A_no_bm25 | ndcg@5 | 84 | 0.004 | [-0.025, 0.037] | 0.828 |
| A_no_bm25 | mrr@5 | 84 | 0.006 | [-0.025, 0.041] | 0.789 |
| A_no_bm25 | context_recall | 84 | -0.006 | [-0.024, 0.012] | 1.000 |
| A_no_bm25 | context_answer_hit | 0 | – | – | – |
| A_no_bm25 | context_tokens | 109 | 5.872 | [-31.606, 45.881] | 0.765 |
| A_no_modality | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | context_answer_hit | 0 | – | – | – |
| A_no_modality | context_tokens | 109 | 3.890 | [-0.560, 9.514] | 0.223 |
| A_no_structural_ref | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_answer_hit | 0 | – | – | – |
| A_no_structural_ref | context_tokens | 109 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | recall@5 | 84 | 0.014 | [-0.008, 0.048] | 0.506 |
| A_no_rrf | ndcg@5 | 84 | 0.017 | [-0.004, 0.048] | 0.251 |
| A_no_rrf | mrr@5 | 84 | 0.016 | [-0.003, 0.047] | 0.497 |
| A_no_rrf | context_recall | 84 | 0.006 | [-0.024, 0.042] | 1.000 |
| A_no_rrf | context_answer_hit | 0 | – | – | – |
| A_no_rrf | context_tokens | 109 | -12.468 | [-36.477, 8.624] | 0.308 |
| A_no_rerank | recall@5 | 84 | 0.041 | [-0.028, 0.117] | 0.271 |
| A_no_rerank | ndcg@5 | 84 | 0.047 | [-0.015, 0.116] | 0.156 |
| A_no_rerank | mrr@5 | 84 | 0.055 | [-0.015, 0.131] | 0.142 |
| A_no_rerank | context_recall | 84 | -0.179 | [-0.260, -0.095] | 0.000 |
| A_no_rerank | context_answer_hit | 0 | – | – | – |
| A_no_rerank | context_tokens | 109 | -597.881 | [-750.147, -466.963] | 0.000 |
| A_no_id_bonus | recall@5 | 84 | 0.012 | [0.000, 0.036] | 1.000 |
| A_no_id_bonus | ndcg@5 | 84 | 0.012 | [0.000, 0.036] | 1.000 |
| A_no_id_bonus | mrr@5 | 84 | 0.012 | [0.000, 0.036] | 1.000 |
| A_no_id_bonus | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | context_answer_hit | 0 | – | – | – |
| A_no_id_bonus | context_tokens | 109 | -0.505 | [-1.505, 0.000] | 0.491 |
| A_no_promotion | recall@5 | 84 | 0.030 | [0.006, 0.062] | 0.054 |
| A_no_promotion | ndcg@5 | 84 | 0.014 | [-0.006, 0.037] | 0.216 |
| A_no_promotion | mrr@5 | 84 | -0.001 | [-0.024, 0.020] | 1.000 |
| A_no_promotion | context_recall | 84 | 0.018 | [0.000, 0.048] | 0.490 |
| A_no_promotion | context_answer_hit | 0 | – | – | – |
| A_no_promotion | context_tokens | 109 | 55.193 | [1.321, 119.009] | 0.053 |
| A_no_expansion | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | context_recall | 84 | -0.018 | [-0.054, 0.006] | 0.494 |
| A_no_expansion | context_answer_hit | 0 | – | – | – |
| A_no_expansion | context_tokens | 109 | 41.651 | [13.193, 73.872] | 0.005 |
| A_no_adaptive | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | context_recall | 84 | -0.177 | [-0.248, -0.113] | 0.000 |
| A_no_adaptive | context_answer_hit | 0 | – | – | – |
| A_no_adaptive | context_tokens | 109 | -810.881 | [-978.083, -654.532] | 0.000 |
| A_no_table_rows | recall@5 | 84 | 0.002 | [-0.024, 0.032] | 1.000 |
| A_no_table_rows | ndcg@5 | 84 | 0.005 | [-0.012, 0.025] | 0.684 |
| A_no_table_rows | mrr@5 | 84 | 0.009 | [-0.006, 0.032] | 0.512 |
| A_no_table_rows | context_recall | 84 | -0.004 | [-0.012, 0.000] | 1.000 |
| A_no_table_rows | context_answer_hit | 0 | – | – | – |
| A_no_table_rows | context_tokens | 109 | 25.367 | [-10.468, 76.761] | 0.334 |
| A_no_context_text | recall@5 | 84 | -0.023 | [-0.056, 0.006] | 0.185 |
| A_no_context_text | ndcg@5 | 84 | -0.025 | [-0.048, -0.003] | 0.039 |
| A_no_context_text | mrr@5 | 84 | -0.021 | [-0.047, 0.004] | 0.115 |
| A_no_context_text | context_recall | 84 | 0.000 | [-0.024, 0.024] | 1.000 |
| A_no_context_text | context_answer_hit | 0 | – | – | – |
| A_no_context_text | context_tokens | 109 | -23.468 | [-60.670, 9.321] | 0.191 |
| A_no_image_description | recall@5 | 84 | 0.020 | [-0.008, 0.060] | 0.517 |
| A_no_image_description | ndcg@5 | 84 | 0.016 | [-0.004, 0.045] | 0.517 |
| A_no_image_description | mrr@5 | 84 | 0.016 | [0.000, 0.044] | 0.517 |
| A_no_image_description | context_recall | 84 | 0.012 | [0.000, 0.036] | 1.000 |
| A_no_image_description | context_answer_hit | 0 | – | – | – |
| A_no_image_description | context_tokens | 109 | 2.321 | [-13.963, 19.532] | 0.790 |

![ablations](figures/ablations.png)

*Change in Recall@5 and context recall when each component is removed. Run mmlb_main.*

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_main.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_main.*
