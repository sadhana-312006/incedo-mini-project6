# StructRAG v2 — development log

v2 addresses the problems found in the v1 benchmark run. **Every decision below was made on the
development split** (`benchmarks/mmlongbench_dev6.json`: 6 MMLongBench-Doc documents, 136 pages,
57 questions, 42 answerable; disjoint from the 11 test documents). The test subset is evaluated
only once, after v2 is frozen.

## Why v2

The v1 retrieval results on the test subset showed:
- **Ranking was already better than the baselines.** StructRAG reached Recall@5 0.74, against
  0.68 for hybrid RAG and 0.63 for naive RAG.
- **That advantage was lost at evidence selection.** The per-element reranker floor (−6)
  discarded correctly ranked elements on slide and chart pages, where one element alone scores
  low. The generator then received one or two items, or none.
- **Structural expansion had no measurable benefit.** It ran after the floor, on only 3 items,
  and its additions competed with the anchors for the item budget.

## Fixes (each is a switch in `backend/retrieval_settings.py`, so each is also an ablation)

| Id | Fix | Setting |
|---|---|---|
| F6 | Metric: does the context contain the gold answer (`context_answer_hit`, METRICS.md) | – |
| F3 | Query-level out-of-scope gate on the best reranker score, plus guaranteed top-k evidence. This replaces the per-element floor. | `relevance_mode="gate"`, `gate_threshold`, `guaranteed_evidence` |
| S1 | Layout relationships from Docling bounding boxes: `SPATIAL_NEAR`, `ABOVE`/`BELOW`, `INSIDE_REGION`/`REGION_CONTAINS`. Built from stored boxes, no re-ingestion (`manage build-spatial`). | – |
| S2 | Structural relevance. Elements are grouped into regions (a whole page for slide-like pages with 8 or fewer elements, otherwise spatial clusters from S1). Region score = log-sum-exp of member scores; each element's score = (1−α)·own + α·region. | `structural_relevance="regions"`, `region_weight` |
| S3 | Layout-aware questions ("cover", "first/last page", "page N", "second slide"): a layout channel plus a page bonus. | `layout_queries=True` |
| F4 | Evidence packaged as one structural block per anchor: the anchor plus its region's elements in reading order, centred on the anchor, capped. A heading with no content of its own takes the following elements. Citations highlight the block's combined bounding box. | `evidence_packaging="blocks"`, `block_chars` |
| F1 | Context-aware reranking: the reranker sees the element with its reading-order neighbours, or the whole page on slide-like pages. | `rerank_context="window"` |
| F2 | Reranker model: `BAAI/bge-reranker-base` evaluated against ms-marco-MiniLM. | `reranker_model` |
| F7 | Prompt: prefer a supported partial answer over refusing when the evidence is related. | `backend/llm.py` |

> **Note on `data/experiments/dev_steps`.** Rows `s3_S2`, `s4_S2_F4` and `s4b_F4_only` there
> were computed before the ranking counted each structural region once (METRICS.md §0). Their
> ranking metrics are therefore not comparable with later runs; their context metrics are
> unaffected. The `dev_tune*` runs are the valid source for all later decisions.

## Step results on the development split (retrieval stage; generator not involved)

Ranking over each system's retrieval units (METRICS.md §0). Run folders are
`data/experiments/dev_steps`, `dev_tune` and `dev_tune2`.

| Step | Recall@5 | nDCG@5 | Context recall | Answer in context | Context tokens |
|---|---|---|---|---|---|
| B3 hybrid RAG (reference) | 0.693 | 0.645 | 0.693 | 0.429 | 1,387 |
| v1 StructRAG | 0.771 | 0.714 | 0.695 | 0.357 | 1,050 |
| + F3 (gate −9, placeholder) | 0.771 | 0.714 | 0.700 | 0.429 | 1,169 |
| + F3 + F4 blocks (1,000 chars), α = 0 | 0.795 | 0.742 | 0.758 | 0.476 | 1,551 |
| + F3 + F4 + S2 (α = 0.25, 1,000 chars) | 0.820 | 0.759 | 0.760 | 0.452 | 1,552 |
| + F3 + F4 + S2 (α = 0.25, 1,600 chars) | 0.820 | 0.759 | 0.775 | 0.476 | 1,978 |

Observations:
1. **F3** fixes the loss of evidence: answer-in-context rises from 0.357 to 0.429 with the same ranking.
2. **F4** blocks carry the surrounding structure to the generator: context recall 0.70 → 0.76–0.78,
   answer-in-context up to 0.476.
