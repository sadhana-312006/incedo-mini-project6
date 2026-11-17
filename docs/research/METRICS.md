# Evaluation metrics

This document defines every number produced by the StructRAG experiment framework
(`python -m backend.experiments`). Each entry gives the definition, formula, range and
direction, the unit it is counted in, how it is aggregated, a worked example, what it tells
you about the pipeline, known caveats, and the function that computes it.

A test (`tests/test_experiment_units.py::test_every_reported_metric_is_documented`) fails if
the report emits a metric that is not documented here.

**Conventions**
- *Question set*: the questions of a run (e.g. the MMLongBench-Doc subset). Each question has
  gold evidence pages `G` (a set of `(document, page)` pairs; empty for unanswerable questions),
  and, where available, a gold answer and answer format.
- *Page-level relevance*: a retrieved item is relevant if its `(document, page)` is in `G`. Flat
  baselines and StructRAG chunk documents differently; judging at page level gives both the
  same ground truth.
- *Aggregation*: unless stated otherwise, metrics are computed per question and then
  **macro-averaged** over questions. Questions for which a metric is undefined (e.g. retrieval
  recall for an unanswerable question with `G = ∅`) are excluded from that metric's mean; the
  report states `n` for every mean.
- *Confidence intervals*: every mean in `summary.json` carries a 95% percentile bootstrap CI
  (2,000 resamples, fixed seed; see *Statistics*).
- *Ranking vs context*: **ranking metrics** judge the ordered candidate list after reranking and
  promotion (before evidence selection). **Context metrics** judge only the evidence actually
  sent to the LLM. This separates how well the retriever ranks from how well evidence selection
  uses the budget.

---

## 0. Retrieval units

Ranking metrics are computed over each system's **retrieval units**, meaning the things it
ranks and hands to the LLM:
- flat baselines: 1,000-character chunks;
- StructRAG v1: document elements;
- StructRAG with structural blocks (`evidence_packaging = "blocks"`): **structural regions**.

When regions are used, the ranking lists each region once, at its best element's position,
because a region is sent as a single block. Without this, several elements of the same slide
would each take a top-k slot and page-level recall would under-count the system.

## 1. Retrieval (ranking) metrics

Computed by `retrieval_metrics` / `retrieval_metrics_at` in `backend/experiments/metrics.py`
for k ∈ {1, 3, 5, 10}. In reports they appear as `recall@5`, `ndcg@10`, and so on; below, `@k`
stands for any of these.

Worked example used below: ranking of pages `[p3, p1, p3, p6, p9]`, gold `G = {p3, p6}`, k = 5.

### `recall@k` — page recall at k
- **Definition:** fraction of gold pages that appear at least once in the top-k ranked items.
- **Formula:** `|{pages in top-k} ∩ G| / |G|`
- **Range / direction:** 0–1, higher is better. **Unit:** distinct pages.
- **Example:** top-5 pages {p3, p1, p6, p9} contain p3 and p6 → 2/2 = **1.0**.
- **Tells you:** whether the evidence needed to answer is reachable at all within k results.
  Cross-page questions need several pages, so they are harder.
- **Caveat:** undefined (excluded) for unanswerable questions.

### `precision@k` — item precision at k
- **Definition:** fraction of the top-k items that lie on a gold page.
- **Formula:** `(number of top-k items whose page ∈ G) / k`
- **Range / direction:** 0–1, higher is better. **Unit:** items (duplicates of a page count again).
- **Example:** items on p3, p1, p3, p6, p9 → 3 of 5 on gold pages → **0.6**.
- **Tells you:** how much of the retrieved list is on target. If a list has fewer than k
  items, the denominator is still k.

### `hit@k` — success at k
- **Definition:** 1 if at least one gold page is in the top-k, else 0.
- **Range / direction:** 0–1 (mean = success rate), higher is better.
- **Example:** p3 is at rank 1 → **1**.
- **Tells you:** whether *any* supporting evidence was found.

### `mrr@k` — reciprocal rank within k
- **Definition:** 1 / rank of the first item on a gold page, if it is within the top-k; 0 otherwise.
- **Range / direction:** 0–1, higher is better.
- **Example:** first gold item at rank 1 → **1.0** (if it were at rank 3: 0.333).
- **Tells you:** how early the first useful evidence appears.

