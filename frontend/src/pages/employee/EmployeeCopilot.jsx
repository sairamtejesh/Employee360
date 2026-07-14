import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CalendarDays, ChevronRight, Copy, Database, Edit3, Loader2, MessageSquarePlus, PanelLeftClose, PanelLeftOpen, Paperclip, PencilLine, RefreshCw, Search, Send, Sparkles, Square, Target, ThumbsDown, ThumbsUp, Trash2, Umbrella, UserRound, Wand2, X } from "lucide-react";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import { getAccessToken, getUser, saveUser } from "../../utils/auth.js";

const suggestedPrompts = [
  "Who am I in Employee360?",
  "What should I focus on today?",
  "Show my leave balance",
  "List upcoming holidays",
];

const emptyAssistant = "Employee Copilot is temporarily unavailable. Please try again in a moment.";

function streamUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL || "/api";
  const base = configured.replace(/\/$/, "");
  return `${base}/employee-copilot/chat`;
}

function parseSse(buffer, onEvent) {
  const events = buffer.split("\n\n");
  const rest = events.pop() || "";
  for (const item of events) {
    const event = item.match(/^event:\s*(.+)$/m)?.[1];
    const dataText = item.match(/^data:\s*(.+)$/m)?.[1];
    if (!event || !dataText) continue;
    try {
      onEvent(event, JSON.parse(dataText));
    } catch {
      // Ignore malformed partial chunks.
    }
  }
  return rest;
}

function firstName(name) {
  return String(name || "").trim().split(/\s+/)[0] || "there";
}

function assistantOwnerName(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  return parts.slice(0, 2).join(" ") || "Employee";
}

function possessive(name) {
  return `${name}${name.toLowerCase().endsWith("s") ? "'" : "'s"}`;
}

