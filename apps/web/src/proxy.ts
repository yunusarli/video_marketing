import { NextResponse, type NextRequest } from "next/server";

/** Name of the session cookie set by the API (apps/api/src/vmp/security.py). */
const SESSION_COOKIE = "vmp_session";

/**
 * Sends visitors without a session cookie to /login, remembering where they were going.
 *
 * This only checks that the cookie is present: the API is what verifies it. A stale cookie gets
 * past here, the first API call answers 401, and the client then redirects (src/lib/api.ts).
 * (Next.js 16 calls this file "proxy"; it is what earlier versions called middleware.)
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();
  const login = new URL("/login", request.url);
  const { pathname, search } = request.nextUrl;
  if (pathname !== "/") login.searchParams.set("next", pathname + search);
  return NextResponse.redirect(login);
}

export const config = {
  // Everything except the API (it answers 401 itself), the login page, Next's own files and
  // files with an extension.
  matcher: ["/((?!api/|login|_next/|.*\\.[a-zA-Z0-9]+$).*)"],
};
