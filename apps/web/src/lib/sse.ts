/**
 * Parser for the chat's server-sent events.
 *
 * The API streams `data: {json}` blocks separated by a blank line. A network chunk can end in the
 * middle of an event or carry several events, so the parser keeps the unfinished tail between
 * calls.
 *
 * The event shape is declared here by hand because a streamed response has no schema in the API's
 * OpenAPI document. It mirrors `AgentEvent.as_dict()` in apps/api/src/vmp/agents/runner.py.
 */
export type AgentEventType =
  "session" | "text" | "tool_use" | "tool_result" | "notice" | "error" | "done";

export interface AgentEvent {
  /** One of `AgentEventType`; unknown types are passed through so the UI can ignore them. */
  type: AgentEventType | (string & {});
  text?: string;
  session_id?: string;
  tool?: string;
  input?: Record<string, unknown>;
  is_error?: boolean;
  error_kind?: string;
}

export interface SseParser {
  /** Feed decoded text. Returns the events completed by this chunk. */
  push(chunk: string): AgentEvent[];
  /** Call at the end of the stream: returns an event left without its closing blank line. */
  flush(): AgentEvent[];
}

function toEvent(data: string): AgentEvent {
  try {
    const value: unknown = JSON.parse(data);
    if (typeof value === "object" && value !== null && "type" in value) {
      const type = (value as { type: unknown }).type;
      if (typeof type === "string") return value as AgentEvent;
    }
  } catch {
    // fall through to the error event
  }
  return { type: "error", text: "The server sent a malformed event.", error_kind: "malformed" };
}

export function createSseParser(): SseParser {
  let buffer = "";
  let dataLines: string[] = [];

  function dispatch(out: AgentEvent[]) {
    if (dataLines.length === 0) return;
    out.push(toEvent(dataLines.join("\n")));
    dataLines = [];
  }

  function readLine(line: string, out: AgentEvent[]) {
    if (line === "") return dispatch(out);
    if (line.startsWith(":")) return; // comment, used as a keep-alive
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    if (field !== "data") return; // event, id, retry: not used by our API
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    dataLines.push(value);
  }

  return {
    push(chunk) {
      const out: AgentEvent[] = [];
      buffer += chunk;
      for (;;) {
        const newline = buffer.indexOf("\n");
        if (newline === -1) break;
        let line = buffer.slice(0, newline);
        if (line.endsWith("\r")) line = line.slice(0, -1);
        buffer = buffer.slice(newline + 1);
        readLine(line, out);
      }
      return out;
    },
    flush() {
      const out: AgentEvent[] = [];
      if (buffer !== "") {
        readLine(buffer.endsWith("\r") ? buffer.slice(0, -1) : buffer, out);
        buffer = "";
      }
      dispatch(out);
      return out;
    },
  };
}

/** Reads a response body and yields each event as soon as its bytes have arrived. */
export async function* readSseStream(body: ReadableStream<Uint8Array>): AsyncGenerator<AgentEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const parser = createSseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      yield* parser.push(decoder.decode(value, { stream: true }));
    }
    yield* parser.push(decoder.decode());
    yield* parser.flush();
  } finally {
    reader.releaseLock();
  }
}
