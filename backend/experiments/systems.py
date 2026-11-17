"""Systems compared in experiments: baselines, full StructRAG and ablations.

Each ablation removes exactly one component from full StructRAG; see
docs/research/EXPERIMENTS.md for the rationale of every row.
"""

from dataclasses import dataclass, field

from backend import config
from backend import element_types as m
from backend.retrieval_settings import V1_SETTINGS, RetrievalSettings

BGE_RERANKER = str(config.PROJECT_ROOT / "data" / "models" / "bge-reranker-base")
# F11 (V2_DEVELOPMENT.md): the Review 3 selector as chosen on the development split.
REVIEW3 = dict(selection="marginal", gain_version="review3", gain_threshold=0.0, sufficiency_stop=False)
REVIEW3_WEIGHTS = RetrievalSettings().review3_weights


@dataclass
class System:
    name: str
    group: str            # "baseline" | "structrag" | "ablation"
    description: str
    kind: str             # "flat" | "structrag"
    flat_mode: str = None
    settings_changes: dict = field(default_factory=dict)
    top_k: int = 5        # evidence items for flat baselines
    # Embedding-level ablations retrieve from a variant index built from the
    # stored elements with a different text representation (no re-parsing).
    index_variant: str = None

    def settings(self):
        return RetrievalSettings.default().replace(**self.settings_changes)


