# StructRAG architecture

StructRAG answers questions over PDFs by retrieving **structured document elements** and the
**relationships between them**, instead of flat text windows. This document describes every
stage precisely enough to be written up as a method section. Parameter defaults are the values
in `backend/config.py`; all are configurable via `.env`.

```text
PDF ─► Docling layout/table/OCR ─► structured elements ─► relationships ─► PostgreSQL
                                        │
                              contextual search text ─► BGE embeddings ─► FAISS (+ id mapping)
Query ─► analysis ─► 5 candidate channels ─► RRF fusion ─► cross-encoder rerank (+ identifier bonus)
      ─► promotion (row→table, caption→figure) ─► structural expansion ─► adaptive evidence selection
      ─► grounded generation with [n] markers ─► application-built citations
```

## 1. Ingestion (`backend/ingestion.py`)

1. **Identity:** SHA-256 of the file. `document_id = "doc_" + sha256[:16]`. A file whose hash is
   already stored is reported as a duplicate, and nothing is written.
2. **Parsing:** Docling `DocumentConverter`, with layout analysis, TableFormer table structure
   and picture extraction (`images_scale = 2`).
   - PDFs of 100 pages or more are converted in 25-page batches.
   - Pages missing from a batch result are retried individually.
3. **OCR plan:**
   - **Auto Detect:** OCR is enabled when any page has fewer than 20 characters of text layer
     but contains images or drawings.
   - **Force OCR:** full-page OCR on every page.
   - **Disable OCR:** OCR is never run.
   - If OCR conversion raises an error, the document is converted again without OCR, and the
     failure is recorded.
4. **Element model:** every element records its type, page, bounding box (PDF points, top-left
   origin), section path and document order.

   | Element (`chunk_type`) | Content |
   |---|---|
   | `SectionHeaderItem` | Heading text. The level comes from its numbering (`IV.` → 1, `A.` → 2, `3.2` → 2, `1)` → 3), with Docling's level as fallback. |
   | `TextItem` | A paragraph. Paragraphs longer than 1,500 characters are split at sentence boundaries, and each part keeps a `split_part` index. |
   | `ListItem` | The items of a Docling list group, joined. |
   | `TableItem` | The full table as Markdown, with the structured grid (`headers`, `rows`) and title stored in metadata. |
   | `TableRowItem` | One row as `Header: value \| …`. Emitted for tables with 2 or more rows; linked to its table. |
   | `PictureItem` | Caption, Florence-2 description and Tesseract OCR text; the image file is saved. |
   | `CaptionItem` | The caption text, linked to its table or figure. |
   | `FormulaItem`, `CodeItem` | The formula or code text. |

   **Caption recovery.** Docling does not always link captions. Three heuristics fill the gap:
   - IEEE-style tables: a bare "TABLE IX" line followed by its title (which Docling labels as a
     heading) becomes the table's caption.
   - A "Fig. N" text within three elements of a picture becomes that picture's caption.
   - "Table N" / "Figure N" in a caption become the labels `table:N` / `figure:N`. Roman numerals
     are normalised, so Table IX is `table:9`.
5. **Contextual search text** (`build_search_text`) is what gets embedded and BM25-indexed. It is
   the element's content prefixed by its section path, with type-specific framing:

   | Element | Search text |
   |---|---|
   | Table | Title, column names and the first 2,500 characters of the Markdown. |
   | Table row | Table title and the row. |
   | Figure | Caption, description, OCR text (up to 800 characters) and the neighbouring paragraphs. |
   | Short text / formula (under 250 characters) | Prefixed with the preceding paragraph (`context_before`). |