3. **S2** improves ranking: Recall@5 0.795 → 0.820 and nDCG 0.742 → 0.759–0.770, because a slide or
   layout region with several relevant pieces now outranks isolated matches.
4. All of these settings use more context tokens than B3. Budget-constrained settings are
   selected next.

## Selection rule for the frozen v2 configuration (fixed in advance)

1. **Constraint:** mean context tokens ≤ B3 hybrid on the development split, so v2 is not bought
   with a larger context.
2. **Objective:** maximise `context_answer_hit`.
3. **Ties (within 0.01):** higher context recall, then higher nDCG@5, then fewer tokens.
4. The gate threshold is then calibrated on top of the chosen configuration with the
   pre-registered out-of-scope rule (at least 90% rejection).

## Budget-constrained configurations (`data/experiments/dev_tune2`)

Grid: α ∈ {0.25, 0.5}, block ∈ {800, 1100} characters, maximum units ∈ {4, 5}, guaranteed
units 3. Hybrid RAG (B3) uses 1,387 tokens.

| Configuration | Recall@5 | nDCG@5 | Context recall | Answer in context | Tokens |
|---|---|---|---|---|---|
| **α 0.25, 1,100 chars, 5 units ("C")** | 0.820 | 0.759 | 0.718 | **0.452** | 1,278 |
| α 0.5, 1,100 chars, 5 units | 0.820 | 0.770 | 0.718 | 0.429 | 1,322 |
| α 0.25, 1,100 chars, 4 units | 0.820 | 0.759 | 0.681 | 0.405 | 1,082 |
| α 0.25, 800 chars, 5 units | 0.820 | 0.759 | 0.718 | 0.381 | 1,071 |

C is the best configuration within the budget.

## Adding S3, F1 and F2 to C (`data/experiments/dev_tune3`)

| Configuration | Recall@5 | nDCG@5 | MRR@5 | Context recall | Answer in context | Tokens | Retrieval s |
|---|---|---|---|---|---|---|---|
| B3 hybrid | 0.693 | 0.645 | 0.675 | 0.693 | 0.429 | 1,387 | 1.1 |
| C | 0.820 | 0.759 | 0.775 | 0.718 | 0.452 | 1,278 | 1.0 |
| **C + S3 (layout questions)** | **0.845** | **0.807** | **0.833** | **0.793** | **0.476** | 1,353 | 1.0 |
| C + S3 + F1 (window reranker input) | 0.818 | 0.779 | 0.800 | 0.773 | 0.405 | 1,363 | 1.3 |
| C + S3 + F2 (bge-reranker-base) | 0.792 | 0.761 | 0.792 | 0.764 | 0.429 | 1,514 | 5.3 |
| C + S3 + F1 + F2 | 0.772 | 0.742 | 0.776 | 0.752 | 0.452 | 1,521 | 7.0 |

- **S3 is kept:** it is better on every metric and within the budget.
- **F1 and F2 are rejected:** both are worse, and F2 is 5× slower.
  - Adding surrounding text to the reranker input dilutes the element-level match. Structural
    context works better when it is used to aggregate scores (S2) and to package evidence (F4)
    than when it is used as reranker input.
  - The larger bge reranker does not help on these slide- and chart-heavy documents.
- Both remain in the test run as "add-on" ablations, so these negative findings are reported.

## Gate calibration on top of C + S3 (`data/experiments/calibration_v2/gate_calibration.md`)

| Gate | Answer in context | Context recall | Tokens | Out-of-scope rejected |
|---|---|---|---|---|
| −6 | 0.447 | 0.698 | 1,216 | 0.99 |
| −7 | 0.447 | 0.725 | 1,242 | 0.99 |
| **−8 (chosen)** | **0.500** | **0.782** | 1,339 | **0.99** |
| −9 | 0.500 | 0.782 | 1,339 | 0.96 |
| −10 | 0.500 | 0.796 | 1,370 | 0.88 (violates the constraint) |

Compared with v1's per-element floor (dev context recall 0.60 at 97% rejection), the gate gives
**both** robustness (99% of off-topic questions refused) **and** evidence (context recall 0.78).
(Answer-in-context here counts answerable questions with gold pages, so the denominator differs
slightly from the run tables.)

## Frozen v2 configuration

Defaults in `backend/retrieval_settings.py`:
- `relevance_mode="gate"`, `gate_threshold=-8.0`, `guaranteed_evidence=3`
- `structural_relevance="regions"`, `region_weight=0.25`, `sparse_page_elements=8`,
  `use_spatial_relations=True`
