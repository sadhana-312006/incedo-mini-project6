import { useEffect, useMemo, useRef, useState } from "react";
import { api, askStream, fmt, PROMPT_SOURCES, TYPE_LABELS } from "../api";
import AnswerText from "../components/AnswerText";
import EvidenceCard from "../components/EvidenceCard";
import PdfPane from "../components/PdfPane";
import PipelineView from "../components/PipelineView";
import PromptPane from "../components/PromptPane";
import { CloseIcon, SendIcon } from "../components/Icons";

const SUGGESTIONS = [
  { q: "How much food output did the National Water Policy 1987 aim for by 2000?", hint: "exact number" },
  { q: "What does Figure 3 show about the basic principles of water policies in India?", hint: "uses a figure" },
  { q: "What are the principles of National Water Policy 2012?", hint: "PDF + slides together" },
  { q: "What is shown in the flowchart on page 44?", hint: "finds a page by number" },
];

let nextId = 1;

function ScopePicker({ documents, scope, setScope }) {
  const [open, setOpen] = useState(false);
  const selected = documents.filter((d) => scope.includes(d.document_id));
  const toggle = (id) => setScope(scope.includes(id) ? scope.filter((x) => x !== id) : [...scope, id]);
  return (
    <div className="row wrap small" style={{ position: "relative" }}>
      <span className="faint">Search in</span>
      <button className="btn sm" onClick={() => setOpen(!open)}>
        {selected.length === 0 ? `All documents (${documents.length})` : `${selected.length} selected`} ▾
      </button>
      {selected.map((d) => (
        <span key={d.document_id} className="tag accent">
          {d.filename}
          <button className="btn ghost sm" style={{ padding: 0 }} onClick={() => toggle(d.document_id)} aria-label="remove"><CloseIcon width={12} height={12} /></button>
        </span>
      ))}
      {open && (
        <div className="card" style={{ position: "absolute", bottom: "110%", left: 60, zIndex: 5, width: 380, maxHeight: 300, overflow: "auto", padding: 8 }}>
          <label className="row" style={{ padding: 4 }}>
            <input type="checkbox" checked={scope.length === 0} onChange={() => setScope([])} /> All documents
          </label>
          {documents.map((d) => (
            <label key={d.document_id} className="row" style={{ padding: 4 }}>
              <input type="checkbox" checked={scope.includes(d.document_id)} onChange={() => toggle(d.document_id)} />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{d.filename}</span>
              <span className="spacer" /><span className="faint">{d.page_count} p.</span>
            </label>
          ))}
          <div className="row" style={{ justifyContent: "flex-end", marginTop: 6 }}>
            <button className="btn sm" onClick={() => setOpen(false)}>Done</button>
          </div>
        </div>
      )}
    </div>
  );
}

const VERDICT_TEXT = {
  evidence_injection: "evidence removed: possible hidden instructions",
  evidence_review: "evidence to check: flagged by the scanner",
  pii_in_answer: "personal data in the answer",
  pii_in_question: "personal data in the question (redacted in logs)",
  grounding: "grounding check",
};

/** How each statement of the answer was judged. An automatic check: it can be wrong. */
const STATEMENT_LABELS = [
  { key: "cited", tone: "good", label: "backed by citation", hint: "The source cited by the statement backs it" },
  { key: "uncited", tone: "good", label: "found in evidence, not cited",
    hint: "The evidence backs the statement, but the answer gives no citation for it" },
  { key: "possible", tone: "", label: "possible match", hint: "One passage may back it, but the check is not sure: compare the two yourself" },
  { key: "miscited", tone: "warn", label: "wrong citation", hint: "Another evidence item backs the statement, not the one it cites" },
  { key: "not_found", tone: "bad", label: "not found", hint: "The check found nothing in the evidence that backs the statement" },
];

