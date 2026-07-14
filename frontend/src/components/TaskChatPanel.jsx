import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Check, CheckCheck, Download, FileText, Loader2, MessageSquareText, MoreVertical, Paperclip, Play, Send, Smile, Trash2, UserRound, X } from "lucide-react";
import api from "../api/client.js";
import { getList, getPageInfo } from "../api/response.js";
import { useSweetAlert } from "./SweetAlertProvider.jsx";
import { getUser } from "../utils/auth.js";
import { mergeTaskMessages, shouldSendComposerKey } from "./taskChatState.js";

const INITIAL_PAGE_SIZE = 20;
const MAX_RENDERED_MESSAGES = 500;
const TASK_CHAT_HEARTBEAT_MS = 30000;
const MESSAGE_SYNC_MS = 30000;
const QUICK_EMOJIS = ["OK", "Done", "Thanks", "Need info", "Reviewing", "Blocked"];

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function dateLabel(value) {
  const date = new Date(value);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (sameDay(date, today)) return "Today";
  if (sameDay(date, yesterday)) return "Yesterday";
  return date.toLocaleDateString([], { day: "2-digit", month: "short", year: "numeric" });
}

function timeLabel(value) {
  if (!value) return "";
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function statusLabel(message, mine) {
  if (!mine) return "";
  if (message.optimistic) return "Sending";
  if (message.status === "SEEN" || message.is_read) return "Read";
  if (message.status === "DELIVERED") return "Delivered";
  return "Sent";
}

function StatusIcon({ message, mine }) {
  if (!mine) return null;
  if (message.optimistic) return <Loader2 size={13} className="animate-spin" />;
  if (message.status === "SEEN" || message.is_read) return <CheckCheck size={14} className="text-sky-500" />;
  if (message.status === "DELIVERED") return <CheckCheck size={14} />;
  return <Check size={14} />;
}

function fileSizeLabel(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function attachmentKind(contentType = "") {
  if (contentType.startsWith("image/")) return "image";
  if (contentType.startsWith("video/")) return "video";
  if (contentType.startsWith("audio/")) return "audio";
  if (contentType.includes("pdf")) return "pdf";
  return "file";
}

function AttachmentPreview({ message }) {
  if (!message.attachment_url) return null;
  const name = message.attachment_name || "Attachment";
  const kind = attachmentKind(message.attachment_content_type || "");
  return (
    <div className={`chat-file chat-file-${kind}`}>
      {kind === "image" && <img src={message.attachment_url} alt={name} loading="lazy" />}
      {kind === "video" && <video src={message.attachment_url} controls preload="metadata" />}
      {kind === "audio" && <audio src={message.attachment_url} controls />}
      {kind !== "image" && kind !== "video" && kind !== "audio" && (
        <div className="chat-file-icon">{kind === "pdf" ? <FileText size={22} /> : <Paperclip size={22} />}</div>
      )}
      <div className="chat-file-meta">
        <div className="min-w-0">
          <div className="truncate font-black text-ink">{name}</div>
          <div className="text-xs font-bold text-slate-500">
            {message.attachment_content_type || "File"} {message.attachment_size ? `- ${fileSizeLabel(message.attachment_size)}` : ""}
          </div>
        </div>
        <a href={message.attachment_url} target="_blank" rel="noreferrer" download={name} className="chat-file-download" title="Download attachment">
          {kind === "video" ? <Play size={16} /> : <Download size={16} />}
        </a>
      </div>
    </div>
  );
}

function AttachmentDraftPreview({ file, url, onRemove }) {
  if (!file) return null;
  const kind = attachmentKind(file.type || "");
  return (
    <div className="chat-compose-preview">
      <div className="chat-compose-media">
        {kind === "image" && url && <img src={url} alt={file.name} />}
        {kind === "video" && url && <video src={url} controls preload="metadata" />}
        {kind !== "image" && kind !== "video" && (
          <div className="chat-file-icon">{kind === "pdf" ? <FileText size={24} /> : <Paperclip size={24} />}</div>
        )}
      </div>
      <div className="chat-compose-meta">
        <div className="min-w-0">
          <div className="truncate font-black text-ink">{file.name}</div>
          <div className="text-xs font-bold text-slate-500">{file.type || "File"} {file.size ? `- ${fileSizeLabel(file.size)}` : ""}</div>
        </div>
        <button type="button" onClick={onRemove} title="Remove attachment"><X size={16} /></button>
      </div>
    </div>
  );
}

function messageKey(message) {
  return message.id || message.client_message_id || `${message.created_at}-${message.comment}`;
}

function ChatAvatar({ name, imageUrl, mine = false }) {
  const initial = String(name || "P").trim().charAt(0).toUpperCase() || "P";
  return (
    <div className={`chat-mini-avatar ${mine ? "chat-mini-avatar-mine" : ""}`}>
      {imageUrl ? (
        <img src={imageUrl} alt={name || "Participant"} loading="lazy" />
      ) : (
        initial
      )}
    </div>
  );
}

export default function TaskChatPanel({
  task,
  endpoint,
  mineRole,
  peerName,
  peerStatus = "Offline",
  placeholder = "Type a message",
  submitLabel = "Send",
  typingUsers = [],
  onTyping,
  onPosted,
  disabled = false,
}) {
  const alert = useSweetAlert();
  const user = getUser();
  const scrollRef = useRef(null);
  const shouldAutoScrollRef = useRef(true);
  const fileRef = useRef(null);
  const composerRef = useRef(null);
  const [messages, setMessages] = useState([]);
  const [page, setPage] = useState({ next: null, hasNext: false });
  const [loading, setLoading] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [text, setText] = useState("");
  const [emojiOpen, setEmojiOpen] = useState(false);
  const [attachment, setAttachment] = useState(null);
  const [attachmentPreviewUrl, setAttachmentPreviewUrl] = useState("");
  const [posting, setPosting] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [openMenuId, setOpenMenuId] = useState(null);
  const [error, setError] = useState("");
  const [preserveScroll, setPreserveScroll] = useState(null);

  const isMine = useCallback(
    (message) => Boolean(message?.commented_by && user?.id) && String(message.commented_by) === String(user.id),
    [user?.id],
  );
  const renderedMessages = useMemo(() => {
    if (messages.length <= MAX_RENDERED_MESSAGES) return messages;
    return messages.slice(messages.length - MAX_RENDERED_MESSAGES);
  }, [messages]);
  const hiddenCount = Math.max(0, messages.length - renderedMessages.length);

  const loadMessages = useCallback(async (url = endpoint, appendOlder = false) => {
    if (!task?.id || !url) return;
    if (appendOlder) {
      setLoadingOlder(true);
      const node = scrollRef.current;
      setPreserveScroll(node ? { height: node.scrollHeight, top: node.scrollTop } : null);
    } else {
      setLoading(true);
      setMessages([]);
    }
    setError("");
    try {
      const res = await api.get(url, appendOlder ? {} : { params: { page_size: INITIAL_PAGE_SIZE } });
      const nextMessages = getList(res).slice().reverse();
      setMessages((current) => appendOlder ? mergeTaskMessages(nextMessages, current) : nextMessages);
      setPage(getPageInfo(res));
    } catch (err) {
      setError(err.message || "Could not load conversation.");
    } finally {
      setLoading(false);
      setLoadingOlder(false);
    }
  }, [endpoint, task?.id]);

  useEffect(() => {
    loadMessages();
  }, [loadMessages]);

  useEffect(() => {
    if (!attachment) {
      setAttachmentPreviewUrl("");
      return undefined;
    }
    const kind = attachmentKind(attachment.type || "");
    if (kind !== "image" && kind !== "video") {
      setAttachmentPreviewUrl("");
      return undefined;
    }
    const url = URL.createObjectURL(attachment);
    setAttachmentPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [attachment]);

  useEffect(() => {
    const handleTaskEvent = (event) => {
      const payload = event.detail || {};
      if (payload.action === "message_status" && String(payload.task_id) === String(task?.id)) {
        const changedIds = new Set((payload.comment_ids || []).map(String));
        setMessages((current) => current.map((message) => changedIds.has(String(message.id)) ? {
          ...message,
          status: payload.status || message.status,
          is_read: payload.status === "SEEN" ? true : message.is_read,
          seen_at: payload.seen_at || message.seen_at,
        } : message));
        return;
      }
      if (payload.action === "comment_deleted" && String(payload.task_id) === String(task?.id)) {
        setMessages((current) => current.filter((message) => String(message.id) !== String(payload.comment_id)));
        setOpenMenuId(null);
        return;
      }
      const incoming = payload.comment;
      if (!incoming || String(payload.task_id) !== String(task?.id)) return;
      const node = scrollRef.current;
      shouldAutoScrollRef.current = !node || node.scrollHeight - node.scrollTop - node.clientHeight < 160;
      setMessages((current) => mergeTaskMessages(current, [incoming]));
      if (incoming.commented_by !== user?.id) {
        window.employee360SendRealtime?.("comment.seen", { task_id: task.id });
      }
    };
    window.addEventListener("employee360:task.update", handleTaskEvent);
    return () => window.removeEventListener("employee360:task.update", handleTaskEvent);
  }, [task?.id, user?.id]);

  useEffect(() => {
    if (!task?.id) return undefined;
    const taskId = task.id;
    const announceOpen = () => {
      if (document.visibilityState === "visible") {
        window.employee360SendRealtime?.("task.conversation.open", { task_id: taskId });
      }
    };
    const handleVisibility = () => {
      window.employee360SendRealtime?.(
        document.visibilityState === "visible" ? "task.conversation.open" : "task.conversation.close",
        { task_id: taskId },
      );
      if (document.visibilityState === "visible") loadMessages(endpoint, false);
    };
    announceOpen();
    const heartbeat = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        window.employee360SendRealtime?.("task.conversation.heartbeat", { task_id: taskId });
      }
    }, TASK_CHAT_HEARTBEAT_MS);
    window.addEventListener("employee360:connection.ready", announceOpen);
    document.addEventListener("visibilitychange", handleVisibility);
    return () => {
      window.clearInterval(heartbeat);
      window.removeEventListener("employee360:connection.ready", announceOpen);
      document.removeEventListener("visibilitychange", handleVisibility);
      window.employee360SendRealtime?.("task.conversation.close", { task_id: taskId });
    };
  }, [endpoint, loadMessages, task?.id]);

  useEffect(() => {
    if (!task?.id) return undefined;
    const sync = async () => {
      if (window.employee360RealtimeStatus === "connected" || document.visibilityState !== "visible") return;
      try {
        const res = await api.get(endpoint, { params: { page_size: INITIAL_PAGE_SIZE } });
        const latest = getList(res).slice().reverse();
        setMessages((current) => mergeTaskMessages(current, latest));
        window.employee360SendRealtime?.("comment.seen", { task_id: task.id });
      } catch {
        // The normal error banner remains controlled by explicit loads and sends.
      }
    };
    const timer = window.setInterval(sync, MESSAGE_SYNC_MS);
    return () => window.clearInterval(timer);
  }, [endpoint, task?.id]);

  useLayoutEffect(() => {
    const node = scrollRef.current;
    if (!node) return;
    if (preserveScroll) {
      node.scrollTop = node.scrollHeight - preserveScroll.height + preserveScroll.top;
      setPreserveScroll(null);
      return;
    }
    if (shouldAutoScrollRef.current) node.scrollTo({ top: node.scrollHeight, behavior: loading ? "auto" : "smooth" });
  }, [messages.length, loading, preserveScroll]);

  useLayoutEffect(() => {
    const node = composerRef.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(Math.max(node.scrollHeight, 44), 144)}px`;
  }, [text]);

  async function submit(e) {
    e.preventDefault();
    const body = text.trim();
    if ((!body && !attachment) || posting || disabled) return;
    setPosting(true);
    setError("");
    const attachmentSnapshot = attachment;
    const clientMessageId = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const optimistic = {
      client_message_id: clientMessageId,
      comment: body,
      attachment_url: attachmentPreviewUrl,
      attachment_name: attachmentSnapshot?.name || "",
      attachment_content_type: attachmentSnapshot?.type || "",
      attachment_size: attachmentSnapshot?.size || 0,
      commented_by: user?.id,
      commented_by_name: user?.full_name || "You",
      commented_by_role: mineRole,
      commented_by_profile_picture_url: user?.profile_picture_url || "",
      created_at: new Date().toISOString(),
      optimistic: true,
      status: "SENT",
    };
    shouldAutoScrollRef.current = true;
    setMessages((current) => mergeTaskMessages(current, [optimistic]));
    setText("");
    setAttachment(null);
    if (fileRef.current) fileRef.current.value = "";
    try {
      const formData = new FormData();
      formData.append("comment", body);
      formData.append("client_message_id", clientMessageId);
      if (attachmentSnapshot) formData.append("attachment", attachmentSnapshot);
      const res = await api.post(endpoint, formData);
      setMessages((current) => mergeTaskMessages(current, [res.data]));
      onPosted?.(res.data);
    } catch (err) {
      setMessages((current) => current.filter((message) => message.client_message_id !== clientMessageId));
      setText(body);
      setAttachment(attachmentSnapshot);
      setError(err.message || "Message was not sent.");
    } finally {
      setPosting(false);
    }
  }

  function handleComposerKeyDown(event) {
    if (!shouldSendComposerKey({ key: event.key, shiftKey: event.shiftKey, isComposing: event.nativeEvent?.isComposing })) return;
    event.preventDefault();
    if (!posting && !disabled && (text.trim() || attachment)) {
      event.currentTarget.form?.requestSubmit();
    }
  }

  function clearAttachment() {
    setAttachment(null);
    if (fileRef.current) fileRef.current.value = "";
  }

  function handleScroll() {
    const node = scrollRef.current;
    if (!node || node.scrollTop > 64 || loadingOlder || !page.next) return;
    loadMessages(page.next, true);
  }

  async function deleteMessage(message, scope = "everyone") {
    if (!message?.id || deletingId || message.optimistic) return;
    const forMe = scope === "me";
    const confirmed = await alert.confirm(
      forMe ? "Delete for me?" : "Delete for everyone?",
      forMe ? "This message will disappear only from your task conversation." : "This message and its attachment will be removed for every task participant.",
      forMe ? "Delete for me" : "Delete for everyone",
    );
    if (!confirmed) return;
    setDeletingId(message.id);
    setError("");
    try {
      await api.delete(`${endpoint}${message.id}/`, { params: { scope } });
      setMessages((current) => current.filter((item) => item.id !== message.id));
      setOpenMenuId(null);
    } catch (err) {
      setError(err.message || "Message was not deleted.");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="chat-shell">
      <header className="chat-header">
        <div className="chat-avatar"><UserRound size={18} /></div>
        <div className="min-w-0">
          <div className="truncate font-black text-ink">Activity / Conversation</div>
          <div className={`text-xs font-semibold ${peerStatus === "Online" ? "text-emerald-600" : "text-slate-500"}`}>
            {typingUsers.length ? `${typingUsers.join(", ")} typing...` : `${peerName || "Participant"} is ${peerStatus.toLowerCase()}`}
          </div>
        </div>
        <MessageSquareText size={18} className="ml-auto text-brand" />
      </header>

      <div ref={scrollRef} className="chat-messages" onScroll={handleScroll}>
        {loading ? (
          <ChatSkeleton />
        ) : (
          <>
            {page.next && (
              <button type="button" className="chat-load-older" disabled={loadingOlder} onClick={() => loadMessages(page.next, true)}>
                {loadingOlder ? "Loading..." : "Load older messages"}
              </button>
            )}
            {hiddenCount > 0 && <div className="chat-window-note">Showing latest {renderedMessages.length} of {messages.length} loaded messages</div>}
            {!messages.length && <div className="chat-empty">No conversations yet. Start a discussion about this task.</div>}
            {renderedMessages.map((message, index) => {
              const mine = isMine(message);
              const previous = renderedMessages[index - 1];
              const showDate = !previous || dateLabel(previous.created_at) !== dateLabel(message.created_at);
              const senderName = message.commented_by_name || (mine ? "You" : peerName) || "Participant";
              const senderPhoto = message.commented_by_profile_picture_url || "";
              return (
                <div key={messageKey(message)} className="chat-message-block">
                  {showDate && <div className="chat-date">{dateLabel(message.created_at)}</div>}
                  <div className={`chat-row ${mine ? "chat-row-mine" : "chat-row-peer"}`}>
                    {!mine && <ChatAvatar name={senderName} imageUrl={senderPhoto} />}
                    <article className={`chat-bubble ${mine ? "chat-bubble-mine" : "chat-bubble-peer"}`}>
                      <header className="chat-message-meta">
                        <div>
                          <span className="font-black text-ink">{mine ? "You" : senderName}</span>
                          <span className="ml-2 text-xs font-bold text-slate-400">{timeLabel(message.created_at)}</span>
                        </div>
                        <div className="chat-message-actions">
                          {mine && <span className="inline-flex items-center gap-1" title={statusLabel(message, mine)}><StatusIcon message={message} mine={mine} /> {statusLabel(message, mine)}</span>}
                          {!message.optimistic && (
                            <div className="chat-options">
                              <button
                                type="button"
                                className="chat-options-trigger"
                                onClick={() => setOpenMenuId((current) => current === message.id ? null : message.id)}
                                title="Message options"
                                aria-label="Message options"
                              >
                                <MoreVertical size={15} />
                              </button>
                              {openMenuId === message.id && (
                                <div className="chat-options-menu">
                                  <button type="button" onClick={() => deleteMessage(message, "me")} disabled={deletingId === message.id}>
                                    <Trash2 size={14} /> Delete for me
                                  </button>
                                  {(mine || ["ADMIN", "ORG_ADMIN"].includes(user?.role)) && (
                                    <button type="button" onClick={() => deleteMessage(message, "everyone")} disabled={deletingId === message.id}>
                                      {deletingId === message.id ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                                      Delete for everyone
                                    </button>
                                  )}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      </header>
                      <AttachmentPreview message={message} />
                      {message.comment && <p>{message.comment}</p>}
                      <footer className="chat-message-footer">
                        <span>{message.optimistic ? (message.attachment_name ? "Uploading..." : "Sending...") : timeLabel(message.created_at)}</span>
                        {mine && <span className="inline-flex items-center gap-1"><StatusIcon message={message} mine={mine} /></span>}
                      </footer>
                    </article>
                    {mine && <ChatAvatar name={senderName} imageUrl={senderPhoto} mine />}
                  </div>
                </div>
              );
            })}
            {typingUsers.length > 0 && (
              <div className="chat-row chat-row-peer">
                <ChatAvatar name={typingUsers[0]} />
                <div className="chat-typing"><span /><span /><span /></div>
              </div>
            )}
          </>
        )}
      </div>

      {error && <div className="chat-error">{error}</div>}
      <AttachmentDraftPreview file={attachment} url={attachmentPreviewUrl} onRemove={clearAttachment} />
      {emojiOpen && (
        <div className="chat-emoji-row">
          {QUICK_EMOJIS.map((emoji) => (
            <button key={emoji} type="button" onClick={() => setText((current) => `${current}${current ? " " : ""}${emoji}`)}>{emoji}</button>
          ))}
        </div>
      )}
      <form className="chat-input" onSubmit={submit}>
        <button type="button" className="chat-icon-button" onClick={() => setEmojiOpen((open) => !open)} title="Emoji"><Smile size={18} /></button>
        <button type="button" className="chat-icon-button" onClick={() => fileRef.current?.click()} title="Preview attachment"><Paperclip size={18} /></button>
        <input ref={fileRef} type="file" className="hidden" onChange={(event) => setAttachment(event.target.files?.[0] || null)} />
        <textarea
          ref={composerRef}
          value={text}
          disabled={disabled || posting}
          placeholder={placeholder}
          onChange={(event) => {
            setText(event.target.value);
            onTyping?.();
          }}
          onKeyDown={handleComposerKeyDown}
          rows={1}
          aria-label={placeholder}
        />
        <button type="submit" className="chat-send" disabled={disabled || posting || (!text.trim() && !attachment)} title={submitLabel}>
          {posting ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
        </button>
      </form>
    </div>
  );
}

function ChatSkeleton() {
  return (
    <div className="grid gap-3">
      {[0, 1, 2, 3, 4].map((item) => (
        <div key={item} className={`chat-row ${item % 2 ? "chat-row-mine" : "chat-row-peer"}`}>
          <div className="h-14 w-52 animate-pulse rounded-lg bg-white/80" />
        </div>
      ))}
    </div>
  );
}
