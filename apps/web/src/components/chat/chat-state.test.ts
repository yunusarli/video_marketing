import type { ChatDetail } from "@/lib/api";

import { chatReducer, initialChatState, itemsFromHistory, type ChatState } from "./chat-state";

function chat(messages: Partial<ChatDetail["messages"][number]>[]): ChatDetail {
  return {
    id: "chat-1",
    role: "intake",
    project_id: "p1",
    profile_id: null,
    format_id: null,
    status: "idle",
    messages: messages.map((message, index) => ({
      id: `m${index}`,
      role: "user",
      content: "",
      events: [],
      created_at: "2026-12-06T10:00:00Z",
      ...message,
    })),
  };
}

function ready(): ChatState {
  return chatReducer(initialChatState, { type: "opened", chat: chat([]) });
}

function run(state: ChatState, ...events: Parameters<typeof chatReducer>[1][]): ChatState {
  return events.reduce(chatReducer, state);
}

describe("itemsFromHistory", () => {
  it("maps stored messages to items, tool calls before the reply text", () => {
    const items = itemsFromHistory(
      chat([
        { role: "user", content: "Describe my app" },
        {
          role: "assistant",
          content: "Saved it.",
          events: [
            { tool: "save_project_profile", input: { profile: {} }, result: "ok", is_error: false },
            { tool: "WebFetch", input: { url: "https://x.test" }, result: "boom", is_error: true },
          ],
        },
        { role: "system", content: "Error: Claude is not configured." },
        { role: "system", content: "A new conversation was started." },
      ]).messages,
    );
    expect(items.map((item) => item.kind)).toEqual([
      "user",
      "tool",
      "tool",
      "assistant",
      "error",
      "notice",
    ]);
    expect(items[1]).toMatchObject({ tool: "save_project_profile", status: "done", result: "ok" });
    expect(items[2]).toMatchObject({ tool: "WebFetch", status: "error", result: "boom" });
    expect(items[4]).toMatchObject({ text: "Claude is not configured." });
  });

  it("skips tool entries it cannot read and assistant messages with no text", () => {
    const items = itemsFromHistory(
      chat([{ role: "assistant", content: "", events: ["junk", null, { tool: "save_hook" }] }])
        .messages,
    );
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ kind: "tool", tool: "save_hook", status: "done" });
  });
});

