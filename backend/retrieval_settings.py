"""Switches and parameters of the StructRAG retrieval pipeline.

The default instance reproduces the production pipeline exactly (values come
from backend/config.py). Experiments create modified copies with
`RetrievalSettings.default().replace(use_bm25=False)` to run ablations.
"""

from dataclasses import asdict, dataclass, field, fields, replace

from backend import config


def _cfg(name):
    return field(default_factory=lambda: getattr(config, name))


@dataclass(frozen=True)
class RetrievalSettings:
    # Candidate channels
    use_dense: bool = True
    use_bm25: bool = True
    use_table_channel: bool = True
    use_image_channel: bool = True
    use_structural_channel: bool = True
    # "rrf" = reciprocal rank fusion; "interleave" = round-robin over channels (no score fusion)
    fusion: str = "rrf"
    # Reranking
    use_reranker: bool = True
    use_identifier_bonus: bool = True
    # Structure
    use_promotion: bool = True
    use_expansion: bool = True
    # "adaptive" = rule-based selection (frozen v2: margin, redundancy, limits);
    # "topk" = first k by score; "marginal" = set-aware greedy selection by
    # marginal gain (the Review 3 design): start from the best unit, add the unit
    # with the largest gain given what is already chosen, stop when no unit adds
    # enough.
    selection: str = "adaptive"
    # Marginal-gain selection. The weights were fixed before any run; only
    # gain_threshold and link_evidence are tuned on the development split.
    gain_threshold: float = 0.2
    relevance_temperature: float = 3.0
    # weights of: relevance, new question-term coverage, modality fit, structural
    # coherence, redundancy (penalty), context cost (penalty)
    gain_weights: tuple = (1.0, 1.0, 0.5, 0.3, 1.0, 1.0)
    # Add elements linked to the top units by references ("see Table 5",
    # "as shown in Fig. 7", both directions) to the selection pool.
    link_evidence: bool = True
    link_top_n: int = 5
    # "v1" = the first marginal-gain score above (F10); "review3" = the full Review 3
    # selection score: relevance + structural relevance + coherence + modality fit
    # + utility + complementarity - redundancy - cost (F11).
    gain_version: str = "v1"
    # Review 3 term weights, in that order; 0 switches a term off (used for ablations).
    # Fixed before any run: R / SR split 0.75 / 0.25 as in the v2 region blend (alpha);
    # coherence and utility count half as much as modality fit and complementarity.
    review3_weights: tuple = (0.75, 0.25, 0.5, 1.0, 0.5, 1.0, 1.0, 1.0)
    cost_scale: float = 2200.0          # characters that cost 1.0 (two full blocks)
    page_bonus: float = 0.25            # complementarity bonus for evidence from a page not yet covered
    # Adaptive stopping also ends selection once the chosen set covers the question:
    # its terms, the modality it asks for and the kind of answer it expects.
    sufficiency_stop: bool = True
    min_selected: int = 1
    # Element types removed from the candidate pool (e.g. {"TableRowItem"})
    exclude_types: frozenset = frozenset()

    # --- v2 (frozen defaults, chosen on the development split; see
    # docs/research/V2_DEVELOPMENT.md). V1_SETTINGS below reproduces v1. ------------
    # F3 relevance decision: "floor" = per-element absolute score floor (v1);
    # "gate" = query-level out-of-scope gate on the best candidate + guaranteed
    # minimum evidence, the LLM makes the final answerability call.
    relevance_mode: str = "gate"
    gate_threshold: float = -8.0
    guaranteed_evidence: int = 3
    # S2 structural relevance: "off" = element ranking (v1); "regions" = scores
    # aggregated over structural regions (spatial clusters / slide pages /
    # section-on-page) and evidence selected region by region.
    structural_relevance: str = "regions"
    region_weight: float = 0.25         # alpha: element score blend with its region score
    sparse_page_elements: int = 8       # pages with at most this many elements form one region
    # S1: split dense pages into regions by bounding-box proximity (True) or,
    # for the ablation, by section only (False).
    use_spatial_relations: bool = True
    # S3 layout-aware query analysis ("first page", "cover", "page 5", "title" ...)
    layout_queries: bool = True
    # F4 evidence packaging: "items" = separate expansion items (v1); "blocks" =
    # one structural context block per anchor/region.
    evidence_packaging: str = "blocks"
    block_chars: int = 1100
    # F1 reranker input: "element" (v1) or "window" (element + reading-order
    # neighbours / whole sparse page).
    rerank_context: str = "element"
    window_chars: int = 1200
    # F2 reranker model (None = config.RERANKER_MODEL)
    reranker_model: str = None
    # F7 generation prompt: "v1" or "v2" (prefers a supported partial answer
    # over refusing when the evidence is related). Used by the answers stage.
    prompt_version: str = "v2"

    dense_candidates: int = _cfg("DENSE_CANDIDATES")
    bm25_candidates: int = _cfg("BM25_CANDIDATES")
    modality_candidates: int = _cfg("MODALITY_CANDIDATES")
    rrf_k: int = _cfg("RRF_K")
    rerank_candidates: int = _cfg("RERANK_CANDIDATES")
    rerank_min_score: float = _cfg("RERANK_MIN_SCORE")
    rerank_relative_margin: float = _cfg("RERANK_RELATIVE_MARGIN")
    identifier_match_bonus: float = _cfg("IDENTIFIER_MATCH_BONUS")
    min_evidence_items: int = _cfg("MIN_EVIDENCE_ITEMS")
    expansion_top_n: int = _cfg("EXPANSION_TOP_N")
    expansion_max_per_item: int = _cfg("EXPANSION_MAX_PER_ITEM")
    expansion_penalty: float = _cfg("EXPANSION_PENALTY")
    max_evidence_items: int = 5         # v2: same number of evidence units as the top-5 baselines
    max_context_chars: int = _cfg("MAX_CONTEXT_CHARS")
    max_images: int = _cfg("MAX_IMAGES")
    max_tables: int = _cfg("MAX_TABLES")
    max_table_chars: int = _cfg("MAX_TABLE_CHARS")
    redundancy_threshold: float = _cfg("REDUNDANCY_THRESHOLD")

    @classmethod
    def default(cls):
        return cls()

    @classmethod
    def v1(cls):
        return cls().replace(**V1_SETTINGS)

    @classmethod
    def live(cls):
        """Settings of the live application, chosen by EVIDENCE_SELECTOR:
        "review3" (default) or "v2". default() stays the frozen v2, because every
        published baseline and ablation is defined relative to it."""
        selector = config.EVIDENCE_SELECTOR
        if selector == "review3":
            return cls().replace(**REVIEW3_SETTINGS)
        if selector == "v2":
            return cls()
        raise ValueError(f"EVIDENCE_SELECTOR must be 'review3' or 'v2', not {selector!r}")

    def replace(self, **changes):
        if "exclude_types" in changes:
            changes["exclude_types"] = frozenset(changes["exclude_types"])
        return replace(self, **changes)

    def to_dict(self):
        data = asdict(self)
        data["exclude_types"] = sorted(self.exclude_types)
        return data

    def diff_from_default(self):
        """Settings that differ from the frozen v2 defaults."""
        default = RetrievalSettings.default()
        return {f.name: getattr(self, f.name) if f.name != "exclude_types" else sorted(self.exclude_types)
                for f in fields(self) if getattr(self, f.name) != getattr(default, f.name)}


# The Review 3 evidence selector (F11 in docs/research/V2_DEVELOPMENT.md). Shared by the
# live application and the StructRAG_review3 benchmark system, so they cannot drift apart.
REVIEW3_SETTINGS = dict(selection="marginal", gain_version="review3", gain_threshold=0.0, sufficiency_stop=False)

# StructRAG v1, as benchmarked in run mmlb_main (per-element floor, element
# ranking, separate expansion items, up to 8 items, v1 prompt).
V1_SETTINGS = dict(
    relevance_mode="floor",
    structural_relevance="off",
    layout_queries=False,
    evidence_packaging="items",
    block_chars=2400,
    max_evidence_items=8,
    guaranteed_evidence=4,
    gate_threshold=-9.0,
    region_weight=0.5,
    prompt_version="v1",
)