function TrustBar({ message, onShowPrompt }) {
  const grounding = message.grounding;
  const verdicts = (message.guard?.verdicts || []).filter((v) => v.action !== "allow");
  const cache = message.cache?.kind;
  const counts = grounding?.counts;
  return (
    <div className="trust-bar">
      {message.status === "verifying" && (
        <span className="tag accent"><span className="spinner" /> checking each statement against its sources…</span>
      )}
      {counts && STATEMENT_LABELS.filter(({ key }) => counts[key] > 0).map(({ key, tone, label, hint }) => (
        <span key={key} className={`tag ${tone}`} title={hint}>{counts[key]} {label}</span>
      ))}
      {(cache === "exact" || cache === "semantic") && (
        <span className="tag good" title={message.cache.original_query ? `cached answer to: ${message.cache.original_query}` : ""}>
          ⚡ from cache ({cache}{message.cache.similarity ? ` ${message.cache.similarity}` : ""})
        </span>
      )}
      {message.prompt && (
        <button className="tag tag-button" onClick={(e) => { e.stopPropagation(); onShowPrompt(); }}
                title={`${PROMPT_SOURCES[message.prompt.source]?.label || message.prompt.source}. Click to see the prompt that was sent.`}>
          prompt <span className="mono">{message.prompt.prompt_id}</span> · {message.prompt.question_type} question
        </button>
      )}
      {verdicts.filter((v) => v.name !== "grounding").map((v, i) => (
        <span key={i} className={`tag ${v.action === "block" ? "bad" : "warn"}`} title={v.detail}>
          {v.action}: {VERDICT_TEXT[v.name] || v.name}
        </span>
      ))}
    </div>
  );
}

