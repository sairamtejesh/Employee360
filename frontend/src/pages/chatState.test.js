import assert from "node:assert/strict";
import test from "node:test";

import {
  latestNumericMessageId,
  mergeConversation,
  mergeMessage,
  normalizeMessage,
  oldestNumericMessageId,
  parseChatHistoryPayload,
  shouldUseChatPolling,
} from "./chatState.js";

test("optimistic message is reconciled with the socket acknowledgement", () => {
  const optimistic = { id: "temp-1", client_message_id: "client-1", sender: { id: "7" }, content: "Hello", created_at: "2026-07-13T10:00:00Z" };
  const acknowledged = { id: 42, client_message_id: "client-1", sender_id: 7, status: "DELIVERED", created_at: "2026-07-13T10:00:00Z" };
  const result = mergeMessage([optimistic], acknowledged);
  assert.equal(result.length, 1);
  assert.equal(result[0].id, 42);
  assert.equal(result[0].content, "Hello");
  assert.equal(result[0].sender_id, 7);
});

test("duplicate socket frames do not duplicate a message", () => {
  const message = { id: 9, client_message_id: "client-9", content: "Once", created_at: "2026-07-13T10:00:00Z" };
  assert.equal(mergeMessage(mergeMessage([], message), message).length, 1);
});

test("messages and conversations remain newest/order correct", () => {
  const messages = mergeMessage(
    [{ id: 2, created_at: "2026-07-13T10:02:00Z" }],
    { id: 1, created_at: "2026-07-13T10:01:00Z" },
  );
  assert.deepEqual(messages.map((item) => item.id), [1, 2]);
  assert.equal(latestNumericMessageId([...messages, { id: "temporary" }]), 2);
  const conversations = mergeConversation(
    [{ id: 1, updated_at: "2026-07-13T10:00:00Z" }],
    { id: 2, updated_at: "2026-07-13T10:03:00Z" },
  );
  assert.deepEqual(conversations.map((item) => item.id), [2, 1]);
});

test("sender identity is normalized across numeric and string payloads", () => {
  assert.equal(normalizeMessage({ sender: { id: "12" } }).sender_id, "12");
});

test("polling is only used while realtime is unavailable", () => {
  assert.equal(shouldUseChatPolling("connected"), false);
  assert.equal(shouldUseChatPolling("reconnecting"), true);
  assert.equal(shouldUseChatPolling("disconnected"), true);
});

test("chat history pagination reads twenty-message cursor payloads", () => {
  const page = parseChatHistoryPayload({ messages: [{ id: 21 }, { id: 40 }], has_more: true, next_before: 21 });
  assert.equal(page.messages.length, 2);
  assert.equal(page.hasMore, true);
  assert.equal(page.nextBefore, 21);
  assert.equal(oldestNumericMessageId([{ id: "temporary" }, { id: 40 }, { id: 21 }]), 21);
});
