import { createSseParser, readSseStream } from "./sse";

function streamOf(chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  });
}

async function collect<T>(source: AsyncIterable<T>): Promise<T[]> {
  const out: T[] = [];
  for await (const item of source) out.push(item);
  return out;
}

describe("createSseParser", () => {
  it("parses one complete event", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"type":"text","text":"Hello"}\n\n')).toEqual([
      { type: "text", text: "Hello" },
    ]);
  });

  it("returns several events that arrive in one chunk", () => {
    const parser = createSseParser();
    const events = parser.push(
      'data: {"type":"session","session_id":"s1"}\n\ndata: {"type":"text","text":"A"}\n\ndata: {"type":"done"}\n\n',
    );
    expect(events.map((e) => e.type)).toEqual(["session", "text", "done"]);
  });

  it("joins an event that is split across chunks", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"type":"te')).toEqual([]);
    expect(parser.push('xt","text":"Hel')).toEqual([]);
    expect(parser.push('lo"}\n')).toEqual([]);
    expect(parser.push("\n")).toEqual([{ type: "text", text: "Hello" }]);
  });

  it("handles a chunk that ends one event and starts the next", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"type":"text","text":"A"}\n\ndata: {"type":"te')).toEqual([
      { type: "text", text: "A" },
    ]);
    expect(parser.push('xt","text":"B"}\n\n')).toEqual([{ type: "text", text: "B" }]);
  });

  it("accepts CRLF line endings, even when the pair is split across chunks", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"type":"done"}\r')).toEqual([]);
    expect(parser.push("\n\r\n")).toEqual([{ type: "done" }]);
  });

  it("joins multi-line data fields and ignores comments and other fields", () => {
    const parser = createSseParser();
    const events = parser.push(
      ': keep-alive\n\nevent: message\nid: 7\ndata: {"type":"text",\ndata: "text":"A"}\n\n',
    );
    expect(events).toEqual([{ type: "text", text: "A" }]);
  });

  it("accepts a data field without the optional space", () => {
    const parser = createSseParser();
    expect(parser.push('data:{"type":"done"}\n\n')).toEqual([{ type: "done" }]);
  });

  it("reports malformed JSON as an error event instead of throwing", () => {
    const parser = createSseParser();
    const events = parser.push('data: {not json\n\ndata: {"type":"done"}\n\n');
    expect(events).toHaveLength(2);
    expect(events[0]?.type).toBe("error");
    expect(events[1]).toEqual({ type: "done" });
  });

  it("reports a payload without a type as an error event", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"text":"x"}\n\n')[0]?.type).toBe("error");
  });

  it("flushes a final event that has no trailing blank line", () => {
    const parser = createSseParser();
    expect(parser.push('data: {"type":"done"}')).toEqual([]);
    expect(parser.flush()).toEqual([{ type: "done" }]);
    expect(parser.flush()).toEqual([]);
  });
});

describe("readSseStream", () => {
  it("decodes bytes, including a multi-byte character split across chunks", async () => {
    const bytes = new TextEncoder().encode(
      'data: {"type":"text","text":"café ☕"}\n\ndata: {"type":"done"}\n\n',
    );
    const cut = bytes.indexOf(0xe2) + 1; // inside the three-byte "☕"
    const events = await collect(
      readSseStream(
        streamOf([bytes.slice(0, cut), bytes.slice(cut, cut + 1), bytes.slice(cut + 1)]),
      ),
    );
    expect(events).toEqual([{ type: "text", text: "café ☕" }, { type: "done" }]);
  });

  it("yields events as they arrive, before the stream ends", async () => {
    const encoder = new TextEncoder();
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const stream = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) });
    const iterator = readSseStream(stream)[Symbol.asyncIterator]();

    controller.enqueue(encoder.encode('data: {"type":"text","text":"first"}\n\n'));
    expect((await iterator.next()).value).toEqual({ type: "text", text: "first" });

    controller.enqueue(encoder.encode('data: {"type":"done"}\n\n'));
    controller.close();
    expect((await iterator.next()).value).toEqual({ type: "done" });
    expect((await iterator.next()).done).toBe(true);
  });
});