6. **Relationships** (`backend/structural.py`). Types:

   | Relationship | Meaning |
   |---|---|
   | `NEXT` / `PREVIOUS` | Reading order, excluding table rows. |
   | `SAME_PAGE` / `SAME_SECTION` | Pairs of elements at most `RELATION_WINDOW = 8` positions apart, both directions. This keeps the edge count linear in document length. |
   | `CONTAINS` | Heading → the elements of its section, and heading → subheading. |
   | `PARENT_OF` / `CHILD_OF` | Heading hierarchy, and table ↔ its rows. |
   | `CAPTION_OF` | Caption → its table or figure. |
   | `REFERENCES` / `REFERENCED_BY` | Text mentioning "Fig. 2", "Table IV" or "Section 3.1" ↔ the labelled element. |
   | `TABLE_OF_SECTION` / `IMAGE_OF_SECTION` | Table or figure → its section heading. |

7. **Embedding:** `BAAI/bge-base-en-v1.5` (768-d). Vectors are L2-normalised, and each passage
   gets the prefix `"Represent this sentence for retrieval: "`, kept for compatibility with the
   original index.
8. **Atomic persistence** (`backend/vector_store.py`), all under a file lock:
   1. Reload FAISS (`IndexFlatL2` on unit vectors, which is equivalent to cosine similarity).
   2. Append the new vectors and write the index and mapping to temporary files.
   3. Commit PostgreSQL.
   4. `os.replace` the temporary files into place.

   If the process crashes after the PostgreSQL commit, the result is database rows without
   vectors, which `manage check` detects and `manage repair` fixes. The FAISS position → chunk_id
   mapping (`.npy`) is the only link between FAISS and PostgreSQL. A sidecar
   `*.meta.json` records the model and passage prefix so a model mismatch is detected.

## 2. Retrieval (`backend/retrieval.py`, settings in `backend/retrieval_settings.py`)

### 2.1 Query analysis (`analyze_query`)
- **`wants_table`:** the query mentions table words (table, row, column, compare, highest, …)
  or a "Table N" reference.
- **`wants_image`:** the query mentions figure words (figure, diagram, chart, graph, flowchart,
  architecture, shown, …) or a "Fig. N" reference.
- **`identifiers`:** tokens containing digits (E-1047, P-256, AES-256) or upper-case acronyms.
- **`references`:** `figure:N`, `table:N` and `section:N` labels, normalised the same way as at
  ingestion.

### 2.2 Candidate channels (`gather_candidates`)

| Channel | Source | Size |
|---|---|---|
| `dense` | FAISS over all admissible elements, query prefix "Represent this sentence for searching relevant passages: ". Similarity = 1 − d²/2. | `DENSE_CANDIDATES = 30` |
| `bm25` | Okapi BM25 (k1 = 1.5, b = 0.75) over the search text, using an identifier-preserving tokenizer: `p-256` → {`p-256`, `p256`, `p`, `256`}. | `BM25_CANDIDATES = 30` |
| `table` | Dense search restricted to Table and TableRow elements. | `MODALITY_CANDIDATES = 5` |
| `image` | Dense search restricted to Picture and Caption elements. | 5 |
| `structural` | Elements whose label matches a query reference (e.g. "Table IV" → `table:4`). | All matches |

Restricted searches use a FAISS `IDSelectorBatch` over the allowed positions. Document scope (the
user selecting specific documents) is applied the same way.

### 2.3 Reciprocal Rank Fusion (`rrf_fuse`)
`score(d) = Σ_c w_c / (k + rank_c(d))`, with `k = RRF_K = 60`. Channel weights:

| Channel | Weight |
|---|---|
| dense | 1.0 |
| bm25 | 1.5 if the query contains identifiers, else 1.0 |
| table | 1.2 if `wants_table`, else 0.5 |
| image | 1.2 if `wants_image`, else 0.5 |
| structural | 2.0 |

The top `RERANK_CANDIDATES = 30` fused candidates go on to reranking. Each candidate keeps the
list of channels that found it (its provenance).

