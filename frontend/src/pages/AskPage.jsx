import { useEffect, useMemo, useRef, useState } from "react";
import { api, askStream, fmt, TYPE_LABELS } from "../api";
import AnswerText from "../components/AnswerText";
import EvidenceCard from "../components/EvidenceCard";
import PdfPane from "../components/PdfPane";
import PipelineView from "../components/PipelineView";
import { CloseIcon, SendIcon } from "../components/Icons";

const SUGGESTIONS = [
  { q: "What is the encryption time of RSA for a 256 KB file?", hint: "reads a table" },
  { q: "Explain the system architecture shown in the diagram.", hint: "uses a figure" },
  { q: "Which NIST curve is used, P-256?", hint: "exact technical term" },
  { q: "How can a user recover access after the time window expires?", hint: "text + structure" },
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

function AssistantMessage({ message, selected, onSelect, onCite }) {
  const statusText = {
    retrieving: "Searching the documents…",
    streaming: "Writing the answer…",
  }[message.status];
  return (
    <div className={`card msg-assistant ${selected ? "selected" : ""}`} onClick={onSelect}>
      {statusText && (
        <div className="status-line" style={{ marginBottom: message.text ? 10 : 0 }}>
          <span className="spinner" /> {statusText}
          {message.evidence && <span className="faint">· {message.evidence.length} evidence items found</span>}
        </div>
      )}
      {message.status === "error" && <div className="notice error">{message.error}</div>}
      {message.insufficient && message.status === "done" ? (
        <div className="notice info">{message.text}</div>
      ) : (
        message.text && <AnswerText text={message.text} onCite={onCite} />
      )}
      {message.shortAnswer && !message.insufficient && message.status === "done" && (
        <div className="short-answer"><b>Answer</b><span>{message.shortAnswer}</span></div>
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
      {message.timings?.total !== undefined && (
        <div className="caption">
          Answered in {fmt(message.timings.total, 1)} s (retrieval {fmt(message.timings.retrieval_total, 1)} s,
          generation {fmt(message.timings.generation, 1)} s)
        </div>
      )}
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
                   bbox: item.chunk.metadata?.bbox });
    setTab("pdf");
  };

  const cite = (message, number) => {
    setSelectedId(message.id);
    setActiveNumber(number);
    setTab("evidence");
    const item = message.evidence?.find((e) => e.number === number);
    if (item?.chunk.document_id) {
      setPdfTarget({ documentId: item.chunk.document_id, filename: item.chunk.filename, page: item.chunk.page_number,
                     bbox: item.chunk.metadata?.bbox });
    }
    setTimeout(() => cardRefs.current[number]?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  const ask = async (question) => {
    const query = (question ?? input).trim();
    if (!query || busy) return;
    setInput("");
    setBusy(true);
    const userId = nextId++;
    const id = nextId++;
    setMessages((all) => [...all, { id: userId, role: "user", text: query },
                                   { id, role: "assistant", status: "retrieving", text: "" }]);
    setSelectedId(id);
    setActiveNumber(null);
    try {
      await askStream({ query, document_ids: scope.length ? scope : null }, (event) => {
        if (event.type === "retrieval") {
          update(id, { evidence: event.evidence, pipeline: event.pipeline, status: "streaming" });
          const first = event.evidence[0];
          if (first?.chunk.document_id) {
            setPdfTarget({ documentId: first.chunk.document_id, filename: first.chunk.filename,
                           page: first.chunk.page_number, bbox: first.chunk.metadata?.bbox });
          }
        } else if (event.type === "token") {
          update(id, (m) => ({ text: m.text + event.text }));
        } else if (event.type === "done") {
          update(id, { status: event.error ? "error" : "done", text: event.answer, shortAnswer: event.short_answer,
                       citations: event.citations, insufficient: event.insufficient_evidence,
                       timings: event.timings, error: event.error });
        } else if (event.type === "error") {
          update(id, { status: "error", error: event.message });
        }
      });
    } catch (error) {
      update(id, { status: "error", error: `Could not reach the StructRAG API (${error.message}). Is it running on port 8000?` });
    } finally {
      setBusy(false);
    }
  };

  const panelOpen = selected && selected.role === "assistant" && (selected.evidence || selected.status !== "retrieving");

  return (
    <div className={`ask ${panelOpen ? "with-panel" : ""}`}>
      <div className="chat">
        <div className="chat-scroll" ref={scroller}>
          {messages.length === 0 ? (
            <div className="empty-state">
              <h1>Ask your documents</h1>
              <p>Answers are grounded in the indexed PDFs, with every claim linked to the exact table, figure or
                paragraph it came from.</p>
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
                                  onSelect={() => setSelectedId(m.id)} onCite={(n) => cite(m, n)} />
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
