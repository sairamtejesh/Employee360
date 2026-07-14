export function sameId(left, right) {
  return String(left ?? "") === String(right ?? "");
}

export function normalizedId(value) {
  return String(value ?? "");
}

export function messageSenderId(message) {
  return normalizedId(message?.sender_id ?? message?.sender?.id);
}

export function normalizeMessage(message) {
  if (!message) return message;
  const senderId = message.sender_id ?? message.sender?.id ?? "";
  return {
    ...message,
    sender_id: senderId,
    sender: message.sender ? { ...message.sender, id: senderId || message.sender.id } : message.sender,
  };
}

export function normalizeMessages(messages) {
  return (messages || []).map(normalizeMessage);
}

export function mergeConversation(items, conversation) {
  if (!conversation) return items;
  const rest = items.filter((item) => !sameId(item.id, conversation.id));
  return [conversation, ...rest].sort((a, b) => new Date(b.last_message?.created_at || b.updated_at) - new Date(a.last_message?.created_at || a.updated_at));
}

export function sortMessages(items) {
  return [...items].sort((a, b) => {
    const byDate = new Date(a.created_at || 0) - new Date(b.created_at || 0);
    if (byDate) return byDate;
    return Number(a.id) - Number(b.id);
  });
}

export function mergeMessage(items, incoming) {
  const normalizedIncoming = normalizeMessage(incoming);
  if (!normalizedIncoming) return items;
  const matchIndex = items.findIndex((item) => (
    (normalizedIncoming.client_message_id && item.client_message_id === normalizedIncoming.client_message_id)
    || sameId(item.id, normalizedIncoming.id)
  ));
  if (matchIndex >= 0) {
    const next = [...items];
    next[matchIndex] = normalizeMessage({ ...next[matchIndex], ...normalizedIncoming });
    return sortMessages(next);
  }
  return sortMessages([...items, normalizedIncoming]);
}

export function latestNumericMessageId(items) {
  return items.reduce((latest, message) => {
    const id = Number(message.id);
    return Number.isFinite(id) ? Math.max(latest, id) : latest;
  }, 0);
}

export function oldestNumericMessageId(items) {
  return items.reduce((oldest, message) => {
    const id = Number(message.id);
    if (!Number.isFinite(id)) return oldest;
    return oldest === null ? id : Math.min(oldest, id);
  }, null);
}

export function parseChatHistoryPayload(payload) {
  if (Array.isArray(payload)) {
    return { messages: payload, hasMore: false, nextBefore: null };
  }
  return {
    messages: Array.isArray(payload?.messages) ? payload.messages : [],
    hasMore: Boolean(payload?.has_more),
    nextBefore: payload?.next_before ?? null,
  };
}

export function shouldUseChatPolling(realtimeStatus) {
  return realtimeStatus !== "connected";
}
