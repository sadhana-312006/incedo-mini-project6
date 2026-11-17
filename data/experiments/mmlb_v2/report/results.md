# Results — run `mmlb_v2`

Generated 2026-10-03T10:44:05 from `data/experiments/mmlb_v2`. Questions: 109. Errors logged: 1. Metric definitions: docs/research/METRICS.md.

## Retrieval

*Retrieval quality (page-level, macro-averaged over answerable questions) and the evidence actually passed to the LLM. Run mmlb_v2, n=109 questions.*

| System | Group | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Recall@10 | Ctx recall | Ctx precision | Ctx tokens | Recall/1k tok |
|---|---|---|---|---|---|---|---|---|---|---|
| B1_naive | baseline | 0.627 | 0.336 | 0.640 | 0.582 | 0.777 | 0.627 | 0.336 | 1359 | 0.485 |
| B2_dense_rerank | baseline | 0.688 | 0.360 | 0.688 | 0.631 | 0.814 | 0.688 | 0.360 | 1316 | 0.561 |
| B3_hybrid | baseline | 0.676 | 0.360 | 0.699 | 0.633 | 0.808 | 0.676 | 0.360 | 1316 | 0.559 |
| B4_structured_topk | baseline | 0.717 | 0.476 | 0.701 | 0.648 | 0.814 | 0.717 | 0.476 | 903 | 0.964 |
| StructRAG | structrag | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| StructRAG_v1 | structrag | 0.743 | 0.414 | 0.700 | 0.667 | 0.833 | 0.596 | 0.400 | 835 | 0.880 |
| A_no_gate | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.645 | 0.467 | 976 | 0.940 |
| A_no_regions | ablation | 0.817 | 0.298 | 0.751 | 0.733 | 0.881 | 0.728 | 0.450 | 1323 | 0.738 |
| A_no_spatial | ablation | 0.798 | 0.319 | 0.753 | 0.726 | 0.881 | 0.723 | 0.462 | 1249 | 0.770 |
| A_no_layout | ablation | 0.801 | 0.274 | 0.721 | 0.709 | 0.871 | 0.666 | 0.412 | 1262 | 0.683 |
| A_no_blocks | ablation | 0.731 | 0.476 | 0.733 | 0.678 | 0.831 | 0.688 | 0.518 | 892 | 1.002 |
| A_no_structure_context | ablation | 0.731 | 0.476 | 0.733 | 0.678 | 0.831 | 0.698 | 0.517 | 872 | 1.041 |
| A_plus_window_rerank | ablation | 0.785 | 0.281 | 0.727 | 0.709 | 0.876 | 0.641 | 0.439 | 1202 | 0.665 |
| A_plus_bge_reranker | ablation | 0.797 | 0.279 | 0.751 | 0.724 | 0.884 | 0.715 | 0.427 | 1423 | 0.564 |
| A_no_bm25 | ablation | 0.805 | 0.310 | 0.744 | 0.732 | 0.878 | 0.723 | 0.481 | 1327 | 0.740 |
| A_no_modality | ablation | 0.817 | 0.295 | 0.757 | 0.737 | 0.875 | 0.726 | 0.465 | 1315 | 0.731 |
| A_no_structural_ref | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.726 | 0.467 | 1331 | 0.726 |
| A_no_rrf | ablation | 0.817 | 0.300 | 0.749 | 0.730 | 0.881 | 0.738 | 0.464 | 1343 | 0.747 |
| A_no_rerank | ablation | 0.733 | 0.252 | 0.620 | 0.616 | 0.870 | 0.612 | 0.383 | 1397 | 0.495 |
| A_no_id_bonus | ablation | 0.811 | 0.295 | 0.748 | 0.729 | 0.881 | 0.726 | 0.464 | 1331 | 0.726 |
| A_no_promotion | ablation | 0.769 | 0.388 | 0.749 | 0.710 | 0.863 | 0.696 | 0.502 | 1120 | 0.772 |
| A_no_adaptive | ablation | 0.817 | 0.298 | 0.757 | 0.738 | 0.881 | 0.731 | 0.482 | 1590 | 0.539 |
| A_no_table_rows | ablation | 0.814 | 0.300 | 0.746 | 0.733 | 0.899 | 0.732 | 0.459 | 1318 | 0.729 |
| A_no_context_text | ablation | 0.802 | 0.300 | 0.768 | 0.743 | 0.869 | 0.748 | 0.462 | 1318 | 0.715 |
| A_no_image_description | ablation | 0.817 | 0.298 | 0.749 | 0.731 | 0.886 | 0.714 | 0.461 | 1329 | 0.726 |

