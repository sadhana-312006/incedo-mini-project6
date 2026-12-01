import { useEffect, useState } from "react";
import { api } from "../api";

const CHECK_LABELS = {
  faiss_index_exists: "FAISS index file exists",
  mapping_exists: "Chunk mapping file exists",
  faiss_readable: "FAISS index is readable",
  mapping_readable: "Mapping is readable",
  count_matches: "Vector count equals mapping length",
  mapping_unique: "Mapping ids are unique",
  dimension_matches: "Embedding dimension matches the model",
  index_model_metadata: "Index was built with the configured model",
  mapping_ids_in_postgres: "Every indexed id exists in PostgreSQL",
  postgres_chunks_indexed: "Every PostgreSQL element has a vector",
};

export default function SystemPage({ status }) {
  const [health, setHealth] = useState(null);
  const [config, setConfig] = useState(null);
  const [error, setError] = useState(null);
  const load = () => {
    setHealth(null);
    api.health().then(setHealth).catch((e) => setError(e.message));
    api.config().then(setConfig).catch(() => {});
  };
  useEffect(load, []);
  return (
    <div className="page stack">
      <div className="page-header">
        <div><h1>System</h1><p>Index consistency, models and configuration.</p></div>
        <button className="btn" onClick={load}>Re-run checks</button>
      </div>
      {error && <div className="notice error">Could not reach the API: {error}</div>}
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(380px, 1fr))" }}>
        <div className="card">
          <div className="card-header"><h2>Index consistency</h2>
            {health && <span className={`tag ${health.empty ? "" : health.ok ? "good" : "bad"}`}>
              {health.empty ? "empty: no documents yet" : health.ok ? "consistent" : "problems found"}</span>}</div>
          <div className="card-body stack">
            {!health ? <div className="status-line"><span className="spinner" /> Checking…</div> : health.checks.map((c) => (
              <div key={c.check} className="row" style={{ alignItems: "flex-start" }}>
                <span>{c.ok ? "✅" : "❌"}</span>
                <div><div>{CHECK_LABELS[c.check] || c.check}</div><div className="faint small">{c.detail}</div></div>
              </div>
            ))}
            {health && !health.ok && <div className="notice">Run <code>python -m backend.manage check</code> for details and <code>repair</code> to re-embed missing elements.</div>}
          </div>
        </div>
        <div className="card">
          <div className="card-header"><h2>Models</h2></div>
          <div className="card-body stack">
            {["embedder", "reranker", "llm"].map((name) => (
              <div key={name} className="row"><span className={`dot ${status?.[name] || "pending"}`} />
                <span style={{ width: 90 }}>{name}</span><span className="muted small">{status?.[name] || "unknown"}</span>
                {status?.errors?.[name] && <span className="tag bad">{status.errors[name]}</span>}</div>
            ))}
            {config && (
              <dl className="kv">
                <dt>Embedding</dt><dd>{config.embedding_model}</dd><dt>Reranker</dt><dd>{config.reranker_model}</dd>
                <dt>Generator</dt><dd>{config.generation_model}{config.generation_supports_images ? " (multimodal)" : ""}</dd>
                <dt>Judge</dt><dd>{config.judge_model}</dd>
                <dt>Figures</dt><dd>{config.vision_model} {config.image_descriptions ? "" : "(disabled)"}</dd>
              </dl>
            )}
          </div>
        </div>
        {config && (
          <div className="card">
            <div className="card-header"><h2>Retrieval and context budget</h2></div>
            <div className="card-body"><pre className="small">{JSON.stringify({ retrieval: config.retrieval, budget: config.budget }, null, 2)}</pre></div>
          </div>
        )}
      </div>
    </div>
  );
}
