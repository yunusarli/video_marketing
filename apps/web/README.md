# @vmp/web

The dashboard: Next.js (App Router), TypeScript, Tailwind CSS. It talks only to our API
(`apps/api`) and holds no secrets.

## Commands

Run from the repository root (`pnpm --filter @vmp/web <script>`) or from this folder (`pnpm <script>`).

| Script           | Does                                                                                     |
| ---------------- | ---------------------------------------------------------------------------------------- |
| `dev`            | Development server on http://localhost:3000. The API must run on port 8000 (`just api`). |
| `build`, `start` | Production build, and serving it.                                                        |
| `lint`           | ESLint (no warnings allowed) and a Prettier check.                                       |
| `typecheck`      | `tsc --noEmit`.                                                                          |
| `test`           | Vitest with Testing Library, once. `test:watch` keeps running.                           |
| `format`         | Prettier, writing.                                                                       |
| `gen:api`        | Regenerates `openapi.json` and `src/lib/api-types.ts` from the backend.                  |

## Layout

```text
src/app/                 Routes only: thin files that hand over to a feature component
  (app)/                 Everything behind the login, wrapped in the app shell
  login/
  api/chats/[sessionId]/messages/route.ts   The one proxied call that is not a rewrite (see Streaming)
src/proxy.ts             Redirects visitors without a session cookie to /login
src/features/            Page-level components, by area (auth, projects, notifications)
src/components/chat/     <AgentChat>, its state reducer, tool wording, markdown
src/components/shell/    Sidebar, breadcrumb, top bar
src/components/ui/       Buttons, fields, cards, badges, section tabs
src/lib/api.ts           Typed client and one function per API call
src/lib/api-types.ts     Generated. Never edit by hand
src/lib/navigation.ts    Sections, sidebar entries and the breadcrumb, as data
src/lib/sse.ts           Parser for the chat's server-sent events
src/test/                Test helpers: fetch mock, navigation mock, fixtures
```

## API types

Types are generated, never hand-written. After the backend's request or response models change:

```sh
pnpm --filter @vmp/web gen:api
```

It needs `uv` and the API's dependencies (`just setup`). Commit both generated files. Two things the
schema cannot describe are declared by hand, next to the code that checks them at runtime: the
chat's streamed events (`src/lib/sse.ts`) and the body of `/api/notifications/unread-count`, which
has no response model (`readCount` in `src/lib/api.ts`).

## Same-origin API

The browser calls `/api/...` on the web origin; Next forwards it to the backend at `API_URL`
(default `http://localhost:8000`). The session cookie is therefore first-party and no CORS is
involved.

## Streaming

A chat reply is a stream of server-sent events. Through the rewrite it does **not** arrive
incrementally: Next gzips rewritten responses and the compressor holds everything until the end
(measured with a backend that sends one event every 400 ms: all of them arrived together after
2.5 s; with `Accept-Encoding: identity` they arrived one by one). So
`POST /api/chats/{id}/messages` has its own route handler that pipes the body through and sets
`Cache-Control: no-cache, no-transform`, which switches the compression off for that response.
The rewrite is registered as a `fallback` rewrite so that route handlers win over it.

If a reverse proxy is put in front of Next in production, it must not buffer this path either
(the handler also sends `X-Accel-Buffering: no` for nginx).

## Gotchas

- `API_URL` is read in two places: `next.config.ts` (the rewrite, fixed at **build** time for
  `next start`) and the streaming route handler (read at run time). Set it for both `build` and
  `start`.
- Next.js 16 renamed middleware to "proxy": the file is `src/proxy.ts`.
- The proxy only checks that the `vmp_session` cookie exists. The API verifies it; on a 401 the
  client redirects to `/login` (`sessionGuard` in `src/lib/api.ts`).
- Asset images come from signed, expiring URLs returned by the API (in development they point
  straight at the API's port), so they use a plain `<img>`, not `next/image`.
- jsdom is pinned to v26: newer versions need a newer Node than 22.14.
- TypeScript is pinned below 6.1 and ESLint to v9 because `eslint-config-next` requires it.

## Adding a page

1. Create the route under `src/app/(app)/...`, following Project → Profile → Format in the URL.
2. Add its entry in `src/lib/navigation.ts` (or switch a `planned` entry to `ready`). Tabs, sidebar
   and breadcrumb pick it up.
3. Put the page's component in `src/features/<area>/` and add its API calls to `src/lib/api.ts`.
4. For an agent chat, render `<AgentChat role="..." scope={{ ... }} onTurnComplete={...} />`.