- `layout_queries=True`
- `evidence_packaging="blocks"`, `block_chars=1100`, `max_evidence_items=5`
- `rerank_context="element"`, reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`
- prompt: chosen by the development answer comparison below

v1 is reproducible as `RetrievalSettings.v1()` and as the `StructRAG_v1` system.

## F7 — prompt (development answers, `data/experiments/dev_prompt`)
Rule (fixed in advance): the higher official accuracy on the development split wins; if the two
are within 0.02, the higher F1 wins. Both prompts ran with the frozen v2 retrieval, on 57 questions.

| Prompt | Accuracy | F1 | Answer recall | Answer precision | Refusal rate | Refusal P / R |
|---|---|---|---|---|---|---|
| v1 | 0.298 | 0.103 | 0.071 | 0.188 | 0.72 | 0.34 / 0.93 |
| **v2 (chosen)** | 0.298 | **0.118** | 0.095 | 0.154 | 0.54 | 0.42 / 0.87 |

The accuracies tie, so the F1 tie-break selects **prompt v2**. It refuses less and answers more
answerable questions. From here on the prompt is v2 for **every** system, baselines included
(`PROMPT_VERSION=v2`).

**Main observation.** The generator, not retrieval, now limits end-to-end quality:
- v2 retrieval places the gold answer in the context for about half of the answerable
  development questions;
- but the 3B generator answers only about 10% of the answerable questions correctly.

This is reported as a finding. A stronger free local model (e.g. `qwen2.5:7b`) is the natural
next step and would apply equally to every system.

During this run the generator looped once without a length limit (ERROR_ANALYSIS E4).
`LLM_MAX_TOKENS=512` now applies everywhere.

## F7b — the project's original prompt ("v0"), tested on the development split

- **Motivation:** error analysis showed the generator often refusing, and the 3B model copying
  the prompt's example (ERROR_ANALYSIS E5/E6). The user reported that their original,
  pre-StructRAG prompt worked well in manual use.
- **What v0 is:** that prompt word for word, as a single user message with no system prompt,
  plus two lines required by the pipeline: numbered references for citations, and a final-answer
  line for scoring.
- **Setup:** the same retrieval, model and rule as F7 (`data/experiments/dev_prompt`, 57 questions).

| Prompt | Accuracy | F1 | Answer recall | Refusal rate | Refused although the answer was in context | Copied the prompt example |
|---|---|---|---|---|---|---|
| v1 | 0.298 | 0.103 | 0.071 | 0.72 | 10 / 16 | 5 |
| **v2 (kept)** | **0.298** | **0.118** | 0.095 | 0.54 | 10 / 16 | 6 |
| v0 (original) | 0.228 | 0.000 | 0.000 | 0.72 | 12 / 16 | 0 |

**Decision: keep v2.** Its accuracy is 0.07 higher, beyond the 0.02 tie margin.

Observations from the raw outputs:
- v0 removes the example-copying.
- v0 does not reduce refusals.
- v0's source-mention rule makes the final answer start with a file name ("According to
  PIP_…pdf"), so numeric answers pick up digits from the file name.
- The development questions often need counting or arithmetic across tables and charts; the 3B
  model fails at these with every prompt.

## F8 — generation fix: hosted answer model and prompt v3 (development split, 2026-10-03)

- **Motivation:** on the test subset every system scored about the same answer accuracy (0.27
  with qwen2.5:3b, 0.34–0.36 with qwen2.5:7b), close to the 0.239 that "always refuse" would
  score. The generator refused about 60% of the time, also when the answer was in the context
  (ERROR_ANALYSIS E5), and the 3B model copied the prompt example (E6/E9).
- **What changed (generation only; no retrieval file was touched):**
  - a hosted answer model through an OpenAI-compatible API (`LLM_PROVIDER=openai_compatible`,
    `backend/llm.py`), run from `.env.cloud`;
  - prompt `v3`: no content example, figure text treated as evidence, counting and arithmetic
    invited, refusal only when no block relates to the question;
  - prompt `v3p`: prompt v3 with a plain evidence header (`[n] (page P)` only).
- **Model:** `gemini-3.5-flash-lite` on the free tier, `LLM_MAX_TOKENS=2048`, temperature 0.1.
  - `gemini-3.8-flash` and `gemini-3.5-flash` are limited to 20 free requests per day, so they
    could not be used. Their partial outputs are kept apart
    (`data/experiments/dev_cloud_partial_gemini35flash`, `dev_cloud_smoke`) and are not reported.
- **Setup:** frozen v2 retrieval settings, 57 development questions, run
  `data/experiments/dev_cloud` (`scripts/run_dev_cloud.ps1`).
- **Rule (fixed in advance):** the highest accuracy wins; within 0.02, the higher F1 wins. Stop
  if no variant reaches 0.30 accuracy on the answerable questions.

| Variant | Accuracy | F1 | Answerable (42) | Unanswerable (15) | Refusal rate | Answer in context (16): correct / refused | Copied example |
|---|---|---|---|---|---|---|---|
| qwen2.5:3b, prompt v2 (F7, for reference) | 0.298 | 0.118 | – | – | 0.54 | – / 10 | 6 |
| hosted, prompt v2 | 0.474 | 0.371 | 0.310 | 0.933 | 0.51 | 9 / 4 | 0 |
| **hosted, prompt v3 (chosen)** | **0.509** | **0.436** | **0.405** | 0.800 | 0.37 | 12 / 2 | 0 |
| hosted, prompt v3, plain evidence | 0.509 | 0.421 | 0.381 | 0.867 | 0.40 | 11 / 2 | 0 |

**Decision: prompt v3 with the standard evidence format.** v3 and v3p tie on accuracy, so the
F1 tie-break selects v3. The stop rule is passed (0.405 on answerable questions).

Observations:
- The model accounts for most of the gain (0.298 → 0.474 with the same prompt v2).
- Prompt v3 adds 0.035 accuracy and 0.065 F1, and cuts refusals when the answer is in the
  context from 4 to 2 of 16. It gives up some refusal recall on unanswerable questions
  (0.933 → 0.800).
- The plain evidence format does not help the hosted model, so the earlier 3B observation
  (plain text answered better than blocks) is a small-model effect.
- With 57 questions the confidence intervals are wide ([0.37, 0.63] for v3); the differences
  between the three hosted variants are not statistically established.

**Test run with the chosen setup** (`data/experiments/mmlb_v2_cloud`, `scripts/run_test_cloud.ps1`,
`PROMPT_OVERRIDE=v3` for every system, retrieval reused from `mmlb_v2`): StructRAG v2 0.550,
B3 hybrid 0.527, B2 dense + rerank 0.511 accuracy; differences not significant. Full tables are
in RESULTS.md §4. This run is post-hoc: it was tuned on the development split after the
pre-registered `mmlb_v2` run.

## F9 — prompt v3 with the local 3B model (development split, 2026-10-03)

- **Motivation:** in the live app (qwen2.5:3b, prompt v2) the sample question about RSA
  encryption time was answered by repeating the prompt's example sentence (ERROR_ANALYSIS E9).
- **Setup:** the same retrieval, model and rule as F7 (`data/experiments/dev_prompt`, system
  `v2_prompt3`, 57 questions).

| Prompt (qwen2.5:3b) | Accuracy | F1 | Answerable (42) | Unanswerable (15) | Refusal rate | Answer in context (16): correct / refused | Answers containing "256" |
|---|---|---|---|---|---|---|---|
| v2 (current default) | 0.298 | 0.118 | 0.095 | 0.867 | 0.54 | 3 / 10 | 14 |
| v3 | 0.281 | **0.256** | **0.262** | 0.333 | 0.23 | 7 / 3 | 0 |

- **By the rule** (accuracy within 0.02, then F1) **v3 wins.**
- **Trade-off:** v3 answers many more answerable questions correctly and never copies an
  example, but it refuses far less on unanswerable questions (correct on 5 of 15, against 13 of
  15), so it more often gives an answer the documents do not support.
- **Decision (user, 2026-10-03):** an F1 of 0.256 is still low, so the live app uses the hosted
  model (gemini-3.5-flash-lite, free tier) with prompt v3, set in the local `.env`. The code
  defaults (Ollama, prompt v2) are unchanged and the frozen benchmark runs are not affected.
  Browser check: the RSA question is answered "240 ms [1]" from Table VII in 2.4 s.

## F10 — marginal-gain evidence selection (the Review 3 design), development split

- **Motivation:** the Review 3 design selected evidence with a set-aware greedy loop that adds
  a unit only while its marginal gain is positive. v2 uses fixed rules instead (three guaranteed
  units, a margin of 7, a redundancy check, five units). F10 implements the planned selector.
- **Method (`selection="marginal"`, `backend/retrieval.py: select_marginal`):** start with the
  best unit; then re-score every remaining unit against the chosen set and add the one with the
  largest gain, until the best gain is below `gain_threshold` or a hard limit is reached.
  gain = 1.0·relevance + 1.0·new question-term coverage + 0.5·modality fit + 0.3·coherence
  − 1.0·redundancy − 1.0·cost, where relevance = exp((s − s_best)/3), coherence = linked by a
  reference, caption, containment or same-section edge to a chosen unit, redundancy = highest
  token Jaccard with a chosen unit, cost = characters / 14,000. With `link_evidence`, elements
  linked to the top five units by references ("see Table 5" ↔ Table 5, across pages) are
  reranked and added to the pool. The weights were fixed before any run.
- **Grid:** gain_threshold ∈ {0.0, 0.1, 0.2, 0.3, 0.4} × link_evidence ∈ {on, off}; all other
  settings are the frozen v2 values. The frozen v2 rules run in the same development run as the
  reference.
- **Rule (fixed before the runs):**
  1. keep the configurations whose development context recall and answer-in-context are each
     at most 0.02 below the frozen v2 values of the same run;
  2. among those, choose the one with the fewest mean context tokens;
  3. ties within 30 tokens: higher answer-in-context, then link_evidence on.
  If no configuration satisfies 1, the one with the highest answer-in-context is reported, and the
  report states that the marginal selector did not match v2's evidence quality.
- **Development results** (run `data/experiments/dev_marginal`, 57 questions; ranking metrics
  are identical for every row because selection acts after ranking: Recall@5 0.845, nDCG@5
  0.807):

| Configuration | Context recall | Answer in context | Evidence units | Context tokens | Passes rule step 1 |
|---|---|---|---|---|---|
| Frozen v2 rules (reference) | 0.793 | 0.421 | 4.26 | 1,353 | – |
| Marginal, threshold 0.0 | 0.778 | 0.447 | 4.00 | 1,306 | yes |
| **Marginal, threshold 0.1 (chosen)** | **0.778** | **0.447** | **3.75** | **1,232** | **yes** |
| Marginal, threshold 0.2 | 0.766 | 0.421 | 3.35 | 1,120 | no (recall) |
| Marginal, threshold 0.3 | 0.741 | 0.421 | 3.07 | 1,044 | no |
| Marginal, threshold 0.4 | 0.728 | 0.395 | 2.67 | 908 | no |

  - **Chosen by the rule: threshold 0.1 with reference links on.** It sends 0.5 fewer units and
    9% fewer tokens than the v2 rules, with context recall 0.015 lower and answer-in-context
    0.026 higher.
  - **Reference links had no effect** on the development split (links on and off give identical
    results): no linked candidate was found for any question. The benchmark index contains only
    2 REFERENCES edges and 20 CAPTION_OF edges across all 17 documents, because these reports
    and slide decks rarely write "see Table 5" and Docling links few captions. The link step is
    covered by a unit test but cannot be evaluated on this benchmark. The same scarcity explains
    why the link-following expansion of v1 showed no measurable effect.
- **Test results** (run `data/experiments/mmlb_v3_cloud`, 109 questions, hosted model with
  prompt 3; retrieval of StructRAG, B2, B3 and A_no_adaptive and the answers of StructRAG, B2 and
  B3 reused unchanged from `mmlb_v2` and `mmlb_v2_cloud`):

| System | Recall@5 | Context recall | Answer in context | Units | Tokens | Accuracy | F1 |
|---|---|---|---|---|---|---|---|
| B0 BM25 only (new baseline) | 0.709 | 0.709 | 0.493 | 4.79 | 1,259 | 0.503 | 0.456 |
| B2 dense + rerank | 0.688 | 0.688 | 0.449 | 5.00 | 1,316 | 0.511 | 0.452 |
| B3 hybrid | 0.676 | 0.676 | 0.478 | 5.00 | 1,316 | 0.527 | 0.492 |
| v2 with plain top-k (A_no_adaptive) | 0.817 | 0.731 | 0.507 | 4.95 | 1,590 | 0.550 | 0.506 |
| **StructRAG v2 (rules)** | 0.817 | 0.726 | 0.493 | 4.19 | 1,331 | 0.550 | 0.506 |
| **StructRAG v2 + marginal selector** | 0.817 | 0.713 | 0.449 | 3.46 | 1,077 | 0.521 | 0.473 |

  Paired comparisons (difference [95% CI], permutation p):
  - marginal minus v2 rules: tokens −253 [−323, −190], p < 0.001; units −0.73, p < 0.001;
    context recall −0.013 (p = 0.53); answer in context −0.043 (p = 0.25); accuracy −0.029
    [−0.065, −0.001], p = 0.13.
  - marginal minus plain top-k: tokens −512 (−32%), p < 0.001; accuracy −0.029 (p = 0.34).
  - v2 rules minus plain top-k: tokens −259 (−16%), p < 0.001; accuracy +0.000 (p = 1.00).
  - v2 rules minus B0 BM25: Recall@5 +0.108 (p = 0.002); accuracy +0.047 (p = 0.18).
- **Reading.** The marginal selector does what the Review 3 design intended: it sends the
  smallest evidence sets of all systems (3.46 units, 1,077 tokens, 32% fewer than plain top-k
  and 18% fewer than the flat baselines). The cost is a small loss of answer evidence and
  2.9 points of accuracy, which is not significant by the permutation test (p = 0.13) although
  the bootstrap interval only just excludes zero. The v2 rules meet the Review 3 success
  criterion ("equal answer quality with smaller contexts than fixed top-k") exactly; the
  marginal selector trades a little quality for a further 19% reduction. The threshold was not
  re-tuned on the test subset.
- **Test protocol:** the chosen configuration is run once on the test subset (new run, retrieval
  reused for unchanged systems), answered with the same hosted model and prompt 3 as
  `mmlb_v2_cloud`, and reported next to the frozen v2 results. A BM25-only flat baseline
  (`B0_bm25`) and answers for the plain top-k variant (`A_no_adaptive`) are added in the same run.

## F11 — the full Review 3 selection score and the multimodal answer step (2026-10-14)

- **Motivation:** F10 implemented the selection loop of Review 3 but not its full score: it had no
  structural-relevance or utility term, coherence was a yes/no flag, and it stopped only on a gain
  threshold. On the test subset it lost 2.9 accuracy points (n.s.). F11 implements the score as
  proposed in Review 3, and the Review 3 "multimodal LLM" step.
- **Score (`gain_version="review3"`, `backend/retrieval.py: review3_gain, select_review3`).** For
  a unit u and the chosen set E:

  Score(u | E) = 0.75·R + 0.25·SR + g·(0.5·Coh·(1 − Red) + 1.0·Mod + 0.5·Util + 1.0·Comp)
  − 1.0·Red − 1.0·Cost, with g = max(R, SR)

  - R (relevance) = exp((s_u − s_best)/3), s = reranker score of the element;
  - SR (structural relevance) = exp((S(r_u) − S_best)/3), S = log-sum-exp score of the unit's
    structural region (S2);
  - Coh (coherence, graded) = 1 for an explicit structural link to a unit of E (reference, caption,
    table/row parent-child), 0.6 for the same section, 0.3 for the same or an adjacent page, else 0;
    multiplied by (1 − Red) so that a repeat earns no coherence;
  - Mod (modality fit) = 1 if u is a table/figure the question asks for and E has none yet, 0.5 if E
    has one, else 0;
  - Util (utility) = does u contain the kind of answer the question expects: the question is typed
    as percentage, date, number, list, entity or other from its wording; u scores 1 if it contains a
    percentage / year / number (or is a table) / list, 0.5 for a bare number on a percentage
    question, 0 otherwise or when the type is entity/other;
  - Comp (complementarity) = share of question terms u covers that E does not cover yet, + 0.25 if
    u comes from a page E does not cover;
  - Red (redundancy) = highest token Jaccard with a unit of E; units at Jaccard ≥ 0.8 (the v2
    redundancy threshold) are dropped;
  - Cost = characters / 2,200 (a full 1,100-character block costs 0.5).
- **Choices the Review 3 plan left open** (made before any run, with the reasons):
  - *How the terms combine.* A plain sum lets an irrelevant unit win on support terms alone
    (new page + a number + a section match). The support terms are therefore gated by
    g = max(R, SR): they decide between relevant units and add little to irrelevant ones.
  - *R / SR split 0.75 / 0.25* mirrors the v2 blend of element and region score (α = 0.25).
  - *Adaptive stopping* has two parts: the gain threshold (as in F10) and a sufficiency stop. The
    loop stops once E covers ≥ 90% of the question terms, contains the table/figure the question
    asks for, and contains the expected kind of answer.
  - *The first unit* is always kept (the v2 gate has already judged the question answerable).
- **Multimodal answer step (`GENERATION_SUPPORTS_IMAGES=true`, `backend/llm.py`).** The hosted
  answer model receives the figure image of every selected figure, and of figures inside a
  selected block. At most 2 images (MAX_IMAGES), each downscaled to ≤ 1,024 px and labelled
  "Figure image for evidence [n]". The text evidence is unchanged.
- **Development grid (retrieval stage):** gain_threshold ∈ {0.0, 0.25, 0.5, 0.75} ×
  sufficiency_stop ∈ {on, off}. The frozen v2 rules and the F10 selector run in the same run as
  references.
- **Rule (fixed before the runs).** F10 lost answer evidence on the test subset, so the margin is
  tighter than in F10:
  1. keep the configurations whose development context recall and answer-in-context are each at
     most 0.01 below the frozen v2 values of the same run;
  2. among those, choose the one with the fewest mean context tokens;
  3. ties within 30 tokens: higher answer-in-context, then sufficiency stop on.

  If no configuration passes step 1, the one with the highest answer-in-context is taken and the
  report says so.
- **Answer check (development split, hosted model, prompt v3):** the chosen configuration is
  answered with and without images, and the v2 rules with images. Images are kept in the final
  system if they do not lower development accuracy. The development answers are reported whatever
  they show. The test subset is run once afterwards.
- **Term ablations:** each term's weight set to 0 in turn (and the sufficiency stop off), retrieval
  stage on the test subset, after the configuration is fixed.
- **Development grid results** (run `data/experiments/dev_review3`, 57 questions; context recall
  over 40 questions with gold pages, answer-in-context over 38; ranking metrics identical for every
  row, Recall@5 0.845):

| Configuration | Context recall | Answer in context | Evidence units | Context tokens |
|---|---|---|---|---|
| Frozen v2 rules (reference) | 0.793 | 0.421 | 4.26 | 1,353 |
| F10 marginal, threshold 0.1 (reference) | 0.778 | 0.447 | 3.75 | 1,232 |
| Review 3, threshold 0.0, stop on | 0.776 | 0.395 | 3.07 | 991 |
| **Review 3, threshold 0.0, stop off (chosen)** | **0.788** | **0.395** | **3.33** | **1,077** |
| Review 3, threshold 0.25, stop on | 0.751 | 0.342 | 2.63 | 873 |
| Review 3, threshold 0.25, stop off | 0.763 | 0.342 | 2.84 | 942 |
| Review 3, threshold 0.5, stop on | 0.707 | 0.316 | 2.11 | 696 |
| Review 3, threshold 0.5, stop off | 0.720 | 0.316 | 2.21 | 731 |
| Review 3, threshold 0.75, stop on / off | 0.645 | 0.263 | 1.56 | 494 |

  - **No configuration passed step 1.** The best Review 3 rows lose answer-in-context on exactly one
    of 38 questions (devb_0010, a two-hop question whose answer v2 only carried in its fifth unit).
    With 38 questions one question is 0.026, so the 0.01 margin meant "lose no question". The
    selector was not changed for that question.
  - **Fallback applied as fixed:** highest answer-in-context, a tie between threshold 0.0 with the
    stop on and off, broken by context recall: **threshold 0.0, sufficiency stop off**. Against the
    v2 rules it sends 0.93 fewer units and 20% fewer tokens, with context recall 0.005 lower.
  - The sufficiency stop saves a further 86 tokens but costs context recall (0.012), so it is off
    in the chosen configuration and tested as an ablation.
- **Development answer check** (hosted model, prompt v3, 57 questions; runs
  `dev_review3_text`, `dev_review3_images`): v2 rules 0.509 accuracy (text); Review 3 selector
  0.491 (text) and **0.544 with figure images**. By the fixed rule (images ≥ text) the images are
  kept. The free-tier daily quota (500 requests) ran out during this run on 2026-10-14; the run
  was resumed on 2026-10-15 with a key from a second free project (same model).
- **Test results** (109 questions, run once; `mmlb_r3_cloud` = text evidence, earlier systems'
  retrieval and answers reused unchanged from `mmlb_v3_cloud`; `mmlb_r3_cloud_images` = the same
  retrieval answered with figure images):

| System | Recall@5 | Context recall | Answer in context | Units | Tokens | Accuracy | F1 |
|---|---|---|---|---|---|---|---|
| B0 BM25 only | 0.709 | 0.709 | 0.493 | 4.79 | 1,259 | 0.503 | 0.456 |
| B2 dense + rerank | 0.688 | 0.688 | 0.449 | 5.00 | 1,316 | 0.511 | 0.452 |
| B3 hybrid | 0.676 | 0.676 | 0.478 | 5.00 | 1,316 | 0.527 | 0.492 |
| v2 with plain top-k | 0.817 | 0.731 | 0.507 | 4.95 | 1,590 | 0.550 | 0.506 |
| StructRAG v2 (rules) | 0.817 | 0.726 | 0.493 | 4.19 | 1,331 | 0.550 | 0.506 |
| v2 rules + figure images | 0.817 | 0.726 | 0.493 | 4.19 | 1,331 | 0.550 | 0.522 |
| F10 marginal selector | 0.817 | 0.713 | 0.449 | 3.46 | 1,077 | 0.521 | 0.473 |
| Review 3 selector (text) | 0.817 | 0.708 | 0.420 | 3.21 | 888 | 0.522 | 0.492 |
| **Review 3 selector + figure images** | 0.817 | 0.708 | 0.420 | **3.21** | **888** | **0.541** | **0.519** |

  Paired comparisons (difference [95% CI], permutation p):
  - Review 3 + images minus v2 rules (text): accuracy −0.009 [−0.064, +0.046], p = 1.00;
    tokens −443 (−33%) [−541, −349], p < 0.001; units −0.98, p < 0.001.
  - Review 3 + images minus plain top-k: accuracy −0.009 [−0.083, +0.064], p = 1.00; tokens −702
    (−44%).
  - Review 3 + images minus Review 3 text: +0.018 (p = 0.71). v2 + images minus v2 text: +0.000.
  - Review 3 text minus v2 rules: −0.028 [−0.073, +0.009], p = 0.39; answer-in-context −0.072
    [−0.145, −0.014], p = 0.06.
- **Term ablations** (test subset, retrieval stage; difference to the Review 3 selector, permutation p):

| Term removed | Context recall | Answer in context | Units | Tokens |
|---|---|---|---|---|
| (Review 3 selector) | 0.708 | 0.420 | 3.21 | 888 |
| Relevance R | −0.038 (p = 0.03) | −0.072 (p = 0.06) | 2.40 | −246 |
| Structural relevance SR | −0.023 (p = 0.06) | 0.000 | 2.63 | −174 |
| Coherence | −0.006 | 0.000 | 3.12 | −38 |
| Modality fit | 0.000 | −0.014 | 3.19 | −11 |
| Utility | −0.016 | −0.014 | 2.88 | −111 |
| Complementarity | −0.026 (p = 0.06) | 0.000 | 3.03 | −50 |
| Redundancy (penalty + filter) | +0.019 | +0.014 | 3.82 | +150 |
| Cost | +0.036 (p = 0.03) | +0.072 (p = 0.06) | 4.14 | +420 |
| Adaptive stopping (fill to 5) | +0.037 (p = 0.02) | +0.043 | 4.41 | +333 |
| + sufficiency stop | −0.012 | −0.014 | 3.10 | −24 |

- **Reading.**
  - The Review 3 design is implemented in full: set-aware greedy selection with all eight score
    terms and adaptive stopping, and a multimodal answer model.
  - With figure images it answers within one question of the v2 rules and of plain top-k
    (0.541 vs 0.550, p = 1.00; F1 0.519 vs 0.506). It sends the smallest evidence sets of every
    system: 3.2 units and 888 tokens, 33% fewer than the v2 rules and 44% fewer than plain top-k.
    This meets the Review 3 success criterion in the sense of no measurable loss with much
    smaller contexts. Equivalence is not proven: the confidence interval is wide (±0.07).
  - Text-only, the selector loses 2.8 points (n.s.). The figure images recover most of that
    loss: the smaller set relies more on figures, and the images let the model read them.
  - The ablations show that every positive term (relevance, structural relevance,
    complementarity, utility) keeps evidence in the set. The cost penalty and the stopping rule
    are what shrink it, and they also cause the loss of answer evidence. Removing the cost term
    restores v2's answer-in-context (0.493) at v2's size (1,309 tokens). This is a test-set
    observation; the configuration was not changed because of it.
  - Coherence and modality fit have small effects on this benchmark, which has few explicit
    links (2 REFERENCES edges) and few table/figure-targeted questions.

## Freeze

- **Frozen on 2026-09-28**, after the full test suite passed (152 tests).
- The code hashes are recorded in the test run's `manifest.json`.
- The test subset (11 documents, 109 questions) is evaluated once, in run `mmlb_v2`.
