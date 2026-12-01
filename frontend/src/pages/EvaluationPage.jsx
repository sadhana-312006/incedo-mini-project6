import { useEffect, useMemo, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart,
  Tooltip, XAxis, YAxis, LabelList,
} from "recharts";
import { api, fmt, urls } from "../api";
import { CloseIcon } from "../components/Icons";

// Comparisons, ablations and charts were computed against REF (the v2 selector).
// The cards and highlighted rows show HEADLINE, the app's default selector, when the run has it.
const REF = "StructRAG";
const HEADLINE = "StructRAG_review3";
const COLORS = { baseline: "#c44e52", structrag: "#2f8f5b", ablation: "#7a6bb3" };
const v = (entry, section, metric) => entry?.[section]?.[metric]?.mean ?? null;

function MetricCard({ label, value, reference, digits = 3, lowerIsBetter, hint }) {
  const delta = value !== null && reference !== null && reference !== undefined ? value - reference : null;
  const better = delta === null ? null : lowerIsBetter ? delta < 0 : delta > 0;
  return (
    <div className="card metric-card" title={hint}>
      <div className="label">{label}</div>
      <div className="value">{fmt(value, digits)}</div>
      {delta !== null && (
        <div className={`delta ${better ? "up" : "down"}`}>
          {delta >= 0 ? "+" : ""}{fmt(delta, digits)} vs best baseline
        </div>
      )}
    </div>
  );
}