## Ablations

*Ablations: change relative to full StructRAG (negative = the removed component helps). p: paired permutation test on Recall@5. Run mmlb_v2, n=109 questions.*

| System | Removed component | ΔRecall@5 | ΔnDCG@5 | ΔCtx recall | ΔCtx tokens | p (Recall@5) |
|---|---|---|---|---|---|---|
| A_no_gate | v1 per-element score floor instead of the query-level gate (F3) | 0.000 | 0.000 | -0.081 | -355 | 1.000 |
| A_no_regions | Without structural relevance: element ranking only (S2) | 0.000 | -0.005 | 0.002 | -7 | 1.000 |
| A_no_spatial | Regions on dense pages by section instead of bounding-box layout (S1) | -0.019 | -0.012 | -0.003 | -82 | 0.253 |
| A_no_layout | Without layout-aware questions: no page channel / bonus (S3) | -0.016 | -0.029 | -0.060 | -69 | 0.240 |
| A_no_blocks | Structural context as separate expansion items instead of blocks (F4) | -0.086 | -0.059 | -0.038 | -438 | 0.000 |
| A_no_structure_context | No structural context at all: no blocks, no expansion | -0.086 | -0.059 | -0.028 | -459 | 0.000 |
| A_plus_window_rerank | Adds context-window reranker input (F1; rejected on dev) | -0.033 | -0.029 | -0.085 | -129 | 0.219 |
| A_plus_bge_reranker | bge-reranker-base instead of ms-marco-MiniLM (F2; rejected on dev) | -0.020 | -0.014 | -0.011 | 92 | 0.534 |
| A_no_bm25 | Without BM25 lexical channel | -0.012 | -0.006 | -0.003 | -3 | 0.682 |
| A_no_modality | Without table and image candidate channels | 0.000 | -0.001 | 0.000 | -15 | 1.000 |
| A_no_structural_ref | Without structural reference channel (Table N / Fig. N lookup) | 0.000 | 0.000 | 0.000 | 0 | 1.000 |
| A_no_rrf | Round-robin interleaving instead of reciprocal rank fusion | 0.000 | -0.007 | 0.012 | 12 | 1.000 |
| A_no_rerank | Without cross-encoder reranking (fused order) | -0.085 | -0.122 | -0.114 | 67 | 0.020 |
| A_no_id_bonus | Without exact-identifier rerank bonus | -0.006 | -0.009 | 0.000 | 1 | 1.000 |
| A_no_promotion | Without row/caption promotion to parent table/figure | -0.048 | -0.028 | -0.030 | -210 | 0.013 |
| A_no_adaptive | Plain top-k instead of gate/margin/redundancy/budget selection | 0.000 | 0.000 | 0.006 | 259 | 1.000 |
| A_no_table_rows | Without table-row elements | -0.003 | -0.005 | 0.006 | -13 | 1.000 |
| A_no_context_text | Elements embedded and BM25-indexed as raw content (no section path / caption / context prefix) | -0.015 | 0.005 | 0.022 | -12 | 0.598 |
| A_no_image_description | Figures indexed without the vision-model description (caption + OCR + context only) | 0.000 | -0.007 | -0.012 | -2 | 1.000 |

## Answers

*Answer quality: MMLongBench-Doc accuracy/F1 (official scoring rules), refusal behaviour, citation precision and LLM-judge scores (0-5). Run mmlb_v2, n=109 questions.*

