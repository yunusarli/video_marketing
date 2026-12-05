/**
 * Streams a chat reply from the API to the browser.
 *
 * Every other /api call goes through the rewrite in next.config.ts. This one cannot: Next
 * compresses rewritten responses, and gzip holds the bytes back until the reply is complete, so
 * the events would arrive all at once at the end (measured: see README, "Streaming"). A route
 * handler takes precedence over the rewrite, and `no-transform` tells Next and any proxy in front
 * of it to pass each chunk on untouched.
 */
const apiUrl = () => (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export const dynamic = "force-dynamic";

export async function POST(
  request: Request,
  { params }: { params: Promise<{ sessionId: string }> },
): Promise<Response> {
  const { sessionId } = await params;
  let upstream: Response;
  try {
    upstream = await fetch(`${apiUrl()}/api/chats/${encodeURIComponent(sessionId)}/messages`, {
      method: "POST",
      headers: {
        "Content-Type": request.headers.get("content-type") ?? "application/json",
        Accept: "text/event-stream",
        Cookie: request.headers.get("cookie") ?? "",
      },
      body: await request.text(),
      // Leaving the page cancels this request; the API still finishes and stores the turn.
      signal: request.signal,
      cache: "no-store",
    });
  } catch {
    return Response.json({ detail: "The API could not be reached." }, { status: 502 });
  }

  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type": upstream.headers.get("content-type") ?? "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
