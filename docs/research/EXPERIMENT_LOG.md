# Experiment log

One entry per report generation (appended automatically by `backend.experiments.report`). Add observations under *Notes*.

## 2026-09-27T18:06:53 — `smoke`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name smoke --doc-limit 2 --stages retrieval`
- Dataset: `benchmarks/mmlongbench_subset.json` (20 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_expansion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/smoke/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.556 | 0.464 | 0.556 | 1440 | – |
| B2_dense_rerank | 0.531 | 0.456 | 0.531 | 1545 | – |
| B3_hybrid | 0.547 | 0.471 | 0.547 | 1566 | – |
| B4_structured_topk | 0.647 | 0.584 | 0.647 | 675 | – |
| StructRAG | 0.659 | 0.620 | 0.500 | 842 | – |

**Notes:** _(add observations here)_

## 2026-09-27T19:52:24 — `mmlb_main`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages retrieval`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_expansion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_main/report`
- Errors: 90

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.660 | 0.584 | 0.660 | 1198 | – |
| B2_dense_rerank | 0.672 | 0.625 | 0.672 | 1237 | – |
| B3_hybrid | 0.685 | 0.634 | 0.685 | 1243 | – |
| B4_structured_topk | 0.712 | 0.645 | 0.712 | 903 | – |
| StructRAG | 0.739 | 0.665 | 0.596 | 841 | – |

**Notes:** _(add observations here)_

## 2026-09-27T20:12:04 — `mmlb_main`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages retrieval --systems B1_naive,B2_dense_rerank,B3_hybrid`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid
- Output: `data/experiments/mmlb_main/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | – |

**Notes:** _(add observations here)_

## 2026-09-27T20:17:03 — `mmlb_main`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages retrieval`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_expansion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_main/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | – |
| B4_structured_topk | 0.712 | 0.645 | 0.712 | 903 | – |
| StructRAG | 0.739 | 0.665 | 0.596 | 841 | – |

**Notes:** _(add observations here)_

## 2026-09-28T15:28:21 — `dev_steps`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_steps --stages retrieval --systems B3_hybrid,StructRAG --variant s2_F3={"relevance_mode":"gate"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: B3_hybrid, StructRAG, s2_F3
- Output: `data/experiments/dev_steps/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B3_hybrid | 0.693 | 0.645 | 0.693 | 1387 | – |
| StructRAG | 0.771 | 0.714 | 0.695 | 1050 | – |

**Notes:** _(add observations here)_

## 2026-09-28T15:37:13 — `dev_steps`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_steps --stages retrieval --systems B3_hybrid,StructRAG --variant s2_F3={"relevance_mode":"gate"} --variant s3_S2={"relevance_mode":"gate","structural_relevance":"regions"} --variant s4_S2_F4={"relevance_mode":"gate","structural_relevance":"regions","evidence_packaging":"blocks"} --variant s4b_F4_only={"relevance_mode":"gate","evidence_packaging":"blocks"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: B3_hybrid, StructRAG, s2_F3, s3_S2, s4_S2_F4, s4b_F4_only
- Output: `data/experiments/dev_steps/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B3_hybrid | 0.693 | 0.645 | 0.693 | 1387 | – |
| StructRAG | 0.771 | 0.714 | 0.695 | 1050 | – |

**Notes:** _(add observations here)_

## 2026-09-28T15:57:07 — `dev_tune`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_tune --stages retrieval --systems B3_hybrid,StructRAG --variant a0_b1000_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"off","region_weight":0,"block_chars":1000,"guaranteed_evidence":3} --variant a0_b1000_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"off","region_weight":0,"block_chars":1000,"guaranteed_evidence":4} --variant a0_b1600_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"off","region_weight":0,"block_chars":1600,"guaranteed_evidence":3} --variant a0_b1600_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"off","region_weight":0,"block_chars":1600,"guaranteed_evidence":4} --variant a0.25_b1000_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1000,"guaranteed_evidence":3} --variant a0.25_b1000_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1000,"guaranteed_evidence":4} --variant a0.25_b1600_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1600,"guaranteed_evidence":3} --variant a0.25_b1600_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1600,"guaranteed_evidence":4} --variant a0.5_b1000_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1000,"guaranteed_evidence":3} --variant a0.5_b1000_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1000,"guaranteed_evidence":4} --variant a0.5_b1600_g3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1600,"guaranteed_evidence":3} --variant a0.5_b1600_g4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1600,"guaranteed_evidence":4}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: B3_hybrid, StructRAG, a0_b1000_g3, a0_b1000_g4, a0_b1600_g3, a0_b1600_g4, a0.25_b1000_g3, a0.25_b1000_g4, a0.25_b1600_g3, a0.25_b1600_g4, a0.5_b1000_g3, a0.5_b1000_g4, a0.5_b1600_g3, a0.5_b1600_g4
- Output: `data/experiments/dev_tune/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B3_hybrid | 0.693 | 0.645 | 0.693 | 1387 | – |
| StructRAG | 0.771 | 0.714 | 0.695 | 1050 | – |

**Notes:** _(add observations here)_

## 2026-09-28T16:05:53 — `dev_tune2`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_tune2 --stages retrieval --systems B3_hybrid --variant a0.25_b800_k4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":800,"guaranteed_evidence":3,"max_evidence_items":4} --variant a0.25_b800_k5={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":800,"guaranteed_evidence":3,"max_evidence_items":5} --variant a0.25_b1100_k4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":4} --variant a0.25_b1100_k5={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5} --variant a0.5_b800_k4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":800,"guaranteed_evidence":3,"max_evidence_items":4} --variant a0.5_b800_k5={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":800,"guaranteed_evidence":3,"max_evidence_items":5} --variant a0.5_b1100_k4={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":4} --variant a0.5_b1100_k5={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.5,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: B3_hybrid, a0.25_b800_k4, a0.25_b800_k5, a0.25_b1100_k4, a0.25_b1100_k5, a0.5_b800_k4, a0.5_b800_k5, a0.5_b1100_k4, a0.5_b1100_k5
- Output: `data/experiments/dev_tune2/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B3_hybrid | 0.693 | 0.645 | 0.693 | 1387 | – |

**Notes:** _(add observations here)_

## 2026-09-28T16:22:42 — `dev_tune3`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_tune3 --stages retrieval --systems B3_hybrid --variant C={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5} --variant C_S3={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true} --variant C_S3_F1={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"rerank_context":"window"} --variant C_S3_F2={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"reranker_model":"data/models/bge-reranker-base"} --variant C_S3_F1_F2={"relevance_mode":"gate","evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"rerank_context":"window","reranker_model":"data/models/bge-reranker-base"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: B3_hybrid, C, C_S3, C_S3_F1, C_S3_F2, C_S3_F1_F2
- Output: `data/experiments/dev_tune3/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B3_hybrid | 0.693 | 0.645 | 0.693 | 1387 | – |

**Notes:** _(add observations here)_

## 2026-09-28T16:28:12 — `dev_prompt`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_prompt --stages retrieval,answers --systems none --variant v2_prompt1={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v1"} --variant v2_prompt2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_prompt1, v2_prompt2
- Output: `data/experiments/dev_prompt/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-09-28T17:18:54 — `dev_prompt`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_prompt --stages answers --systems none --answer-systems v2_prompt1,v2_prompt2 --variant v2_prompt1={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v1"} --variant v2_prompt2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_prompt1, v2_prompt2
- Output: `data/experiments/dev_prompt/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-09-28T18:08:14 — `mmlb_main`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages answers --answer-systems StructRAG,B3_hybrid,A_no_adaptive,B1_naive,A_no_expansion`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG_v1
- Output: `data/experiments/mmlb_main/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | – |
| B4_structured_topk | 0.712 | 0.645 | 0.712 | 903 | – |
| StructRAG_v1 | – | – | – | – | – |

**Notes:** _(add observations here)_

## 2026-09-28T18:08:56 — `mmlb_main`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_main --stages answers --answer-systems StructRAG,B3_hybrid,A_no_adaptive,B1_naive,A_no_expansion`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_expansion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_main/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | – |
| B4_structured_topk | 0.712 | 0.645 | 0.712 | 903 | – |
| StructRAG | 0.739 | 0.665 | 0.596 | 841 | – |

**Notes:** _(add observations here)_

## 2026-09-28T19:00:18 — `mmlb_v2`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2 --stages retrieval,answers`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, StructRAG_v1, A_no_gate, A_no_regions, A_no_spatial, A_no_layout, A_no_blocks, A_no_structure_context, A_plus_window_rerank, A_plus_bge_reranker, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_v2/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.000 |
| B4_structured_topk | 0.717 | 0.648 | 0.717 | 903 | – |
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | – |
| StructRAG_v1 | 0.743 | 0.667 | 0.596 | 835 | – |

**Notes:** _(add observations here)_

## 2026-09-30T11:51:00 — `dev_prompt`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_prompt --stages retrieval,answers --systems none --answer-systems v2_prompt0 --variant v2_prompt0={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v0"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_prompt0
- Output: `data/experiments/dev_prompt/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-09-30T11:53:44 — `mmlb_v2`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2 --stages answers --no-report`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, StructRAG_v1, A_no_gate, A_no_regions, A_no_spatial, A_no_layout, A_no_blocks, A_no_structure_context, A_plus_window_rerank, A_plus_bge_reranker, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_v2/report`
- Errors: 1

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.289 |
| B4_structured_topk | 0.717 | 0.648 | 0.717 | 903 | – |
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | – |
| StructRAG_v1 | 0.743 | 0.667 | 0.596 | 835 | – |

**Notes:** _(add observations here)_

## 2026-10-03T10:44:05 — `mmlb_v2`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2 --stages judge --systems StructRAG,B3_hybrid --judge-systems StructRAG,B3_hybrid --judge-sample 40 --no-report`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: B1_naive, B2_dense_rerank, B3_hybrid, B4_structured_topk, StructRAG, StructRAG_v1, A_no_gate, A_no_regions, A_no_spatial, A_no_layout, A_no_blocks, A_no_structure_context, A_plus_window_rerank, A_plus_bge_reranker, A_no_bm25, A_no_modality, A_no_structural_ref, A_no_rrf, A_no_rerank, A_no_id_bonus, A_no_promotion, A_no_adaptive, A_no_table_rows, A_no_context_text, A_no_image_description
- Output: `data/experiments/mmlb_v2/report`
- Errors: 1

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| B1_naive | 0.627 | 0.582 | 0.627 | 1359 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.272 |
| B4_structured_topk | 0.717 | 0.648 | 0.717 | 903 | – |
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.266 |
| StructRAG_v1 | 0.743 | 0.667 | 0.596 | 835 | 0.220 |

**Notes:** _(add observations here)_

## 2026-10-03T10:44:58 — `mmlb_v2_7b`

- Command: `python -m backend.experiments --env .env.bench7b run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2_7b --stages judge --systems StructRAG,B3_hybrid,B2_dense_rerank --judge-systems StructRAG,B3_hybrid --judge-sample 40 --no-report`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, B3_hybrid, B2_dense_rerank
- Output: `data/experiments/mmlb_v2_7b/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.344 |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.348 |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | 0.357 |

**Notes:** _(add observations here)_

## 2026-10-03T10:59:41 — `dev_cloud_smoke`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud_smoke --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --limit 2 --stages retrieval,answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (2 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud_smoke/report`
- Errors: 6

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T11:00:41 — `dev_cloud_smoke`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud_smoke --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --limit 2 --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (2 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud_smoke/report`
- Errors: 12

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T11:14:16 — `dev_cloud_smoke`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud_smoke --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --limit 2 --stages retrieval,answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (2 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud_smoke/report`
- Errors: 13

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T11:14:45 — `dev_cloud_smoke`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud_smoke --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --limit 2 --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (2 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud_smoke/report`
- Errors: 13

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T12:24:39 — `dev_cloud`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --stages retrieval,answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud/report`
- Errors: 62

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T12:25:05 — `dev_cloud`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_cloud --systems none --answer-systems cloud_p2,cloud_p3,cloud_p3plain --variant cloud_p2={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v2"} --variant cloud_p3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"} --variant cloud_p3plain={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3p"} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: cloud_p2, cloud_p3, cloud_p3plain
- Output: `data/experiments/dev_cloud/report`
- Errors: 62

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-03T13:08:32 — `mmlb_v2_cloud`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v2_cloud --systems StructRAG,B3_hybrid,B2_dense_rerank --reuse-retrieval-from mmlb_v2 --stages answers --answer-systems StructRAG,B3_hybrid,B2_dense_rerank`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, B3_hybrid, B2_dense_rerank
- Output: `data/experiments/mmlb_v2_cloud/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.550 |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.527 |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | 0.511 |

**Notes:** _(add observations here)_

## 2026-10-03T13:50:41 — `dev_prompt`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_prompt --stages retrieval,answers --systems none --answer-systems v2_prompt3 --variant v2_prompt3={"relevance_mode":"gate","gate_threshold":-8.0,"evidence_packaging":"blocks","structural_relevance":"regions","region_weight":0.25,"block_chars":1100,"guaranteed_evidence":3,"max_evidence_items":5,"layout_queries":true,"prompt_version":"v3"}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_prompt3
- Output: `data/experiments/dev_prompt/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-14T12:41:31 — `dev_marginal`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_marginal --stages retrieval --systems none --variant v2_rules={} --variant m_t00_link={"selection":"marginal","gain_threshold":0.0,"link_evidence":true} --variant m_t00_nolink={"selection":"marginal","gain_threshold":0.0,"link_evidence":false} --variant m_t01_link={"selection":"marginal","gain_threshold":0.1,"link_evidence":true} --variant m_t01_nolink={"selection":"marginal","gain_threshold":0.1,"link_evidence":false} --variant m_t02_link={"selection":"marginal","gain_threshold":0.2,"link_evidence":true} --variant m_t02_nolink={"selection":"marginal","gain_threshold":0.2,"link_evidence":false} --variant m_t03_link={"selection":"marginal","gain_threshold":0.3,"link_evidence":true} --variant m_t03_nolink={"selection":"marginal","gain_threshold":0.3,"link_evidence":false} --variant m_t04_link={"selection":"marginal","gain_threshold":0.4,"link_evidence":true} --variant m_t04_nolink={"selection":"marginal","gain_threshold":0.4,"link_evidence":false}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, m_t00_link, m_t00_nolink, m_t01_link, m_t01_nolink, m_t02_link, m_t02_nolink, m_t03_link, m_t03_nolink, m_t04_link, m_t04_nolink
- Output: `data/experiments/dev_marginal/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-14T13:29:25 — `mmlb_v3_cloud`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_subset.json --name mmlb_v3_cloud --systems StructRAG,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal,B0_bm25 --reuse-retrieval-from mmlb_v2 --reuse-answers-from mmlb_v2_cloud --reuse-answers-systems StructRAG,B2_dense_rerank,B3_hybrid --answer-systems StructRAG_marginal,A_no_adaptive,B0_bm25,StructRAG,B2_dense_rerank,B3_hybrid --stages retrieval,answers`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, B2_dense_rerank, B3_hybrid, A_no_adaptive, StructRAG_marginal, B0_bm25
- Output: `data/experiments/mmlb_v3_cloud/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.550 |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | 0.511 |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.527 |
| StructRAG_marginal | 0.817 | 0.738 | 0.713 | 1077 | 0.521 |
| B0_bm25 | 0.709 | 0.642 | 0.709 | 1259 | 0.503 |

**Notes:** _(add observations here)_

## 2026-10-14T20:34:20 — `dev_review3`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3 --stages retrieval --systems none --variant v2_rules={} --variant f10_t01={"selection":"marginal","gain_threshold":0.1} --variant r3_t00_stop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":true} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --variant r3_t025_stop={"selection":"marginal","gain_version":"review3","gain_threshold":0.25,"sufficiency_stop":true} --variant r3_t025_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.25,"sufficiency_stop":false} --variant r3_t05_stop={"selection":"marginal","gain_version":"review3","gain_threshold":0.5,"sufficiency_stop":true} --variant r3_t05_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.5,"sufficiency_stop":false} --variant r3_t075_stop={"selection":"marginal","gain_version":"review3","gain_threshold":0.75,"sufficiency_stop":true} --variant r3_t075_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.75,"sufficiency_stop":false}`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, f10_t01, r3_t00_stop, r3_t00_nostop, r3_t025_stop, r3_t025_nostop, r3_t05_stop, r3_t05_nostop, r3_t075_stop, r3_t075_nostop
- Output: `data/experiments/dev_review3/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-14T20:51:53 — `dev_review3_text`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3_text --systems none --reuse-retrieval-from dev_review3 --answer-systems v2_rules,r3_t00_nostop --variant v2_rules={} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, r3_t00_nostop
- Output: `data/experiments/dev_review3_text/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-14T21:12:50 — `dev_review3_images`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3_images --systems none --reuse-retrieval-from dev_review3 --answer-systems v2_rules,r3_t00_nostop --variant v2_rules={} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, r3_t00_nostop
- Output: `data/experiments/dev_review3_images/report`
- Errors: 84

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-14T21:15:23 — `mmlb_r3_cloud`

- Command: `python -m backend.experiments --env .env.benchmark run --dataset benchmarks/mmlongbench_subset.json --name mmlb_r3_cloud --systems StructRAG,B0_bm25,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal,StructRAG_review3,R3_no_relevance,R3_no_structural,R3_no_coherence,R3_no_modality,R3_no_utility,R3_no_complementarity,R3_no_redundancy,R3_no_cost,R3_no_adaptive_stop,R3_plus_sufficiency_stop --reuse-retrieval-from mmlb_v3_cloud --stages retrieval`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, B0_bm25, B2_dense_rerank, B3_hybrid, A_no_adaptive, StructRAG_marginal, StructRAG_review3, R3_no_relevance, R3_no_structural, R3_no_coherence, R3_no_modality, R3_no_utility, R3_no_complementarity, R3_no_redundancy, R3_no_cost, R3_no_adaptive_stop, R3_plus_sufficiency_stop
- Output: `data/experiments/mmlb_r3_cloud/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | – |
| B0_bm25 | 0.709 | 0.642 | 0.709 | 1259 | – |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | – |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | – |
| StructRAG_marginal | 0.817 | 0.738 | 0.713 | 1077 | – |
| StructRAG_review3 | 0.817 | 0.738 | 0.708 | 888 | – |

**Notes:** _(add observations here)_

## 2026-10-15T07:57:15 — `dev_review3_text`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3_text --systems none --reuse-retrieval-from dev_review3 --answer-systems v2_rules,r3_t00_nostop --variant v2_rules={} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, r3_t00_nostop
- Output: `data/experiments/dev_review3_text/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-15T08:28:06 — `dev_review3_text`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3_text --systems none --reuse-retrieval-from dev_review3 --answer-systems v2_rules,r3_t00_nostop --variant v2_rules={} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, r3_t00_nostop
- Output: `data/experiments/dev_review3_text/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-15T08:34:29 — `dev_review3_images`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_dev6.json --name dev_review3_images --systems none --reuse-retrieval-from dev_review3 --answer-systems v2_rules,r3_t00_nostop --variant v2_rules={} --variant r3_t00_nostop={"selection":"marginal","gain_version":"review3","gain_threshold":0.0,"sufficiency_stop":false} --stages answers`
- Dataset: `benchmarks/mmlongbench_dev6.json` (57 questions)
- Systems: v2_rules, r3_t00_nostop
- Output: `data/experiments/dev_review3_images/report`
- Errors: 98

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|

**Notes:** _(add observations here)_

## 2026-10-15T08:47:54 — `mmlb_r3_cloud`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_subset.json --name mmlb_r3_cloud --systems StructRAG,B0_bm25,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal,StructRAG_review3,R3_no_relevance,R3_no_structural,R3_no_coherence,R3_no_modality,R3_no_utility,R3_no_complementarity,R3_no_redundancy,R3_no_cost,R3_no_adaptive_stop,R3_plus_sufficiency_stop --reuse-answers-from mmlb_v3_cloud --reuse-answers-systems StructRAG,B0_bm25,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal --answer-systems StructRAG,B0_bm25,B2_dense_rerank,B3_hybrid,A_no_adaptive,StructRAG_marginal,StructRAG_review3 --stages answers`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, B0_bm25, B2_dense_rerank, B3_hybrid, A_no_adaptive, StructRAG_marginal, StructRAG_review3, R3_no_relevance, R3_no_structural, R3_no_coherence, R3_no_modality, R3_no_utility, R3_no_complementarity, R3_no_redundancy, R3_no_cost, R3_no_adaptive_stop, R3_plus_sufficiency_stop
- Output: `data/experiments/mmlb_r3_cloud/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.550 |
| B0_bm25 | 0.709 | 0.642 | 0.709 | 1259 | 0.503 |
| B2_dense_rerank | 0.688 | 0.631 | 0.688 | 1316 | 0.511 |
| B3_hybrid | 0.676 | 0.633 | 0.676 | 1316 | 0.527 |
| StructRAG_marginal | 0.817 | 0.738 | 0.713 | 1077 | 0.521 |
| StructRAG_review3 | 0.817 | 0.738 | 0.708 | 888 | 0.522 |

**Notes:** _(add observations here)_

## 2026-10-15T09:15:16 — `mmlb_r3_cloud_images`

- Command: `python -m backend.experiments --env .env.cloud run --dataset benchmarks/mmlongbench_subset.json --name mmlb_r3_cloud_images --systems StructRAG,StructRAG_review3 --reuse-retrieval-from mmlb_r3_cloud --answer-systems StructRAG,StructRAG_review3 --stages answers`
- Dataset: `benchmarks/mmlongbench_subset.json` (109 questions)
- Systems: StructRAG, StructRAG_review3
- Output: `data/experiments/mmlb_r3_cloud_images/report`
- Errors: 0

| System | Recall@5 | nDCG@5 | Ctx recall | Ctx tokens | Accuracy |
|---|---|---|---|---|---|
| StructRAG | 0.817 | 0.738 | 0.726 | 1331 | 0.550 |
| StructRAG_review3 | 0.817 | 0.738 | 0.708 | 888 | 0.541 |

**Notes:** _(add observations here)_