| System | Accuracy | 95% CI | F1 | Refusal P | Refusal R | Citation precision | Faithfulness | Completeness | Citation corr. | Gen. s |
|---|---|---|---|---|---|---|---|---|---|---|
| B3_hybrid | 0.272 | [0.189, 0.358] | 0.124 | 0.314 | 0.846 | 0.607 | 3.33 | 3.48 | 4.30 | 28.2 |
| StructRAG | 0.266 | [0.183, 0.358] | 0.104 | 0.299 | 0.885 | 0.713 | 3.38 | 3.35 | 4.33 | 30.2 |
| StructRAG_v1 | 0.220 | [0.147, 0.303] | 0.056 | 0.250 | 0.808 | 0.611 | – | – | – | 16.2 |
| A_no_structure_context | 0.297 | [0.210, 0.383] | 0.188 | 0.296 | 0.808 | 0.712 | – | – | – | 17.0 |

## By Category

*Recall@5 by evidence modality of the question. Run mmlb_v2, n=109 questions.*

| Category | n | B1_naive R@5 | B2_dense_rerank R@5 | B3_hybrid R@5 | B4_structured_topk R@5 | StructRAG R@5 | StructRAG_v1 R@5 |
|---|---|---|---|---|---|---|---|
| Chart | 20 | 0.775 | 0.770 | 0.720 | 0.787 | 0.838 | 0.787 |
| Figure | 15 | 0.389 | 0.567 | 0.533 | 0.444 | 0.711 | 0.556 |
| Layout | 6 | 0.400 | 0.492 | 0.492 | 0.600 | 0.675 | 0.675 |
| Pure-text | 22 | 0.496 | 0.655 | 0.701 | 0.739 | 0.826 | 0.716 |
| Table | 19 | 0.842 | 0.816 | 0.789 | 0.842 | 0.895 | 0.868 |
| Unanswerable | 27 | 1.000 | 0.500 | 0.500 | 1.000 | 1.000 | 1.000 |

## Failures

*Where answerable questions fail, in pipeline order: retrieval miss (no gold page in top-10), selection miss (ranked but not sent), answer not in context, generator error (answer in context but wrong), correct (official score ≥ 0.5). Run mmlb_v2, n=109 questions.*

| System | Answerable n | correct | generator error | answer not in context | selection miss | retrieval miss |
|---|---|---|---|---|---|---|
| B3_hybrid | 83 | 8 (10%) | 24 (29%) | 38 (46%) | 6 (7%) | 7 (8%) |
| StructRAG | 83 | 6 (7%) | 26 (31%) | 39 (47%) | 7 (8%) | 5 (6%) |
| StructRAG_v1 | 83 | 3 (4%) | 23 (28%) | 30 (36%) | 19 (23%) | 8 (10%) |
| A_no_structure_context | 83 | 12 (14%) | 18 (22%) | 40 (48%) | 5 (6%) | 8 (10%) |

## Latency

*Mean latency per question on CPU. Run mmlb_v2, n=109 questions.*

| System | Embed s | Rerank s | Retrieval s | Generation s |
|---|---|---|---|---|
| B1_naive | – | 0.00 | 0.30 | – |
| B2_dense_rerank | – | 1.39 | 1.51 | – |
| B3_hybrid | – | 1.85 | 1.96 | 28.2 |
| B4_structured_topk | 0.10 | 1.42 | 1.57 | – |
| StructRAG | 0.11 | 1.48 | 1.67 | 30.2 |
| StructRAG_v1 | 0.10 | 1.48 | 1.63 | 16.2 |
| A_no_gate | 0.10 | 1.47 | 1.63 | – |
| A_no_regions | 0.10 | 1.49 | 1.66 | – |
| A_no_spatial | 0.07 | 1.03 | 1.15 | – |
| A_no_layout | 0.06 | 0.96 | 1.07 | – |
| A_no_blocks | 0.06 | 0.94 | 1.05 | – |
| A_no_structure_context | 0.06 | 0.95 | 1.06 | 17.0 |
| A_plus_window_rerank | 0.07 | 1.39 | 1.50 | – |
| A_plus_bge_reranker | 0.10 | 8.31 | 8.48 | – |
| A_no_bm25 | 0.10 | 1.43 | 1.59 | – |
| A_no_modality | 0.10 | 1.48 | 1.65 | – |
| A_no_structural_ref | 0.10 | 1.50 | 1.67 | – |
| A_no_rrf | 0.10 | 1.58 | 1.75 | – |
| A_no_rerank | 0.09 | 0.00 | 0.16 | – |
| A_no_id_bonus | 0.10 | 1.49 | 1.66 | – |
| A_no_promotion | 0.10 | 1.50 | 1.67 | – |
| A_no_adaptive | 0.10 | 1.47 | 1.64 | – |
| A_no_table_rows | 0.10 | 1.56 | 1.73 | – |
| A_no_context_text | 0.05 | 0.79 | 4.22 | – |
| A_no_image_description | 0.06 | 0.80 | 1.54 | – |

