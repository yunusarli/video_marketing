// @vitest-environment node
import { POST } from "./route";

const params = { params: Promise.resolve({ sessionId: "chat-1" }) };

function request() {
  return new Request("http://localhost:3000/api/chats/chat-1/messages", {
    method: "POST",
    headers: { "Content-Type": "application/json", Cookie: "vmp_session=abc" },
    body: JSON.stringify({ text: "Hi" }),
  });
}

describe("POST /api/chats/[sessionId]/messages", () => {
  it("forwards the message and the session cookie to the API", async () => {
    const upstream = vi.fn<typeof fetch>(
      async () =>
        new Response('data: {"type":"done"}\n\n', {
          headers: { "Content-Type": "text/event-stream; charset=utf-8" },
        }),
    );
    vi.stubGlobal("fetch", upstream);
    vi.stubEnv("API_URL", "http://api.internal:9000/");

    const response = await POST(request(), params);

    const [url, init] = upstream.mock.calls[0]!;
    expect(url).toBe("http://api.internal:9000/api/chats/chat-1/messages");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe('{"text":"Hi"}');
    expect(new Headers(init?.headers).get("cookie")).toBe("vmp_session=abc");
    expect(await response.text()).toBe('data: {"type":"done"}\n\n');
    vi.unstubAllEnvs();
  });

  it("marks the reply as not to be compressed or buffered", async () => {
    const upstream = new Response("data: {}\n\n", {
      headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" },
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => upstream),
    );
    const response = await POST(request(), params);
    expect(response.headers.get("cache-control")).toContain("no-transform");
    expect(response.headers.get("x-accel-buffering")).toBe("no");
    expect(response.headers.get("content-type")).toContain("text/event-stream");
  });

  it("hands each chunk on as it arrives instead of waiting for the end", async () => {
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(body)),
    );
    const response = await POST(request(), params);
    const reader = response.body!.getReader();

    controller.enqueue(new TextEncoder().encode("first"));
    expect(new TextDecoder().decode((await reader.read()).value)).toBe("first");
    controller.enqueue(new TextEncoder().encode("second"));
    expect(new TextDecoder().decode((await reader.read()).value)).toBe("second");
    controller.close();
    expect((await reader.read()).done).toBe(true);
  });

  it("passes the API's status and error body through", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ detail: "Not logged in" }, { status: 401 })),
    );
    const response = await POST(request(), params);
    expect(response.status).toBe(401);
    expect(response.headers.get("content-type")).toContain("application/json");
    expect(await response.json()).toEqual({ detail: "Not logged in" });
  });

  it("answers 502 when the API cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    const response = await POST(request(), params);
    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ detail: "The API could not be reached." });
  });
});
