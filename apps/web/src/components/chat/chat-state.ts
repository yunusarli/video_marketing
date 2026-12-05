/**
 * State of one agent chat: the visible items and whether a turn is running.
 *
 * Kept as a pure reducer so the streaming logic is testable without React. The component feeds it
 * the stored history once (`opened`) and then one action per server-sent event.
 */
import type { ChatDetail } from "@/lib/api";
import type { AgentEvent } from "@/lib/sse";

export type ToolStatus = "running" | "done" | "error" | "interrupted";

export type ChatItem =
  | { kind: "user"; id: string; text: string }
  | { kind: "assistant"; id: string; text: string }
  | {
      kind: "tool";
      id: string;
      tool: string;
      input: Record<string, unknown>;
      status: ToolStatus;
      result: string;
    }
  | { kind: "notice"; id: string; text: string }
  | { kind: "error"; id: string; text: string };

/** What happened during the turn in progress; handed to `onTurnComplete` when it ends. */
export interface TurnSummary {
  /** Names of the tools the agent called, in order, with repeats. */
  tools: string[];
  /** True when the turn reported an error. */
  failed: boolean;
}

export interface ChatState {
  status: "loading" | "failed" | "ready" | "streaming";
  chatId: string | null;
  loadError: string;
  items: ChatItem[];
  turn: TurnSummary | null;
  /** True when the server says a turn was already running when the chat was opened. */
  busyElsewhere: boolean;
  /** Counter behind the ids of items created on the client. */
  seq: number;
}

export type ChatAction =
  | { type: "reset" }
  | { type: "opened"; chat: ChatDetail }
  | { type: "openFailed"; message: string }
  | { type: "turnStarted"; text: string }
  | { type: "event"; event: AgentEvent }
  | { type: "turnEnded"; error?: string };

export const initialChatState: ChatState = {
  status: "loading",
  chatId: null,
  loadError: "",
  items: [],
  turn: null,
  busyElsewhere: false,
  seq: 0,
};

export const emptyTurn: TurnSummary = { tools: [], failed: false };

/** Folds one event into the summary of the turn. Returns the same object when nothing changed. */
export function accumulateTurn(turn: TurnSummary, event: AgentEvent): TurnSummary {
  if (event.type === "tool_use") return { ...turn, tools: [...turn.tools, event.tool ?? ""] };
  if (event.type === "error" || (event.type === "done" && event.is_error)) {
    return turn.failed ? turn : { ...turn, failed: true };
  }
  return turn;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Stored messages → items. A stored assistant message keeps its tool calls in `events`. */
export function itemsFromHistory(messages: ChatDetail["messages"]): ChatItem[] {
  const items: ChatItem[] = [];
  for (const message of messages) {
    if (message.role === "user") {
      items.push({ kind: "user", id: message.id, text: message.content });
    } else if (message.role === "assistant") {
      message.events.forEach((raw, index) => {
        if (!isRecord(raw) || typeof raw.tool !== "string") return;
        items.push({
          kind: "tool",
          id: `${message.id}:tool:${index}`,
          tool: raw.tool,
          input: isRecord(raw.input) ? raw.input : {},
          status: raw.is_error === true ? "error" : "done",
          result: typeof raw.result === "string" ? raw.result : "",
        });
      });
      if (message.content) items.push({ kind: "assistant", id: message.id, text: message.content });
    } else if (message.content.startsWith("Error: ")) {
      items.push({ kind: "error", id: message.id, text: message.content.slice("Error: ".length) });
    } else if (message.content) {
      items.push({ kind: "notice", id: message.id, text: message.content });
    }
  }
  return items;
}

function append(state: ChatState, make: (id: string) => ChatItem): ChatState {
  return { ...state, items: [...state.items, make(`local:${state.seq}`)], seq: state.seq + 1 };
}

function applyEvent(state: ChatState, event: AgentEvent): ChatState {
  const before = state.turn ?? emptyTurn;
  const turn = accumulateTurn(before, event);
  const text = event.text ?? "";
  switch (event.type) {
    case "text": {
      if (!text) return state;
      const last = state.items.at(-1);
      if (last?.kind === "assistant" && last.id.startsWith("local:")) {
        const merged = { ...last, text: `${last.text}\n\n${text}` };
        return { ...state, items: [...state.items.slice(0, -1), merged] };
      }
      return append(state, (id) => ({ kind: "assistant", id, text }));
    }
    case "tool_use": {
      const tool = event.tool ?? "";
      const next = append(state, (id) => ({
        kind: "tool",
        id,
        tool,
        input: event.input ?? {},
        status: "running",
        result: "",
      }));
      return { ...next, turn };
    }
    case "tool_result": {
      const running = (item: ChatItem) => item.kind === "tool" && item.status === "running";
      let index = event.tool
        ? state.items.findLastIndex(
            (item) => running(item) && item.kind === "tool" && item.tool === event.tool,
          )
        : -1;
      if (index === -1) index = state.items.findIndex(running);
      const target = state.items[index];
      if (!target || target.kind !== "tool") return state;
      const items = [...state.items];
      items[index] = { ...target, status: event.is_error ? "error" : "done", result: text };
      return { ...state, items };
    }
    case "notice":
      return text ? append(state, (id) => ({ kind: "notice", id, text })) : state;
    case "error": {
      const next = append(state, (id) => ({
        kind: "error",
        id,
        text: text || "The agent reported an error.",
      }));
      return { ...next, turn };
    }
    case "done": {
      if (!event.is_error) return state;
      if (before.failed) return state; // the error event before it already said why
      const next = append(state, (id) => ({
        kind: "error",
        id,
        text: text || "The agent stopped with an error.",
      }));
      return { ...next, turn };
    }
    default:
      return state; // `session` and anything added later
  }
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "reset":
      return initialChatState;
    case "opened":
      return {
        ...initialChatState,
        status: "ready",
        chatId: action.chat.id,
        busyElsewhere: action.chat.status === "running",
        items: itemsFromHistory(action.chat.messages),
      };
    case "openFailed":
      return { ...initialChatState, status: "failed", loadError: action.message };
    case "turnStarted": {
      if (state.status !== "ready") return state;
      const next = append(state, (id) => ({ kind: "user", id, text: action.text }));
      return { ...next, status: "streaming", busyElsewhere: false, turn: emptyTurn };
    }
    case "event":
      return state.status === "streaming" ? applyEvent(state, action.event) : state;
    case "turnEnded": {
      if (state.status !== "streaming") return state;
      let next: ChatState = {
        ...state,
        items: state.items.map((item) =>
          item.kind === "tool" && item.status === "running"
            ? { ...item, status: "interrupted" }
            : item,
        ),
      };
      const error = action.error;
      if (error) next = append(next, (id) => ({ kind: "error", id, text: error }));
      return { ...next, status: "ready", turn: null };
    }
  }
}