### 2.4 Reranking (`rerank`)
- **Model:** cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2`.
- **Input:** the query paired with `"SECTION:\n<section path>\n\nCONTENT:\n<body>"`, where the
  body depends on the element type:
  - table: title + Markdown;
  - row: table title + the row;
  - figure: caption + description + OCR + preceding context;
  - short text: prefixed with its preceding paragraph.
- **Identifier bonus:** `+IDENTIFIER_MATCH_BONUS (3.0)` for each query identifier containing a
  digit that appears as a whole token in the element. The cross-encoder treats "E-1047" and
  "E-2210" as nearly identical; the bonus restores exact-code matching.
- If the reranker fails, the fused order is used and a warning is recorded.

### 2.5 Promotion (`promote_to_parents`)
- A `TableRowItem` candidate is replaced by its whole `TableItem` (via `CHILD_OF`).
- A `CaptionItem` candidate is replaced by the table or figure it captions (via `CAPTION_OF`).
- The parent keeps the best score among its children.
- Rows whose score is at least `RERANK_MIN_SCORE` are recorded as `matched_rows`; they are marked
  ► for the LLM and highlighted in the UI.

### 2.6 Structural expansion (`expand`)
Only the top `EXPANSION_TOP_N = 3` primaries are expanded, with at most
`EXPANSION_MAX_PER_ITEM = 3` additions each. Added items score `anchor_score − 1.5`
(`EXPANSION_PENALTY`) and carry `relation` and `expanded_from`.

| Anchor type | Relations followed (target types, maximum) |
|---|---|
| Figure | `REFERENCED_BY` (text, 1); `SAME_SECTION` (text, 2, nearest first) |
| Table | `REFERENCED_BY` (text, 1); `PREVIOUS` (text, 1) |
| Heading | `CONTAINS` (text/list/table/figure, 3, document order) |
| Text | `REFERENCES` (table/figure, 2); `NEXT`/`PREVIOUS` (text, 1 each), but only if the text is under 400 characters or is part of a split paragraph |
| List | `PREVIOUS` (text, 1); `REFERENCES` (table/figure, 1) |
| Formula | `PREVIOUS` / `NEXT` (text, 1 each) |

### 2.7 Adaptive evidence selection (`select_evidence`)

```text
ranked   ← all candidates (primaries, expansions, below-threshold) sorted by score
best     ← highest rerank score among non-expansion candidates
floor    ← RERANK_MIN_SCORE (−6.0)
thresh   ← max(floor, best − RERANK_RELATIVE_MARGIN (7.0))
relevant ← candidates with score ≥ thresh, plus expansions (judged by their anchor)
if fewer than MIN_EVIDENCE_ITEMS (3) primaries: add next-best primaries with score ≥ floor
if the query wants a table/figure and none is in the first k: insert the best table/figure with
   score ≥ thresh − 3 at position 2                                         (modality guarantee)
for c in relevant (in order):
    drop if duplicate | expansion whose anchor was not kept | table/figure limit reached
         (MAX_TABLES = 3, MAX_IMAGES = 2)
         | token-set Jaccard ≥ REDUNDANCY_THRESHOLD (0.8) with a kept item
         | adding it exceeds MAX_CONTEXT_CHARS (14,000), unless it is the first item (truncated)
    stop at MAX_EVIDENCE_ITEMS (8)