### `ndcg@k` — normalised discounted cumulative gain at k
- **Definition:** binary gains, with each gold page counted only at its first occurrence.
- **Formula:** `DCG = Σ_{i=1..k} rel_i / log2(i+1)`, where `rel_i = 1` if item i is on a gold page
  not already seen. `IDCG = Σ_{i=1..min(k,|G|)} 1/log2(i+1)`. `nDCG = DCG / IDCG`.
- **Range / direction:** 0–1, higher is better.
- **Example:** gold pages first seen at ranks 1 and 4 → DCG = 1/log2(2) + 1/log2(5) = 1 + 0.431 =
  1.431; IDCG = 1 + 1/log2(3) = 1.631 → **0.877**.
- **Tells you:** ranking quality that rewards putting *different* gold pages near the top.

## 2. Context (evidence selection) metrics

Computed by `context_metrics` in `backend/experiments/metrics.py` from the final evidence list
passed to the generator (StructRAG: the output of adaptive selection; flat baselines: their
top-5 chunks).

### `context_recall` — gold coverage of the LLM context
- **Definition:** fraction of gold pages represented in the final evidence.
- **Formula:** `|{pages of evidence items} ∩ G| / |G|`
- **Range / direction:** 0–1, higher is better.
- **Example:** evidence on pages [p3, p5, p6], gold {p3, p6, p8} → 2/3 = **0.667**.
- **Tells you:** whether the generator *could* answer from what it was shown. This is the key
  metric for structural expansion and adaptive selection.

### `context_precision` — on-target share of the context
- **Formula:** `(evidence items on a gold page) / (number of evidence items)`
- **Range / direction:** 0–1, higher is better. 0 when the context is empty.
- **Example:** items on p3, p5, p6 with gold {p3, p6, p8} → **0.667**.
- **Tells you:** how much of the context is noise for the question.

### `context_tokens` — size of the LLM context
- **Definition:** tokens in the formatted evidence block (headers plus contents, exactly as sent),
  counted with the generator's tokenizer (Qwen2.5). If the tokenizer can't be loaded,
  `len(text) // 4` is used instead. The manifest records which counter was used
  (`models.token_counter`).
- **Range / direction:** ≥ 0, lower is cheaper. **Unit:** tokens. Averaged over all questions.
- **Tells you:** the cost and latency driver of generation. Must be read together with
  `context_recall`.
- **Code:** `count_tokens`.

### `context_items` — number of evidence items
- **Definition:** number of evidence items passed to the LLM. Averaged over all questions.

### `recall_per_1k_tokens` — evidence efficiency
- **Formula:** `context_recall / (context_tokens / 1000)`
- **Range / direction:** ≥ 0, higher is better.
- **Example:** recall 0.667 with 1,500 tokens → **0.444**.
- **Tells you:** how much gold evidence each 1,000 context tokens buys. This is the metric behind
  an "efficient RAG" claim.
- **Caveat:** favours very small contexts when recall is equal; always report it next to
  `context_recall`.

### `context_answer_hit` — does the context contain the answer?
- **Definition:** 1 if the gold answer appears in the formatted evidence text sent to the LLM,
  else 0. Undefined (excluded) for unanswerable questions.
