import { vi } from "vitest";

import type { AgentEvent } from "@/lib/sse";

/**
 * Replaces `fetch` with a table of routes, so tests exercise the real API client and stop at
 * the network boundary.
 *
 *   const api = mockApi({
 *     "GET /api/projects": [project],                       // plain data → 200 JSON
 *     "POST /api/projects": ({ body }) => json({ ...project, ...body }, 201),
 *   });
 *   expect(api.calls("POST /api/projects")[0]?.body).toEqual({ ... });
 *
 * A request with no matching route answers 500 and is listed in `api.unhandled`.
 */
export interface MockCall {
  method: string;
  path: string;
  url: URL;
  /** Parsed JSON, a FormData, or undefined. */
  body: unknown;
  headers: Headers;
}

export type MockHandler = (call: MockCall) => Response | Promise<Response>;
export type MockRoutes = Record<string, MockHandler | object | null>;

export function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export const noContent = () => new Response(null, { status: 204 });

export const apiError = (status: number, detail: string) => json({ detail }, status);

const encoder = new TextEncoder();
const frame = (event: AgentEvent) => encoder.encode(`data: ${JSON.stringify(event)}\n\n`);

/** A complete streamed reply. */
export function sse(events: AgentEvent[]): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      events.forEach((event) => controller.enqueue(frame(event)));
      controller.close();
    },
  });
  return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
}

/** A streamed reply the test feeds by hand, to observe the UI between events. */
export function sseControlled() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) });
  return {
    response: new Response(body, { headers: { "Content-Type": "text/event-stream" } }),
    send: (event: AgentEvent) => controller.enqueue(frame(event)),
    close: () => controller.close(),
    fail: () => controller.error(new TypeError("network error")),
  };
}

async function readBody(request: Request): Promise<unknown> {
  const type = request.headers.get("content-type") ?? "";
  if (type.includes("application/json")) return request.json();
  if (type.includes("multipart/form-data")) return request.formData();
  const text = await request.text();
  return text === "" ? undefined : text;
}

export function mockApi(routes: MockRoutes) {
  const table: MockRoutes = { ...routes };
  const log: MockCall[] = [];
  const unhandled: string[] = [];

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = new Request(input, init);
    const url = new URL(request.url);
    const key = `${request.method} ${url.pathname}`;
    const call: MockCall = {
      method: request.method,
      path: url.pathname,
      url,
      body: await readBody(request),
      headers: request.headers,
    };
    log.push(call);
    if (!(key in table)) {
      unhandled.push(key);
      return apiError(500, `No mock for ${key}`);
    }
    const route = table[key];
    return typeof route === "function" ? (route as MockHandler)(call) : json(route);
  });
  vi.stubGlobal("fetch", fetchMock);

  return {
    fetch: fetchMock,
    unhandled,
    /** Calls made so far, optionally only those to one route ("GET /api/projects"). */
    calls: (key?: string) => log.filter((call) => !key || `${call.method} ${call.path}` === key),
    /** Adds or replaces routes after the fact. */
    set: (more: MockRoutes) => void Object.assign(table, more),
  };
}
