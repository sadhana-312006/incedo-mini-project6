export const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (await response.json()).detail || detail;
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
  }
  return response.json();
}

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  status: () => request("/status"),
  config: () => request("/config"),
  health: () => request("/health"),
  documents: () => request("/documents"),
  document: (id) => request(`/documents/${id}`),
  outline: (id) => request(`/documents/${id}/outline`),
  removeDocument: (id) => request(`/documents/${id}`, { method: "DELETE" }),
  reindex: (id, ocrMode) => request(`/documents/${id}/reindex`, json({ ocr_mode: ocrMode })),
  upload: (file, ocrMode) => {
    const form = new FormData();
    form.append("file", file);
    form.append("ocr_mode", ocrMode);
    return request("/documents", { method: "POST", body: form });
  },
  job: (id) => request(`/jobs/${id}`),
  jobs: () => request("/jobs"),
  runs: () => request("/eval/runs"),
  run: (name) => request(`/eval/runs/${encodeURIComponent(name)}`),
  runQuestions: (name) => request(`/eval/runs/${encodeURIComponent(name)}/questions`),
  trace: (name, system, qid) =>
    request(`/eval/runs/${encodeURIComponent(name)}/trace/${encodeURIComponent(system)}/${encodeURIComponent(qid)}`),
};

export const urls = {
  pdf: (documentId) => `${API_BASE}/documents/${documentId}/pdf`,
  image: (path) => `${API_BASE}/image?path=${encodeURIComponent(path)}`,
  figure: (run, file) => `${API_BASE}/eval/runs/${encodeURIComponent(run)}/figures/${encodeURIComponent(file)}`,
};

/** POST /ask/stream and call onEvent for every NDJSON event. */
export async function askStream(body, onEvent, signal) {
  const response = await fetch(`${API_BASE}/ask/stream`, { ...json(body), signal });
  if (!response.ok || !response.body) {
    throw new Error(`Request failed (${response.status})`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline;
    while ((newline = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (line) onEvent(JSON.parse(line));
    }
  }
  if (buffer.trim()) onEvent(JSON.parse(buffer));
}

export const TYPE_LABELS = {
  TextItem: "Text",
  SectionHeaderItem: "Heading",
  ListItem: "List",
  TableItem: "Table",
  TableRowItem: "Table row",
  PictureItem: "Figure",
  CaptionItem: "Caption",
  FormulaItem: "Formula",
  CodeItem: "Code",
};

export const fmt = (value, digits = 3) =>
  value === null || value === undefined || Number.isNaN(value) ? "–" : Number(value).toFixed(digits);