describe("chatReducer", () => {
  it("starts loading and becomes ready with the history once the chat opens", () => {
    expect(initialChatState.status).toBe("loading");
    const state = chatReducer(initialChatState, {
      type: "opened",
      chat: chat([{ role: "user", content: "Hi" }]),
    });
    expect(state.status).toBe("ready");
    expect(state.chatId).toBe("chat-1");
    expect(state.items).toMatchObject([{ kind: "user", text: "Hi" }]);
  });

  it("records a failure to open the chat", () => {
    const state = chatReducer(initialChatState, { type: "openFailed", message: "Nope" });
    expect(state).toMatchObject({ status: "failed", loadError: "Nope" });
  });

  it("adds the user's message and becomes busy when a turn starts", () => {
    const state = chatReducer(ready(), { type: "turnStarted", text: "Hello" });
    expect(state.status).toBe("streaming");
    expect(state.items).toMatchObject([{ kind: "user", text: "Hello" }]);
    expect(state.turn).toEqual({ tools: [], failed: false });
  });

  it("ignores a second turn while one is running", () => {
    const busy = chatReducer(ready(), { type: "turnStarted", text: "one" });
    expect(chatReducer(busy, { type: "turnStarted", text: "two" })).toBe(busy);
  });

  it("merges consecutive text events into one assistant message", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "session", session_id: "sdk-1" } },
      { type: "event", event: { type: "text", text: "First." } },
      { type: "event", event: { type: "text", text: "Second." } },
    );
    expect(state.items).toHaveLength(2);
    expect(state.items[1]).toMatchObject({ kind: "assistant", text: "First.\n\nSecond." });
  });

  it("tracks a tool call from running to done and starts a new text block after it", () => {
    let state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "text", text: "Let me save that." } },
      {
        type: "event",
        event: { type: "tool_use", tool: "save_project_profile", input: { profile: { a: 1 } } },
      },
    );
    expect(state.items[2]).toMatchObject({
      kind: "tool",
      tool: "save_project_profile",
      status: "running",
      input: { profile: { a: 1 } },
    });
    state = run(
      state,
      {
        type: "event",
        event: {
          type: "tool_result",
          tool: "save_project_profile",
          text: "Project profile saved.",
        },
      },
      { type: "event", event: { type: "text", text: "Done." } },
    );
    expect(state.items.map((item) => item.kind)).toEqual([
      "user",
      "assistant",
      "tool",
      "assistant",
    ]);
    expect(state.items[2]).toMatchObject({ status: "done", result: "Project profile saved." });
    expect(state.turn?.tools).toEqual(["save_project_profile"]);
  });

  it("matches a result to the most recent unfinished call of the same tool", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "tool_use", tool: "WebFetch", input: { url: "a" } } },
      { type: "event", event: { type: "tool_use", tool: "WebSearch", input: { query: "q" } } },
      { type: "event", event: { type: "tool_use", tool: "WebFetch", input: { url: "b" } } },
      {
        type: "event",
        event: { type: "tool_result", tool: "WebFetch", text: "B", is_error: true },
      },
      { type: "event", event: { type: "tool_result", tool: "WebFetch", text: "A" } },
    );
    expect(state.items.slice(1)).toMatchObject([
      { input: { url: "a" }, status: "done", result: "A" },
      { tool: "WebSearch", status: "running" },
      { input: { url: "b" }, status: "error", result: "B" },
    ]);
  });

  it("falls back to the oldest unfinished call when the result names no tool", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "tool_use", tool: "Read" } },
      { type: "event", event: { type: "tool_result", text: "contents" } },
    );
    expect(state.items[1]).toMatchObject({ status: "done", result: "contents" });
  });

  it("shows notices and errors as their own items", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "notice", text: "A new conversation was started." } },
      { type: "event", event: { type: "error", text: "Claude is not configured." } },
      { type: "event", event: { type: "done", is_error: true, text: "Claude is not configured." } },
    );
    expect(state.items.slice(1)).toMatchObject([
      { kind: "notice", text: "A new conversation was started." },
      { kind: "error", text: "Claude is not configured." },
    ]);
    expect(state.turn?.failed).toBe(true);
  });

  it("shows the text of a failed `done` when no error event came before it", () => {
    const state = run(chatReducer(ready(), { type: "turnStarted", text: "Hi" }), {
      type: "event",
      event: { type: "done", is_error: true, text: "Rate limited" },
    });
    expect(state.items[1]).toMatchObject({ kind: "error", text: "Rate limited" });
  });

  it("ignores event types it does not know", () => {
    const busy = chatReducer(ready(), { type: "turnStarted", text: "Hi" });
    expect(chatReducer(busy, { type: "event", event: { type: "heartbeat" } })).toBe(busy);
  });

  it("returns to ready when the turn ends and marks unfinished tools as interrupted", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "tool_use", tool: "WebFetch" } },
      { type: "turnEnded" },
    );
    expect(state.status).toBe("ready");
    expect(state.turn).toBeNull();
    expect(state.items[1]).toMatchObject({ kind: "tool", status: "interrupted" });
  });

  it("adds an error and returns to ready when the connection fails mid-turn", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "text", text: "Partial" } },
      { type: "turnEnded", error: "The connection was lost." },
    );
    expect(state.status).toBe("ready");
    expect(state.items.map((item) => item.kind)).toEqual(["user", "assistant", "error"]);
  });

  it("gives every item a unique id", () => {
    const state = run(
      chatReducer(ready(), { type: "turnStarted", text: "Hi" }),
      { type: "event", event: { type: "text", text: "A" } },
      { type: "event", event: { type: "tool_use", tool: "x" } },
      { type: "event", event: { type: "text", text: "B" } },
      { type: "turnEnded" },
      { type: "turnStarted", text: "Again" },
    );
    const ids = state.items.map((item) => item.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("busyElsewhere", () => {
  it("is set when the chat opens while the server is still running a turn", () => {
    const state = chatReducer(initialChatState, {
      type: "opened",
      chat: { ...chat([]), status: "running" },
    });
    expect(state.busyElsewhere).toBe(true);
    expect(chatReducer(state, { type: "turnStarted", text: "Hi" }).busyElsewhere).toBe(false);
  });
});
