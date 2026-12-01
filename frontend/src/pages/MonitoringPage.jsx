import { useCallback, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt } from "../api";

const WINDOWS = [
  { hours: 1, label: "1 h" },
  { hours: 24, label: "24 h" },
  { hours: 168, label: "7 days" },
  { hours: 720, label: "30 days" },
  { hours: 0, label: "All" },
];

const pct = (value) => (value === null || value === undefined ? "–" : `${(value * 100).toFixed(1)}%`);
const secs = (value) => (value === null || value === undefined ? "–" : `${Number(value).toFixed(2)} s`);

function Kpi({ label, value, hint, tone }) {
  return (
    <div className="card metric-card" title={hint}>
      <div className="label">{label}</div>
      <div className={`value ${tone || ""}`}>{value}</div>
      {hint && <div className="caption" style={{ marginTop: 2 }}>{hint}</div>}
    </div>
  );
}

function CacheTag({ kind }) {
  if (kind === "exact" || kind === "semantic") return <span className="tag good">⚡ {kind}</span>;
  if (kind === "miss") return <span className="tag">miss</span>;
  return <span className="tag faint">off</span>;
}

function GroundingTag({ ratio }) {
  if (ratio === null || ratio === undefined) return <span className="faint">–</span>;
  const tone = ratio >= 0.9 ? "good" : ratio >= 0.6 ? "warn" : "bad";
  return <span className={`tag ${tone}`}>{pct(ratio)}</span>;
}