function Overview({ summary }) {
  const systems = summary.systems;
  const shown = systems[HEADLINE] ? HEADLINE : REF;
  const ref = systems[shown];
  const baselines = Object.entries(systems).filter(([, e]) => e.group === "baseline");
  const best = (section, metric, lower) => {
    const values = baselines.map(([, e]) => v(e, section, metric)).filter((x) => x !== null);
    if (!values.length) return null;
    return lower ? Math.min(...values) : Math.max(...values);
  };
  const main = Object.entries(systems).filter(([, e]) => e.group !== "ablation");
  const hasAnswers = main.some(([, e]) => e.answers);
  return (
    <div className="stack">
      <div className="caption">
        {shown === HEADLINE
          ? <>The cards and highlighted rows show <strong>{HEADLINE}</strong> (Review 3), the app's default evidence selector.
            {systems[REF] && <> Elsewhere, <strong>{REF}</strong> means the v2 selector. The main comparisons, ablations and highlighted chart bars use it as the reference.</>}</>
          : <>The cards show <strong>{REF}</strong>. This run doesn't include {HEADLINE} (Review 3), the app's default evidence selector.</>}
      </div>
      <div className="metric-cards">
        <MetricCard label="Recall@5" value={v(ref, "retrieval", "recall@5")} reference={best("retrieval", "recall@5")}
                    hint="Share of gold evidence pages found in the top 5 results" />
        <MetricCard label="nDCG@5" value={v(ref, "retrieval", "ndcg@5")} reference={best("retrieval", "ndcg@5")} />
        <MetricCard label="Context recall" value={v(ref, "context", "context_recall")} reference={best("context", "context_recall")}
                    hint="Share of gold pages present in what the LLM actually saw" />
        <MetricCard label="Context tokens" value={v(ref, "context", "context_tokens")} reference={best("context", "context_tokens", true)}
                    digits={0} lowerIsBetter hint="Mean tokens of evidence sent to the LLM" />
        {hasAnswers && <MetricCard label="Answer accuracy" value={v(ref, "answers", "accuracy")} reference={best("answers", "accuracy")} />}
        {hasAnswers && <MetricCard label="Answer F1" value={v(ref, "answers", "f1")} reference={best("answers", "f1")} />}
      </div>

      <div className="card">
        <div className="card-header"><h2>Retrieval and context</h2></div>
        <div className="table-wrap" style={{ border: 0 }}>
          <table className="data">
            <thead><tr><th>System</th><th>Group</th><th className="num">Recall@1</th><th className="num">Recall@5</th>
              <th className="num">Recall@10</th><th className="num">MRR@5</th><th className="num">nDCG@5</th>
              <th className="num">Ctx recall</th><th className="num">Ctx precision</th><th className="num">Ctx tokens</th>
              <th className="num">Recall / 1k tok</th><th className="num">Retrieval s</th></tr></thead>
            <tbody>
              {Object.entries(systems).map(([name, e]) => (
                <tr key={name} className={name === shown ? "highlight" : ""}>
                  <td title={e.description}><strong>{name}</strong></td><td className="small muted">{e.group}</td>
                  {["recall@1", "recall@5", "recall@10", "mrr@5", "ndcg@5"].map((m) => <td key={m} className="num">{fmt(v(e, "retrieval", m))}</td>)}
                  <td className="num">{fmt(v(e, "context", "context_recall"))}</td>
                  <td className="num">{fmt(v(e, "context", "context_precision"))}</td>
                  <td className="num">{fmt(v(e, "context", "context_tokens"), 0)}</td>
                  <td className="num">{fmt(v(e, "context", "recall_per_1k_tokens"))}</td>
                  <td className="num">{fmt(v(e, "latency", "retrieval_seconds"), 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="caption" style={{ padding: "0 16px 12px" }}>
          Page-level relevance, macro-averaged over answerable questions (n={summary.questions} questions in the run).
          Hover a system name for its description. Definitions: docs/research/METRICS.md.
        </div>
      </div>

      {hasAnswers && (
        <div className="card">
          <div className="card-header"><h2>Answer quality</h2></div>
          <div className="table-wrap" style={{ border: 0 }}>
            <table className="data">
              <thead><tr><th>System</th><th className="num">Accuracy</th><th>95% CI</th><th className="num">F1</th>
                <th className="num">Refusal precision</th><th className="num">Refusal recall</th>
                <th className="num">Citation precision</th><th className="num">Faithfulness</th>
                <th className="num">Completeness</th><th className="num">Generation s</th></tr></thead>
              <tbody>
                {Object.entries(systems).filter(([, e]) => e.answers).map(([name, e]) => (
                  <tr key={name} className={name === shown ? "highlight" : ""}>
                    <td><strong>{name}</strong></td>
                    <td className="num">{fmt(v(e, "answers", "accuracy"))}</td>
                    <td className="small muted">{e.answers.accuracy.ci_low !== undefined && e.answers.accuracy.ci_low !== null
                      ? `[${fmt(e.answers.accuracy.ci_low)}, ${fmt(e.answers.accuracy.ci_high)}]` : "–"}</td>
                    <td className="num">{fmt(v(e, "answers", "f1"))}</td>
                    <td className="num">{fmt(v(e, "answers", "refusal_precision"))}</td>
                    <td className="num">{fmt(v(e, "answers", "refusal_recall"))}</td>
                    <td className="num">{fmt(v(e, "answers", "citation_precision"))}</td>
                    <td className="num">{fmt(v(e, "judge", "faithfulness"), 2)}</td>
                    <td className="num">{fmt(v(e, "judge", "answer_completeness"), 2)}</td>
                    <td className="num">{fmt(v(e, "latency", "generation_seconds"), 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="caption" style={{ padding: "0 16px 12px" }}>
            Accuracy/F1 use the official MMLongBench-Doc scoring rules. Judge scores (0–5) come from a local LLM judge on a sample.
          </div>
        </div>
      )}

      {Object.keys(summary.comparisons || {}).length > 0 && (
        <div className="card">
          <div className="card-header"><h2>Is StructRAG's difference real?</h2></div>
          <div className="table-wrap" style={{ border: 0 }}>
            <table className="data">
              <thead><tr><th>Compared with</th><th>Metric</th><th className="num">n</th><th className="num">StructRAG − system</th>
                <th>95% CI</th><th className="num">p-value</th><th>Verdict</th></tr></thead>
              <tbody>
                {Object.entries(summary.comparisons).flatMap(([name, metrics]) =>
                  Object.entries(metrics).map(([metric, c]) => {
                    const significant = c.ci_low !== null && (c.ci_low > 0 || c.ci_high < 0);
                    return (
                      <tr key={`${name}-${metric}`}>
                        <td>{name}</td><td>{metric}</td><td className="num">{c.n}</td>
                        <td className="num">{fmt(c.mean_diff)}</td>
                        <td className="small muted">{c.ci_low === null ? "–" : `[${fmt(c.ci_low)}, ${fmt(c.ci_high)}]`}</td>
                        <td className="num">{fmt(c.p_value)}</td>
                        <td>{significant ? <span className="tag good">reliable</span> : <span className="tag">not significant</span>}</td>
                      </tr>
                    );
                  }))}
              </tbody>
            </table>
          </div>
          <div className="caption" style={{ padding: "0 16px 12px" }}>
            Paired over the same questions. "Reliable" = the 95% bootstrap CI of the difference excludes zero.
            For context tokens, a negative difference means StructRAG uses fewer tokens.
          </div>
        </div>
      )}
    </div>
  );
}

function Ablations({ summary }) {
  const ref = summary.systems[REF];
  const rows = Object.entries(summary.systems).filter(([, e]) => e.group === "ablation").map(([name, e]) => ({
    name: name.replace(/^A_/, ""),
    description: e.description,
    recall: (v(e, "retrieval", "recall@5") ?? 0) - (v(ref, "retrieval", "recall@5") ?? 0),
    context: (v(e, "context", "context_recall") ?? 0) - (v(ref, "context", "context_recall") ?? 0),
    tokens: (v(e, "context", "context_tokens") ?? 0) - (v(ref, "context", "context_tokens") ?? 0),
    p: summary.comparisons?.[name]?.["recall@5"]?.p_value,
  }));
  if (!rows.length) return <div className="muted">This run has no ablations.</div>;
  return (
    <div className="stack">
      <div className="card card-body">
        <h2>What happens when each component is removed</h2>
        <p className="muted small">Bars show the change relative to full StructRAG. Negative means the removed component was helping.</p>
        <ResponsiveContainer width="100%" height={Math.max(260, rows.length * 44)}>
          <BarChart data={rows} layout="vertical" margin={{ left: 40, right: 30 }}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
            <XAxis type="number" tickFormatter={(x) => x.toFixed(2)} />
            <YAxis type="category" dataKey="name" width={150} />
            <Tooltip formatter={(x) => Number(x).toFixed(3)} />
            <Legend />
            <ReferenceLine x={0} stroke="#888" />
            <Bar dataKey="recall" name="Δ Recall@5" fill="#4c72b0" />
            <Bar dataKey="context" name="Δ Context recall" fill="#dd8452" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="card">
        <table className="data">
          <thead><tr><th>Ablation</th><th>Removed</th><th className="num">Δ Recall@5</th><th className="num">Δ Ctx recall</th>
            <th className="num">Δ Ctx tokens</th><th className="num">p (Recall@5)</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}><td><strong>{r.name}</strong></td><td className="small">{r.description}</td>
                <td className="num">{fmt(r.recall)}</td><td className="num">{fmt(r.context)}</td>
                <td className="num">{fmt(r.tokens, 0)}</td><td className="num">{fmt(r.p)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Breakdown({ summary }) {
  const categories = summary.breakdowns?.category || {};
  const main = Object.entries(summary.systems).filter(([, e]) => e.group !== "ablation").map(([n]) => n);
  const palette = ["#c44e52", "#dd8452", "#937860", "#8c8c8c", "#2f8f5b", "#4c72b0"];
  const data = Object.entries(categories).map(([category, cells]) => ({
    category, n: Object.values(cells)[0]?.n ?? 0,
    ...Object.fromEntries(main.map((name) => [name, cells[name]?.["recall@5"] ?? 0])),
  }));
  const points = Object.entries(summary.systems).map(([name, e]) => ({
    name, group: e.group, tokens: v(e, "context", "context_tokens"), recall: v(e, "context", "context_recall"),
  })).filter((p) => p.tokens !== null);
  return (
    <div className="stack">
      <div className="card card-body">
        <h2>Recall@5 by question type</h2>
        <p className="muted small">Question type = the modality of the gold evidence (MMLongBench-Doc evidence sources).</p>
        <ResponsiveContainer width="100%" height={320}>
          <BarChart data={data}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="category" tickFormatter={(c) => `${c}`} />
            <YAxis domain={[0, 1]} />
            <Tooltip formatter={(x) => Number(x).toFixed(3)} />
            <Legend />
            {main.map((name, i) => <Bar key={name} dataKey={name} fill={name === REF ? "#2f8f5b" : palette[i % palette.length]} />)}
          </BarChart>
        </ResponsiveContainer>
        <div className="caption">{data.map((d) => `${d.category}: n=${d.n}`).join(" · ")}</div>
      </div>
      <div className="card card-body">
        <h2>Evidence efficiency</h2>
        <p className="muted small">Each point is a system. Up and to the left = more gold evidence for fewer tokens.</p>
        <ResponsiveContainer width="100%" height={340}>
          <ScatterChart margin={{ top: 10, right: 40, bottom: 20, left: 10 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" dataKey="tokens" name="Context tokens" label={{ value: "context tokens", position: "insideBottom", offset: -10 }} />
            <YAxis type="number" dataKey="recall" name="Context recall" domain={[0, 1]} />
            <Tooltip cursor={{ strokeDasharray: "3 3" }} formatter={(x) => Number(x).toFixed(3)} labelFormatter={() => ""} />
            <Scatter data={points}>
              {points.map((p) => <Cell key={p.name} fill={COLORS[p.group] || "#888"} />)}
              <LabelList dataKey="name" position="right" style={{ fontSize: 10 }} />
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function TraceView({ records }) {
  const retrieval = records.find((r) => r.stage === "retrieval");
  const answer = records.find((r) => r.stage === "answers");
  const trace = retrieval?.trace || {};
  const decisions = trace.selection?.decisions || [];
  return (
    <div className="stack">
      {retrieval && (
        <>
          <h3>Retrieval channels</h3>
          <div className="row wrap">{Object.entries(trace.channels || {}).map(([k, hits]) => <span key={k} className="tag">{k}: {hits.length}</span>)}</div>
          <h3>Evidence selection decisions</h3>
          <div className="table-wrap" style={{ maxHeight: 260 }}>
            <table className="data">
              <thead><tr><th>Element</th><th>Type</th><th className="num">Page</th><th className="num">Score</th><th>Decision</th><th>Reason</th></tr></thead>
              <tbody>
                {decisions.map((d, i) => (
                  <tr key={i}><td className="mono small">{d.chunk_id?.split("_chunk_").pop()}</td><td className="small">{d.type}</td>
                    <td className="num">{d.page}</td><td className="num">{fmt(d.score, 2)}</td>
                    <td><span className={`tag ${d.decision === "kept" ? "good" : ""}`}>{d.decision}</span></td>
                    <td className="small">{d.reason}{d.duplicate_of ? ` (of ${d.duplicate_of.split("_chunk_").pop()}, J=${d.jaccard})` : ""}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {answer && (
        <>
          <h3>Generation</h3>
          <dl className="kv">
            <dt>Final answer line</dt><dd>{answer.short_answer ?? "–"}</dd>
            <dt>Extracted</dt><dd>{answer.extracted_prediction}</dd>
            <dt>Gold</dt><dd>{answer.gold_answer}</dd>
            <dt>Score</dt><dd>{fmt(answer.score)}</dd>
          </dl>
          <details><summary className="small muted">Raw model output</summary><pre className="small">{answer.raw_output}</pre></details>
          <details><summary className="small muted">Full prompt</summary><pre className="small">{(answer.prompt || []).map((m) => `## ${m.role}\n${m.content}`).join("\n\n")}</pre></details>
        </>
      )}
      <details><summary className="small muted">Complete trace (JSON)</summary><pre className="small">{JSON.stringify(records, null, 2)}</pre></details>
    </div>
  );
}

function Questions({ run }) {
  const [questions, setQuestions] = useState(null);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState(null);
  const [trace, setTrace] = useState(null);
  useEffect(() => { api.runQuestions(run).then((d) => setQuestions(d.questions)).catch(() => setQuestions([])); }, [run]);
  const systems = useMemo(() => {
    const names = new Set();
    (questions || []).forEach((q) => Object.keys(q.systems).forEach((s) => names.add(s)));
    return ["StructRAG", "B3_hybrid", "B1_naive"].filter((s) => names.has(s)).concat([...names].filter((s) => !["StructRAG", "B3_hybrid", "B1_naive"].includes(s)).slice(0, 2));
  }, [questions]);
  if (!questions) return <div className="status-line"><span className="spinner" /> Loading questions…</div>;
  const categories = ["all", ...new Set(questions.map((q) => q.category))];
  const shown = questions.filter((q) => filter === "all" || q.category === filter);
  const loadTrace = (system) => { setTrace({ system, records: null }); api.trace(run, system, open.id).then((d) => setTrace({ system, records: d.records })).catch((e) => setTrace({ system, error: e.message })); };
  return (
    <div className="stack">
      <div className="row wrap">
        {categories.map((c) => <button key={c} className={`btn sm ${filter === c ? "primary" : ""}`} onClick={() => setFilter(c)}>{c}</button>)}
        <span className="spacer" /><span className="faint small">{shown.length} questions</span>
      </div>
      <div className="card table-wrap" style={{ maxHeight: "64vh" }}>
        <table className="data">
          <thead><tr><th>ID</th><th>Question</th><th>Type</th>
            {systems.map((s) => <th key={s} className="num">{s} R@5</th>)}
            {systems.map((s) => <th key={`${s}-a`} className="num">{s} score</th>)}</tr></thead>
          <tbody>
            {shown.map((q) => (
              <tr key={q.id} className="clickable" onClick={() => { setOpen(q); setTrace(null); }}>
                <td className="mono small">{q.id}</td><td>{q.question}</td><td className="small">{q.category}</td>
                {systems.map((s) => <td key={s} className="num">{fmt(q.systems[s]?.retrieval?.metrics?.["recall@5"], 2)}</td>)}
                {systems.map((s) => <td key={`${s}-a`} className="num">{fmt(q.systems[s]?.answer?.score, 2)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {open && (
        <>
          <div className="drawer-backdrop" onClick={() => setOpen(null)} />
          <div className="drawer">
            <div className="card-header"><div><h2>{open.id}</h2><div className="small muted">{open.category} · gold pages {(open.gold_pages || []).map((g) => g[1]).join(", ") || "none"}</div></div>
              <button className="btn ghost" onClick={() => setOpen(null)}><CloseIcon width={18} height={18} /></button></div>
            <div className="drawer-body stack">
              <div><strong>{open.question}</strong></div>
              <dl className="kv"><dt>Gold answer</dt><dd>{open.gold_answer ?? "–"}</dd><dt>Format</dt><dd>{open.answer_format ?? "–"}</dd>
                <dt>Evidence</dt><dd>{(open.evidence_sources || []).join(", ") || "–"}</dd></dl>
              {Object.entries(open.systems).map(([system, data]) => (
                <div key={system} className="card card-body stack">
                  <div className="row"><strong>{system}</strong><span className="spacer" />
                    <button className="btn sm" onClick={() => loadTrace(system)}>View trace</button></div>
                  <div className="small muted">
                    Ranked pages: {(data.retrieval?.ranked_pages || []).map((p) => p[1]).join(", ")} ·
                    Context pages: {(data.retrieval?.context_pages || []).map((p) => p[1]).join(", ") || "none"} ·
                    R@5 {fmt(data.retrieval?.metrics?.["recall@5"], 2)} · Ctx recall {fmt(data.retrieval?.metrics?.context_recall, 2)} ·
                    {" "}{data.retrieval?.metrics?.context_tokens} tokens
                  </div>
                  {data.answer && (
                    <div className="stack">
                      <div className="row wrap"><span className="tag">prediction: {data.answer.pred}</span>
                        <span className={`tag ${data.answer.score >= 0.5 ? "good" : "bad"}`}>score {fmt(data.answer.score, 2)}</span></div>
                      <div className="small" style={{ whiteSpace: "pre-wrap" }}>{data.answer.full_answer}</div>
                    </div>
                  )}
                  {trace?.system === system && (trace.error ? <div className="notice error">{trace.error}</div> :
                    trace.records ? <TraceView records={trace.records} /> : <div className="status-line"><span className="spinner" /> Loading trace…</div>)}
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Provenance({ data }) {
  const m = data.manifest || {};
  return (
    <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))" }}>
      <div className="card card-body stack"><h2>Run</h2>
        <dl className="kv"><dt>Run id</dt><dd>{m.run_id}</dd><dt>Created</dt><dd>{m.created_at}</dd>
          <dt>Command</dt><dd className="mono small">{m.command}</dd><dt>Dataset</dt><dd className="small">{m.dataset?.path}<br /><span className="faint mono">{m.dataset?.sha256?.slice(0, 16)}…</span></dd>
          <dt>Questions</dt><dd>{m.questions}</dd></dl>
        {data.dataset_stats && <pre className="small">{JSON.stringify(data.dataset_stats, null, 2)}</pre>}
      </div>
      <div className="card card-body stack"><h2>Models</h2><pre className="small">{JSON.stringify(m.models, null, 2)}</pre></div>
      <div className="card card-body stack"><h2>Hardware and libraries</h2><pre className="small">{JSON.stringify({ hardware: m.hardware, libraries: m.libraries }, null, 2)}</pre></div>
      <div className="card card-body stack"><h2>Systems and their settings</h2>
        {(m.systems || []).map((s) => (
          <div key={s.name}><strong>{s.name}</strong> <span className="faint small">{s.description}</span>
            {s.settings_diff_from_full && Object.keys(s.settings_diff_from_full).length > 0 && <pre className="small">{JSON.stringify(s.settings_diff_from_full)}</pre>}</div>
        ))}</div>
      <div className="card card-body stack"><h2>Invocations</h2><pre className="small">{JSON.stringify(m.invocations, null, 2)}</pre></div>
      {data.errors?.length > 0 && <div className="card card-body stack"><h2>Logged errors</h2><pre className="small">{JSON.stringify(data.errors, null, 2)}</pre></div>}
    </div>
  );
}

// Open the report with the most questions (the newest if tied), so a small trial
// run is never shown first.
function defaultRun(runs) {
  return runs.filter((r) => r.has_report).sort((a, b) =>
    (b.questions || 0) - (a.questions || 0) || (b.generated_at || "").localeCompare(a.generated_at || ""))[0];
}

export default function EvaluationPage() {
  const [runs, setRuns] = useState(null);
  const [name, setName] = useState(null);
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("overview");
  const [error, setError] = useState(null);

  useEffect(() => {
    api.runs().then((d) => {
      setRuns(d.runs);
      const first = defaultRun(d.runs);
      if (first) setName(first.name);
    }).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (!name) return;
    setData(null);
    api.run(name).then(setData).catch((e) => setError(e.message));
  }, [name]);

  return (
    <div className="page stack">
      <div className="page-header">
        <div><h1>Evaluation</h1><p>Benchmark results, ablations and per-question traces for StructRAG and the baselines.</p></div>
        {runs?.length > 0 && (
          <select className="select" style={{ width: 280 }} value={name || ""} onChange={(e) => setName(e.target.value)}>
            {runs.map((r) => <option key={r.name} value={r.name} disabled={!r.has_report}>{r.name}{r.has_report ? ` (${r.questions} q)` : " (no report yet)"}</option>)}
          </select>
        )}
      </div>
      {error && <div className="notice error">{error}</div>}
      {runs && runs.length === 0 && (
        <div className="card card-body muted">No experiment runs yet. Run <code>python -m backend.experiments --env .env.benchmark run …</code> (see docs/research/EXPERIMENTS.md).</div>
      )}
      {name && !data && !error && <div className="status-line"><span className="spinner" /> Loading run…</div>}
      {data?.summary && (
        <>
          <div className="tabs">
            {[["overview", "Overview"], ["ablations", "Ablations"], ["breakdown", "By question type"], ["questions", "Questions"],
              ["figures", "Report figures"], ["provenance", "Provenance"]].map(([key, label]) => (
              <button key={key} className={`tab ${tab === key ? "on" : ""}`} onClick={() => setTab(key)}>{label}</button>
            ))}
          </div>
          {tab === "overview" && <Overview summary={data.summary} />}
          {tab === "ablations" && <Ablations summary={data.summary} />}
          {tab === "breakdown" && <Breakdown summary={data.summary} />}
          {tab === "questions" && <Questions run={name} />}
          {tab === "figures" && (
            <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
              {data.figures.map((f) => <div key={f} className="card card-body"><img src={urls.figure(name, f)} alt={f} style={{ width: "100%" }} /><div className="caption">{f}</div></div>)}
            </div>
          )}
          {tab === "provenance" && <Provenance data={data} />}
        </>
      )}
    </div>
  );
}