```

If no candidate reaches the floor, retrieval returns **no evidence**. Generation then returns the
controlled "insufficient evidence" answer without calling the LLM.

Every kept or dropped candidate gets a **decision record with its reason** in
`diagnostics["trace"]["selection"]`:
- kept: `relevant`, `min_evidence_backfill`, `modality_guarantee`, `expansion_of_selected`,
  `truncated_to_budget`;
- dropped: `below_floor`, `below_relative_margin`, `redundant`, `over_budget`, `type_limit`,
  `orphan_expansion`, `max_items_reached`, `duplicate`.

**Rendering for the LLM** (`render_content`):
- Tables are rendered in full, with ► on matched rows. Tables over 5,000 characters are cut to
  the header plus the matched rows, then further rows up to the budget.
- Figures are rendered as caption, "visual description (generated by a vision model)" and
  "text inside image (OCR)".

## 3. Generation and citations (`backend/llm.py`)

- **Model:** `qwen2.5:3b` via Ollama (`num_ctx = 8192`, temperature 0.1).
- **Evidence format:** numbered blocks `[n] source | page | section | type`.
- **Instructions:** use only the evidence, cite every sentence with `[n]`, read tables row by
  row, treat figure descriptions as possibly wrong, and reply `INSUFFICIENT_EVIDENCE` only if
  nothing relates to the question. The answer ends with `Final answer: …`. Small models follow
  instructions placed last best, so the key ones are repeated at the end of the user message.
- **Citations are produced by the application, not the model.**
  1. `[n]` markers are validated against the evidence list, and invented numbers are deleted.
  2. Each valid marker is resolved to file, page, chunk id, section, table or figure id, and bbox
     from stored metadata.
  3. If the model cites nothing, every evidence item is listed and flagged `cited = false`.
- **Short answer:** the `Final answer:` line is removed from the displayed answer and returned
  as `short_answer`. The benchmark scores this line.
- **Multimodal generation:** optional. With `GENERATION_SUPPORTS_IMAGES=true`, figure images are
  also passed to a vision-capable model.

## 3a. StructRAG v2: structural relevance and structural evidence

v2 changes how relevance is **decided** and how evidence is **packaged**, using the document
structure that Docling provides (element types, reading order, sections, pages and bounding
boxes). Sections 2.6–2.7 describe v1; in v2 they are replaced by the steps below. All settings
are in `backend/retrieval_settings.py`, and the development history is in V2_DEVELOPMENT.md.

### S1 — Layout relationships from bounding boxes (`structural.build_spatial_relationships`)
For every page, each element box is taken in PDF points with a top-left origin. Table rows are
skipped because they have no box of their own. Three kinds of relationship are stored:
- **`SPATIAL_NEAR`** (symmetric): the edge-to-edge gap `√(dx² + dy²)` is at most
  0.03 × page height, keeping at most the 6 nearest per element.
- **`INSIDE_REGION` / `REGION_CONTAINS`**: at least 50% of a text box's area lies on a figure or
  table box. This captures chart labels, legends and callouts.
- **`ABOVE` / `BELOW`**: the nearest element directly below, in the same column, meaning a
  horizontal overlap of at least 50% of the narrower box.

They are computed at ingestion, or afterwards from the stored boxes with
`python -m backend.manage build-spatial`, which needs no re-parsing.

### S2 — Structural regions and structural relevance (`retrieval.apply_structural_relevance`)
**Regions.**
- A *sparse* page (at most 8 elements, typical of slides and covers) forms one region.
- On a denser page, regions are the connected components of the `SPATIAL_NEAR`, `INSIDE_REGION`
  and `REGION_CONTAINS` edges: the visual blocks of the page.

**Scores.** Let `s_e` be the reranker score (logit) of candidate `e`, and `C(r)` the candidates
in region `r`. Then

```
S(r)  = log Σ_{e∈C(r)} exp(s_e)        ≈ max_e s_e + log(# similarly relevant members)
s'_e  = (1 − α) · s_e + α · S(r(e)),    α = 0.25
```

A region with several relevant pieces (for example a slide whose title, number and chart
caption each match weakly) outranks an isolated match. A lone element keeps its score, because
then `S(r) = s_e`. The ranking lists each region once, since a region is sent as one unit
(METRICS.md §0).

### F3 — Query-level relevance gate (`retrieval.retrieve`, `select_evidence`)
- **Gate.** If `max_e s_e < τ` (τ = −8, using scores before S2 blending), the question is judged
  not to be about the scoped documents and no evidence is returned.
- **Otherwise:** no per-element floor is applied. The top `guaranteed_evidence` (3) units
  always pass; further units pass if they are within the relative margin (7) of the best, up to
  `max_evidence_items` (5) and the character budget. Redundancy removal and the table and figure
  limits still apply.
- **The final "not answerable" decision is left to the generator.**
- τ was calibrated on the development split with a pre-registered rule: out-of-scope rejection
  of at least 0.9, then maximise answer-in-context.

### S3 — Layout-aware questions (`retrieval.layout_pages`)
- **Recognised positional phrases:**
  - "cover", "front page", "title page" → page 1;
  - "last / final page", "back cover" → the last page;
  - ordinals such as "second slide" → that page;
  - "page N", "slide N", "p. N" → page N.
- **Effect:**
  - A `layout` candidate channel (RRF weight 2.0) adds the elements of those pages.
  - Candidates on those pages receive the same +3.0 bonus as exact identifiers, because a
    text-only reranker cannot see page position.

### F4 — Structural evidence blocks (`retrieval.assemble_blocks`)
- **Contents:** each selected anchor is sent with its region, in reading order, capped at 1,100
  characters and kept centred on the anchor.
  - For a sparse page, the region is the whole page; otherwise it is the layout block.
  - A heading whose region holds nothing else takes the following elements of its page, which
    fixes heading-only evidence on cover pages.
- **Deduplication:** candidates already inside a selected block are dropped as
  `inside_selected_block`.
- **Citations:** a block's citation carries the union bounding box of its members, so the UI
  highlights the whole region.

### Evaluated and rejected on the development split (kept as ablations)
- **F1:** giving the reranker a context window (neighbouring elements, or the whole sparse page).
- **F2:** replacing the reranker with `BAAI/bge-reranker-base`.

Both lowered development ranking and answer-in-context (V2_DEVELOPMENT.md).

## 4. Consistency and operations
- **`python -m backend.manage check`:**
  - FAISS index and mapping exist and are readable;
  - vector count equals mapping length; ids are unique;
  - the dimension matches the model; the model metadata matches the configuration;
  - every mapped id exists in PostgreSQL, and every PostgreSQL element has a vector.
- **`repair`:** re-embeds elements that have no vector.
- **`remove` / `reindex`:** explicit only.
- **`ingestion_runs` table:** records the stage flags of every attempt (`postgres_committed`,
  `faiss_persisted`, timings), so a failure can be located.

## 5. Default parameters

| Parameter | Value | Parameter | Value |
|---|---|---|---|
| DENSE_CANDIDATES | 30 | EXPANSION_TOP_N | 3 |
| BM25_CANDIDATES | 30 | EXPANSION_MAX_PER_ITEM | 3 |
| MODALITY_CANDIDATES | 5 | EXPANSION_PENALTY | 1.5 |
| RRF_K | 60 | MAX_EVIDENCE_ITEMS | 8 |
| RERANK_CANDIDATES | 30 | MIN_EVIDENCE_ITEMS | 3 |
| RERANK_MIN_SCORE | −6.0 | MAX_CONTEXT_CHARS | 14,000 |
| RERANK_RELATIVE_MARGIN | 7.0 | MAX_TABLES / MAX_IMAGES | 3 / 2 |
| IDENTIFIER_MATCH_BONUS | 3.0 | MAX_TABLE_CHARS | 5,000 |
| REDUNDANCY_THRESHOLD | 0.8 (Jaccard) | RELATION_WINDOW | 8 |
| MAX_CHUNK_CHARS | 1,500 | LLM_NUM_CTX | 8,192 |

**How these were set.**
- The floor and margin were first set on the in-domain paper, then checked by a pre-registered
  calibration on a disjoint MMLongBench-Doc development split, which confirmed −6 and 7
  (EXPERIMENTS.md §2a).
- Minimum evidence items, the identifier bonus and short-element context were set on the
  in-domain paper only.
- None of these values was tuned on the test subset.
