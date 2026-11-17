# Related work and published MMLongBench-Doc numbers

These numbers are **for context only**. They are not directly comparable to StructRAG results because:
- they use different generator models, some much larger or multimodal, running on H100 GPUs;
- they are computed on the **full** benchmark, while ours use a stratified subset;
- some use a different answer evaluation protocol.

Each figure below was checked against the cited paper's own table (arXiv versions retrieved on
2026-09-27 and 2026-10-03).

## The benchmark

**MMLongBench-Doc** — Ma et al., *MMLongBench-Doc: Benchmarking Long-context Document
Understanding with Visualizations*, NeurIPS 2024 Datasets & Benchmarks Track (Spotlight).
arXiv:2407.01523.
- The paper reports 130 PDFs and 1,062 expert-annotated questions, with an average of 49.4 pages
  and 20,971 text tokens per document; 33.2% of questions are cross-page and 22.8% unanswerable.
- The Hugging Face release (`yubo2333/MMLongBench-Doc`) used here contains **135 PDFs and 1,091
  questions**, apparently a later revision.
- Best reported LVLM (arXiv v3, Table 3, page-image input): GPT-4o at **ACC 42.8 / F1 44.9**;
  GPT-4V at ACC 32.4 / F1 31.2. The first arXiv version's abstract gives 42.7 F1 for GPT-4o.
- The paper notes that 12 of the 14 LVLMs perform worse than their LLM counterparts fed with
  OCR-parsed text. Text pipelines are therefore a strong reference on this benchmark.
- The OCR + LLM rows of Table 3 were not verified here; check them in the paper before citing.

## RAG systems evaluated on MMLongBench-Doc

### M3DocRAG (official accuracy and F1)
Cho et al., *M3DocRAG: Multi-modal Retrieval is What You Need for Multi-page Multi-document
Understanding*, arXiv:2411.04952, Table 2 ("Closed-domain DocVQA evaluation results on
MMLongBench-Doc"). It uses the official MMLongBench-Doc accuracy (ACC) and F1, the same
definitions as our `accuracy` / `f1`.

| Method (pages given to the model) | TXT | LAY | CHA | TAB | IMG | Single | Cross | Unans. | ACC | F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| ChatGLM-128k (text, up to 120) | 23.4 | 12.7 | 9.7 | 10.2 | 12.2 | 18.8 | 11.5 | 18.1 | 16.3 | 14.9 |
| Mistral-Instruct-v0.2 (text, up to 120) | 19.9 | 13.4 | 10.2 | 10.1 | 11.0 | 16.9 | 11.3 | 24.1 | 16.4 | 13.8 |
| Text RAG: ColBERT v2 + Llama 3.1 8B (top-1) | 20.1 | 14.8 | 12.7 | 17.4 | 7.4 | 21.8 | 7.8 | 41.3 | 21.0 | 16.1 |
| Text RAG: ColBERT v2 + Llama 3.1 8B (top-4) | 23.7 | 17.7 | 14.9 | 24.0 | 11.9 | 25.7 | 12.2 | 38.1 | 23.5 | 19.7 |
| M3DocRAG: ColPali + Qwen2-VL 7B (top-1) | 25.7 | 21.0 | 18.5 | 16.4 | 19.7 | 30.4 | 10.6 | 5.8 | 18.8 | 20.1 |
| M3DocRAG: ColPali + Qwen2-VL 7B (top-4) | 30.0 | 23.5 | 18.9 | 20.1 | 20.8 | 32.4 | 14.8 | 5.8 | 21.0 | 22.6 |

Observations relevant to StructRAG:
- Text RAG is **competitive on accuracy (23.5 vs 21.0)**, largely because it handles unanswerable
  questions well (38.1 vs 5.8).
- Multimodal retrieval wins on charts, images and layout.
- StructRAG is a text-plus-structure pipeline with figure descriptions, so the closest published
  reference points are the text-RAG rows.

### MDocAgent (GPT-4o-judged binary accuracy, not the official ACC)
Han et al., *MDocAgent: A Multi-Modal Multi-Agent Framework for Document Understanding*,
arXiv:2503.13964, Table 1. It uses GPT-4o as a binary correctness judge, which is **a different
protocol** from the official rule-based scoring, so its numbers are not comparable to ACC above.

| Method | MMLongBench accuracy (top-1) | (top-4) |
|---|---|---|
| Qwen2.5-VL-7B (no retrieval) | 0.224 | — |
| ColBERTv2 + Llama-3.1-8B | 0.241 | 0.273 |
| M3DocRAG (ColPali + Qwen2-VL-7B) | 0.276 | 0.296 |
| MDocAgent (5 agents, Llama-3.1-8B + Qwen2-VL-7B) | 0.299 | 0.315 |

### Page retrieval (VLD-RAG, Table 1)
*VLD-RAG: Agentic Vision-Language Retrieval-Augmented Generation for Long, Visually-Rich
Multi-Page Documents*, arXiv:2607.24748, Table 1 ("Retrieval performance evaluation across
varying top-K settings", percentages, MMLongBench-Doc columns). Verified from the PDF on
2026-10-03.

| Method | Recall@1 | Recall@3 | Recall@5 | Precision@5 | nDCG@5 | MRR@5 |
|---|---|---|---|---|---|---|
| M3DocRAG | 43.31 | 64.17 | 72.00 | 22.58 | 54.06 | 66.92 |
| MDocAgent (text) | 29.30 | 43.21 | 50.60 | 15.48 | 37.19 | 46.98 |
| MDocAgent (image) | 43.79 | 64.74 | 71.45 | 22.37 | 54.58 | 67.53 |
| MoLoRAG | 45.46 | 67.22 | 74.13 | 35.83 | 57.29 | 69.63 |
| VLD-RAG | 48.92 | 70.16 | 77.96 | 24.52 | 71.82 | 73.39 |

StructRAG v2 on our 11-document subset: Recall@1 0.477, Recall@5 0.817, nDCG@5 0.738, MRR@5
0.757. The subset's documents are shorter (at most 30 pages) and our ranking is over retrieval
units, so this places StructRAG in the range of these systems without showing it is better.

### Other recent work (not verified here; check before citing)
A web search on 2026-09-27 also surfaced these systems:
- MLDocRAG (arXiv:2602.10271), reported 47.9% accuracy
- MAGE-RAG, reported 53.26 accuracy / 51.19 F1

Check their settings and evaluation protocol in the original papers before including them.

## How to position StructRAG

- **Same-condition comparison (the main claim).** Our baselines B1–B4 run with the identical
  embedding model, reranker, generator, prompt, subset and hardware. Differences between them
  are therefore attributable to StructRAG's components, and this is what the paper can claim
  rigorously.
- **Published reference points (context).** Report the rows above in a separate table, labelled
  "reported in [ref]; different models, full benchmark".
- **Answer models.** Our answer results use qwen2.5:3b and 7b on CPU and, post-hoc, the hosted
  gemini-3.5-flash-lite (RESULTS.md §4).
- **Efficiency angle.** None of the papers above report context size. StructRAG's
  `context_tokens` and `recall_per_1k_tokens` are a distinct contribution axis.
