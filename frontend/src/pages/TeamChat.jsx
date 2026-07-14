import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowLeft, Check, CheckCheck, Download, Eraser, FileArchive, FileText, Image as ImageIcon, Loader2, MessageCircle, MoreVertical, PanelLeftClose, PanelLeftOpen, Paperclip, Search, Send, Trash2, UserRound, X } from "lucide-react";
import api from "../api/client.js";
import { useSweetAlert } from "../components/SweetAlertProvider.jsx";
import { getAuthenticatedUserId, getUser, saveUser } from "../utils/auth.js";
import { latestNumericMessageId, mergeConversation, mergeMessage, messageSenderId, normalizeMessages, normalizedId, oldestNumericMessageId, parseChatHistoryPayload, sameId, shouldUseChatPolling, sortMessages } from "./chatState.js";

const MAX_FILE_SIZE = 25 * 1024 * 1024;
const MESSAGE_SYNC_MS = 30000;
const CHAT_HEARTBEAT_MS = 30000;
const IMAGE_OPTIMIZE_MIN_SIZE = 800 * 1024;
const IMAGE_OPTIMIZE_MAX_EDGE = 1920;

function looksLikeLegacyEncryptedPayload(value = "") {
  const text = String(value).trim();
  return text.length >= 20 && /^[A-Za-z0-9+/=_-]+$/.test(text) && /[A-Z]/.test(text) && /[a-z]/.test(text) && /\d/.test(text);
}

function displayContent(message) {
  if (!message?.content) return "";
  return looksLikeLegacyEncryptedPayload(message.content) ? "" : message.content;
}

function initials(name) {
  return String(name || "?").split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

function timeLabel(value) {
  if (!value) return "";
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function dateLabel(value) {
  const date = new Date(value);
  return date.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
}

function statusLabel(user) {
  if (user?.presence_status === "ONLINE") return "Online";
  if (user?.presence_status === "AWAY") return "Away";
  if (user?.last_active_at) return `Last seen ${new Date(user.last_active_at).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}`;
  return "Offline";
}

function fileSizeLabel(bytes = 0) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function attachmentKind(type = "") {
  if (type.startsWith("image/")) return "image";
  if (type.includes("zip")) return "zip";
  if (type.includes("pdf") || type.includes("word") || type.includes("excel") || type.includes("text") || type.includes("csv")) return "doc";
  return "file";
}

function messageStatusIcon(status) {
  if (status === "SEEN") return <CheckCheck size={14} className="text-blue-500" />;
  if (status === "DELIVERED") return <CheckCheck size={14} />;
  return <Check size={14} />;
}

function applyPresenceToUser(item, presence) {
  if (!item || !sameId(item.id, presence.user_id)) return item;
  return {
    ...item,
    presence_status: presence.presence_status,
    last_active_at: presence.last_active_at,
  };
}

function applyPresenceToConversation(conversation, presence) {
  if (!conversation) return conversation;
  return {
    ...conversation,
    participants: (conversation.participants || []).map((participant) => applyPresenceToUser(participant, presence)),
    other_user: applyPresenceToUser(conversation.other_user, presence),
  };
}

function liteProtectContent(text, clientMessageId) {
  try {
    const salt = clientMessageId || "myhub-chat";
    const mixed = [...text].map((char, index) => String.fromCharCode(char.charCodeAt(0) ^ salt.charCodeAt(index % salt.length))).join("");
    return window.btoa(unescape(encodeURIComponent(mixed)));
  } catch {
    return "";
  }
}

async function optimizeImageFile(file) {
  if (!file || file.size < IMAGE_OPTIMIZE_MIN_SIZE || !["image/jpeg", "image/webp"].includes(file.type)) return file;
  if (!("createImageBitmap" in window)) return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, IMAGE_OPTIMIZE_MAX_EDGE / Math.max(bitmap.width, bitmap.height));
    if (scale >= 1 && file.size < 2 * 1024 * 1024) return file;
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d", { alpha: false });
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, file.type, 0.84));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], file.name, { type: file.type, lastModified: Date.now() });
  } catch {
    return file;
  }
}

