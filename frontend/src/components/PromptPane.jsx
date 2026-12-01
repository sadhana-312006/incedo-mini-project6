import { fmt, PROMPT_SOURCES } from "../api";

const KINDS = {
  rules: "Prompt rules",
  type: "Added for this question type",
  security: "Security rule",
  evidence: "Evidence from your documents",
  question: "Your question",
  images: "Notes about attached images",
};

const ROLES = { system: "System message: how the AI must behave", user: "User message: evidence, question and task" };

/** The exact text sent to the answer model, with its parts labelled by colour. */
export default function PromptPane({ prompt, running }) {
  if (!prompt) {
    return <div className="muted">{running
      ? "The prompt appears here when the app starts writing the answer."
      : "The prompt sent to the AI isn't available for this question."}</div>;
  }
  if (!prompt.sent) {
    return <div className="notice info">{prompt.reason === "no_evidence"
      ? "Nothing was sent to the AI, because no relevant evidence was found. The app wrote this reply itself."
      : "This answer was saved before the app kept prompts, so its prompt isn't available."}</div>;
  }
  const source = PROMPT_SOURCES[prompt.source] || { label: prompt.source, tone: "", text: "" };
  const used = new Set(prompt.messages.flatMap((m) => m.segments.map((s) => s.kind)));
  return (
    <div className="stack">
      <div className="row wrap">
        <span className="tag">prompt <b className="mono">{prompt.prompt_id}</b></span>
        <span className="tag">{prompt.question_type} question</span>
        <span className={`tag ${source.tone}`}>{source.label}</span>
      </div>
      <div className="small muted">{source.text} {prompt.description}</div>
      {prompt.from_cache && (
        <div className="notice info">
          This answer came from the cache, so nothing was sent to the AI this time. This is the prompt that produced it,
          and it may contain an earlier, very similar question.
          {prompt.redacted && " Personal data in that question has been hidden."}
        </div>
      )}
      <dl className="kv">
        <dt>{prompt.from_cache ? "Was sent to" : "Sent to"}</dt>
        <dd><span className="mono">{prompt.model}</span> ({prompt.hosted ? "online service" : "on this computer"})</dd>
        <dt>Size</dt><dd>about {fmt(prompt.approx_tokens, 0)} tokens of text
          {prompt.images.length > 0 && <>, plus {prompt.images.length} figure image{prompt.images.length > 1 ? "s" : ""}</>}</dd>
        <dt>Settings</dt><dd className="mono">{Object.entries(prompt.settings).map(([k, v]) => `${k}=${v}`).join(", ")}</dd>
      </dl>
      <div className="row wrap prompt-legend">
        {Object.entries(KINDS).filter(([kind]) => used.has(kind)).map(([kind, label]) => (
          <span key={kind}><i className={`seg-${kind}`} />{label}</span>
        ))}
      </div>
      {prompt.messages.map((message, i) => (
        <div key={i}>
          <div className="caption">{ROLES[message.role] || message.role}</div>
          <pre className="sent-prompt">{message.segments.map((s, j) => (
            <span key={j} className={`seg-${s.kind}`} title={KINDS[s.kind]}>{s.text}</span>
          ))}</pre>
        </div>
      ))}
    </div>
  );
}
