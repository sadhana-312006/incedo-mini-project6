export const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";
// Sent as X-API-Key when the backend has API_KEYS configured (frontend/.env.local: VITE_API_KEY=...).
export const API_KEY = import.meta.env.VITE_API_KEY || "";

const withKey = (headers = {}) => (API_KEY ? { ...headers, "X-API-Key": API_KEY } : headers);
// <img> and the PDF viewer cannot send headers, so file URLs carry the key as a query parameter.
const keyParam = (url) => (API_KEY ? `${url}${url.includes("?") ? "&" : "?"}api_key=${encodeURIComponent(API_KEY)}` : url);

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers: withKey(options.headers) });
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
  safety: (id) => request(`/documents/${id}/safety`),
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
  feedback: (requestId, rating, comment) => request("/feedback", json({ request_id: requestId, rating, comment })),
  metrics: (hours) => request(`/metrics/summary?hours=${hours}`),
  recentQueries: (limit = 50) => request(`/metrics/queries?limit=${limit}`),
  prompts: () => request("/prompts"),
  resolvePrompt: (query) => request("/prompts/resolve", json({ query })),
  cache: () => request("/cache"),
  clearCache: () => request("/cache", { method: "DELETE" }),
  guardrails: () => request("/guardrails"),
};

export const urls = {
  pdf: (documentId) => keyParam(`${API_BASE}/documents/${documentId}/pdf`),
  image: (path) => keyParam(`${API_BASE}/image?path=${encodeURIComponent(path)}`),
  figure: (run, file) => keyParam(`${API_BASE}/eval/runs/${encodeURIComponent(run)}/figures/${encodeURIComponent(file)}`),
};

/** POST /ask/stream and call onEvent for every NDJSON event. */
export async function askStream(body, onEvent, signal) {
  const options = json(body);
  const response = await fetch(`${API_BASE}/ask/stream`, { ...options, headers: withKey(options.headers), signal });
  if (!response.ok || !response.body) {
    let detail = `Request failed (${response.status})`;
    try {
      detail = (await response.json()).detail || detail;
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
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

/** Why a question uses its prompt (prompts.resolve in the backend). */
export const PROMPT_SOURCES = {
  "optimised-type": { label: "optimised for this question type", tone: "good",
    text: "The prompt test chose this prompt for this type of question." },
  "optimised-general": { label: "optimised for all question types", tone: "good",
    text: "The prompt test chose this prompt for general use." },
  kept: { label: "current prompt, kept after testing", tone: "",
    text: "The prompt test kept the current prompt for this type of question." },
  default: { label: "default prompt, not optimised", tone: "warn",
    text: "There is no prompt test result for this answer model yet, so the default prompt is used." },
};

export const fmt = (value, digits = 3) =>
  value === null || value === undefined || Number.isNaN(value) ? "–" : Number(value).toFixed(digits);
