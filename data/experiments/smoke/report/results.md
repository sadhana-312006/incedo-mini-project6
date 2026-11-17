# Results — run `smoke`

Generated 2026-09-27T18:06:53 from `data/experiments/smoke`. Questions: 20. Errors logged: 0. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run smoke, n=20 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B1_naive | baseline | 0.556 | 0.212 | 0.450 | 0.464 | 0.709 | 0.556 | 0.212 | 1440 | 0.434 |
| B2_dense_rerank | baseline | 0.531 | 0.213 | 0.458 | 0.456 | 0.713 | 0.531 | 0.213 | 1545 | 0.439 |
| B3_hybrid | baseline | 0.547 | 0.225 | 0.490 | 0.471 | 0.697 | 0.547 | 0.225 | 1566 | 0.431 |
| B4_structured_topk | baseline | 0.647 | 0.413 | 0.627 | 0.584 | 0.672 | 0.647 | 0.413 | 675 | 1.097 |
| StructRAG | structrag | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 842 | 1.290 |
| A_no_bm25 | ablation | 0.691 | 0.400 | 0.656 | 0.637 | 0.719 | 0.500 | 0.397 | 825 | 1.263 |
| A_no_modality | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 842 | 1.290 |
| A_no_structural_ref | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 842 | 1.290 |
| A_no_rrf | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 832 | 1.288 |
| A_no_rerank | ablation | 0.634 | 0.350 | 0.677 | 0.622 | 0.812 | 0.800 | 0.344 | 1753 | 0.702 |
| A_no_id_bonus | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 842 | 1.290 |
| A_no_promotion | ablation | 0.584 | 0.400 | 0.615 | 0.560 | 0.672 | 0.406 | 0.414 | 569 | 1.258 |
| A_no_expansion | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.469 | 0.409 | 728 | 1.543 |
| A_no_adaptive | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.703 | 0.409 | 1860 | 0.625 |
| A_no_table_rows | ablation | 0.691 | 0.400 | 0.656 | 0.637 | 0.719 | 0.500 | 0.386 | 763 | 1.285 |
| A_no_context_text | ablation | 0.659 | 0.338 | 0.688 | 0.643 | 0.688 | 0.500 | 0.393 | 923 | 1.253 |
| A_no_image_description | ablation | 0.659 | 0.362 | 0.656 | 0.620 | 0.688 | 0.500 | 0.397 | 842 | 1.290 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run smoke, n=20 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|
| A_no_bm25 | Without BM25 lexical channel | 0.031 | 0.017 | 0.000 | -17 | 1.000 |
| A_no_modality | Without table and image candidate channels | 0.000 | 0.000 | 0.000 | 0 | 1.000 |
| A_no_structural_ref | Without structural reference channel (Table N / Fig. N lookup) | 0.000 | 0.000 | 0.000 | 0 | 1.000 |
| A_no_rrf | Round-robin interleaving instead of reciprocal rank fusion | 0.000 | 0.000 | 0.000 | -11 | 1.000 |
| A_no_rerank | Without cross-encoder reranking (fused order) | -0.025 | 0.001 | 0.300 | 911 | 1.000 |
| A_no_id_bonus | Without exact-identifier rerank bonus | 0.000 | 0.000 | 0.000 | 0 | 1.000 |
| A_no_promotion | Without row/caption promotion to parent table/figure | -0.075 | -0.060 | -0.094 | -273 | 0.490 |
| A_no_expansion | Without structural expansion | 0.000 | 0.000 | -0.031 | -115 | 1.000 |
| A_no_adaptive | Plain top-8 instead of adaptive evidence selection | 0.000 | 0.000 | 0.203 | 1018 | 1.000 |
| A_no_table_rows | Without table-row elements | 0.031 | 0.017 | 0.000 | -80 | 1.000 |
| A_no_context_text | Elements embedded and BM25-indexed as raw content (no section path / caption / context prefix) | 0.000 | 0.023 | 0.000 | 81 | 1.000 |
| A_no_image_description | Figures indexed without the vision-model description (caption + OCR + context only) | 0.000 | 0.000 | 0.000 | 0 | 1.000 |

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run smoke, n=20 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|

