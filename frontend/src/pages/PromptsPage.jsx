import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt, PROMPT_SOURCES } from "../api";

const DATASET = "--dataset benchmarks/mmlongbench_dev6.json";
const OPTIMISE_COMMAND = ["fetch-documents", "ingest", "optimize-prompts"]
  .map((step) => `python -m backend.experiments --bench ${step} ${DATASET}${step === "optimize-prompts" ? " --name prompt_opt_1" : ""}`)
  .join("\n");

function SelectionSummary({ selection, candidates, active }) {
  const rows = candidates
    .map((id) => ({ id, testedOn: selection.candidates[id].tested_on, ...selection.candidates[id].overall }))
    .filter((r) => r.n);
  const chosen = new Set([selection.general, ...Object.values(selection.by_type || {})]);
  const general = rows.filter((r) => r.testedOn === "any");
  const check = selection.cross_check;
  return (
    <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
      <div className="card">
        <div className="card-header"><h2>Optimisation result</h2>
          <span className={`tag ${!active ? "warn" : selection.adopted ? "good" : ""}`}>
            {!active ? "not in use" : selection.adopted ? "new prompts in use" : "current prompt kept"}</span></div>
        <div className="card-body stack">
          <dl className="kv">
            <dt>General prompt</dt><dd className="mono"><b>{selection.general}</b></dd>
            <dt>Chosen</dt><dd>{selection.chosen_at ? new Date(selection.chosen_at).toLocaleString() : "–"}</dd>
            <dt>Questions</dt><dd>{selection.questions} from <span className="mono">{selection.dataset}</span></dd>
            <dt>Evidence</dt><dd>live settings ({selection.system}), figure images {selection.images ? "on" : "off"}</dd>
            {check && <><dt>Left-out check</dt><dd>{fmt(check.mean_a)} against {fmt(check.mean_b)} for the current prompt
              ({check.mean_diff >= 0 ? "+" : ""}{fmt(check.mean_diff)}, p = {fmt(check.p_value)})</dd></>}
            <dt>Model</dt><dd className="mono">{selection.generation_model}</dd>
          </dl>
          <div>Result: {selection.reason}.</div>
          <div className="caption">Rule, fixed before scoring: {selection.rule}.</div>
          <div className="caption">The left-out check chooses prompts without one document, then scores them on it.
            Scores on the practice questions themselves are optimistic.</div>
        </div>
      </div>
      <div className="card">
        <div className="card-header"><h2>General prompts: score on all questions</h2></div>
        <div className="card-body">
          <ResponsiveContainer width="100%" height={Math.max(120, general.length * 44)}>
            <BarChart data={general} layout="vertical" margin={{ left: 30, right: 30 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis type="number" domain={[0, 1]} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="id" tick={{ fontSize: 12 }} width={90} />
              <Tooltip formatter={(v) => fmt(v, 3)} />
              <Bar dataKey="accuracy">
                {general.map((r) => <Cell key={r.id} fill={chosen.has(r.id) ? "#2f8f5b" : "#9aa5b8"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="card">
        <div className="card-header"><h2>Candidate scores (development split)</h2></div>
        <div className="table-wrap" style={{ border: 0 }}>
          <table className="data">
            <thead><tr><th>Prompt</th><th>Tested on</th><th>Score</th><th>Confirmed</th><th>Evidence tokens</th><th>Refusals</th><th>n</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} style={r.id === selection.general ? { fontWeight: 600 } : undefined}>
                  <td className="mono">{r.id}{r.id === selection.general && <span className="tag good" style={{ marginLeft: 6 }}>general</span>}</td>
                  <td>{r.testedOn === "any" ? "all questions" : `${r.testedOn} questions`}</td>
                  <td>{fmt(r.accuracy)}</td><td>{fmt(r.grounding)}</td><td>{fmt(r.tokens, 0)}</td><td>{r.refusals}</td><td>{r.n}</td>
                </tr>
              ))}
              {Object.entries(selection.skipped || {}).map(([id, reason]) => (
                <tr key={id}><td className="mono">{id}</td><td colSpan={6} className="muted">not tested: {reason}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <div className="card-header"><h2>Prompt per question type</h2></div>
        <div className="table-wrap" style={{ border: 0 }}>
          <table className="data">
            <thead><tr><th>Type</th><th>Uses</th><th>Best candidate</th><th>Gain</th><th>Wins / losses</th><th>n</th><th>Decision</th></tr></thead>
            <tbody>
              {Object.entries(selection.decisions || {}).map(([kind, d]) => (
                <tr key={kind}>
                  <td>{kind}</td>
                  <td className="mono"><b>{selection.by_type[kind]}</b></td>
                  <td className="mono">{d.best} <span className="faint">({fmt(d.best_accuracy)} vs {fmt(d.general_accuracy)})</span></td>
                  <td>{d.gain > 0 ? "+" : ""}{fmt(d.gain)}</td>
                  <td>{d.wins ?? "–"} / {d.losses ?? "–"}</td>
                  <td>{d.n}</td>
                  <td>{d.adopted && !selection.adopted
                    ? <span className="tag warn">better here, but failed the left-out check</span>
                    : <span className={`tag ${d.adopted ? "good" : ""}`}>{d.reason}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function PromptCard({ prompt, usedFor }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={`card ${prompt.selected ? "prompt-selected" : ""}`}>
      <div className="card-header">
        <h2 className="mono" style={{ fontSize: 15 }}>{prompt.id}</h2>
        <div className="row wrap">
          {prompt.selected && <span className="tag good">optimised · in use</span>}
          {usedFor.map((kind) => <span key={kind} className="tag accent">{kind}</span>)}
          <span className="tag">base {prompt.base}</span>
          {prompt.question_type !== "any" && <span className="tag">written for {prompt.question_type}</span>}
        </div>
      </div>
      <div className="card-body stack">
        <div className="muted">{prompt.description}</div>
        {(prompt.system_extra || prompt.user_extra) && (
          <div className="small">
            {prompt.system_extra && <div><b>Adds to system rules:</b> {prompt.system_extra}</div>}
            {prompt.user_extra && <div><b>Adds to the question:</b> {prompt.user_extra}</div>}
          </div>
        )}
        <button className="btn sm" style={{ alignSelf: "flex-start" }} onClick={() => setOpen(!open)}>
          {open ? "Hide full prompt" : "Show full prompt"}
        </button>
        {open && prompt.messages.map((m, i) => (
          <div key={i}>
            <div className="caption" style={{ textTransform: "uppercase" }}>{m.role}</div>
            <pre className="small prompt-text">{m.content}</pre>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function PromptsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [question, setQuestion] = useState("");
  const [resolved, setResolved] = useState(null);

  useEffect(() => {
    api.prompts().then(setData).catch((e) => setError(e.message));
  }, []);

  const tryQuestion = () => {
    if (!question.trim()) return;
    api.resolvePrompt(question).then(setResolved).catch((e) => setError(e.message));
  };

  if (error) return <div className="page"><div className="notice error">Could not load prompts: {error}</div></div>;
  if (!data) return <div className="page"><div className="status-line"><span className="spinner" /> Loading prompts…</div></div>;

  const selection = data.selection;
  const usedFor = {};
  if (data.selection_active) {
    Object.entries(selection.by_type || {}).forEach(([kind, id]) => { (usedFor[id] = usedFor[id] || []).push(kind); });
  }
  const candidates = selection ? Object.keys(selection.candidates || {}) : [];

  return (
    <div className="page stack">
      <div className="page-header">
        <div>
          <h1>Prompts</h1>
          <p>Every prompt the system can use, which one was selected by the automated optimisation, and why.</p>
        </div>
        <div className="row wrap">
          <span className={`tag ${data.routing_enabled ? "good" : ""}`}>routing {data.routing_enabled ? "on" : "off"}</span>
          <span className="tag">default <span className="mono">{data.default_prompt}</span></span>
        </div>
      </div>

      {selection ? (
        <>
          {!data.selection_active && (
            <div className="notice">
              This result isn't in use. {data.routing_enabled
                ? <>It was measured with <b>{selection.generation_model}</b>, but the app uses <b>{data.generation_model}</b>.
                    The best prompt can differ between models, so run the optimisation again for this one.</>
                : "Prompt routing is off (PROMPT_ROUTING=false)."}
              {" "}Every question uses the default prompt <b>{data.default_prompt}</b>.
            </div>
          )}
          <SelectionSummary selection={selection} candidates={candidates} active={data.selection_active} />
        </>
      ) : (
        <div className="notice info">
          No optimised selection yet, so every question uses the default prompt <b>{data.default_prompt}</b>.
          Run the optimisation on the development split to create one:
          <pre className="small" style={{ marginTop: 8, whiteSpace: "pre-wrap" }}>{OPTIMISE_COMMAND}</pre>
        </div>
      )}

      <div className="card">
        <div className="card-header"><h2>Which prompt would answer this question?</h2></div>
        <div className="card-body stack">
          <div className="row">
            <input className="input" placeholder="Type a question…" value={question}
                   onChange={(e) => setQuestion(e.target.value)} onKeyDown={(e) => e.key === "Enter" && tryQuestion()} />
            <button className="btn primary" onClick={tryQuestion} disabled={!question.trim()}>Check</button>
          </div>
          {resolved && (
            <div className="row wrap">
              <span>Question type <b>{resolved.question_type}</b></span>
              <span>→ prompt <b className="mono">{resolved.prompt_id}</b></span>
              <span className="tag accent">{PROMPT_SOURCES[resolved.source]?.label || resolved.source}</span>
            </div>
          )}
        </div>
      </div>

      <h2 style={{ margin: "8px 0 0" }}>Prompt library</h2>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
        {data.prompts.map((p) => <PromptCard key={p.id} prompt={p} usedFor={usedFor[p.id] || []} />)}
      </div>
    </div>
  );
}
