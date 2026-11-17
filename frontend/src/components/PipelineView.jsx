import { fmt } from "../api";

const CHANNEL_LABELS = {
  dense: "Semantic search (FAISS)",
  bm25: "Keyword search (BM25)",
  table: "Table search",
  image: "Figure search",
  structural: "Reference lookup",
};

const REASON_LABELS = {
  below_floor: "Not relevant enough (below score floor)",
  below_relative_margin: "Much weaker than the best match",
  redundant: "Near-duplicate of kept evidence",
  over_budget: "Context budget full",
  type_limit: "Table/figure limit reached",
  orphan_expansion: "Context of an item that was not kept",
  max_items_reached: "Evidence limit reached",
  duplicate: "Duplicate",
};

const TIMING_LABELS = {
  embedding: "Query embedding",
  dense: "Vector search",
  bm25: "Keyword search",
  db_fetch: "Database fetch",
  rerank: "Reranking",
  expansion: "Structural expansion",
  selection: "Evidence selection",
  generation: "Answer generation",
  total: "Total",
};

function Bar({ label, value, max, soft }) {
  return (
    <div className="funnel-row">
      <span>{label}</span>
      <div className={`funnel-bar ${soft ? "soft" : ""}`} style={{ width: `${max ? (100 * value) / max : 0}%` }} />
      <span className="num small" style={{ textAlign: "right" }}>{value}</span>
    </div>
  );
}

export default function PipelineView({ pipeline, timings }) {
  if (!pipeline) return <div className="muted">No pipeline information.</div>;
  const channelValues = Object.values(pipeline.channels || {});
  const max = Math.max(pipeline.fused || 0, ...channelValues, 1);
  const analysis = pipeline.analysis || {};
  const allTimings = { ...(pipeline.timings || {}), ...(timings || {}) };
  return (
    <div className="stack">
      <section className="stack">
        <h3>How the question was read</h3>
        <div className="row wrap">
          {analysis.wants_table && <span className="tag accent">asks about a table</span>}
          {analysis.wants_image && <span className="tag accent">asks about a figure</span>}
          {(analysis.identifiers || []).map((id) => <span key={id} className="tag">exact term: {id}</span>)}
          {(analysis.references || []).map((r) => <span key={r} className="tag">reference: {r}</span>)}
          {(analysis.pages || []).map((p) => <span key={p} className="tag accent">points at {p === -1 ? "the last page" : `page ${p}`}</span>)}
          {pipeline.gate && (
            <span className={`tag ${pipeline.gate.in_scope ? "good" : "warn"}`} title={`best match ${pipeline.gate.best_score} vs gate ${pipeline.gate.threshold}`}>
              {pipeline.gate.in_scope ? "about these documents" : "not about these documents"}</span>
          )}
          {!analysis.wants_table && !analysis.wants_image && !(analysis.identifiers || []).length && !(analysis.references || []).length && (
            <span className="faint small">general question</span>
          )}
        </div>
      </section>

      <section className="stack">
        <h3>Candidates found</h3>
        <div className="funnel">
          {Object.entries(pipeline.channels || {}).map(([name, count]) => (
            <Bar key={name} label={CHANNEL_LABELS[name] || name} value={count} max={max} soft />
          ))}
          <Bar label="Merged (RRF)" value={pipeline.fused} max={max} />
          <Bar label="Reranked" value={pipeline.reranked} max={max} />
          {pipeline.promoted > 0 && <Bar label="Rows/captions → parent" value={pipeline.promoted} max={max} soft />}
          {pipeline.regions > 0 && <Bar label="Structural regions" value={pipeline.regions} max={max} soft />}
          {pipeline.blocks > 0 ? (
            <Bar label="Structural blocks" value={pipeline.blocks} max={max} soft />
          ) : (
            <Bar label="Added by structure" value={pipeline.expanded} max={max} soft />
          )}
          <Bar label="Sent to the model" value={pipeline.selected} max={max} />
        </div>
      </section>

      {Object.keys(pipeline.dropped_reasons || {}).length > 0 && (
        <section className="stack">
          <h3>Why candidates were left out</h3>
          <div className="decision-list">
            {Object.entries(pipeline.dropped_reasons).sort((a, b) => b[1] - a[1]).map(([reason, count]) => (
              <div key={reason} className="row"><span>{REASON_LABELS[reason] || reason}</span><span className="spacer" /><span className="muted">{count}</span></div>
            ))}
          </div>
        </section>
      )}

      <section className="stack">
        <h3>Time spent</h3>
        <div className="decision-list">
          {Object.entries(TIMING_LABELS).filter(([key]) => allTimings[key] !== undefined).map(([key, label]) => (
            <div key={key} className="row"><span>{label}</span><span className="spacer" /><span className="mono small">{fmt(allTimings[key], 2)} s</span></div>
          ))}
        </div>
      </section>

      {(pipeline.warnings || []).length > 0 && (
        <div className="notice">{pipeline.warnings.join(" · ")}</div>
      )}
    </div>
  );
}