export default function MonitoringPage() {
  const [hours, setHours] = useState(24);
  const [summary, setSummary] = useState(null);
  const [queries, setQueries] = useState([]);
  const [guard, setGuard] = useState(null);
  const [error, setError] = useState(null);
  const [auto, setAuto] = useState(true);

  const load = useCallback(() => {
    api.metrics(hours).then((s) => { setSummary(s); setError(null); }).catch((e) => setError(e.message));
    api.recentQueries(50).then((d) => setQueries(d.queries)).catch(() => {});
    api.guardrails().then(setGuard).catch(() => {});
  }, [hours]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!auto) return undefined;
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [auto, load]);

  const clearCache = () => api.clearCache().then(load).catch((e) => setError(e.message));

  const t = summary?.totals;
  const r = summary?.rates;
  const lat = summary?.latency_seconds;
  const series = (summary?.series || []).map((p) => ({ ...p, uncached: p.count - p.cached - p.blocked }));
  const types = Object.entries(summary?.by_question_type || {});
  const prompts = Object.entries(summary?.by_prompt || {});
  const guardEvents = Object.entries(summary?.guard_events || {});
  const store = summary?.cache_store;

  return (
    <div className="page stack">
      <div className="page-header">
        <div>
          <h1>Monitoring</h1>
          <p>Live metrics from every question answered through the API: speed, cache, guardrails, grounding and feedback.</p>
        </div>
        <div className="row wrap">
          {WINDOWS.map((w) => (
            <button key={w.hours} className={`btn sm ${hours === w.hours ? "primary" : ""}`} onClick={() => setHours(w.hours)}>
              {w.label}
            </button>
          ))}
          <label className="row small muted" style={{ gap: 4 }}>
            <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> auto-refresh
          </label>
          <button className="btn sm" onClick={load}>Refresh</button>
        </div>
      </div>
      {error && <div className="notice error">Could not load metrics: {error}</div>}
      {!summary ? (
        <div className="status-line"><span className="spinner" /> Loading metrics…</div>
      ) : t.questions === 0 ? (
        <div className="notice info">No questions in this window yet. Ask something on the Ask page and come back.</div>
      ) : (
        <>
          <div className="metric-cards">
            <Kpi label="Questions" value={t.questions} hint={`${t.answered} answered · ${t.blocked} blocked · ${t.errors} errors`} />
            <Kpi label="Median latency" value={secs(lat.p50)} hint={`p95 ${secs(lat.p95)}`} />
            <Kpi label="Latency without cache" value={secs(lat.p50_uncached)} hint={`p95 ${secs(lat.p95_uncached)}`} />
            <Kpi label="Cache hit rate" value={pct(r.cache_hit)} hint={`${summary.cache.exact || 0} exact · ${summary.cache.semantic || 0} semantic`} />
            <Kpi label="Confirmed statements" value={pct(summary.grounding.mean_supported_ratio)}
                 hint={`${summary.grounding.answers_with_unsupported} answers had statements to check`} />
            <Kpi label="Refusal rate" value={pct(r.refusal)} hint="answered 'not enough evidence'" />
            <Kpi label="Blocked by guardrails" value={pct(r.blocked)} hint={`${t.blocked} requests`} />
            <Kpi label="Feedback" value={`👍 ${summary.feedback.up} · 👎 ${summary.feedback.down}`}
                 hint={`mean prompt ≈ ${fmt(summary.tokens.prompt_mean, 0)} tokens`} />
          </div>

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
            <div className="card">
              <div className="card-header"><h2>Questions per {summary.bucket}</h2></div>
              <div className="card-body">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                    <XAxis dataKey="bucket" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="uncached" stackId="q" name="answered" fill="#2f5bd3" />
                    <Bar dataKey="cached" stackId="q" name="from cache" fill="#2f8f5b" />
                    <Bar dataKey="blocked" stackId="q" name="blocked" fill="#c44e52" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="card">
              <div className="card-header"><h2>Latency (seconds)</h2></div>
              <div className="card-body">
                <ResponsiveContainer width="100%" height={240}>
                  <LineChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                    <XAxis dataKey="bucket" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => (v === null ? "–" : Number(v).toFixed(2))} />
                    <Legend />
                    <Line type="monotone" dataKey="p50" name="median" stroke="#2f5bd3" dot={false} connectNulls />
                    <Line type="monotone" dataKey="p95" name="p95" stroke="#a86400" dot={false} connectNulls />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))" }}>
            <div className="card">
              <div className="card-header"><h2>By question type</h2></div>
              <div className="table-wrap" style={{ border: 0 }}>
                <table className="data">
                  <thead><tr><th>Type</th><th>Questions</th><th>Median</th><th>Grounded</th><th>Refusals</th></tr></thead>
                  <tbody>
                    {types.map(([kind, e]) => (
                      <tr key={kind}><td>{kind}</td><td>{e.count}</td><td>{secs(e.p50)}</td>
                        <td><GroundingTag ratio={e.grounding} /></td><td>{pct(e.refusal)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <div className="card-header"><h2>Prompts used</h2></div>
              <div className="table-wrap" style={{ border: 0 }}>
                <table className="data">
                  <thead><tr><th>Prompt</th><th>Answers</th></tr></thead>
                  <tbody>{prompts.map(([id, count]) => <tr key={id}><td className="mono">{id}</td><td>{count}</td></tr>)}</tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <div className="card-header"><h2>Guardrail events</h2></div>
              <div className="table-wrap" style={{ border: 0 }}>
                <table className="data">
                  <thead><tr><th>Check</th><th>Action</th><th>Count</th></tr></thead>
                  <tbody>
                    {guardEvents.length === 0 ? <tr><td colSpan={3} className="muted">No blocks, flags or redactions.</td></tr> :
                      guardEvents.map(([key, count]) => {
                        const [name, action] = key.split(":");
                        const tone = action === "block" ? "bad" : action === "flag" ? "warn" : "accent";
                        return <tr key={key}><td>{name}</td><td><span className={`tag ${tone}`}>{action}</span></td><td>{count}</td></tr>;
                      })}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="card">
              <div className="card-header"><h2>Cache and guardrails</h2>
                <button className="btn sm" onClick={clearCache}>Clear cache</button></div>
              <div className="card-body">
                <dl className="kv">
                  <dt>Answer cache</dt><dd>{store?.enabled ? `${store.entries} entries, ${store.total_hits} hits` : "off"}</dd>
                  <dt>Semantic match</dt><dd>{store?.semantic ? `cosine ≥ ${store.threshold}` : "off"}</dd>
                  <dt>Retrieval cache</dt><dd>{store?.retrieval_entries ?? "–"} entries (in memory)</dd>
                  {guard && <>
                    <dt>Grounding</dt><dd>{guard.grounding_mode} · threshold {guard.grounding_threshold} · {guard.models.grounding_model || "lexical"}</dd>
                    <dt>Injection</dt><dd>{guard.models.injection_model || "rules only"} · question ≥ {guard.injection_threshold} · document ≥ {guard.document_threshold}</dd>
                    <dt>Personal data</dt><dd>{guard.pii_output} ({guard.models.pii_engine})</dd>
                    <dt>API</dt><dd>{guard.auth_enabled ? "API key required" : "no API key (local)"} · {guard.ask_rate_limit_per_minute} questions/min</dd>
                  </>}
                </dl>
              </div>
            </div>
          </div>
        </>
      )}

      <div className="card">
        <div className="card-header"><h2>Recent questions</h2><span className="faint small">personal data is redacted before logging</span></div>
        <div className="table-wrap" style={{ border: 0, maxHeight: 420 }}>
          <table className="data">
            <thead><tr><th>Time</th><th>Question</th><th>Type</th><th>Prompt</th><th>Cache</th><th>Grounded</th><th>Latency</th><th>Feedback</th></tr></thead>
            <tbody>
              {queries.map((q) => (
                <tr key={q.request_id}>
                  <td className="small faint" style={{ whiteSpace: "nowrap" }}>{new Date(q.created_at).toLocaleString()}</td>
                  <td>
                    {q.query}
                    {q.blocked && <span className="tag bad" style={{ marginLeft: 6 }}>blocked</span>}
                    {q.insufficient && <span className="tag warn" style={{ marginLeft: 6 }}>no answer</span>}
                    {q.error && <span className="tag bad" style={{ marginLeft: 6 }} title={q.error}>error</span>}
                  </td>
                  <td>{q.question_type || "–"}</td>
                  <td className="mono small">{q.prompt_id || "–"}</td>
                  <td><CacheTag kind={q.cache} /></td>
                  <td><GroundingTag ratio={q.grounding_ratio} /></td>
                  <td>{secs(q.total_seconds)}</td>
                  <td>{q.feedback === 1 ? "👍" : q.feedback === -1 ? "👎" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