- **Matching rules:** text is lower-cased, whitespace is collapsed, and thousands separators are
  removed.
  - **Int:** the integer appears as a whole number (not as part of a longer number).
  - **Float:** the number, or the ×100 / ÷100 equivalent (0.35 ↔ 35%), appears as a whole
    number, at up to 2 decimals.
  - **Str:** the cleaned answer (as in the official scorer's `get_clean_string`) appears as a
    substring.
  - **List:** every item appears.
- **Range / direction:** 0–1, higher is better.
- **Example:** gold "Florida Department of Health" (Str); the context contains "Produced by:
  Florida Department of Health 4052 Bald Cypress Way" → **1**.
- **Tells you:** whether the evidence actually carries the answer. Page-level metrics can't show
  this: neighbouring paragraphs added by structural expansion are usually on an already-counted
  page, so they don't raise `context_recall`, but they can supply the answer. This makes it the
  primary metric for structural expansion and evidence assembly.
- **Caveat:** it is a lower bound. Answers that must be computed (counts, differences, "how
  many figures…") may be fully supported by the context without appearing in it verbatim.
- **Correction (2026-09-29, applied retroactively to all runs):**
  - Only evidence content is searched. The application's evidence header lines
    (`[n] source: … | page N | section: …`) are excluded, because page numbers in headers
    produced false matches.
  - Integer answers below 10 are undefined, because a single digit occurs almost anywhere.
  - All stored runs were recomputed from their saved evidence (`recompute-context`). The
    previous values are archived in each run's `superseded/`.
- **Code:** `context_answer_hit`.

## 3. Answer metrics (official MMLongBench-Doc scoring)

Ported from the official evaluation code (`eval/eval_score.py` in
github.com/mayubo2333/MMLongBench-Doc): `eval_score`, `anls_compute`, `is_float_equal`,
`get_clean_string`, `is_exact_match`, `answer_scores` in `backend/experiments/metrics.py`.

**Prediction extraction (documented deviation).** The official pipeline uses GPT-4o to extract
a short answer from the model's response. StructRAG instead asks the generator to end with
`Final answer: …` (`backend/llm.py`). `extract_prediction` then normalises that line
deterministically:
- **Int / Float:** the first number, with thousands separators removed; a trailing `%` is kept for Float.
- **List:** split on commas, semicolons and "and".
- **Refusal phrases or empty text:** `Not answerable`.

Every run stores the raw output, the final-answer line and the extracted prediction in
`traces/<system>.jsonl`, so the extraction can be audited.

### Per-question score `score` (in `answers.jsonl`)
Range 0–1, depending on `answer_format`:
- **Int:** exact integer equality (`int(float(pred))`).
- **Float:** equal within 1% relative tolerance, or equal after rounding. The gold value is also
  tried ×100 and ÷100, so 0.35 and 35% both match.
- **Str / None:** the string is cleaned (lower-cased; parentheses, quotes, `$` and `%` removed).
  URLs, dates, times, phone numbers, e-mails and `page …` need an exact match. Anything else is
  scored with **ANLS** = 1 − Levenshtein/max_length, set to 0 when ≤ 0.5.
  - Example: gold "Germanwings", prediction "Germanwing" → ANLS 0.909.
- **List:** 0 if the lengths differ. Otherwise the items are sorted and cleaned; numeric or
  exact-match items must all match exactly, and other items score the minimum ANLS over pairs.
- **Unanswerable questions** (gold "Not answerable") score 1 only if the prediction is
  "Not answerable".

### `accuracy`
- **Formula:** mean `score` over all scored questions, including unanswerable ones.
- **Range / direction:** 0–1, higher is better. Reported with a bootstrap CI.

### `answer_recall`
- **Formula:** Σ score over answerable questions / number of answerable questions.

### `answer_precision`
- **Formula:** Σ score over answerable questions / number of questions where the prediction is
  not "Not answerable".

### `f1`
- **Formula:** `2·answer_recall·answer_precision / (answer_recall + answer_precision)`, which is
  the official MMLongBench-Doc F1. It rewards answering correctly *and* refusing appropriately.
- **Example:** four questions scored [1, 0, 1(unanswerable, refused), 0(refused)] →
  - accuracy = 0.5
  - answer_recall = 1/3
  - answer_precision = 1/2
  - f1 = 0.4

### `refusal_rate`
- **Definition:** share of questions answered "Not answerable". Code: `refusal_metrics`.

### `refusal_precision`
- **Definition:** of the questions the system refused, the share that were truly unanswerable.
- **Tells you:** whether refusals are justified. A low value means over-cautious behaviour.

### `refusal_recall`
- **Definition:** of the truly unanswerable questions, the share the system refused.
- **Tells you:** whether the system resists hallucinating when there is no evidence. This is the
  spec's "insufficient evidence" requirement.

### `citation_precision`
- **Definition:** of the evidence items the answer actually cites with `[n]` markers, the share
  lying on a gold page.
- **Range / direction:** 0–1, higher is better.
- **Undefined** when nothing is cited or the question has no gold pages.
- **Example:** cites [1] (p3) and [2] (p5), gold {p3} → **0.5**.
- **Tells you:** whether the application-generated citations point at the true evidence.
- **Code:** `citation_precision`.

### `answered_questions`
- **Definition:** number of questions with a completed answer record for the system. Recorded
  so tables show `n`.

### Failure analysis (`summary.json → failure_analysis`)
Each answerable question is assigned exactly one stage, checked in pipeline order
(`report.classify_failure`):

| Stage | Meaning |
|---|---|
| retrieval miss | No gold page among the top-10 ranked units |
| selection miss | A gold page was ranked, but none reached the LLM |
| answer not in context | A gold page is in the context, but the gold answer text is not (computed answers, charts, paraphrases) |
| generator error | The answer is in the context (`context_answer_hit` = 1), but the official score is below 0.5 |
| correct | Official score ≥ 0.5 |

Counts are reported overall and per modality. Unanswerable questions are covered by the refusal
metrics instead.

## 4. LLM-as-judge metrics

Produced by `evaluate_rag` in `backend/evaluator.py`, using the configured `JUDGE_MODEL`
(default `qwen2.5:7b`, temperature 0), on a seeded random sample of questions (default 40) that
is shared across the compared systems.

The judge sees **only** the question, the exact evidence block the generator received, and the
generated answer. It has no gold answer and no other document text, as the spec (§39) requires.
Each criterion is an integer from 0 to 5 (5 = excellent; see the rubric in `backend/evaluator.py`),
averaged over the sample.

- **`faithfulness`**: are the answer's claims supported by the evidence? Unsupported or
  contradictory claims lower the score.
- **`answer_relevance`**: does the answer address the question directly?
- **`answer_completeness`**: does the answer cover the relevant information present in the evidence?
- **`citation_correctness`**: do the `[n]` markers point to evidence that supports the cited
  statement?
- **`context_relevance`**: is the evidence itself relevant to the question? This is a
  judge-based view of retrieval.

**Caveat:** a 7B local judge is noisy and may be lenient. Use judge scores as supporting
evidence next to the deterministic metrics above, not as the headline.

## 5. Latency metrics

Wall-clock seconds on the run's hardware (recorded in `manifest.json`), averaged over questions.
- **`retrieval_seconds`**: full retrieval call per question.
  - StructRAG: from query analysis to final evidence.
  - Flat baselines: search plus rerank.
- **`embedding_seconds`**: query embedding time within retrieval. The first question includes
  model loading unless the models were warmed up.
- **`rerank_seconds`**: cross-encoder scoring time (0 when reranking is disabled).
- **`generation_seconds`**: LLM generation time (Ollama, CPU).
- **`answer_total_seconds`**: whole answers-stage time per question, including prediction
  extraction and bookkeeping.
- **Ingestion cost:** `seconds_per_page` in `<dataset>.ingestion_report.json`. It covers the
  one-time Docling parsing, figure description, embedding and indexing, per document and in total.

## 6. Statistics

In `backend/experiments/stats.py`; all use the fixed seed `20260927`.
- **Bootstrap CI** (`bootstrap_ci`): 2,000 resamples of the per-question values, taking the
  2.5th and 97.5th percentiles of the resampled means.
- **Paired difference** (`paired_bootstrap_diff`): the mean of (StructRAG − system) over questions
  both systems have values for, with a bootstrap CI of that mean. A CI excluding 0 indicates a
  reliable difference.
- **Permutation test** (`paired_permutation_test`): a two-sided sign-flip test with 5,000
  permutations. Under H0 the sign of each paired difference is random; p = (extreme + 1) / (5000 + 1).
- **Reported comparisons** (`summary.json → comparisons`): StructRAG against every other system
  on `recall@5`, `ndcg@5`, `mrr@5`, `context_recall`, `context_tokens` and `accuracy`.

## 7. Breakdowns

`summary.json → breakdowns` repeats `recall@5`, `ndcg@5`, `context_recall` and `accuracy` per group:
- **`category`**: the primary evidence modality of the question
  (`backend/experiments/datasets.py::primary_category`).
  - Values: Table, Chart, Figure, Layout, Pure-text, Unanswerable.
  - A question with several sources is assigned the first match in that order, so that
    structured modalities are not hidden behind "Pure-text".
- **`cross_page`**: whether the question has more than one gold page.