export default function TeamChat() {
  const alert = useSweetAlert();
  const [searchParams] = useSearchParams();
  const requestedConversationId = searchParams.get("conversation");
  const [currentUser, setCurrentUser] = useState(() => getUser());
  const [authUserId, setAuthUserId] = useState(() => getAuthenticatedUserId());
  const currentUserId = normalizedId(authUserId || currentUser?.id);
  const currentUserRole = currentUser?.role || "";
  const [conversations, setConversations] = useState([]);
  const [activeConversation, setActiveConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [query, setQuery] = useState("");
  const [users, setUsers] = useState([]);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState(null);
  const [attachmentPreviewUrl, setAttachmentPreviewUrl] = useState("");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [posting, setPosting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [typingUsers, setTypingUsers] = useState({});
  const [mobileListOpen, setMobileListOpen] = useState(true);
  const [chatListCollapsed, setChatListCollapsed] = useState(false);
  const [openChatMenu, setOpenChatMenu] = useState(false);
  const [openMessageMenuId, setOpenMessageMenuId] = useState(null);
  const [hasOlderMessages, setHasOlderMessages] = useState(false);
  const [loadingOlderMessages, setLoadingOlderMessages] = useState(false);
  const bottomRef = useRef(null);
  const messageViewportRef = useRef(null);
  const fileRef = useRef(null);
  const typingTimerRef = useRef(null);
  const activeConversationRef = useRef(null);
  const messagesRef = useRef([]);
  const openRequestRef = useRef(0);
  const pendingSocketFallbacksRef = useRef({});
  const loadingOlderRef = useRef(false);
  const preserveScrollHeightRef = useRef(null);
  const shouldScrollToBottomRef = useRef(true);
  const openedRequestedConversationRef = useRef("");

  const activePeer = activeConversation?.other_user;
  const typingNames = useMemo(() => Object.values(typingUsers).filter(Boolean), [typingUsers]);
  const isMineMessage = useCallback((message) => messageSenderId(message) === currentUserId, [currentUserId]);

  useEffect(() => {
    let alive = true;
    const syncCurrentUser = async (refresh = false) => {
      const tokenUserId = getAuthenticatedUserId();
      if (tokenUserId && alive) setAuthUserId(tokenUserId);
      const cached = getUser();
      if (cached?.id && alive) setCurrentUser(cached);
      if (!refresh && cached?.id) return;
      try {
        const response = await api.get("/auth/profile/");
        if (!alive) return;
        await saveUser(response.data);
        setAuthUserId(normalizedId(response.data?.id || tokenUserId));
        setCurrentUser(response.data);
      } catch {
        if (!cached?.id && !tokenUserId && alive) setCurrentUser(null);
      }
    };
    const syncFromBrowserState = () => syncCurrentUser(document.visibilityState === "visible");
    syncCurrentUser(!getAuthenticatedUserId());
    window.addEventListener("focus", syncFromBrowserState);
    window.addEventListener("storage", syncFromBrowserState);
    document.addEventListener("visibilitychange", syncFromBrowserState);
    return () => {
      alive = false;
      window.removeEventListener("focus", syncFromBrowserState);
      window.removeEventListener("storage", syncFromBrowserState);
      document.removeEventListener("visibilitychange", syncFromBrowserState);
    };
  }, []);

  useEffect(() => {
    activeConversationRef.current = activeConversation;
    window.employee360ActiveChatConversationId = activeConversation?.id || null;
    return () => {
      if (sameId(window.employee360ActiveChatConversationId, activeConversation?.id)) {
        window.employee360ActiveChatConversationId = null;
      }
    };
  }, [activeConversation]);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => () => {
    Object.values(pendingSocketFallbacksRef.current).forEach((timer) => window.clearTimeout(timer));
    pendingSocketFallbacksRef.current = {};
  }, []);

  const loadConversations = useCallback(async () => {
    const response = await api.get("/chat/conversations/");
    setConversations(response.data || []);
  }, []);

  const searchUsers = useCallback(async (value) => {
    const response = await api.get("/chat/users/", { params: { q: value } });
    setUsers(response.data || []);
  }, []);

  useEffect(() => {
    let alive = true;
    loadConversations()
      .catch((err) => { if (alive) setError(err.message || "Could not load chat."); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [loadConversations]);

  useEffect(() => {
    if (!query.trim()) {
      setUsers([]);
      return undefined;
    }
    const timer = window.setTimeout(() => searchUsers(query).catch(() => {}), 250);
    return () => window.clearTimeout(timer);
  }, [query, searchUsers]);

  useEffect(() => {
    if (!attachment) {
      setAttachmentPreviewUrl("");
      return undefined;
    }
    if (!attachment.type?.startsWith("image/")) {
      setAttachmentPreviewUrl("");
      return undefined;
    }
    const url = URL.createObjectURL(attachment);
    setAttachmentPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [attachment]);

  const fetchConversationMessages = useCallback(async (conversationId, options = {}) => {
    const params = {};
    if (options.after) params.after = options.after;
    if (options.before) params.before = options.before;
    const response = await api.get(`/chat/conversations/${conversationId}/messages/`, { params });
    const page = parseChatHistoryPayload(response.data);
    const loaded = normalizeMessages(page.messages);
    if (options.requestId && openRequestRef.current !== options.requestId) return { ...page, messages: loaded };
    if (options.replace || options.before) setHasOlderMessages(page.hasMore);
    setMessages((items) => options.replace ? sortMessages(loaded) : loaded.reduce((next, message) => mergeMessage(next, message), items));
    if (!options.markRead || (options.after && !loaded.length)) return { ...page, messages: loaded };
    await api.post(`/chat/conversations/${conversationId}/read/`, {});
    setConversations((items) => items.map((item) => sameId(item.id, conversationId) ? { ...item, unread_count: 0 } : item));
    window.dispatchEvent(new CustomEvent("employee360:chat.unread.changed"));
    return { ...page, messages: loaded };
  }, []);

  const openConversation = useCallback(async (conversation) => {
    const requestId = openRequestRef.current + 1;
    openRequestRef.current = requestId;
    setActiveConversation(conversation);
    setMobileListOpen(false);
    setMessages([]);
    setHasOlderMessages(false);
    shouldScrollToBottomRef.current = true;
    setError("");
    await fetchConversationMessages(conversation.id, { replace: true, markRead: true, requestId });
  }, [fetchConversationMessages]);

  useEffect(() => {
    if (!requestedConversationId || !conversations.length) return;
    if (openedRequestedConversationRef.current === String(requestedConversationId)) return;
    const requested = conversations.find((conversation) => sameId(conversation.id, requestedConversationId));
    if (!requested) return;
    openedRequestedConversationRef.current = String(requestedConversationId);
    openConversation(requested).catch((err) => setError(err.message || "Could not open chat."));
  }, [conversations, openConversation, requestedConversationId]);

  const startConversation = async (target) => {
    setError("");
    const response = await api.post("/chat/conversations/", { user_id: target.id });
    setQuery("");
    setConversations((items) => mergeConversation(items, response.data));
    await openConversation(response.data);
  };

  useEffect(() => {
    const viewport = messageViewportRef.current;
    if (viewport && preserveScrollHeightRef.current !== null) {
      const previousHeight = preserveScrollHeightRef.current;
      preserveScrollHeightRef.current = null;
      viewport.scrollTop += viewport.scrollHeight - previousHeight;
      return;
    }
    if (shouldScrollToBottomRef.current) {
      bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
    }
  }, [messages]);

  const loadOlderMessages = useCallback(async () => {
    if (!activeConversation?.id || !hasOlderMessages || loadingOlderRef.current) return;
    const before = oldestNumericMessageId(messagesRef.current);
    const viewport = messageViewportRef.current;
    if (!before || !viewport) return;
    loadingOlderRef.current = true;
    setLoadingOlderMessages(true);
    preserveScrollHeightRef.current = viewport.scrollHeight;
    try {
      await fetchConversationMessages(activeConversation.id, { before });
    } catch (err) {
      preserveScrollHeightRef.current = null;
      setError(err.message || "Could not load older messages.");
    } finally {
      loadingOlderRef.current = false;
      setLoadingOlderMessages(false);
    }
  }, [activeConversation?.id, fetchConversationMessages, hasOlderMessages]);

  useEffect(() => {
    if (!activeConversation?.id) return undefined;
    const conversationId = activeConversation.id;
    const announceOpenConversation = () => {
      if (document.visibilityState === "visible") {
        window.employee360SendRealtime?.("chat.conversation.open", { conversation_id: conversationId });
      }
    };
    const handleVisibility = () => {
      window.employee360SendRealtime?.(
        document.visibilityState === "visible" ? "chat.conversation.open" : "chat.conversation.close",
        { conversation_id: conversationId },
      );
      if (document.visibilityState === "visible") {
        const after = latestNumericMessageId(messagesRef.current);
        fetchConversationMessages(conversationId, { after, markRead: true }).catch(() => {});
      }
    };
    announceOpenConversation();
    const heartbeat = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        window.employee360SendRealtime?.("chat.conversation.heartbeat", { conversation_id: conversationId });
      }
    }, CHAT_HEARTBEAT_MS);
    window.addEventListener("employee360:connection.ready", announceOpenConversation);
    document.addEventListener("visibilitychange", handleVisibility);
    return () => {
      window.clearInterval(heartbeat);
      window.removeEventListener("employee360:connection.ready", announceOpenConversation);
      document.removeEventListener("visibilitychange", handleVisibility);
      window.employee360SendRealtime?.("chat.conversation.close", { conversation_id: conversationId });
    };
  }, [activeConversation?.id, fetchConversationMessages]);

  useEffect(() => {
    if (!activeConversation?.id) return undefined;
    const sync = () => {
      if (!shouldUseChatPolling(window.employee360RealtimeStatus)) return;
      const after = latestNumericMessageId(messagesRef.current);
      fetchConversationMessages(activeConversation.id, { after, markRead: true }).catch(() => {});
      loadConversations().catch(() => {});
    };
    const timer = window.setInterval(sync, MESSAGE_SYNC_MS);
    return () => window.clearInterval(timer);
  }, [activeConversation?.id, fetchConversationMessages, loadConversations]);

  useEffect(() => {
    const onMessage = async (event) => {
      const payload = event.detail || {};
      const current = activeConversationRef.current;
      setConversations((items) => mergeConversation(items, payload.conversation));
      if (String(payload.conversation_id) !== String(current?.id)) return;
      const viewport = messageViewportRef.current;
      if (viewport) shouldScrollToBottomRef.current = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 160;
      setMessages((items) => mergeMessage(items, payload.message));
      if (payload.message?.client_message_id && pendingSocketFallbacksRef.current[payload.message.client_message_id]) {
        window.clearTimeout(pendingSocketFallbacksRef.current[payload.message.client_message_id]);
        delete pendingSocketFallbacksRef.current[payload.message.client_message_id];
      }
      if (messageSenderId(payload.message) !== currentUserId) {
        window.employee360SendRealtime?.("chat.message.seen", { conversation_id: payload.conversation_id });
        setConversations((items) => items.map((item) => sameId(item.id, payload.conversation_id) ? { ...item, unread_count: 0 } : item));
      }
    };
    const onTyping = (event) => {
      const payload = event.detail || {};
      if (!sameId(payload.conversation_id, activeConversationRef.current?.id) || sameId(payload.user_id, currentUserId)) return;
      setTypingUsers((items) => ({ ...items, [payload.user_id]: event.type.endsWith("start") ? payload.name : "" }));
      if (event.type.endsWith("start")) window.setTimeout(() => setTypingUsers((items) => ({ ...items, [payload.user_id]: "" })), 3000);
    };
    const onSeen = (event) => {
      const payload = event.detail || {};
      if (!sameId(payload.conversation_id, activeConversationRef.current?.id) || sameId(payload.user_id, currentUserId)) return;
      setMessages((items) => items.map((message) => (
        isMineMessage(message) && (!payload.message_id || Number(message.id) <= Number(payload.message_id))
          ? { ...message, status: "SEEN", seen_at: payload.seen_at || message.seen_at }
          : message
      )));
      setConversations((items) => items.map((item) => sameId(item.id, payload.conversation_id) ? { ...item, unread_count: 0 } : item));
    };
    const onDeleted = (event) => {
      const payload = event.detail || {};
      if (payload.scope === "me" && !sameId(payload.user_id, currentUserId)) return;
      setMessages((items) => items.filter((message) => !sameId(message.id, payload.message_id)));
      setConversations((items) => items.map((item) => sameId(item.id, payload.conversation_id) && sameId(item.last_message?.id, payload.message_id) ? { ...item, last_message: null } : item));
      loadConversations().catch(() => {});
    };
    const onCleared = (event) => {
      const payload = event.detail || {};
      if (!sameId(payload.user_id, currentUserId)) return;
      if (sameId(payload.conversation_id, activeConversationRef.current?.id)) setMessages([]);
      setConversations((items) => items.map((item) => sameId(item.id, payload.conversation_id) ? { ...item, last_message: null, unread_count: 0 } : item));
    };
    const onConversationDeleted = (event) => {
      const payload = event.detail || {};
      if (!sameId(payload.user_id, currentUserId)) return;
      setConversations((items) => items.filter((item) => !sameId(item.id, payload.conversation_id)));
      if (sameId(payload.conversation_id, activeConversationRef.current?.id)) {
        setActiveConversation(null);
        setMessages([]);
        setMobileListOpen(true);
      }
    };
    const onPresence = (event) => {
      const payload = event.detail || {};
      if (!payload.user_id) return;
      setUsers((items) => items.map((item) => applyPresenceToUser(item, payload)));
      setConversations((items) => items.map((item) => applyPresenceToConversation(item, payload)));
      setActiveConversation((current) => applyPresenceToConversation(current, payload));
    };
    window.addEventListener("employee360:chat.message.new", onMessage);
    window.addEventListener("employee360:chat.typing.start", onTyping);
    window.addEventListener("employee360:chat.typing.stop", onTyping);
    window.addEventListener("employee360:chat.message.seen", onSeen);
    window.addEventListener("employee360:chat.message.deleted", onDeleted);
    window.addEventListener("employee360:chat.conversation.cleared", onCleared);
    window.addEventListener("employee360:chat.conversation.deleted", onConversationDeleted);
    window.addEventListener("employee360:presence.update", onPresence);
    return () => {
      window.removeEventListener("employee360:chat.message.new", onMessage);
      window.removeEventListener("employee360:chat.typing.start", onTyping);
      window.removeEventListener("employee360:chat.typing.stop", onTyping);
      window.removeEventListener("employee360:chat.message.seen", onSeen);
      window.removeEventListener("employee360:chat.message.deleted", onDeleted);
      window.removeEventListener("employee360:chat.conversation.cleared", onCleared);
      window.removeEventListener("employee360:chat.conversation.deleted", onConversationDeleted);
      window.removeEventListener("employee360:presence.update", onPresence);
    };
  }, [currentUserId, isMineMessage, loadConversations]);

  const sendMessage = async () => {
    const text = input.trim();
    if ((!text && !attachment) || !activeConversation || posting) return;
    if (attachment && attachment.size > MAX_FILE_SIZE) {
      setError("Attachment must be 25 MB or smaller.");
      return;
    }
    setPosting(true);
    shouldScrollToBottomRef.current = true;
    setUploadProgress(attachment ? 3 : 0);
    const clientMessageId = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const optimistic = {
      id: clientMessageId,
      conversation: activeConversation.id,
      sender: { id: currentUserId, full_name: currentUser?.full_name, email: currentUser?.email },
      sender_id: currentUserId,
      client_message_id: clientMessageId,
      message_type: attachment ? "ATTACHMENT" : "TEXT",
      content: text,
      attachment_url: attachmentPreviewUrl,
      attachment_name: attachment?.name || "",
      attachment_content_type: attachment?.type || "",
      attachment_size: attachment?.size || 0,
      status: "SENT",
      created_at: new Date().toISOString(),
    };
    setMessages((items) => mergeMessage(items, optimistic));
    setConversations((items) => mergeConversation(items, { ...activeConversation, last_message: optimistic, updated_at: optimistic.created_at }));
    setInput("");
    setAttachment(null);
    setError("");
    const sendViaRest = async () => {
      const formData = new FormData();
      formData.append("content", text);
      formData.append("client_message_id", clientMessageId);
      if (attachment) formData.append("attachment", attachment);
      const response = await api.post(`/chat/conversations/${activeConversation.id}/messages/`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (event) => {
          if (event.total) setUploadProgress(Math.max(5, Math.round((event.loaded / event.total) * 100)));
        },
      });
      setMessages((items) => mergeMessage(items, response.data));
      setConversations((items) => mergeConversation(items, { ...activeConversation, last_message: response.data, updated_at: response.data.created_at }));
    };
    try {
      if (!attachment) {
        const sent = window.employee360SendRealtime?.("chat.message.send", {
          conversation_id: activeConversation.id,
          content: text,
          client_message_id: clientMessageId,
          metadata: {
            encryption_lite: "xor-base64-v1",
            protected_copy: liteProtectContent(text, clientMessageId),
          },
        });
        if (sent) {
          pendingSocketFallbacksRef.current[clientMessageId] = window.setTimeout(() => {
            const acknowledged = messagesRef.current.some((message) => message.client_message_id === clientMessageId && !String(message.id).includes("-"));
            if (!acknowledged) sendViaRest().catch((err) => setError(err.message || "Message failed. Please try again."));
            delete pendingSocketFallbacksRef.current[clientMessageId];
          }, 6000);
          return;
        }
      }
      await sendViaRest();
    } catch (err) {
      setError(err.message || "Message failed. Please try again.");
    } finally {
      setPosting(false);
      setUploadProgress(0);
    }
  };

  const deleteMessage = async (message, scope = "everyone") => {
    if (!message?.id || String(message.id).includes("-")) {
      setMessages((items) => items.filter((item) => item.client_message_id !== message.client_message_id));
      return;
    }
    const label = scope === "me" ? "Delete for me?" : "Delete for everyone?";
    const text = scope === "me" ? "This message will disappear only from your chat history." : "This message will be removed for every participant.";
    const confirmed = await alert.confirm(label, text, scope === "me" ? "Delete for me" : "Delete for everyone");
    if (!confirmed) return;
    await api.delete(`/chat/messages/${message.id}/`, { params: { scope } });
    setOpenMessageMenuId(null);
    if (scope === "me") setMessages((items) => items.filter((item) => !sameId(item.id, message.id)));
  };

  const clearChat = async () => {
    if (!activeConversation?.id) return;
    const confirmed = await alert.confirm("Clear chat?", "Messages will be removed from your history only.", "Clear chat");
    if (!confirmed) return;
    await api.post(`/chat/conversations/${activeConversation.id}/clear/`, {});
    setMessages([]);
    setConversations((items) => items.map((item) => sameId(item.id, activeConversation.id) ? { ...item, last_message: null, unread_count: 0 } : item));
    setOpenChatMenu(false);
  };

  const deleteConversation = async () => {
    if (!activeConversation?.id) return;
    const confirmed = await alert.confirm("Delete chat?", "This conversation will be removed from your chat list only.", "Delete chat");
    if (!confirmed) return;
    await api.delete(`/chat/conversations/${activeConversation.id}/delete/`);
    setConversations((items) => items.filter((item) => !sameId(item.id, activeConversation.id)));
    setActiveConversation(null);
    setMessages([]);
    setMobileListOpen(true);
    setOpenChatMenu(false);
  };

  const sendTyping = (started) => {
    if (!activeConversation) return;
    window.employee360SendRealtime?.(started ? "chat.typing.start" : "chat.typing.stop", { conversation_id: activeConversation.id });
  };

  const onFileSelected = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const uploadFile = await optimizeImageFile(file);
    if (uploadFile.size > MAX_FILE_SIZE) {
      setError("Attachment must be 25 MB or smaller.");
      return;
    }
    setAttachment(uploadFile);
  };

  if (loading || !currentUserId) return <div className="panel p-6 text-sm font-semibold text-slate-600">Starting chat...</div>;

  return (
    <div className={`team-chat-layout grid h-[calc(100dvh-7.5rem)] min-h-[38rem] overflow-hidden rounded-lg border border-line bg-white shadow-sm ${chatListCollapsed ? "is-collapsed" : ""}`}>
      <aside className={`${mobileListOpen ? "flex" : "hidden"} min-h-0 flex-col overflow-hidden border-r border-line bg-slate-50 lg:flex`}>
        <div className={`${chatListCollapsed ? "lg:hidden" : ""} flex min-h-0 flex-1 flex-col`}>
          <div className="border-b border-line bg-white p-5">
            <div className="flex items-center gap-3">
              <div className="grid h-11 w-11 place-items-center rounded-md bg-emerald-50 text-brand"><MessageCircle size={22} /></div>
              <div className="min-w-0 flex-1">
                <h1 className="text-lg font-black text-ink">Team Chat</h1>
                <p className="text-xs font-semibold text-slate-500">Live messages and file sharing</p>
              </div>
              <button className="hidden h-10 w-10 shrink-0 place-items-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-ink lg:grid" onClick={() => setChatListCollapsed(true)} title="Collapse chat list" aria-label="Collapse chat list"><PanelLeftClose size={19} /></button>
            </div>
            <label className="mt-4 flex h-11 items-center gap-2 rounded-md border border-line bg-white px-3 text-sm">
              <Search size={16} className="text-slate-400" />
              <input className="min-w-0 flex-1 bg-transparent outline-none" placeholder="Search name, ID, email" value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
          </div>
          {error && <div className="m-3 rounded-md border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-700">{error}</div>}
          <div className="team-chat-scrollbar min-h-0 flex-1 overflow-y-auto p-4">
            <SectionTitle title={query ? "People" : "Recent Chats"} />
            {(query ? users : conversations).map((item) => {
              const person = query ? item : item.other_user;
              const preview = query ? `${person.designation || person.role_label} ${person.department ? `- ${person.department}` : ""}` : messagePreview(item.last_message);
              return (
                <button key={query ? person.id : item.id} className={`mb-2 flex w-full items-center gap-3 rounded-md border bg-white p-3 text-left shadow-sm transition hover:border-brand/30 ${sameId(activeConversation?.id, item.id) ? "border-brand/40 ring-2 ring-brand/10" : "border-transparent"}`} onClick={() => query ? startConversation(person) : openConversation(item)}>
                  <Avatar user={person} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <div className="truncate text-sm font-black text-ink">{person.full_name}</div>
                      {!query && <div className="shrink-0 text-[11px] font-semibold text-slate-400">{timeLabel(item.last_message?.created_at || item.updated_at)}</div>}
                    </div>
                    <div className="truncate text-xs font-semibold text-slate-500">{preview}</div>
                    <div className="mt-1 flex items-center gap-2 text-[11px] font-bold text-slate-400"><PresenceDot user={person} /> {statusLabel(person)}</div>
                  </div>
                  {!query && item.unread_count > 0 && <span className="rounded-full bg-accent px-2 py-0.5 text-[10px] font-black text-white">{item.unread_count}</span>}
                </button>
              );
            })}
            {!query && !conversations.length && <EmptyList />}
          </div>
        </div>
        {chatListCollapsed && (
          <div className="hidden min-h-0 flex-1 flex-col items-center bg-white lg:flex">
            <div className="grid w-full place-items-center border-b border-line py-4">
              <button className="grid h-11 w-11 place-items-center rounded-md border border-line text-slate-500 transition hover:border-brand/30 hover:bg-emerald-50 hover:text-brand" onClick={() => setChatListCollapsed(false)} title="Expand chat list" aria-label="Expand chat list"><PanelLeftOpen size={19} /></button>
            </div>
            <div className="team-chat-scrollbar flex min-h-0 w-full flex-1 flex-col items-center gap-3 overflow-y-auto px-2 py-4">
              {conversations.map((conversation) => {
                const person = conversation.other_user;
                return (
                  <button key={conversation.id} className={`relative rounded-lg p-1 transition hover:bg-emerald-50 ${sameId(activeConversation?.id, conversation.id) ? "bg-emerald-50 ring-2 ring-brand/20" : ""}`} onClick={() => openConversation(conversation)} title={person?.full_name || "Open conversation"} aria-label={`Open chat with ${person?.full_name || "user"}`}>
                    <Avatar user={person} />
                    {conversation.unread_count > 0 && <span className="absolute -right-1 -top-1 grid min-h-5 min-w-5 place-items-center rounded-full bg-accent px-1 text-[9px] font-black text-white ring-2 ring-white">{conversation.unread_count > 99 ? "99+" : conversation.unread_count}</span>}
                  </button>
                );
              })}
              {!conversations.length && <MessageCircle size={22} className="mt-2 text-slate-300" />}
            </div>
          </div>
        )}
      </aside>

      <section className={`${mobileListOpen ? "hidden" : "grid"} min-w-0 min-h-0 grid-rows-[auto_minmax(0,1fr)_auto] lg:grid`}>
        {activeConversation ? (
          <>
            <header className="flex items-center justify-between gap-3 border-b border-line bg-white px-5 py-4">
              <div className="flex min-w-0 items-center gap-3">
                <button className="rounded-md p-2 text-slate-500 hover:bg-slate-100 lg:hidden" onClick={() => setMobileListOpen(true)}><ArrowLeft size={19} /></button>
                <Avatar user={activePeer} />
                <div className="min-w-0">
                  <div className="truncate text-base font-black text-ink">{activePeer?.full_name}</div>
                  <div className="truncate text-xs font-semibold text-slate-500">{typingNames.length ? `${typingNames.join(", ")} typing...` : `${activePeer?.designation || activePeer?.role_label} - ${statusLabel(activePeer)}`}</div>
                </div>
              </div>
              <div className="flex gap-2 text-slate-400">
                <div className="relative">
                  <button className="grid h-10 w-10 place-items-center rounded-md border border-line" title="Chat options" onClick={() => setOpenChatMenu((open) => !open)}><MoreVertical size={17} /></button>
                  {openChatMenu && (
                    <div className="absolute right-0 top-12 z-20 w-44 overflow-hidden rounded-md border border-line bg-white py-1 text-sm font-bold text-ink shadow-lg">
                      <button className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50" onClick={clearChat}><Eraser size={15} /> Clear chat</button>
                      <button className="flex w-full items-center gap-2 px-3 py-2 text-left text-accent hover:bg-red-50" onClick={deleteConversation}><Trash2 size={15} /> Delete chat</button>
                    </div>
                  )}
                </div>
              </div>
            </header>
            <main
              ref={messageViewportRef}
              className="team-chat-scrollbar min-h-0 overflow-y-auto bg-[#f7faf9] px-5 py-5"
              onScroll={(event) => {
                const viewport = event.currentTarget;
                shouldScrollToBottomRef.current = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 160;
                if (viewport.scrollTop <= 80) loadOlderMessages();
              }}
            >
              <div className="mx-auto max-w-5xl space-y-3">
                {loadingOlderMessages && <div className="mx-auto w-fit rounded-full border border-line bg-white px-3 py-1 text-xs font-bold text-slate-500"><Loader2 size={13} className="mr-1 inline animate-spin" /> Loading older messages...</div>}
                {!hasOlderMessages && messages.length >= 20 && <div className="mx-auto w-fit text-[11px] font-bold uppercase text-slate-400">Beginning of conversation</div>}
                {messages.map((message, index) => {
                  const mine = isMineMessage(message);
                  const content = displayContent(message);
                  const showDate = index === 0 || dateLabel(messages[index - 1]?.created_at) !== dateLabel(message.created_at);
                  return (
                    <div key={message.id || message.client_message_id}>
                      {showDate && <div className="mx-auto my-4 w-fit rounded-full border border-line bg-white px-3 py-1 text-[11px] font-black uppercase text-slate-400">{dateLabel(message.created_at)}</div>}
                      <div className={`group flex items-end gap-2 ${mine ? "justify-end" : "justify-start"}`}>
                        <div className={`relative mb-1 shrink-0 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100 ${sameId(openMessageMenuId, message.id) ? "opacity-100" : ""}`}>
                          <button className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-ink" onClick={() => setOpenMessageMenuId((id) => sameId(id, message.id) ? null : message.id)} title="Message options" aria-label="Message options">
                            <MoreVertical size={14} />
                          </button>
                          {sameId(openMessageMenuId, message.id) && (
                            <div className={`absolute bottom-8 z-20 w-44 overflow-hidden rounded-md border border-line bg-white py-1 text-xs font-bold text-ink shadow-lg ${mine ? "right-0" : "left-0"}`}>
                              <button className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-50" onClick={() => deleteMessage(message, "me")}><Trash2 size={14} /> Delete for me</button>
                              {(mine || ["ADMIN", "ORG_ADMIN"].includes(currentUserRole)) && <button className="flex w-full items-center gap-2 px-3 py-2 text-left text-accent hover:bg-red-50" onClick={() => deleteMessage(message, "everyone")}><Trash2 size={14} /> Delete for everyone</button>}
                            </div>
                          )}
                        </div>
                        <div className={`max-w-[min(44rem,88%)] rounded-2xl px-4 py-2.5 shadow-sm ${mine ? "rounded-br-md bg-brand text-white" : "rounded-bl-md border border-line bg-white text-ink"}`}>
                          {content && <div className="whitespace-pre-wrap break-words text-sm leading-6">{content}</div>}
                          {!content && !message.attachment_url && <div className={`text-sm italic leading-6 ${mine ? "text-white/70" : "text-slate-400"}`}>Legacy encrypted message</div>}
                          <AttachmentView message={message} mine={mine} />
                          <div className={`mt-1 flex justify-end gap-1 text-[10px] font-bold ${mine ? "text-white/70" : "text-slate-400"}`}>
                            {timeLabel(message.created_at)} {mine && messageStatusIcon(message.status)}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>
            </main>
            <footer className="border-t border-line bg-white px-4 py-4">
              <AttachmentDraft file={attachment} url={attachmentPreviewUrl} progress={uploadProgress} onRemove={() => setAttachment(null)} />
              <div className="flex min-h-14 items-center gap-2 rounded-xl border border-line bg-slate-50 px-3 py-2 shadow-inner">
                <button className="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-slate-400 hover:bg-white hover:text-brand" onClick={() => fileRef.current?.click()} title="Attach file"><Paperclip size={18} /></button>
                <input ref={fileRef} type="file" className="hidden" onChange={onFileSelected} accept="image/*,.pdf,.doc,.docx,.xls,.xlsx,.zip,.txt,.csv" />
                <textarea
                  rows={1}
                  className="max-h-28 min-h-10 flex-1 resize-none bg-transparent py-2 text-sm leading-6 outline-none"
                  placeholder="Write a message..."
                  value={input}
                  disabled={posting}
                  onChange={(event) => {
                    setInput(event.target.value.slice(0, 4000));
                    sendTyping(true);
                    window.clearTimeout(typingTimerRef.current);
                    typingTimerRef.current = window.setTimeout(() => sendTyping(false), 1400);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      sendMessage();
                    }
                  }}
                />
                <button className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-brand text-white transition hover:bg-brand-dark disabled:cursor-not-allowed disabled:bg-slate-300" onClick={sendMessage} disabled={posting || (!input.trim() && !attachment)}>{posting ? <Loader2 className="animate-spin" size={17} /> : <Send size={17} />}</button>
              </div>
            </footer>
          </>
        ) : (
          <div className="grid place-items-center bg-[#f7faf9] p-8 text-center">
            <div>
              <div className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-emerald-50 text-brand"><MessageCircle size={31} /></div>
              <h2 className="mt-4 text-2xl font-black text-ink">Select a conversation</h2>
              <p className="mt-2 max-w-md text-sm font-semibold leading-6 text-slate-500">Search admins or employees, open a chat, and send messages or files in real time.</p>
              <button className="btn-primary mt-5 lg:hidden" onClick={() => setMobileListOpen(true)}>Open chat list</button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

function messagePreview(message) {
  if (!message) return "No messages yet";
  const content = displayContent(message);
  if (content) return content;
  if (message.attachment_name) return `Attachment: ${message.attachment_name}`;
  return looksLikeLegacyEncryptedPayload(message.content) ? "Legacy encrypted message" : "Attachment";
}

function SectionTitle({ title }) {
  return <div className="mb-2 px-1 text-xs font-black uppercase text-slate-400">{title}</div>;
}

function Avatar({ user }) {
  return (
    <div className="relative grid h-11 w-11 shrink-0 place-items-center overflow-hidden rounded-md bg-slate-100 text-sm font-black text-slate-600">
      {user?.profile_picture_url ? <img className="h-full w-full object-cover" src={user.profile_picture_url} alt={user.full_name} /> : user?.full_name ? initials(user.full_name) : <UserRound size={19} />}
      <PresenceDot user={user} floating />
    </div>
  );
}

function PresenceDot({ user, floating = false }) {
  const color = user?.presence_status === "ONLINE" ? "bg-emerald-500" : user?.presence_status === "AWAY" ? "bg-amber-500" : "bg-slate-300";
  return <span className={`${floating ? "absolute bottom-0 right-0 border-2 border-white" : ""} h-2.5 w-2.5 shrink-0 rounded-full ${color}`} />;
}

function AttachmentView({ message, mine }) {
  if (!message.attachment_url) return null;
  const kind = attachmentKind(message.attachment_content_type || "");
  const name = message.attachment_name || "Attachment";
  if (kind === "image") {
    return (
      <a href={message.attachment_url} target="_blank" rel="noreferrer" className="mt-2 block overflow-hidden rounded-lg border border-white/30 bg-white/10">
        <img src={message.attachment_url} alt={name} className="max-h-72 w-full object-cover" loading="lazy" />
      </a>
    );
  }
  const Icon = kind === "zip" ? FileArchive : kind === "doc" ? FileText : ImageIcon;
  return (
    <a href={message.attachment_url} target="_blank" rel="noreferrer" download={name} className={`mt-2 flex items-center gap-3 rounded-lg border p-3 text-left ${mine ? "border-white/30 bg-white/10 text-white" : "border-line bg-slate-50 text-ink"}`}>
      <Icon size={22} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-black">{name}</span>
        <span className={`block text-xs font-semibold ${mine ? "text-white/70" : "text-slate-500"}`}>{message.attachment_content_type || "File"} {message.attachment_size ? `- ${fileSizeLabel(message.attachment_size)}` : ""}</span>
      </span>
      <Download size={18} />
    </a>
  );
}

function AttachmentDraft({ file, url, progress, onRemove }) {
  if (!file) return null;
  const kind = attachmentKind(file.type || "");
  const Icon = kind === "zip" ? FileArchive : kind === "doc" ? FileText : ImageIcon;
  return (
    <div className="mb-3 rounded-lg border border-line bg-slate-50 p-3">
      <div className="flex items-center gap-3">
        {url ? <img src={url} alt={file.name} className="h-14 w-14 rounded-md object-cover" /> : <div className="grid h-14 w-14 place-items-center rounded-md bg-white text-brand"><Icon size={24} /></div>}
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-black text-ink">{file.name}</div>
          <div className="text-xs font-semibold text-slate-500">{file.type || "File"} - {fileSizeLabel(file.size)}</div>
          {progress > 0 && <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200"><div className="h-full rounded-full bg-brand transition-all" style={{ width: `${progress}%` }} /></div>}
        </div>
        <button className="rounded-md p-2 text-slate-400 hover:bg-white hover:text-accent" onClick={onRemove} title="Remove attachment"><X size={17} /></button>
      </div>
    </div>
  );
}

function EmptyList() {
  return <div className="rounded-md border border-dashed border-line bg-white p-4 text-sm font-semibold text-slate-500">No chats yet. Search for an admin or employee to start.</div>;
}