## StructRAG vs each system (paired)

*Mean difference StructRAG − system with 95% paired-bootstrap CI and permutation-test p-value.*

| System | Metric | n | Diff | 95% CI | p |
|---|---|---|---|---|---|
| B1_naive | recall@5 | 84 | 0.190 | [0.109, 0.274] | 0.000 |
| B1_naive | ndcg@5 | 84 | 0.156 | [0.075, 0.238] | 0.001 |
| B1_naive | mrr@5 | 84 | 0.117 | [0.035, 0.202] | 0.008 |
| B1_naive | context_recall | 84 | 0.099 | [0.021, 0.179] | 0.016 |
| B1_naive | context_answer_hit | 69 | 0.087 | [0.000, 0.188] | 0.151 |
| B1_naive | context_tokens | 109 | -28.560 | [-122.028, 70.413] | 0.581 |
| B2_dense_rerank | recall@5 | 84 | 0.129 | [0.064, 0.200] | 0.001 |
| B2_dense_rerank | ndcg@5 | 84 | 0.106 | [0.048, 0.173] | 0.001 |
| B2_dense_rerank | mrr@5 | 84 | 0.070 | [0.004, 0.141] | 0.053 |
| B2_dense_rerank | context_recall | 84 | 0.038 | [-0.033, 0.109] | 0.305 |
| B2_dense_rerank | context_answer_hit | 69 | 0.043 | [-0.043, 0.130] | 0.517 |
| B2_dense_rerank | context_tokens | 109 | 14.330 | [-82.330, 116.468] | 0.781 |
| B3_hybrid | recall@5 | 84 | 0.141 | [0.087, 0.204] | 0.000 |
| B3_hybrid | ndcg@5 | 84 | 0.105 | [0.051, 0.166] | 0.001 |
| B3_hybrid | mrr@5 | 84 | 0.058 | [-0.006, 0.129] | 0.111 |
| B3_hybrid | context_recall | 84 | 0.050 | [-0.009, 0.112] | 0.125 |
| B3_hybrid | context_answer_hit | 69 | 0.014 | [-0.072, 0.101] | 1.000 |
| B3_hybrid | context_tokens | 109 | 15.156 | [-81.028, 117.174] | 0.778 |
| B3_hybrid | accuracy | 109 | -0.005 | [-0.066, 0.059] | 1.000 |
| B4_structured_topk | recall@5 | 84 | 0.100 | [0.056, 0.149] | 0.000 |
| B4_structured_topk | ndcg@5 | 84 | 0.090 | [0.055, 0.129] | 0.000 |
| B4_structured_topk | mrr@5 | 84 | 0.057 | [0.016, 0.102] | 0.011 |
| B4_structured_topk | context_recall | 84 | 0.008 | [-0.040, 0.057] | 0.764 |
| B4_structured_topk | context_answer_hit | 69 | 0.130 | [0.029, 0.246] | 0.034 |
| B4_structured_topk | context_tokens | 109 | 427.982 | [273.550, 578.725] | 0.000 |
| StructRAG_v1 | recall@5 | 84 | 0.074 | [0.035, 0.118] | 0.001 |
| StructRAG_v1 | ndcg@5 | 84 | 0.071 | [0.039, 0.108] | 0.000 |
| StructRAG_v1 | mrr@5 | 84 | 0.057 | [0.022, 0.099] | 0.005 |
| StructRAG_v1 | context_recall | 84 | 0.130 | [0.069, 0.199] | 0.000 |
| StructRAG_v1 | context_answer_hit | 69 | 0.087 | [0.014, 0.174] | 0.073 |
| StructRAG_v1 | context_tokens | 109 | 495.642 | [382.312, 622.982] | 0.000 |
| StructRAG_v1 | accuracy | 109 | 0.046 | [-0.009, 0.101] | 0.168 |
| A_no_gate | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_gate | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_gate | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_gate | context_recall | 84 | 0.081 | [0.036, 0.132] | 0.000 |
| A_no_gate | context_answer_hit | 69 | 0.029 | [0.000, 0.072] | 0.508 |
| A_no_gate | context_tokens | 109 | 354.514 | [238.881, 486.275] | 0.000 |
| A_no_regions | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_regions | ndcg@5 | 84 | 0.005 | [0.000, 0.014] | 0.499 |
| A_no_regions | mrr@5 | 84 | 0.007 | [0.000, 0.019] | 0.499 |
| A_no_regions | context_recall | 84 | -0.002 | [-0.007, 0.000] | 1.000 |
| A_no_regions | context_answer_hit | 69 | -0.014 | [-0.043, 0.000] | 1.000 |
| A_no_regions | context_tokens | 109 | 7.358 | [-25.101, 32.927] | 0.678 |
| A_no_spatial | recall@5 | 84 | 0.019 | [0.000, 0.049] | 0.253 |
| A_no_spatial | ndcg@5 | 84 | 0.012 | [0.002, 0.026] | 0.046 |
| A_no_spatial | mrr@5 | 84 | 0.004 | [-0.001, 0.013] | 0.502 |
| A_no_spatial | context_recall | 84 | 0.003 | [0.000, 0.009] | 1.000 |
| A_no_spatial | context_answer_hit | 69 | 0.029 | [0.000, 0.072] | 0.491 |
| A_no_spatial | context_tokens | 109 | 81.743 | [36.275, 128.339] | 0.000 |
| A_no_layout | recall@5 | 84 | 0.016 | [0.000, 0.036] | 0.240 |
| A_no_layout | ndcg@5 | 84 | 0.029 | [0.003, 0.061] | 0.060 |
| A_no_layout | mrr@5 | 84 | 0.036 | [0.002, 0.077] | 0.091 |
| A_no_layout | context_recall | 84 | 0.060 | [0.018, 0.113] | 0.031 |
| A_no_layout | context_answer_hit | 69 | 0.014 | [0.000, 0.043] | 1.000 |
| A_no_layout | context_tokens | 109 | 68.697 | [19.174, 135.349] | 0.009 |
| A_no_blocks | recall@5 | 84 | 0.086 | [0.042, 0.135] | 0.000 |
| A_no_blocks | ndcg@5 | 84 | 0.059 | [0.035, 0.086] | 0.000 |
| A_no_blocks | mrr@5 | 84 | 0.024 | [0.008, 0.042] | 0.003 |
| A_no_blocks | context_recall | 84 | 0.038 | [0.004, 0.075] | 0.058 |
| A_no_blocks | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.065 |
| A_no_blocks | context_tokens | 109 | 438.312 | [350.642, 529.927] | 0.000 |
| A_no_structure_context | recall@5 | 84 | 0.086 | [0.042, 0.135] | 0.000 |
| A_no_structure_context | ndcg@5 | 84 | 0.059 | [0.035, 0.086] | 0.000 |
| A_no_structure_context | mrr@5 | 84 | 0.024 | [0.008, 0.042] | 0.003 |
| A_no_structure_context | context_recall | 84 | 0.028 | [0.004, 0.060] | 0.124 |
| A_no_structure_context | context_answer_hit | 69 | 0.072 | [0.014, 0.145] | 0.065 |
| A_no_structure_context | context_tokens | 109 | 458.624 | [376.991, 541.523] | 0.000 |
| A_no_structure_context | accuracy | 109 | -0.031 | [-0.089, 0.023] | 0.359 |
| A_plus_window_rerank | recall@5 | 84 | 0.033 | [-0.016, 0.083] | 0.219 |
| A_plus_window_rerank | ndcg@5 | 84 | 0.029 | [-0.013, 0.075] | 0.210 |
| A_plus_window_rerank | mrr@5 | 84 | 0.030 | [-0.024, 0.085] | 0.316 |
| A_plus_window_rerank | context_recall | 84 | 0.085 | [0.028, 0.149] | 0.004 |
| A_plus_window_rerank | context_answer_hit | 69 | 0.000 | [-0.043, 0.043] | 1.000 |
| A_plus_window_rerank | context_tokens | 109 | 128.927 | [51.385, 221.147] | 0.002 |
| A_plus_bge_reranker | recall@5 | 84 | 0.020 | [-0.043, 0.083] | 0.534 |
| A_plus_bge_reranker | ndcg@5 | 84 | 0.014 | [-0.054, 0.081] | 0.698 |
| A_plus_bge_reranker | mrr@5 | 84 | 0.006 | [-0.076, 0.086] | 0.904 |
| A_plus_bge_reranker | context_recall | 84 | 0.011 | [-0.063, 0.082] | 0.788 |
| A_plus_bge_reranker | context_answer_hit | 69 | 0.058 | [-0.014, 0.145] | 0.293 |
| A_plus_bge_reranker | context_tokens | 109 | -92.339 | [-186.266, 1.872] | 0.054 |
| A_no_bm25 | recall@5 | 84 | 0.012 | [-0.024, 0.057] | 0.682 |
| A_no_bm25 | ndcg@5 | 84 | 0.006 | [-0.019, 0.033] | 0.668 |
| A_no_bm25 | mrr@5 | 84 | 0.013 | [-0.010, 0.037] | 0.378 |
| A_no_bm25 | context_recall | 84 | 0.003 | [-0.030, 0.039] | 1.000 |
| A_no_bm25 | context_answer_hit | 69 | 0.043 | [0.000, 0.101] | 0.247 |
| A_no_bm25 | context_tokens | 109 | 3.294 | [-48.404, 55.908] | 0.917 |
| A_no_modality | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | ndcg@5 | 84 | 0.001 | [0.000, 0.002] | 1.000 |
| A_no_modality | mrr@5 | 84 | 0.001 | [0.000, 0.002] | 1.000 |
| A_no_modality | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_modality | context_answer_hit | 69 | 0.014 | [0.000, 0.043] | 1.000 |
| A_no_modality | context_tokens | 109 | 15.376 | [0.202, 38.945] | 0.082 |
| A_no_structural_ref | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_answer_hit | 69 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_structural_ref | context_tokens | 109 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_rrf | recall@5 | 84 | 0.000 | [-0.018, 0.018] | 1.000 |
| A_no_rrf | ndcg@5 | 84 | 0.007 | [-0.007, 0.026] | 0.438 |
| A_no_rrf | mrr@5 | 84 | 0.008 | [-0.002, 0.027] | 1.000 |
| A_no_rrf | context_recall | 84 | -0.012 | [-0.060, 0.030] | 0.812 |
| A_no_rrf | context_answer_hit | 69 | 0.014 | [0.000, 0.043] | 1.000 |
| A_no_rrf | context_tokens | 109 | -12.477 | [-44.642, 18.294] | 0.439 |
| A_no_rerank | recall@5 | 84 | 0.085 | [0.015, 0.156] | 0.020 |
| A_no_rerank | ndcg@5 | 84 | 0.122 | [0.045, 0.205] | 0.005 |
| A_no_rerank | mrr@5 | 84 | 0.137 | [0.040, 0.236] | 0.008 |
| A_no_rerank | context_recall | 84 | 0.114 | [0.030, 0.203] | 0.011 |
| A_no_rerank | context_answer_hit | 69 | 0.101 | [0.014, 0.188] | 0.066 |
| A_no_rerank | context_tokens | 109 | -66.743 | [-152.349, 20.954] | 0.123 |
| A_no_id_bonus | recall@5 | 84 | 0.006 | [0.000, 0.018] | 1.000 |
| A_no_id_bonus | ndcg@5 | 84 | 0.009 | [0.000, 0.027] | 1.000 |
| A_no_id_bonus | mrr@5 | 84 | 0.010 | [0.000, 0.029] | 1.000 |
| A_no_id_bonus | context_recall | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | context_answer_hit | 69 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_id_bonus | context_tokens | 109 | -0.798 | [-2.890, 0.495] | 1.000 |
| A_no_promotion | recall@5 | 84 | 0.048 | [0.015, 0.092] | 0.013 |
| A_no_promotion | ndcg@5 | 84 | 0.028 | [0.008, 0.052] | 0.013 |
| A_no_promotion | mrr@5 | 84 | 0.008 | [-0.010, 0.028] | 0.507 |
| A_no_promotion | context_recall | 84 | 0.030 | [0.006, 0.062] | 0.054 |
| A_no_promotion | context_answer_hit | 69 | 0.058 | [0.014, 0.116] | 0.129 |
| A_no_promotion | context_tokens | 109 | 210.450 | [119.229, 324.202] | 0.000 |
| A_no_adaptive | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | ndcg@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | mrr@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_adaptive | context_recall | 84 | -0.006 | [-0.055, 0.042] | 0.872 |
| A_no_adaptive | context_answer_hit | 69 | -0.014 | [-0.072, 0.029] | 1.000 |
| A_no_adaptive | context_tokens | 109 | -258.872 | [-352.817, -169.183] | 0.000 |
| A_no_table_rows | recall@5 | 84 | 0.003 | [-0.021, 0.033] | 1.000 |
| A_no_table_rows | ndcg@5 | 84 | 0.005 | [-0.011, 0.022] | 0.645 |
| A_no_table_rows | mrr@5 | 84 | 0.011 | [0.000, 0.031] | 0.261 |
| A_no_table_rows | context_recall | 84 | -0.006 | [-0.018, 0.000] | 1.000 |
| A_no_table_rows | context_answer_hit | 69 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_table_rows | context_tokens | 109 | 12.771 | [-20.119, 49.248] | 0.507 |
| A_no_context_text | recall@5 | 84 | 0.015 | [-0.024, 0.060] | 0.598 |
| A_no_context_text | ndcg@5 | 84 | -0.005 | [-0.033, 0.021] | 0.725 |
| A_no_context_text | mrr@5 | 84 | -0.011 | [-0.038, 0.015] | 0.468 |
| A_no_context_text | context_recall | 84 | -0.022 | [-0.060, 0.006] | 0.318 |
| A_no_context_text | context_answer_hit | 69 | 0.029 | [0.000, 0.072] | 0.479 |
| A_no_context_text | context_tokens | 109 | 12.239 | [-37.853, 60.110] | 0.640 |
| A_no_image_description | recall@5 | 84 | 0.000 | [0.000, 0.000] | 1.000 |
| A_no_image_description | ndcg@5 | 84 | 0.007 | [-0.001, 0.021] | 0.758 |
| A_no_image_description | mrr@5 | 84 | 0.008 | [-0.002, 0.027] | 1.000 |
| A_no_image_description | context_recall | 84 | 0.012 | [0.000, 0.036] | 1.000 |
| A_no_image_description | context_answer_hit | 69 | 0.014 | [0.000, 0.043] | 1.000 |
| A_no_image_description | context_tokens | 109 | 1.734 | [-11.725, 16.064] | 0.825 |

![ablations](figures/ablations.png)

*Change in Recall@5 and context recall when each component is removed. Run mmlb_v2.*

![efficiency](figures/efficiency.png)

*Context recall versus context size; up and to the left is better. Run mmlb_v2.*

![by_category](figures/by_category.png)

*Recall@5 per evidence modality (baselines and full StructRAG). Run mmlb_v2.*
