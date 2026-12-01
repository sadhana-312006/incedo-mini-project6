import { useCallback, useEffect, useRef, useState } from "react";
import { api, fmt, TYPE_LABELS, urls } from "../api";
import TableView from "../components/TableView";
import { CloseIcon, UploadIcon } from "../components/Icons";

const ACCEPTED = [".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".md", ".txt", ".csv"];

const OCR_MODES = ["Auto Detect", "Force OCR", "Disable OCR"];
const STAGES = ["queued", "hashing", "checking", "parsing", "structuring", "embedding", "saving", "done"];
const STAGE_LABELS = {
  queued: "Queued", hashing: "Fingerprint", checking: "Duplicate check", parsing: "Reading layout",
  structuring: "Building structure", embedding: "Embedding", saving: "Saving", done: "Done",
};

function pageList(pages, limit = 20) {
  return pages.slice(0, limit).join(", ") + (pages.length > limit ? ` and ${pages.length - limit} more` : "");
}

function MissingPages({ pages }) {
  return (
    <div className="notice error">
      {pages?.length
        ? <><strong>{pages.length === 1 ? "1 page is" : `${pages.length} pages are`} missing or incomplete:</strong> {pageList(pages)}.{" "}</>
        : <><strong>Only part of this file could be read.</strong>{" "}</>}
      Answers may miss information from {pages?.length === 1 ? "that page" : pages?.length ? "those pages" : "the rest of it"}.
      {" "}Close other programs to free memory, then reindex it.
    </div>
  );
}

function JobRow({ job }) {
  const failed = job.status === "failed";
  const incomplete = job.status === "ingested" && job.result?.failed_pages?.length > 0;
  const finished = !["queued", "running"].includes(job.status);
  const current = STAGES.indexOf(job.stage);
  const started = job.stages?.[0]?.at;
  const end = job.finished_at || Date.now() / 1000;
  const parsing = job.stages?.find((s) => s.stage === "parsing")?.info;
  return (
    <div className="card card-body stack">
      <div className="row">
        <strong>{job.filename}</strong>
        <span className="spacer" />
        {finished ? (
          <span className={`tag ${failed ? "bad" : incomplete || job.status === "duplicate" ? "warn" : "good"}`}>
            {job.status === "duplicate" ? "already in library" : incomplete ? "incomplete" : job.status}
          </span>
        ) : (
          <span className="status-line"><span className="spinner" /> {STAGE_LABELS[job.stage]}</span>
        )}
        {started && <span className="faint small">{Math.round(end - started)} s</span>}
      </div>
      {job.status !== "duplicate" && (
        <div className="stepper">
          {STAGES.slice(1).map((stage, i) => {
            const index = i + 1;
            const state = failed && index === current ? "failed" : index < current || job.status === "ingested" ? "done" : index === current ? "current" : "";
            return <span key={stage} className={`step ${state}`}>{STAGE_LABELS[stage]}</span>;
          })}
        </div>
      )}
      {parsing?.pages && !finished && (
        <div className="small muted">{parsing.pages} pages · OCR {parsing.ocr?.ocr_used ? "on" : "off"} ·
          reading layout, tables and figures (the slowest step, about 15–40 s per page on CPU)</div>
      )}
      {parsing && !parsing.pages && parsing.ocr?.format && !finished && (
        <div className="small muted">{parsing.ocr.format.toUpperCase()} file · reading its structure, tables and figures
          (the first document also loads the parsing models, which takes a few minutes)</div>
      )}
      {job.status === "queued" && <div className="small muted">Waiting: documents are processed one at a time.</div>}
      {job.error && <div className="notice error">{job.error}</div>}
      {incomplete && <MissingPages pages={job.result.failed_pages} />}
      {job.result?.element_counts && (
        <div className="small muted">
          {job.result.page_count} pages · {Object.values(job.result.element_counts).reduce((a, b) => a + b, 0)} elements ·{" "}
          {job.result.element_counts.TableItem || 0} tables · {job.result.element_counts.PictureItem || 0} figures ·{" "}
          {job.result.relationship_count} relationships
        </div>
      )}
    </div>
  );
}

function ConfirmModal({ title, body, confirmLabel, danger, onConfirm, onCancel }) {
  return (
    <div className="modal" onClick={onCancel}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        <div className="muted">{body}</div>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button className="btn" onClick={onCancel}>Cancel</button>
          <button className={`btn ${danger ? "danger" : "primary"}`} onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

function SafetyList({ title, note, items, tone }) {
  if (!items.length) return null;
  return (
    <div className="stack">
      <div className="row wrap"><span className={`tag ${tone}`}>{title}: {items.length}</span><span className="small muted">{note}</span></div>
      {items.map((p) => (
        <div key={p.chunk_id} className="card card-body stack">
          <div className="small muted">
            {TYPE_LABELS[p.type] || p.type} · page {p.page}
            {p.score !== null && ` · scanner score ${fmt(p.score, 2)}`}
            {p.part && " · a hidden caption or table row belongs to it"}
          </div>
          <div style={{ overflowWrap: "anywhere" }}>{p.text}</div>
        </div>
      ))}
    </div>
  );
}

function SafetyTab({ safety }) {
  if (!safety) return <div className="status-line"><span className="spinner" /> Checking…</div>;
  if (!safety.enabled) return <div className="notice">The safety checks are turned off, so nothing is hidden from the AI.</div>;
  return (
    <div className="stack">
      {!safety.scanned && (
        <div className="notice">There is no record of a full scan for this document. Only the attack rules apply. Reindex it to run the full scan.</div>
      )}
      {!safety.hidden.length && !safety.review.length && <div className="muted">Nothing is hidden or marked for checking.</div>}
      <SafetyList title="Hidden from the AI" tone="bad" items={safety.hidden}
                  note="Possible instructions to an AI. Any evidence that contains this text is left out of answers." />
      <SafetyList title="Check these" tone="warn" items={safety.review}
                  note="The scanner isn't sure, so this text can still be used. Read it before relying on it." />
      <div className="caption">The scanner can miss attacks and can hide harmless text, so only upload files you trust.</div>
    </div>
  );
}

function DocumentDrawer({ document, onClose, onChanged, onJob }) {
  const [outline, setOutline] = useState(null);
  const [safety, setSafety] = useState(null);
  const [tab, setTab] = useState("outline");
  const [confirm, setConfirm] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.outline(document.document_id).then(setOutline).catch((e) => setError(e.message));
    api.safety(document.document_id).then(setSafety).catch((e) => setError(e.message));
  }, [document.document_id]);

  const remove = async () => {
    setConfirm(null);
    try {
      await api.removeDocument(document.document_id);
      onChanged();
      onClose();
    } catch (e) {
      setError(e.message);
    }
  };
  const reindex = async () => {
    setConfirm(null);
    try {
      onJob(await api.reindex(document.document_id, "Auto Detect"));
      onClose();
    } catch (e) {
      setError(e.message);
    }
  };

  const counts = document.element_counts || {};
  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} />
      <div className="drawer">
        <div className="card-header">
          <div>
            <h2>{document.filename}</h2>
            <div className="small muted">{document.page_count} pages · added {new Date(document.created_at).toLocaleString()}</div>
          </div>
          <button className="btn ghost" onClick={onClose} aria-label="Close"><CloseIcon width={18} height={18} /></button>
        </div>
        <div className="drawer-body stack">
          {error && <div className="notice error">{error}</div>}
          {!document.file_exists && <div className="notice">The source file is missing on disk; it cannot be opened or reindexed.</div>}
          {document.page_check === "incomplete" && <MissingPages pages={document.failed_pages} />}
          {document.page_check === "unchecked" && (
            <div className="notice">This file was added before the app checked every page, so some pages may be missing. Reindex it to check.</div>
          )}
          <div className="row wrap">
            {document.page_check === "complete" && <span className="tag good">No missing pages found</span>}
            {Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([type, n]) => <span key={type} className="tag">{type.replace("Item", "")}: {n}</span>)}
            {document.ocr?.ocr_used && <span className="tag warn">OCR used</span>}
            {document.status === "legacy" && <span className="tag warn">legacy structure — reindex for full structure</span>}
          </div>
          <div className="row">
            <a className="btn" href={urls.pdf(document.document_id)} target="_blank" rel="noreferrer">Open file</a>
            <button className="btn" onClick={() => setConfirm("reindex")} disabled={!document.file_exists}>Reindex</button>
            <button className="btn danger" onClick={() => setConfirm("remove")}>Remove</button>
          </div>
          <div className="tabs">
            {[["outline", "Outline", outline?.headings.length], ["tables", "Tables", outline?.tables.length],
              ["figures", "Figures", outline?.figures.length],
              ["safety", "Safety", safety && safety.hidden.length + safety.review.length]].map(([key, label, n]) => (
              <button key={key} className={`tab ${tab === key ? "on" : ""}`} onClick={() => setTab(key)}>
                {label}<span className="count">{n ?? ""}</span>
              </button>
            ))}
          </div>
          {tab === "safety" ? <SafetyTab safety={safety} /> : !outline ? <div className="status-line"><span className="spinner" /> Loading structure…</div> :
            tab === "outline" ? (
              outline.headings.length ? outline.headings.map((h) => (
                <div key={h.chunk_id} className="outline-item" style={{ paddingLeft: Math.max(0, h.level - 1) * 18 }}>
                  {h.text} <span className="faint small">p.{h.page}</span>
                </div>
              )) : <div className="muted">No headings detected.</div>
            ) : tab === "tables" ? (
              outline.tables.length ? outline.tables.map((t) => (
                <div key={t.chunk_id} className="card card-body stack">
                  <div className="row"><strong>{t.title || "Untitled table"}</strong><span className="spacer" /><span className="faint small">p.{t.page} · {t.rows} rows</span></div>
                  <TableView table={t.table} maxHeight={220} />
                </div>
              )) : <div className="muted">No tables detected.</div>
            ) : (
              outline.figures.length ? (
                <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))" }}>
                  {outline.figures.map((f) => (
                    <div key={f.chunk_id} className="card card-body stack">
                      {f.image_path && <img className="figure-img" src={urls.image(f.image_path)} alt={f.caption} />}
                      <div className="small">{f.caption || <span className="faint">No caption</span>}</div>
                      <div className="faint small">p.{f.page}</div>
                    </div>
                  ))}
                </div>
              ) : <div className="muted">No figures detected.</div>
            )}
        </div>
      </div>
      {confirm === "remove" && (
        <ConfirmModal title="Remove document?" danger confirmLabel="Remove"
                      body={`${document.filename} will be removed from the database and the vector index. The source file itself is kept. This cannot be undone.`}
                      onConfirm={remove} onCancel={() => setConfirm(null)} />
      )}
      {confirm === "reindex" && (
        <ConfirmModal title="Reindex document?" confirmLabel="Reindex"
                      body={`${document.filename} will be read again, which takes several minutes. The current copy stays in use until the new one is ready, and is kept if any more pages can't be read.`}
                      onConfirm={reindex} onCancel={() => setConfirm(null)} />
      )}
    </>
  );
}

