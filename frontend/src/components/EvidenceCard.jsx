import { useState } from "react";
import { TYPE_LABELS, fmt, urls } from "../api";
import TableView from "./TableView";

const SOURCE_LABELS = {
  dense: "semantic",
  bm25: "keyword",
  table: "table search",
  image: "figure search",
  structural: "structure",
  flat: "flat",
};

const RELATION_LABELS = {
  NEXT: "next paragraph",
  PREVIOUS: "previous paragraph",
  SAME_SECTION: "same section",
  CONTAINS: "section content",
  REFERENCES: "referenced item",
  REFERENCED_BY: "text referring to it",
  parent_of_match: "whole table/figure of a match",
};

export default function EvidenceCard({ item, active, onShowInPdf, innerRef }) {
  const [expanded, setExpanded] = useState(false);
  const { chunk } = item;
  const meta = chunk.metadata || {};
  const type = chunk.chunk_type;
  const isBlock = (item.block_members || []).length > 1;
  // In a structural block, the card shows the anchor element; the rest of the
  // block (its slide / layout region) is available below.
  const anchorText = isBlock ? item.element_content || item.content : item.content;
  return (
    <div className={`evidence-card ${active ? "active" : ""}`} ref={innerRef}>
      <div className="evidence-head">
        <div className="evidence-num">{item.number}</div>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div className="row wrap">
            <strong>{TYPE_LABELS[type] || type}</strong>
            {item.scanner_review && (
              <span className="tag warn" title="The safety scanner isn't sure about some text here. Read it before relying on it.">check this text</span>
            )}
            <span className="muted small">{chunk.filename} · page {chunk.page_number}</span>
          </div>
          {chunk.section && <div className="breadcrumb">{chunk.section}</div>}
          <div className="row wrap" style={{ marginTop: 6 }}>
            {(item.retrieval_sources || []).map((s) => (
              <span key={s} className="tag">{SOURCE_LABELS[s] || s}</span>
            ))}
            {item.relation && <span className="tag accent">via {RELATION_LABELS[item.relation] || item.relation}</span>}
            {isBlock && <span className="tag accent" title="Sent to the model together with its page region">
              structural block · {item.block_members.length} elements</span>}
            {item.rerank_score !== null && item.rerank_score !== undefined && (
              <span className="tag" title="Cross-encoder relevance score">score {fmt(item.rerank_score, 2)}</span>
            )}
          </div>
        </div>
        {chunk.document_id && (
          <button className="btn sm" onClick={() => onShowInPdf?.(item)}>Show in PDF</button>
        )}
      </div>
      <div className="evidence-body stack">
        {type === "TableItem" && meta.table ? (
          <>
            {meta.title && <div><strong>{meta.title}</strong></div>}
            <TableView table={meta.table} matchedRows={item.matched_rows} />
            {item.matched_rows?.length > 0 && <div className="caption">Highlighted rows matched the question.</div>}
          </>
        ) : type === "PictureItem" ? (
          <>
            {chunk.image_path && <img className="figure-img" src={urls.image(chunk.image_path)} alt={meta.caption || "figure"} />}
            <dl className="kv">
              <dt>Caption</dt><dd>{meta.caption || <span className="faint">none</span>}</dd>
              {meta.description && (<><dt>Description</dt><dd>{meta.description} <span className="faint small">(vision model)</span></dd></>)}
            </dl>
            {meta.ocr_text && (
              <details><summary className="small muted">Text inside the image (OCR)</summary><pre className="small">{meta.ocr_text}</pre></details>
            )}
          </>
        ) : (
          <>
            <div className={expanded ? "" : "clamp"} style={{ whiteSpace: "pre-wrap" }}>{anchorText}</div>
            {anchorText.length > 420 && (
              <button className="btn ghost sm" onClick={() => setExpanded(!expanded)}>{expanded ? "Show less" : "Show more"}</button>
            )}
          </>
        )}
        {isBlock && (
          <details>
            <summary className="small muted">Surrounding structure sent with it ({item.block_members.length - 1} more elements from the same {item.region?.includes(":p") && item.region.split(":").length === 2 ? "page" : "layout region"})</summary>
            <pre className="small" style={{ marginTop: 6 }}>{item.content}</pre>
          </details>
        )}
      </div>
    </div>
  );
}
