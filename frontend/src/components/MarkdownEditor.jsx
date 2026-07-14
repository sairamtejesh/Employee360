import { Bold, Heading2, Italic, Link, List, ListChecks, ListOrdered, Quote, Redo2, Undo2 } from "lucide-react";

function wrapSelection(textarea, before, after = before, fallback = "text") {
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const selected = textarea.value.slice(start, end) || fallback;
  const next = `${textarea.value.slice(0, start)}${before}${selected}${after}${textarea.value.slice(end)}`;
  return { value: next, start: start + before.length, end: start + before.length + selected.length };
}

function prefixLines(textarea, prefix, fallback = "List item") {
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const selected = textarea.value.slice(start, end) || fallback;
  const lines = selected.split("\n").map((line, index) => prefix.replace("{n}", index + 1) + line.replace(/^([-*•]|\d+[\).])\s+/, ""));
  const nextText = lines.join("\n");
  const next = `${textarea.value.slice(0, start)}${nextText}${textarea.value.slice(end)}`;
  return { value: next, start, end: start + nextText.length };
}

export default function MarkdownEditor({ value, onChange, disabled, placeholder }) {
  function apply(changeFactory) {
    const textarea = document.getElementById("task-description-editor");
    if (!textarea) return;
    const result = changeFactory(textarea);
    onChange(result.value);
    window.requestAnimationFrame(() => {
      textarea.focus();
      textarea.setSelectionRange(result.start, result.end);
    });
  }

  return (
    <div className="markdown-editor">
      <div className="markdown-toolbar" aria-label="Description formatting toolbar">
        <button type="button" disabled={disabled} onClick={() => apply((node) => wrapSelection(node, "**", "**", "bold text"))} title="Bold"><Bold size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => wrapSelection(node, "*", "*", "italic text"))} title="Italic"><Italic size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => prefixLines(node, "## ", "Heading"))} title="Heading"><Heading2 size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => prefixLines(node, "- "))} title="Bullet list"><List size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => prefixLines(node, "{n}. "))} title="Numbered list"><ListOrdered size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => prefixLines(node, "- [ ] ", "Checklist item"))} title="Checklist"><ListChecks size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => prefixLines(node, "> ", "Quoted note"))} title="Quote"><Quote size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => apply((node) => wrapSelection(node, "[", "](https://)", "link text"))} title="Link"><Link size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => document.execCommand("undo")} title="Undo"><Undo2 size={16} /></button>
        <button type="button" disabled={disabled} onClick={() => document.execCommand("redo")} title="Redo"><Redo2 size={16} /></button>
      </div>
      <textarea
        id="task-description-editor"
        className="markdown-textarea"
        disabled={disabled}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        required
      />
      <div className="markdown-help">Use Markdown: headings, bullets, numbered lists, checklists, **bold**, *italic*, links, quotes, and code blocks.</div>
    </div>
  );
}
