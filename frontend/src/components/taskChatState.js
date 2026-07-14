export function mergeTaskMessages(current, incoming) {
  return [...current, ...incoming].reduce((messages, message) => {
    const index = messages.findIndex((item) => (
      (item.id && message.id && String(item.id) === String(message.id))
      || (item.client_message_id && message.client_message_id && item.client_message_id === message.client_message_id)
    ));
    if (index < 0) return [...messages, message];
    const next = [...messages];
    const merged = { ...next[index], ...message };
    if (message.id) delete merged.optimistic;
    next[index] = merged;
    return next;
  }, []).sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
}

export function shouldSendComposerKey(event) {
  return event?.key === "Enter" && !event.shiftKey && !event.isComposing;
}
