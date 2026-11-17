# Limitations and threats to validity

Write these up honestly in the paper; reviewers will look for them.

## Scale and statistics
- **Subset, not the full benchmark.** 109 of 1,091 questions, from 11 of 135 documents, selected
  by a seeded protocol. The documents have at most 30 pages, while MMLongBench-Doc averages about
  49; longer documents make retrieval harder. Results should be described as "on a stratified
  subset of MMLongBench-Doc".
- **Power.** With about 80 answerable questions, small differences will not be significant.
  Report CIs.
- **Single run and seed.** Retrieval is deterministic. Generation uses temperature 0.1 on a
  local model, so re-running answers can change a few predictions.

## Models and hardware
- **Small CPU-run models.** The generator is qwen2.5:3b and the judge qwen2.5:7b. Published
  systems use 7–8B GPU models or GPT-4o. Absolute accuracy is therefore not comparable; the
  within-study comparison (same models for every system) is what is claimed.
- **Hosted answer model (post-hoc run).** `gemini-3.5-flash-lite` and prompt v3 were chosen on
  the development split after the pre-registered run. The model is proprietary and may change;
  its outputs are not exactly repeatable. Evidence text is sent to the provider. The run reuses
  the frozen retrieval records, and the same model and prompt are used for every system.
- **Local LLM judge.** A 7B judge is noisy and can be lenient. Judge scores are supporting
  evidence; the headline answer metrics are the deterministic official scores.

## Evaluation protocol
- **Answer extraction deviation.** The official scorer extracts answers with GPT-4o. Here the
  generator writes a `Final answer:` line, which is normalised with deterministic rules
  (`extract_prediction`). This can under-score correct answers that are formatted unusually. All
  raw outputs are kept in the traces for auditing.
- **Page-level relevance.** Retrieval metrics count any item on a gold page as relevant, even if
  that item is not the actual evidence on the page. This affects all systems equally.
- **Hyper-parameters.**
  - The rerank floor and relative margin were calibrated on a 3-document development split that
    is disjoint from the test subset (EXPERIMENTS.md §2a). The calibration kept the original
    values (−6 and 7).
  - The development split is small (19 answerable questions), so its recall estimates are coarse.
  - Other parameters (minimum evidence items, identifier bonus, expansion limits) were set by hand
    on the in-domain paper and were never tuned on MMLongBench-Doc.
  - A smoke run on two test documents was inspected before calibration. It was used only to
    detect the problem; no value was chosen from it.

## System
- **Parsing errors propagate.** Docling may miss or mis-segment tables, charts and captions.
  Charts are represented only by caption, vision description and OCR text; the answer model
  does not see the image unless a multimodal generator is configured. Chart questions that need
  exact values read from the plot are expected to remain hard.
- **Page numbering.** Gold pages are compared with the PDF page index (1-based). Documents whose
  printed page labels differ from the physical index are handled correctly because only physical
  indices are used, but this should be stated.
- **Ingestion cost.** About 15–40 s per page on CPU, dominated by layout analysis and figure
  descriptions. It is a one-time cost per document, reported per page in the ingestion report.