## By Category

*Recall@5 by evidence modality of the question. Run smoke, n=20 questions.*

| Category | n | B1_naive R@5 | B2_dense_rerank R@5 | B3_hybrid R@5 | B4_structured_topk R@5 | StructRAG R@5 |
|---|---|---|---|---|---|---|
| Chart | 3 | 0.667 | 0.667 | 0.750 | 0.750 | 0.750 |
| Figure | 2 | 0.000 | 0.000 | 0.000 | 0.500 | 0.500 |
| Layout | 2 | 0.200 | 0.000 | 0.000 | 0.300 | 0.400 |
| Pure-text | 5 | 0.600 | 0.600 | 0.600 | 0.600 | 0.600 |
| Table | 4 | 0.875 | 0.875 | 0.875 | 0.875 | 0.875 |
| Unanswerable | 4 | – | – | – | – | – |

## Latency

*Mean latency per question on CPU. Run smoke, n=20 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B1_naive | – | 0.00 | 1.61 | – |
| B2_dense_rerank | – | 1.06 | 1.10 | – |
| B3_hybrid | – | 0.96 | 1.01 | – |
| B4_structured_topk | 0.05 | 0.87 | 0.96 | – |
| StructRAG | 0.04 | 0.95 | 1.02 | – |
| A_no_bm25 | 0.04 | 0.91 | 0.97 | – |
| A_no_modality | 0.04 | 1.01 | 1.08 | – |
| A_no_structural_ref | 0.04 | 0.97 | 1.04 | – |
| A_no_rrf | 0.04 | 1.13 | 1.20 | – |
| A_no_rerank | 0.04 | 0.00 | 0.07 | – |
| A_no_id_bonus | 0.04 | 1.02 | 1.08 | – |
| A_no_promotion | 0.04 | 1.01 | 1.08 | – |
| A_no_expansion | 0.04 | 1.04 | 1.10 | – |
| A_no_adaptive | 0.04 | 1.02 | 1.09 | – |
| A_no_table_rows | 0.04 | 1.15 | 1.22 | – |
| A_no_context_text | 0.08 | 1.20 | 11.43 | – |
| A_no_image_description | 0.07 | 1.03 | 2.93 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B1_naive | recall@5 | 16 | 0.103 | [0.000, 0.244] | 0.260 |
| B1_naive | ndcg@5 | 16 | 0.156 | [0.001, 0.329] | 0.098 |
| B1_naive | mrr@5 | 16 | 0.206 | [-0.002, 0.435] | 0.115 |
| B1_naive | context_recall | 16 | -0.056 | [-0.212, 0.069] | 0.752 |
| B1_naive | context_tokens | 20 | -597.650 | [-941.000, -264.900] | 0.001 |
| B2_dense_rerank | recall@5 | 16 | 0.128 | [0.000, 0.287] | 0.260 |
| B2_dense_rerank | ndcg@5 | 16 | 0.164 | [0.023, 0.331] | 0.067 |
| B2_dense_rerank | mrr@5 | 16 | 0.198 | [0.021, 0.396] | 0.127 |
| B2_dense_rerank | context_recall | 16 | -0.031 | [-0.188, 0.094] | 1.000 |
| B2_dense_rerank | context_tokens | 20 | -702.850 | [-1201.450, -257.050] | 0.004 |
| B3_hybrid | recall@5 | 16 | 0.113 | [0.000, 0.275] | 0.511 |
| B3_hybrid | ndcg@5 | 16 | 0.149 | [0.008, 0.312] | 0.097 |
| B3_hybrid | mrr@5 | 16 | 0.167 | [0.000, 0.344] | 0.157 |
| B3_hybrid | context_recall | 16 | -0.047 | [-0.188, 0.078] | 0.752 |
| B3_hybrid | context_tokens | 20 | -723.650 | [-1277.500, -242.350] | 0.007 |
| B4_structured_topk | recall@5 | 16 | 0.013 | [0.000, 0.038] | 1.000 |
| B4_structured_topk | ndcg@5 | 16 | 0.036 | [0.000, 0.078] | 0.247 |
| B4_structured_topk | mrr@5 | 16 | 0.029 | [0.000, 0.069] | 0.490 |
| B4_structured_topk | context_recall | 16 | -0.147 | [-0.341, 0.025] | 0.200 |
| B4_structured_topk | context_tokens | 20 | 167.300 | [-180.900, 574.100] | 0.427 |
| A_no_bm25 | recall@5 | 16 | -0.031 | [-0.094, 0.000] | 1.000 |
| A_no_bm25 | ndcg@5 | 16 | -0.017 | [-0.050, 0.000] | 1.000 |
| A_no_bm25 | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_bm25 | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_bm25 | context_tokens | 20 | 17.250 | [-98.900, 165.250] | 0.930 |
| A_no_modality | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | context_tokens | 20 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_tokens | 20 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | context_tokens | 20 | 10.900 | [-3.700, 36.900] | 0.741 |
| A_no_rerank | recall@5 | 16 | 0.025 | [0.000, 0.075] | 1.000 |
| A_no_rerank | ndcg@5 | 16 | -0.001 | [-0.092, 0.089] | 1.000 |
| A_no_rerank | mrr@5 | 16 | -0.021 | [-0.125, 0.083] | 1.000 |
| A_no_rerank | context_recall | 16 | -0.300 | [-0.531, -0.081] | 0.054 |
| A_no_rerank | context_tokens | 20 | -910.900 | [-1411.050, -488.500] | 0.001 |
| A_no_id_bonus | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | context_tokens | 20 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_promotion | recall@5 | 16 | 0.075 | [0.000, 0.200] | 0.490 |
| A_no_promotion | ndcg@5 | 16 | 0.060 | [0.000, 0.145] | 0.247 |
| A_no_promotion | mrr@5 | 16 | 0.042 | [0.000, 0.104] | 0.490 |
| A_no_promotion | context_recall | 16 | 0.094 | [0.000, 0.250] | 0.492 |
| A_no_promotion | context_tokens | 20 | 273.300 | [42.650, 563.450] | 0.047 |
| A_no_expansion | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_expansion | context_recall | 16 | 0.031 | [0.000, 0.094] | 1.000 |
| A_no_expansion | context_tokens | 20 | 114.900 | [21.850, 253.700] | 0.064 |
| A_no_adaptive | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | context_recall | 16 | -0.203 | [-0.391, -0.031] | 0.135 |
| A_no_adaptive | context_tokens | 20 | -1017.500 | [-1524.650, -561.350] | 0.001 |
| A_no_table_rows | recall@5 | 16 | -0.031 | [-0.094, 0.000] | 1.000 |
| A_no_table_rows | ndcg@5 | 16 | -0.017 | [-0.050, 0.000] | 1.000 |
| A_no_table_rows | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_table_rows | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_table_rows | context_tokens | 20 | 79.850 | [-73.950, 323.800] | 0.817 |
| A_no_context_text | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_context_text | ndcg@5 | 16 | -0.023 | [-0.069, 0.000] | 1.000 |
| A_no_context_text | mrr@5 | 16 | -0.031 | [-0.094, 0.000] | 1.000 |
| A_no_context_text | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_context_text | context_tokens | 20 | -80.800 | [-193.200, -0.800] | 0.089 |
| A_no_image_description | recall@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_image_description | ndcg@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_image_description | mrr@5 | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_image_description | context_recall | 16 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_image_description | context_tokens | 20 | 0.000 | [0.000, 0.000] | 1.000 |

![ablations](figures/ablations.png)

*Change in Recall@5 and context recall when each component is removed. Run smoke.*

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run smoke.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run smoke.*