SYSTEMS = [
    System("B0_bm25", "baseline", "Flat 1000-char chunks, BM25 lexical retrieval only, top-5", "flat", flat_mode="bm25"),
    System("B1_naive", "baseline", "Flat 1000-char chunks, dense retrieval, top-5", "flat", flat_mode="naive"),
    System("B2_dense_rerank", "baseline", "Flat chunks, dense top-20 + cross-encoder rerank, top-5", "flat",
           flat_mode="dense_rerank"),
    System("B3_hybrid", "baseline", "Flat chunks, dense + BM25 + RRF + cross-encoder rerank, top-5", "flat",
           flat_mode="hybrid"),
    System("B4_structured_topk", "baseline",
           "StructRAG elements, dense + rerank only, no fusion/expansion/adaptive selection, top-5", "structrag",
           settings_changes=dict(use_bm25=False, use_table_channel=False, use_image_channel=False,
                                 use_structural_channel=False, use_expansion=False, use_promotion=False,
                                 use_identifier_bonus=False, selection="topk", max_evidence_items=5,
                                 structural_relevance="off", evidence_packaging="items", layout_queries=False,
                                 relevance_mode="floor")),
    System("StructRAG", "structrag", "StructRAG v2 (frozen): gate + structural regions + layout + blocks", "structrag"),
    System("StructRAG_v1", "structrag", "StructRAG v1 as first benchmarked (per-element floor, element ranking, "
           "expansion items)", "structrag", settings_changes=dict(V1_SETTINGS)),
    # F10 (V2_DEVELOPMENT.md): the Review 3 selector, chosen on the development split.
    System("StructRAG_marginal", "structrag", "StructRAG v2 with set-aware marginal-gain evidence selection "
           "(gain threshold 0.1, reference links on)", "structrag",
           settings_changes=dict(selection="marginal", gain_threshold=0.1, link_evidence=True)),
    # F11: the full Review 3 selection score, chosen on the development split.
    System("StructRAG_review3", "structrag", "StructRAG v2 with the Review 3 selection score (relevance, structural "
           "relevance, coherence, modality fit, utility, complementarity, redundancy, cost; threshold 0.0)",
           "structrag", settings_changes=REVIEW3),
    # --- Review 3 score terms, removed one at a time (weights: R, SR, Coh, Mod, Util, Comp, Red, Cost) --
    *[System(f"R3_no_{term}", "ablation", f"Review 3 selector without the {label} term", "structrag",
             settings_changes=dict(REVIEW3, review3_weights=tuple(0.0 if i == index else w
                                                                  for i, w in enumerate(REVIEW3_WEIGHTS)),
                                   **extra))
      for index, term, label, extra in [
          (0, "relevance", "element relevance", {}),
          (1, "structural", "structural (region) relevance", {}),
          (2, "coherence", "coherence", {}),
          (3, "modality", "modality fit", {}),
          (4, "utility", "utility (expected answer type)", {}),
          (5, "complementarity", "complementarity", {}),
          (6, "redundancy", "redundancy (penalty and duplicate filter)", {"redundancy_threshold": 1.01}),
          (7, "cost", "context cost", {}),
      ]],
    System("R3_no_adaptive_stop", "ablation", "Review 3 selector without adaptive stopping (fills up to 5 units)",
           "structrag", settings_changes=dict(REVIEW3, gain_threshold=-100.0)),
    System("R3_plus_sufficiency_stop", "ablation", "Review 3 selector with the sufficiency stop on (rejected on dev)",
           "structrag", settings_changes=dict(REVIEW3, sufficiency_stop=True)),
    # --- v2 components, removed one at a time -----------------------------------------------
    System("A_no_gate", "ablation", "v1 per-element score floor instead of the query-level gate (F3)", "structrag",
           settings_changes=dict(relevance_mode="floor")),
    System("A_no_regions", "ablation", "Without structural relevance: element ranking only (S2)", "structrag",
           settings_changes=dict(structural_relevance="off")),
    System("A_no_spatial", "ablation", "Regions on dense pages by section instead of bounding-box layout (S1)",
           "structrag", settings_changes=dict(use_spatial_relations=False)),
    System("A_no_layout", "ablation", "Without layout-aware questions: no page channel / bonus (S3)", "structrag",
           settings_changes=dict(layout_queries=False)),
    System("A_no_blocks", "ablation", "Structural context as separate expansion items instead of blocks (F4)",
           "structrag", settings_changes=dict(evidence_packaging="items")),
    System("A_no_structure_context", "ablation", "No structural context at all: no blocks, no expansion",
           "structrag", settings_changes=dict(evidence_packaging="items", use_expansion=False)),
    System("A_plus_window_rerank", "ablation", "Adds context-window reranker input (F1; rejected on dev)",
           "structrag", settings_changes=dict(rerank_context="window")),
    System("A_plus_bge_reranker", "ablation", "bge-reranker-base instead of ms-marco-MiniLM (F2; rejected on dev)",
           "structrag", settings_changes=dict(reranker_model=BGE_RERANKER)),
    # --- other components --------------------------------------------------------------
    System("A_no_bm25", "ablation", "Without BM25 lexical channel", "structrag",
           settings_changes=dict(use_bm25=False)),
    System("A_no_modality", "ablation", "Without table and image candidate channels", "structrag",
           settings_changes=dict(use_table_channel=False, use_image_channel=False)),
    System("A_no_structural_ref", "ablation", "Without structural reference channel (Table N / Fig. N lookup)",
           "structrag", settings_changes=dict(use_structural_channel=False)),
    System("A_no_rrf", "ablation", "Round-robin interleaving instead of reciprocal rank fusion", "structrag",
           settings_changes=dict(fusion="interleave")),
    System("A_no_rerank", "ablation", "Without cross-encoder reranking (fused order)", "structrag",
           settings_changes=dict(use_reranker=False)),
    System("A_no_id_bonus", "ablation", "Without exact-identifier rerank bonus", "structrag",
           settings_changes=dict(use_identifier_bonus=False)),
    System("A_no_promotion", "ablation", "Without row/caption promotion to parent table/figure", "structrag",
           settings_changes=dict(use_promotion=False)),
    System("A_no_adaptive", "ablation", "Plain top-k instead of gate/margin/redundancy/budget selection",
           "structrag", settings_changes=dict(selection="topk")),
    System("A_no_table_rows", "ablation", "Without table-row elements", "structrag",
           settings_changes=dict(exclude_types={m.TABLE_ROW})),
    System("A_no_context_text", "ablation",
           "Elements embedded and BM25-indexed as raw content (no section path / caption / context prefix)",
           "structrag", index_variant="raw_content"),
    System("A_no_image_description", "ablation",
           "Figures indexed without the vision-model description (caption + OCR + context only)",
           "structrag", index_variant="no_image_description"),
]

BY_NAME = {s.name: s for s in SYSTEMS}

# Systems whose answers are generated in the default "answers" stage
# (generation is the expensive part on CPU; about 30 s per answer).
ANSWER_SYSTEMS = ["StructRAG", "B3_hybrid", "StructRAG_v1", "A_no_structure_context"]


def adhoc(spec):
    """'NAME={"use_bm25": false}' -> a StructRAG variant with those settings
    (used for development experiments; recorded in the run manifest)."""
    import json

    name, _, changes = spec.partition("=")
    changes = json.loads(changes or "{}")
    RetrievalSettings.default().replace(**changes)  # validate early
    return System(name.strip(), "variant", f"Development variant: {json.dumps(changes, sort_keys=True)}",
                  "structrag", settings_changes=changes)


def get(names):
    if names in (None, "", "all"):
        return list(SYSTEMS)
    unknown = [n for n in names if n not in BY_NAME]
    if unknown:
        raise KeyError(f"Unknown systems: {unknown}. Known: {list(BY_NAME)}")
    return [BY_NAME[n] for n in names]