/** Statements that are not confirmed, with the passage to compare them with. */
function StatementsToCheck({ grounding, onCite }) {
  const items = (grounding?.sentences || []).filter((s) => /(possible|miscited|unsupported)$/.test(s.status || ""));
  if (!items.length) return null;
  const open = (event, number) => { event.stopPropagation(); onCite(number); };
  return (
    <details className="unsupported" onClick={(e) => e.stopPropagation()}>
      <summary>{items.length} statement{items.length > 1 ? "s" : ""} to check yourself</summary>
      <ul>
        {items.map((s, i) => {
          const key = s.status.endsWith("possible") ? "possible" : s.status === "miscited" ? "miscited" : "not_found";
          const { label, tone } = STATEMENT_LABELS.find((l) => l.key === key);
          return (
            <li key={i}>
              <span className={`tag ${tone}`}>{label}</span> {s.text}
              {s.found_in && (
                <div className="passage">
                  <button className="cite" onClick={(e) => open(e, s.found_in)} title={`Show evidence ${s.found_in}`}>{s.found_in}</button>{" "}
                  “{s.passage}”
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <div className="caption">This is an automatic check by a small model. It can miss a match or accept a wrong statement.</div>
    </details>
  );
}

function Feedback({ message, onRate }) {
  if (!message.requestId || message.status !== "done") return null;
  return (
    <div className="feedback" onClick={(e) => e.stopPropagation()}>
      <span className="faint small">Was this helpful?</span>
      <button className={`btn ghost sm ${message.rating === 1 ? "on" : ""}`} onClick={() => onRate(1)} aria-label="Helpful">👍</button>
      <button className={`btn ghost sm ${message.rating === -1 ? "on" : ""}`} onClick={() => onRate(-1)} aria-label="Not helpful">👎</button>
    </div>
  );
}

const STEPS = [
  { key: "checking", label: "Checking question" },
  { key: "searching", label: "Searching documents" },
  { key: "writing", label: "Writing answer" },
  { key: "verifying", label: "Verifying statements" },
];

/** Live elapsed seconds while a request is running. */
function useElapsed(running, startedAt) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, [running]);
  return startedAt ? Math.max(0, (now - startedAt) / 1000) : 0;
}

function ProgressSteps({ message, onShowPrompt }) {
  const running = ["retrieving", "streaming", "verifying"].includes(message.status);
  const elapsed = useElapsed(running, message.startedAt);
  if (!running) return null;
  const current = Math.max(0, STEPS.findIndex((s) => s.key === message.stage));
  const hint = {
    checking: "safety checks on the question",
    searching: message.evidence ? `${message.evidence.length} evidence items found` : "six search channels, then reranking",
    writing: "the language model is writing; text appears as it is generated",
    verifying: "checking every sentence against the evidence it cites",
  }[message.stage] || "";
  return (
    <div className="progress" aria-live="polite">
      <div className="progress-track">
        {STEPS.map((step, i) => (
          <div key={step.key} className={`progress-seg ${i < current ? "done" : i === current ? "current" : ""}`} />
        ))}
      </div>
      <div className="progress-labels">
        {STEPS.map((step, i) => (
          <span key={step.key} className={i < current ? "done" : i === current ? "current" : ""}>{step.label}</span>
        ))}
      </div>
      <div className="status-line small">
        <span className="spinner" /> {STEPS[current].label}… <span className="faint">{hint}</span>
        <span className="spacer" />
        {message.sentPrompt && (
          <button className="btn sm" onClick={(e) => { e.stopPropagation(); onShowPrompt(); }}>See the prompt sent</button>
        )}
        <span className="mono faint">{elapsed.toFixed(1)} s</span>
      </div>
    </div>
  );
}

const TIMING_LABELS = {
  input_guard: "Safety check on the question",
  cache_lookup: "Cache lookup",
  embedding: "Question embedding",
  faiss_load: "Index load",
  dense: "Meaning search (FAISS)",
  bm25: "Keyword search (BM25)",
  db_fetch: "Database fetch",
  rerank: "Reranking",
  structural_relevance: "Structure scoring",
  expansion: "Structural blocks",
  selection: "Evidence selection",
  generation: "Writing the answer",
  grounding: "Verifying statements",
};
const RETRIEVAL_KEYS = ["embedding", "faiss_load", "dense", "bm25", "db_fetch", "rerank", "structural_relevance",
                        "expansion", "selection"];

function TimingDetails({ message }) {
  const t = message.timings;
  if (!t || t.total === undefined) return null;
  const cached = message.cache?.kind === "exact" || message.cache?.kind === "semantic";
  const groups = cached
    ? [["input_guard", t.input_guard], ["cache_lookup", t.cache_lookup]]
    : [["input_guard", t.input_guard], ["cache_lookup", t.cache_lookup], ["retrieval", t.retrieval_total],
       ["generation", t.generation], ["grounding", t.grounding]];
  const rows = groups.filter(([, v]) => v !== undefined && v !== null);
  const max = Math.max(...rows.map(([, v]) => v), 0.001);
  const models = message.models || {};
  return (
    <details className="timing" onClick={(e) => e.stopPropagation()}>
      <summary>
        {cached ? "Answered from cache" : message.status === "verifying" ? "Answer written" : "Answered"} in{" "}
        <b>{fmt(t.total, 1)} s</b> <span className="faint">· time split, models and details</span>
      </summary>
      <div className="timing-body">
        {rows.map(([key, value]) => (
          <div key={key} className="timing-row">
            <span>{key === "retrieval" ? "Finding evidence" : TIMING_LABELS[key]}</span>
            <span className="timing-bar"><span style={{ width: `${Math.max(1, (value / max) * 100)}%` }} /></span>
            <span className="mono">{fmt(value, 2)} s</span>
          </div>
        ))}
        {!cached && t.retrieval_total !== undefined && (
          <div className="timing-sub">
            {RETRIEVAL_KEYS.filter((k) => t[k] !== undefined).map((k) => (
              <span key={k}>{TIMING_LABELS[k]} <b className="mono">{fmt(t[k], 2)} s</b></span>
            ))}
          </div>
        )}
        <dl className="kv timing-kv">
          {models.generation && <><dt>Answer model</dt><dd>{models.generation} · {models.generation_provider}</dd></>}
          {models.embedding && <><dt>Search models</dt><dd>{models.embedding} + {models.reranker}</dd></>}
          {models.evidence_selector && <><dt>Evidence selector</dt><dd>{models.evidence_selector === "review3" ? "Review 3 (marginal gain)" : "v2 (rules)"}</dd></>}
          {models.grounding && <><dt>Verifier</dt><dd>{models.grounding}</dd></>}
          {message.prompt && <><dt>Prompt</dt><dd>{message.prompt.prompt_id} ({message.prompt.question_type} question, {message.prompt.source})</dd></>}
          {message.usage && <><dt>Size</dt><dd>{message.usage.evidence_items} evidence items · ≈{message.usage.prompt_tokens} tokens in · ≈{message.usage.answer_tokens} tokens out</dd></>}
          {message.cache && <><dt>Cache</dt><dd>{message.cache.kind}{message.cache.retrieval_cached ? " (evidence reused)" : ""}</dd></>}
        </dl>
      </div>
    </details>
  );
}

function AssistantMessage({ message, selected, onSelect, onCite, onRate, onShowPrompt }) {
  const answered = ["done", "verifying"].includes(message.status);
  return (
    <div className={`card msg-assistant ${selected ? "selected" : ""}`} onClick={onSelect}>
      <ProgressSteps message={message} onShowPrompt={onShowPrompt} />
      {message.status === "error" && <div className="notice error">{message.error}</div>}
      {message.status === "blocked" && <div className="notice error">🛡 {message.text}</div>}
      {message.status === "blocked" ? null : message.insufficient && answered ? (
        <div className="notice info">{message.text}</div>
      ) : (
        message.text && <AnswerText text={message.text} onCite={onCite} />
      )}
      {message.showShortAnswer && message.shortAnswer && !message.insufficient && answered && (
        <div className="short-answer"><b>In short</b><span>{message.shortAnswer}</span></div>
      )}
      {message.citations?.length > 0 && (
        <>
          {!message.citations[0].cited && (
            <div className="caption">The model did not cite specific items; all evidence it received is listed.</div>
          )}
          <div className="sources">
            {message.citations.map((c) => (
              <button key={c.marker} className="source-chip" onClick={(e) => { e.stopPropagation(); onCite(c.marker); }}>
                <b>[{c.marker}]</b> {c.filename} · p.{c.page_number} · {TYPE_LABELS[c.chunk_type] || c.chunk_type}
              </button>
            ))}
          </div>
        </>
      )}
      {message.status === "done" && <StatementsToCheck grounding={message.grounding} onCite={onCite} />}
      {answered && <TrustBar message={message} onShowPrompt={onShowPrompt} />}
      {answered && <TimingDetails message={message} />}
      <Feedback message={message} onRate={onRate} />
    </div>
  );
}

export default function AskPage() {
  const [documents, setDocuments] = useState([]);
  const [scope, setScope] = useState([]);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [tab, setTab] = useState("evidence");
  const [activeNumber, setActiveNumber] = useState(null);
  const [pdfTarget, setPdfTarget] = useState(null);
  const scroller = useRef(null);
  const cardRefs = useRef({});

  useEffect(() => {
    api.documents().then((d) => setDocuments(d.documents)).catch(() => setDocuments([]));
  }, []);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const selected = useMemo(() => messages.find((m) => m.id === selectedId), [messages, selectedId]);

  const update = (id, patch) =>
    setMessages((all) => all.map((m) => (m.id === id ? { ...m, ...(typeof patch === "function" ? patch(m) : patch) } : m)));

  const openInPdf = (item) => {
    setPdfTarget({ documentId: item.chunk.document_id, filename: item.chunk.filename, page: item.chunk.page_number,
                   bbox: item.chunk.metadata?.bbox, format: item.chunk.metadata?.format });
    setTab("pdf");
  };

  const cite = (message, number) => {
    setSelectedId(message.id);
    setActiveNumber(number);
    setTab("evidence");
    const item = message.evidence?.find((e) => e.number === number);
    if (item?.chunk.document_id) {
      setPdfTarget({ documentId: item.chunk.document_id, filename: item.chunk.filename, page: item.chunk.page_number,
                     bbox: item.chunk.metadata?.bbox, format: item.chunk.metadata?.format });
    }
    setTimeout(() => cardRefs.current[number]?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  const rate = (message, rating) => {
    const next = message.rating === rating ? 0 : rating;
    update(message.id, { rating: next });
    api.feedback(message.requestId, next).catch(() => update(message.id, { rating: message.rating }));
  };

  const ask = async (question) => {
    const query = (question ?? input).trim();
    if (!query || busy) return;
    setInput("");
    setBusy(true);
    const userId = nextId++;
    const id = nextId++;
    setMessages((all) => [...all, { id: userId, role: "user", text: query },
                                   { id, role: "assistant", status: "retrieving", stage: "checking", text: "",
                                     startedAt: Date.now() }]);
    setSelectedId(id);
    setActiveNumber(null);
    try {
      await askStream({ query, document_ids: scope.length ? scope : null }, (event) => {
        if (event.type === "stage") {
          update(id, { stage: event.stage });
        } else if (event.type === "blocked") {
          update(id, { status: "blocked", text: event.message, guard: event.guard, requestId: event.request_id });
        } else if (event.type === "answer") {
          // The final answer arrives before the grounding check; show it right away.
          update(id, { status: event.error ? "error" : event.verifying ? "verifying" : "streaming",
                       stage: event.verifying ? "verifying" : "writing", text: event.answer,
                       shortAnswer: event.short_answer, showShortAnswer: event.show_short_answer,
                       citations: event.citations,
                       insufficient: event.insufficient_evidence, timings: event.timings, error: event.error });
        } else if (event.type === "retrieval") {
          update(id, { evidence: event.evidence, pipeline: event.pipeline, status: "streaming",
                       cache: event.cache, prompt: event.prompt, requestId: event.request_id });
          const first = event.evidence[0];
          if (first?.chunk.document_id) {
            setPdfTarget({ documentId: first.chunk.document_id, filename: first.chunk.filename,
                           page: first.chunk.page_number, bbox: first.chunk.metadata?.bbox,
                           format: first.chunk.metadata?.format });
          }
        } else if (event.type === "prompt") {
          update(id, { sentPrompt: event.sent_prompt });
        } else if (event.type === "token") {
          update(id, (m) => ({ text: m.text + event.text }));
        } else if (event.type === "done") {
          update(id, { status: event.error ? "error" : "done", text: event.answer,
                       shortAnswer: event.short_answer, showShortAnswer: event.show_short_answer,
                       citations: event.citations, insufficient: event.insufficient_evidence,
                       timings: event.timings, error: event.error, grounding: event.grounding,
                       guard: event.guard, cache: event.cache, prompt: event.prompt, requestId: event.request_id,
                       models: event.models, usage: event.usage });
        } else if (event.type === "error") {
          update(id, { status: "error", error: event.message });
        }
      });
    } catch (error) {
      const offline = error instanceof TypeError;
      update(id, {
        status: "error",
        error: offline ? `Could not reach the StructRAG API (${error.message}). Is it running on port 8000?` : error.message,
      });
    } finally {
      setBusy(false);
    }
  };

  const panelOpen = selected && selected.role === "assistant" && selected.status !== "blocked"
    && (selected.evidence || selected.status !== "retrieving");

  return (
    <div className={`ask ${panelOpen ? "with-panel" : ""}`}>
      <div className="chat">
        <div className="chat-scroll" ref={scroller}>
          {messages.length === 0 ? (
            <div className="empty-state">
              <h1>Ask your documents</h1>
              <p>Answers are grounded in the indexed documents, with every claim linked to the exact table, figure or
                paragraph it came from and checked against it.</p>
              <div className="suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s.q} className="suggestion" onClick={() => ask(s.q)}>{s.q}<span>{s.hint}</span></button>
                ))}
              </div>
            </div>
          ) : (
            <div className="chat-inner">
              {messages.map((m) => m.role === "user" ? (
                <div key={m.id} className="msg-user">{m.text}</div>
              ) : (
                <AssistantMessage key={m.id} message={m} selected={m.id === selectedId}
                                  onSelect={() => setSelectedId(m.id)} onCite={(n) => cite(m, n)}
                                  onRate={(rating) => rate(m, rating)}
                                  onShowPrompt={() => { setSelectedId(m.id); setTab("prompt"); }} />
              ))}
            </div>
          )}
        </div>
        <div className="composer">
          <div className="composer-inner">
            <ScopePicker documents={documents} scope={scope} setScope={setScope} />
            <div className="row">
              <textarea className="input" rows={1} placeholder="Ask a question about your documents…" value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }} />
              <button className="btn primary" onClick={() => ask()} disabled={busy || !input.trim()} aria-label="Ask">
                <SendIcon width={16} height={16} /> Ask
              </button>
            </div>
          </div>
        </div>
      </div>

      {panelOpen && (
        <aside className="panel">
          <div className="tabs">
            <button className={`tab ${tab === "evidence" ? "on" : ""}`} onClick={() => setTab("evidence")}>
              Evidence<span className="count">{selected.evidence?.length ?? 0}</span>
            </button>
            <button className={`tab ${tab === "pdf" ? "on" : ""}`} onClick={() => setTab("pdf")}>PDF</button>
            <button className={`tab ${tab === "prompt" ? "on" : ""}`} onClick={() => setTab("prompt")}>Prompt sent</button>
            <button className={`tab ${tab === "pipeline" ? "on" : ""}`} onClick={() => setTab("pipeline")}>How it was found</button>
            <span className="spacer" />
            <button className="btn ghost sm" onClick={() => setSelectedId(null)} aria-label="Close panel"><CloseIcon width={16} height={16} /></button>
          </div>
          {tab === "pdf" ? (
            <PdfPane target={pdfTarget} />
          ) : (
            <div className="panel-body">
              {tab === "evidence" ? (
                selected.evidence?.length ? (
                  <div className="grid">
                    {selected.evidence.map((item) => (
                      <EvidenceCard key={item.number} item={item} active={item.number === activeNumber}
                                    innerRef={(el) => { cardRefs.current[item.number] = el; }} onShowInPdf={openInPdf} />
                    ))}
                  </div>
                ) : (
                  <div className="muted">No evidence was relevant enough to send to the model.</div>
                )
              ) : tab === "prompt" ? (
                <PromptPane prompt={selected.sentPrompt} running={["retrieving", "streaming"].includes(selected.status)} />
              ) : (
                <PipelineView pipeline={selected.pipeline} timings={selected.timings} />
              )}
            </div>
          )}
        </aside>
      )}
    </div>
  );
}
