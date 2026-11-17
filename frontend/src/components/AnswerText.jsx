import { Fragment } from "react";

/** Renders [1] / [1][2] markers as clickable citation chips. */
function withCitations(text, onCite, keyPrefix) {
  const parts = text.split(/(\[\d+\])/g);
  return parts.map((part, i) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (match && onCite) {
      const n = Number(match[1]);
      return (
        <button key={`${keyPrefix}-${i}`} className="cite" onClick={() => onCite(n)} title={`Show evidence ${n}`}>
          {n}
        </button>
      );
    }
    return <Fragment key={`${keyPrefix}-${i}`}>{renderInline(part)}</Fragment>;
  });
}

function renderInline(text) {
  // **bold** only; everything else is plain text.
  return text.split(/(\*\*[^*]+\*\*)/g).map((piece, i) =>
    piece.startsWith("**") && piece.endsWith("**") ? <strong key={i}>{piece.slice(2, -2)}</strong> : piece,
  );
}

/** Minimal block renderer: paragraphs and bullet/numbered lists. */
export default function AnswerText({ text, onCite }) {
  const blocks = [];
  let list = null;
  text.split("\n").forEach((raw) => {
    const line = raw.trim();
    const bullet = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (bullet) {
      const ordered = /^\d/.test(line);
      if (!list || list.ordered !== ordered) {
        list = { ordered, items: [] };
        blocks.push(list);
      }
      list.items.push(bullet[1]);
    } else {
      list = null;
      if (line) blocks.push({ paragraph: line });
    }
  });
  return (
    <div className="answer-text">
      {blocks.map((block, i) => {
        if (block.paragraph !== undefined) return <p key={i}>{withCitations(block.paragraph, onCite, i)}</p>;
        const Tag = block.ordered ? "ol" : "ul";
        return (
          <Tag key={i}>
            {block.items.map((item, j) => <li key={j}>{withCitations(item, onCite, `${i}-${j}`)}</li>)}
          </Tag>
        );
      })}
    </div>
  );
}