export default function LibraryPage() {
  const [documents, setDocuments] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [files, setFiles] = useState([]);
  const [ocrMode, setOcrMode] = useState("Auto Detect");
  const [drag, setDrag] = useState(false);
  const [open, setOpen] = useState(null);
  const [error, setError] = useState(null);
  const input = useRef(null);

  const refresh = useCallback(() => {
    api.documents().then((d) => setDocuments(d.documents)).catch((e) => setError(e.message));
  }, []);
  useEffect(refresh, [refresh]);

  // Ingestion runs on the server; reload running and recently finished jobs whenever
  // the page opens, so progress is not lost after visiting another page.
  useEffect(() => {
    const recent = Date.now() / 1000 - 15 * 60;
    api.jobs()
      .then((d) => setJobs(d.jobs.filter((j) => ["queued", "running"].includes(j.status) || (j.finished_at || 0) > recent)))
      .catch(() => {});
  }, []);

  const active = jobs.some((j) => ["queued", "running"].includes(j.status));
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(async () => {
      const updated = await Promise.all(jobs.map((j) => (["queued", "running"].includes(j.status) ? api.job(j.job_id).catch(() => j) : j)));
      setJobs(updated);
      if (updated.some((j, i) => j.status !== jobs[i].status && !["queued", "running"].includes(j.status))) refresh();
    }, 1200);
    return () => clearInterval(timer);
  }, [active, jobs, refresh]);

  const addFiles = (list) => setFiles([...files, ...Array.from(list).filter((f) => ACCEPTED.some((ext) => f.name.toLowerCase().endsWith(ext)))]);

  const upload = async () => {
    setError(null);
    const started = [];
    for (const file of files) {
      try {
        started.push(await api.upload(file, ocrMode));
      } catch (e) {
        setError(`${file.name}: ${e.message}`);
      }
    }
    setJobs([...started, ...jobs]);
    setFiles([]);
  };

  return (
    <div className="page stack">
      <div className="page-header">
        <div>
          <h1>Library</h1>
          <p>Upload PDF, Word, PowerPoint, Excel, CSV, HTML, Markdown or text files. Each one is read once: its layout,
            tables and figures are extracted, then indexed for search.</p>
        </div>
      </div>

      <div className="card card-body stack">
        <div className={`dropzone ${drag ? "drag" : ""}`} onClick={() => input.current?.click()}
             onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
             onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}>
          <UploadIcon width={22} height={22} />
          <div><strong>Drop documents here</strong> or click to choose files</div>
          <input ref={input} type="file" accept={ACCEPTED.join(",")} multiple hidden onChange={(e) => addFiles(e.target.files)} />
        </div>
        {files.length > 0 && (
          <div className="row wrap">{files.map((f, i) => <span key={i} className="tag">{f.name}</span>)}</div>
        )}
        <div className="row wrap">
          <span className="small muted">OCR</span>
          <div className="segmented">
            {OCR_MODES.map((mode) => <button key={mode} className={ocrMode === mode ? "on" : ""} onClick={() => setOcrMode(mode)}>{mode}</button>)}
          </div>
          <span className="faint small">
            {ocrMode === "Auto Detect" ? "OCR only for pages without a text layer" : ocrMode === "Force OCR" ? "OCR every page (scanned documents)" : "never run OCR"}
          </span>
          <span className="spacer" />
          <button className="btn primary" disabled={!files.length} onClick={upload}>Upload and ingest {files.length || ""}</button>
        </div>
        {error && <div className="notice error">{error}</div>}
      </div>

      {jobs.length > 0 && <div className="grid">{jobs.map((job) => <JobRow key={job.job_id} job={job} />)}</div>}

      <div className="card">
        <div className="card-header"><h2>Documents</h2><span className="faint small">{documents?.length ?? "…"} indexed</span></div>
        {documents === null ? (
          <div className="card-body status-line"><span className="spinner" /> Loading…</div>
        ) : documents.length === 0 ? (
          <div className="card-body muted">No documents yet. Upload a PDF, Word, PowerPoint, Excel, CSV, HTML, Markdown or text file to get started.</div>
        ) : (
          <table className="data">
            <thead>
              <tr><th>Document</th><th className="num">Pages</th><th className="num">Elements</th><th className="num">Tables</th>
                <th className="num">Figures</th><th>OCR</th><th>Added</th><th>Status</th></tr>
            </thead>
            <tbody>
              {documents.map((d) => {
                const c = d.element_counts || {};
                return (
                  <tr key={d.document_id} className="clickable" onClick={() => setOpen(d)}>
                    <td><strong>{d.filename}</strong>{!d.file_exists && <span className="tag bad" style={{ marginLeft: 6 }}>file missing</span>}</td>
                    <td className="num">{d.page_count ?? "–"}</td>
                    <td className="num">{Object.values(c).reduce((a, b) => a + b, 0)}</td>
                    <td className="num">{c.TableItem || 0}</td>
                    <td className="num">{c.PictureItem || 0}</td>
                    <td>{d.ocr?.ocr_used ? "used" : "–"}</td>
                    <td className="small muted">{d.created_at ? new Date(d.created_at).toLocaleDateString() : "–"}</td>
                    <td><span className={`tag ${d.status === "completed" && d.page_check !== "unchecked" ? "good" : "warn"}`}>
                      {d.page_check === "unchecked" ? "pages not checked" : d.status}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {open && <DocumentDrawer document={open} onClose={() => setOpen(null)} onChanged={refresh}
                               onJob={(job) => setJobs([job, ...jobs])} />}
    </div>
  );
}
