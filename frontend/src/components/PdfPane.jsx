import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";
import { urls } from "../api";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

/** PDF page viewer that outlines the cited element's bounding box.
 * target: { documentId, filename, page, bbox? } where bbox uses PDF points
 * with a top-left origin plus page_width/page_height. */
export default function PdfPane({ target }) {
  const container = useRef(null);
  const [width, setWidth] = useState(520);
  const [page, setPage] = useState(target?.page || 1);
  const [pages, setPages] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setPage(target?.page || 1);
    setError(null);
  }, [target]);

  useEffect(() => {
    if (!container.current) return undefined;
    // Small or sub-pixel width changes are ignored, so a scrollbar appearing or disappearing
    // cannot start a resize -> re-render -> resize loop (the page flickering blank).
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.max(280, Math.floor(entry.contentRect.width - 32));
      setWidth((prev) => (Math.abs(prev - next) > 8 ? next : prev));
    });
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);

  if (!target) return <div className="panel-body muted">Choose a source or evidence item to open its page.</div>;
  if (target.format && target.format !== "pdf") {
    return (
      <div className="panel-body stack">
        <div className="notice info">
          {target.filename} is a {target.format.toUpperCase()} file. Page preview with highlighting is available for
          PDFs only; the evidence tab shows the exact cited content.
        </div>
        <a className="btn" style={{ alignSelf: "flex-start" }} href={urls.pdf(target.documentId)} target="_blank" rel="noreferrer">
          Download {target.filename}
        </a>
      </div>
    );
  }

  const bbox = target.bbox && page === target.page ? target.bbox : null;
  const scale = bbox ? width / bbox.page_width : 1;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="pdf-toolbar">
        <strong className="small">{target.filename}</strong>
        <span className="spacer" />
        <button className="btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹</button>
        <span className="small">Page {page}{pages ? ` of ${pages}` : ""}</span>
        <button className="btn sm" disabled={pages && page >= pages} onClick={() => setPage(page + 1)}>›</button>
        {page !== target.page && <button className="btn sm" onClick={() => setPage(target.page)}>Back to cited page</button>}
      </div>
      <div ref={container} style={{ flex: 1, overflow: "auto", scrollbarGutter: "stable", textAlign: "center", background: "var(--surface-2)" }}>
        {error ? (
          <div className="notice error" style={{ margin: 16 }}>Could not load the PDF: {error}</div>
        ) : (
          <Document
            file={urls.pdf(target.documentId)}
            onLoadSuccess={({ numPages }) => setPages(numPages)}
            onLoadError={(e) => setError(e.message)}
            loading={<div className="status-line" style={{ padding: 24, justifyContent: "center" }}><span className="spinner" /> Loading PDF…</div>}
          >
            <div className="pdf-stage">
              <Page pageNumber={page} width={width} renderTextLayer renderAnnotationLayer={false} />
              {bbox && (
                <div
                  className="pdf-highlight"
                  style={{
                    left: bbox.l * scale - 3,
                    top: bbox.t * scale - 3,
                    width: (bbox.r - bbox.l) * scale + 6,
                    height: (bbox.b - bbox.t) * scale + 6,
                  }}
                />
              )}
            </div>
          </Document>
        )}
      </div>
    </div>
  );
}
