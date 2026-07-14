import assert from "node:assert/strict";
import test from "node:test";

import { mergeTaskMessages, shouldSendComposerKey } from "./taskChatState.js";

test("server acknowledgement clears the optimistic sending state", () => {
  const optimistic = {
    client_message_id: "task-client-1",
    comment: "Hello",
    optimistic: true,
    created_at: "2026-07-13T10:00:00Z",
  };
  const saved = {
    id: 91,
    client_message_id: "task-client-1",
    status: "DELIVERED",
    created_at: "2026-07-13T10:00:00Z",
  };
  const result = mergeTaskMessages([optimistic], [saved]);
  assert.equal(result.length, 1);
  assert.equal(result[0].id, 91);
  assert.equal(result[0].comment, "Hello");
  assert.equal(result[0].optimistic, undefined);
});

test("duplicate websocket acknowledgement does not duplicate a task comment", () => {
  const saved = { id: 92, client_message_id: "task-client-2", comment: "Done", created_at: "2026-07-13T10:01:00Z" };
  assert.equal(mergeTaskMessages(mergeTaskMessages([], [saved]), [saved]).length, 1);
});

test("Enter sends while Shift+Enter and IME Enter keep editing", () => {
  assert.equal(shouldSendComposerKey({ key: "Enter", shiftKey: false, isComposing: false }), true);
  assert.equal(shouldSendComposerKey({ key: "Enter", shiftKey: true, isComposing: false }), false);
  assert.equal(shouldSendComposerKey({ key: "Enter", shiftKey: false, isComposing: true }), false);
});