function greetingForNow(date = new Date()) {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export default function EmployeeCopilot() {
  const cachedUser = getUser();
  const [profile, setProfile] = useState(cachedUser || {});
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState({});
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [clearConfirmOpen, setClearConfirmOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const abortRef = useRef(null);
  const bottomRef = useRef(null);
  const user = { ...(cachedUser || {}), ...(profile || {}) };
  const ownerName = assistantOwnerName(user?.full_name || user?.email);
  const assistantName = `${possessive(ownerName)} Assistant`;
  const lastUserMessage = useMemo(() => [...messages].reverse().find((message) => message.role === "user")?.content || "", [messages]);

  const loadHistory = useCallback(async (params = {}) => {
    setLoadingHistory(true);
    try {
      const response = await api.get("/employee-copilot/history", { params });
      setConversations(getList(response));
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => { loadHistory(); }, [loadHistory]);
  useEffect(() => {
    let alive = true;
    api.get("/employee/profile/")
      .then((response) => {
        if (!alive) return;
        setProfile(response.data || {});
        saveUser({ ...(cachedUser || {}), ...(response.data || {}) });
      })
      .catch(() => {});
    return () => { alive = false; };
  }, []);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages, generating]);

  async function openConversation(id) {
    if (generating) return;
    const response = await api.get(`/employee-copilot/history/${id}`);
    setActiveId(response.data.id);
    setMessages(response.data.messages || []);
    setError("");
  }

  async function newChat() {
    if (generating) abortRef.current?.abort();
    setActiveId(null);
    setMessages([]);
    setInput("");
    setError("");
  }

  async function renameConversation(conversation) {
    const title = window.prompt("Rename chat", conversation.title);
    if (!title || title.trim() === conversation.title) return;
    const response = await api.patch(`/employee-copilot/history/${conversation.id}`, { title: title.trim() });
    setConversations((items) => items.map((item) => item.id === conversation.id ? response.data : item));
  }

  async function confirmDeleteConversation() {
    if (!deleteTarget) return;
    await api.delete(`/employee-copilot/history/${deleteTarget.id}`);
    setConversations((items) => items.filter((item) => item.id !== deleteTarget.id));
    if (activeId === deleteTarget.id) await newChat();
    setDeleteTarget(null);
  }

  async function clearHistory() {
    if (!conversations.length) return;
    await api.delete("/employee-copilot/history");
    setConversations([]);
    await newChat();
    setClearConfirmOpen(false);
  }

  async function sendMessage(text = input, conversationId = activeId) {
    const content = text.trim();
    if (!content || generating) return;
    setInput("");
    setError("");
    setGenerating(true);
    const localAssistantId = `assistant-${Date.now()}`;
    setMessages((items) => [
      ...items,
      { id: `user-${Date.now()}`, role: "user", content },
      { id: localAssistantId, role: "assistant", content: "" },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    let nextConversationId = conversationId;
    let assistantText = "";

    try {
      const response = await fetch(streamUrl(), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getAccessToken()}`,
        },
        body: JSON.stringify({ message: content, conversation_id: conversationId }),
        signal: controller.signal,
      });
      if (!response.ok || !response.body) throw new Error("Copilot request failed.");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        buffer = parseSse(buffer, (event, data) => {
          if (event === "conversation") {
            nextConversationId = data.id;
            setActiveId(data.id);
          }
          if (event === "chunk") {
            assistantText += data.content || "";
            setMessages((items) => items.map((message) => message.id === localAssistantId ? { ...message, content: assistantText } : message));
          }
        });
      }
      setMessages((items) => items.map((message) => message.id === localAssistantId ? { ...message, content: assistantText || emptyAssistant } : message));
      await loadHistory();
      if (nextConversationId) setActiveId(nextConversationId);
    } catch (err) {
      if (err.name !== "AbortError") {
        setError("Copilot could not respond. Please retry in a moment.");
        setMessages((items) => items.map((message) => message.id === localAssistantId ? { ...message, content: emptyAssistant } : message));
      }
    } finally {
      setGenerating(false);
      abortRef.current = null;
    }
  }

  function stopGeneration() {
    abortRef.current?.abort();
    setGenerating(false);
  }

  return (
    <div className={`relative grid h-[calc(100dvh-7.25rem)] min-h-[38rem] overflow-hidden rounded-2xl border border-line bg-[#f8fbfc] shadow-sm ${historyOpen ? "lg:grid-cols-[23rem_minmax(0,1fr)]" : "lg:grid-cols-[minmax(0,1fr)]"}`}>
      {historyOpen && (
        <HistoryPanel
          conversations={conversations}
          activeId={activeId}
          loadingHistory={loadingHistory}
          search={search}
          setSearch={setSearch}
          loadHistory={loadHistory}
          openConversation={openConversation}
          newChat={newChat}
          renameConversation={renameConversation}
          setDeleteTarget={setDeleteTarget}
          setClearConfirmOpen={setClearConfirmOpen}
        />
      )}

      <section className="grid min-h-0 min-w-0 grid-rows-[auto_minmax(0,1fr)] bg-[#f8fbfc]">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line bg-white px-4 py-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-4">
            <button
              type="button"
              className="btn-secondary !h-12 !w-12 !p-0 rounded-xl"
              onClick={() => setHistoryOpen((open) => !open)}
              title={historyOpen ? "Hide recent chats" : "Show recent chats"}
              aria-label={historyOpen ? "Hide recent chats" : "Show recent chats"}
            >
              {historyOpen ? <PanelLeftClose size={19} /> : <PanelLeftOpen size={19} />}
            </button>
            <AssistantAvatar user={user} size="lg" />
            <div className="min-w-0">
              <h1 className="truncate text-xl font-black text-ink">{assistantName}</h1>
              <p className="truncate text-sm font-semibold text-slate-500">Personal help for tasks, leave, holidays, policies, and polished work messages.</p>
            </div>
          </div>
          {generating && <button className="btn-secondary !h-12 !w-auto rounded-xl" onClick={stopGeneration}><Square size={14} /> Stop</button>}
        </header>

        <main className="min-h-0 overflow-y-auto px-4 py-5 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-7xl space-y-5">
            {!messages.length ? (
              <EmptyCopilotState user={user} assistantName={assistantName} onPrompt={sendMessage} />
            ) : (
              <section className="rounded-2xl border border-line bg-white p-4 shadow-sm">
                <div className="max-h-[calc(100dvh-28rem)] min-h-[18rem] overflow-y-auto pr-2">
                  <div className="mx-auto max-w-5xl space-y-3">
                    {messages.map((message) => (
                      <ChatBubble key={message.id} message={message} user={user} feedback={feedback[message.id]} onFeedback={(value) => setFeedback((items) => ({ ...items, [message.id]: value }))} />
                    ))}
                    {generating && <TypingIndicator />}
                    {error && <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-700">{error}</div>}
                    <div ref={bottomRef} />
                  </div>
                </div>
              </section>
            )}

            <Composer
              input={input}
              setInput={setInput}
              generating={generating}
              sendMessage={sendMessage}
              lastUserMessage={lastUserMessage}
              activeId={activeId}
            />
          </div>
        </main>
      </section>
      {deleteTarget && (
        <ConfirmDialog
          title="Delete this chat?"
          message={`"${deleteTarget.title}" will be removed from your Copilot history.`}
          confirmLabel="Delete Chat"
          danger
          onCancel={() => setDeleteTarget(null)}
          onConfirm={confirmDeleteConversation}
        />
      )}
      {clearConfirmOpen && (
        <ConfirmDialog
          title="Clear all chats?"
          message="This removes every Copilot conversation from your history."
          confirmLabel="Clear All"
          danger
          onCancel={() => setClearConfirmOpen(false)}
          onConfirm={clearHistory}
        />
      )}
    </div>
  );
}

function ConfirmDialog({ title, message, confirmLabel, danger = false, onCancel, onConfirm }) {
  return (
    <div className="absolute inset-0 z-30 grid place-items-center bg-ink/35 p-4 backdrop-blur-sm">
      <div className="w-full max-w-sm rounded-lg border border-line bg-white p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-black text-ink">{title}</h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">{message}</p>
          </div>
          <button className="rounded-md p-2 text-slate-400 hover:bg-slate-100 hover:text-ink" onClick={onCancel} aria-label="Close confirmation">
            <X size={18} />
          </button>
        </div>
        <div className="mt-5 flex gap-2">
          <button className="btn-secondary flex-1" onClick={onCancel}>Cancel</button>
          <button className={`btn-primary flex-1 ${danger ? "bg-accent hover:bg-accent/90" : ""}`} onClick={onConfirm}>
            <Trash2 size={16} /> {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

function HistoryPanel({ conversations, activeId, loadingHistory, search, setSearch, loadHistory, openConversation, newChat, renameConversation, setDeleteTarget, setClearConfirmOpen }) {
  return (
    <aside className="flex min-h-0 flex-col border-b border-line bg-slate-50 p-4 lg:border-b-0 lg:border-r">
      <div className="flex gap-2">
        <button className="btn-primary min-h-12 flex-1" onClick={newChat}><MessageSquarePlus size={17} /> New Chat</button>
        <button className="btn-secondary !h-12 !w-12 !p-0" onClick={() => setClearConfirmOpen(true)} title="Clear history" disabled={!conversations.length} aria-label="Clear history"><Trash2 size={18} /></button>
      </div>
      <label className="mt-4 flex min-h-12 items-center gap-2 rounded-lg border border-line bg-white px-3 py-2 text-sm shadow-sm">
        <Search size={17} className="text-slate-400" />
        <input className="min-w-0 flex-1 bg-transparent outline-none" placeholder="Search chats" value={search} onChange={(event) => { setSearch(event.target.value); loadHistory({ search: event.target.value }); }} />
      </label>
      <div className="mt-4 min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
        {loadingHistory ? <div className="h-20 animate-pulse rounded-md bg-white" /> : conversations.map((conversation) => (
          <div key={conversation.id} className={`group flex w-full items-start gap-2 rounded-lg border bg-white p-2 text-left transition ${activeId === conversation.id ? "border-brand shadow-sm ring-2 ring-brand/10" : "border-line hover:border-brand/40 hover:shadow-sm"}`}>
            <button className="min-w-0 flex-1 rounded-md px-2 py-1.5 text-left" onClick={() => openConversation(conversation.id)}>
              <div className="line-clamp-1 text-sm font-black text-ink">{conversation.title}</div>
              <div className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">{conversation.last_message || "No messages yet"}</div>
            </button>
            <div className="flex shrink-0 gap-1 pt-0.5">
              <button type="button" className="grid h-9 w-9 place-items-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-ink" onClick={() => renameConversation(conversation)} title="Rename chat" aria-label="Rename chat"><Edit3 size={16} /></button>
              <button type="button" className="grid h-9 w-9 place-items-center rounded-md text-slate-500 transition hover:bg-red-50 hover:text-accent" onClick={() => setDeleteTarget(conversation)} title="Delete chat" aria-label="Delete chat"><Trash2 size={16} /></button>
            </div>
          </div>
        ))}
      </div>
    </aside>
  );
}

function AssistantAvatar({ user, size = "sm" }) {
  const classes = size === "xl" ? "h-20 w-20 rounded-2xl" : size === "lg" ? "h-11 w-11 rounded-md" : "h-8 w-8 rounded-full";
  const iconSize = size === "xl" ? 34 : size === "lg" ? 21 : 16;
  const label = user?.full_name || user?.email || "Assistant";
  return (
    <div className={`grid shrink-0 place-items-center overflow-hidden bg-emerald-50 text-brand ring-1 ring-emerald-100 ${classes}`}>
      {user?.profile_picture_url ? (
        <img className="h-full w-full object-cover" src={user.profile_picture_url} alt={`${label} assistant`} />
      ) : (
        <UserRound size={iconSize} />
      )}
    </div>
  );
}

function EmptyCopilotState({ user, assistantName, onPrompt }) {
  const name = firstName(user?.full_name || user?.email);
  return (
    <div className="space-y-5">
      <section className="relative overflow-hidden rounded-2xl border border-line bg-white p-7 shadow-sm sm:p-10">
        <img className="absolute inset-0 h-full w-full object-cover opacity-95" src="/copilot/assistant-desk-hero.png" alt="Clean workspace with laptop and coffee" />
        <div className="absolute inset-0 bg-gradient-to-r from-white via-white/90 to-white/20" />
        <div className="relative max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs font-black uppercase text-brand">
            <Sparkles size={16} /> {greetingForNow()}, {name}
          </div>
          <h2 className="mt-5 text-3xl font-black leading-tight text-ink sm:text-4xl">How can I help you today?</h2>
          <p className="mt-4 max-w-xl text-sm font-semibold leading-7 text-slate-600">
            I can help you plan the day, understand leave balance and holidays, summarize tasks, check policies, and draft friendly work messages from your Employee360 context.
          </p>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        {[
          [Database, "Read my data", "Tasks, attendance, leave, assets and more", "from-blue-50 to-white", "text-blue-600"],
          [Target, "Think with me", "Priorities, blockers, next steps", "from-violet-50 to-white", "text-violet-600"],
          [PencilLine, "Write for me", "EOD, replies, summaries", "from-emerald-50 to-white", "text-brand"],
        ].map(([Icon, title, body, tone, iconTone]) => (
          <button key={title} className={`flex min-h-24 items-center gap-4 rounded-2xl border border-line bg-gradient-to-br ${tone} p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-brand/30 hover:shadow-md`}>
            <span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-white/80 ${iconTone}`}><Icon size={27} /></span>
            <span className="min-w-0 flex-1">
              <span className="block text-base font-black text-ink">{title}</span>
              <span className="mt-1 block text-sm font-semibold leading-5 text-slate-500">{body}</span>
            </span>
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white text-ink shadow-sm"><ChevronRight size={18} /></span>
          </button>
        ))}
      </div>

      <section>
        <h3 className="mb-3 text-base font-black text-ink">Try asking something</h3>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {suggestedPrompts.map((prompt, index) => {
            const icons = [UserRound, Target, CalendarDays, Umbrella];
            const Icon = icons[index] || Wand2;
            return (
              <button key={prompt} className="flex min-h-12 items-center justify-center gap-3 rounded-xl border border-dashed border-emerald-300 bg-white px-4 text-sm font-bold text-slate-700 transition hover:border-brand hover:text-brand hover:shadow-sm" onClick={() => onPrompt(prompt)}>
                <Icon size={19} className="text-brand" />
                <span className="line-clamp-1">{prompt}</span>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Composer({ input, setInput, generating, sendMessage, lastUserMessage, activeId }) {
  return (
    <footer className="rounded-2xl border border-line bg-white p-4 shadow-sm">
      <textarea
        className="max-h-32 min-h-14 w-full resize-none rounded-md border-0 bg-transparent text-sm leading-6 outline-none"
        placeholder="Ask like a teammate: plan my day, summarize tasks, draft an update, explain my leave, check policies..."
        value={input}
        disabled={generating}
        onChange={(event) => setInput(event.target.value.slice(0, 4000))}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            sendMessage();
          }
        }}
      />
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
        <div className="flex min-w-0 items-center gap-3">
          <button type="button" className="grid h-11 w-11 place-items-center rounded-xl border border-line text-slate-600 transition hover:border-brand/40 hover:text-brand" title="Attachments coming soon"><Paperclip size={19} /></button>
          <button type="button" className="hidden min-h-11 items-center gap-2 rounded-xl border border-line px-4 text-sm font-bold text-slate-600 transition hover:border-brand/40 hover:text-brand sm:inline-flex">
            <UserRound size={16} /> Add context
          </button>
        </div>
        <div className="ml-auto flex items-center gap-3">
          <span className="text-sm font-semibold text-slate-400">{input.length} / 4000</span>
          {lastUserMessage && <button className="btn-secondary !h-11 !w-auto rounded-xl" onClick={() => sendMessage(lastUserMessage, activeId)} disabled={generating}><RefreshCw size={15} /> Regenerate</button>}
          <button className="btn-primary !h-11 !w-auto rounded-xl px-5" onClick={() => sendMessage()} disabled={generating || !input.trim()}>{generating ? <Loader2 className="animate-spin" size={17} /> : <Send size={18} />} Send</button>
        </div>
      </div>
    </footer>
  );
}

function ChatBubble({ message, user, feedback, onFeedback }) {
  const mine = message.role === "user";
  return (
    <div className={`flex gap-2 ${mine ? "justify-end" : "justify-start"}`}>
      {!mine && <div className="mt-1 hidden sm:block"><AssistantAvatar user={user} /></div>}
      <div className={`max-w-[min(48rem,90%)] rounded-xl px-4 py-3 shadow-sm ${mine ? "bg-brand text-white" : "border border-line bg-white text-ink"}`}>
        <MarkdownRenderer content={message.content || ""} mine={mine} />
        {!mine && message.content && (
          <div className="mt-3 flex gap-1 border-t border-line pt-2 text-slate-400">
            <button className="rounded p-1 hover:bg-slate-100 hover:text-ink" onClick={() => navigator.clipboard?.writeText(message.content)} title="Copy"><Copy size={14} /></button>
            <button className={`rounded p-1 hover:bg-slate-100 ${feedback === "up" ? "text-brand" : "hover:text-ink"}`} onClick={() => onFeedback("up")} title="Helpful"><ThumbsUp size={14} /></button>
            <button className={`rounded p-1 hover:bg-slate-100 ${feedback === "down" ? "text-accent" : "hover:text-ink"}`} onClick={() => onFeedback("down")} title="Not helpful"><ThumbsDown size={14} /></button>
          </div>
        )}
      </div>
    </div>
  );
}

function TypingIndicator() {
  return <div className="inline-flex items-center gap-2 rounded-full border border-line bg-white px-3 py-2 text-xs font-bold text-slate-500 shadow-sm"><Loader2 className="animate-spin" size={14} /> Copilot is thinking...</div>;
}

function MarkdownRenderer({ content, mine }) {
  const blocks = content.split(/\n{2,}/);
  return (
    <div className={`space-y-2 text-sm leading-6 ${mine ? "text-white" : "text-slate-700"}`}>
      {blocks.map((block, index) => {
        if (block.startsWith("```")) return <pre key={index} className="overflow-x-auto rounded-md bg-ink p-3 text-xs text-white"><code>{block.replace(/```/g, "").trim()}</code></pre>;
        if (/^\s*[-*]\s+/m.test(block)) return <ul key={index} className="list-disc space-y-1 pl-5">{block.split("\n").map((line, item) => <li key={item}>{inline(line.replace(/^\s*[-*]\s+/, ""))}</li>)}</ul>;
        if (/^\s*\d+\.\s+/m.test(block)) return <ol key={index} className="list-decimal space-y-1 pl-5">{block.split("\n").map((line, item) => <li key={item}>{inline(line.replace(/^\s*\d+\.\s+/, ""))}</li>)}</ol>;
        if (block.startsWith(">")) return <blockquote key={index} className="border-l-4 border-brand/40 pl-3 italic">{inline(block.replace(/^>\s?/, ""))}</blockquote>;
        if (block.startsWith("### ")) return <h3 key={index} className={`text-base font-black ${mine ? "text-white" : "text-ink"}`}>{inline(block.slice(4))}</h3>;
        if (block.startsWith("## ")) return <h2 key={index} className={`text-lg font-black ${mine ? "text-white" : "text-ink"}`}>{inline(block.slice(3))}</h2>;
        if (block.startsWith("# ")) return <h1 key={index} className={`text-xl font-black ${mine ? "text-white" : "text-ink"}`}>{inline(block.slice(2))}</h1>;
        return <p key={index} className="whitespace-pre-line">{inline(block)}</p>;
      })}
    </div>
  );
}

function inline(text) {
  const parts = String(text).split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) return <code key={index} className="rounded bg-slate-900/10 px-1 py-0.5 text-[0.9em]">{part.slice(1, -1)}</code>;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("*") && part.endsWith("*")) return <em key={index}>{part.slice(1, -1)}</em>;
    return part;
  });
}
