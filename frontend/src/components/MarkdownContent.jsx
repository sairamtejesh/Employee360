import { Fragment } from "react";

function parseInline(text) {
  const parts = [];
  const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|__[^_]+__|_[^_]+_|`[^`]+`|\[[^\]]+\]\([^)]+\))/g;
  let lastIndex = 0;
  let match;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) parts.push(text.slice(lastIndex, match.index));
    const token = match[0];

    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(<strong key={parts.length}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("__") && token.endsWith("__")) {
      parts.push(<span key={parts.length} className="underline">{token.slice(2, -2)}</span>);
    } else if ((token.startsWith("*") && token.endsWith("*")) || (token.startsWith("_") && token.endsWith("_"))) {
      parts.push(<em key={parts.length}>{token.slice(1, -1)}</em>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(<code key={parts.length}>{token.slice(1, -1)}</code>);
    } else {
      const linkMatch = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      const href = linkMatch?.[2] || "";
      const safeHref = /^(https?:\/\/|mailto:)/i.test(href) ? href : "#";
      parts.push(
        <a key={parts.length} href={safeHref} target="_blank" rel="noreferrer">
          {linkMatch?.[1] || token}
        </a>
      );
    }
    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) parts.push(text.slice(lastIndex));
  return parts.map((part, index) => typeof part === "string" ? <Fragment key={index}>{part}</Fragment> : part);
}

function flushParagraph(lines, blocks) {
  if (!lines.length) return;
  blocks.push({ type: "paragraph", text: lines.join("\n") });
  lines.length = 0;
}

function flushList(list, blocks) {
  if (!list.items.length) return;
  blocks.push({ ...list });
  list.type = "";
  list.items = [];
}

function parseBlocks(markdown = "") {
  const blocks = [];
  const paragraph = [];
  const list = { type: "", items: [] };
  const lines = String(markdown || "").replace(/\r\n/g, "\n").split("\n");
  let code = null;

  for (const line of lines) {
    if (line.trim().startsWith("```")) {
      flushParagraph(paragraph, blocks);
      flushList(list, blocks);
      if (code) {
        blocks.push({ type: "code", text: code.join("\n") });
        code = null;
      } else {
        code = [];
      }
      continue;
    }

    if (code) {
      code.push(line);
      continue;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      flushParagraph(paragraph, blocks);
      flushList(list, blocks);
      continue;
    }

    const heading = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph(paragraph, blocks);
      flushList(list, blocks);
      blocks.push({ type: "heading", level: heading[1].length, text: heading[2] });
      continue;
    }

    const quote = trimmed.match(/^>\s+(.+)$/);
    if (quote) {
      flushParagraph(paragraph, blocks);
      flushList(list, blocks);
      blocks.push({ type: "quote", text: quote[1] });
      continue;
    }

    const checklist = trimmed.match(/^[-*]\s+\[( |x|X)\]\s+(.+)$/);
    if (checklist) {
      flushParagraph(paragraph, blocks);
      if (list.type && list.type !== "check") flushList(list, blocks);
      list.type = "check";
      list.items.push({ text: checklist[2], checked: checklist[1].toLowerCase() === "x" });
      continue;
    }

    const bullet = trimmed.match(/^[-*•]\s+(.+)$/);
    if (bullet) {
      flushParagraph(paragraph, blocks);
      if (list.type && list.type !== "ul") flushList(list, blocks);
      list.type = "ul";
      list.items.push(bullet[1]);
      continue;
    }

    const ordered = trimmed.match(/^\d+[\).]\s+(.+)$/);
    if (ordered) {
      flushParagraph(paragraph, blocks);
      if (list.type && list.type !== "ol") flushList(list, blocks);
      list.type = "ol";
      list.items.push(ordered[1]);
      continue;
    }

    flushList(list, blocks);
    paragraph.push(line);
  }

  flushParagraph(paragraph, blocks);
  flushList(list, blocks);
  if (code) blocks.push({ type: "code", text: code.join("\n") });
  return blocks;
}

export default function MarkdownContent({ value, empty = "No description provided." }) {
  const blocks = parseBlocks(value);
  if (!blocks.length) return <p className="text-sm font-semibold text-slate-500">{empty}</p>;

  return (
    <div className="markdown-content">
      {blocks.map((block, index) => {
        if (block.type === "heading") {
          const Tag = block.level === 1 ? "h2" : block.level === 2 ? "h3" : "h4";
          return <Tag key={index}>{parseInline(block.text)}</Tag>;
        }
        if (block.type === "ul") return <ul key={index}>{block.items.map((item, itemIndex) => <li key={itemIndex}>{parseInline(item)}</li>)}</ul>;
        if (block.type === "ol") return <ol key={index}>{block.items.map((item, itemIndex) => <li key={itemIndex}>{parseInline(item)}</li>)}</ol>;
        if (block.type === "check") {
          return (
            <ul key={index} className="markdown-checklist">
              {block.items.map((item, itemIndex) => (
                <li key={itemIndex}><input type="checkbox" checked={item.checked} readOnly /> <span>{parseInline(item.text)}</span></li>
              ))}
            </ul>
          );
        }
        if (block.type === "quote") return <blockquote key={index}>{parseInline(block.text)}</blockquote>;
        if (block.type === "code") return <pre key={index}><code>{block.text}</code></pre>;
        return <p key={index}>{parseInline(block.text)}</p>;
      })}
    </div>
  );
}
