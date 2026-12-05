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
src/features/            Page-level components, by area: auth, projects, profiles, formats,
                         research (findings), approvals, dashboard, notifications, navigation
src/components/chat/     <AgentChat>, its state reducer, tool wording, markdown
src/components/shell/    Sidebar, breadcrumb, top bar
src/components/ui/       Buttons, fields, cards, badges, section tabs, tables, confirm button
src/lib/api.ts           Typed client and one function per API call
src/lib/api-types.ts     Generated. Never edit by hand
src/lib/api-shapes.ts    The only hand-written response shapes (see API types)
src/lib/use-action.ts    Runs a button's API call: busy state and the API's refusal message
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

A third exception lives in ONE file, `src/lib/api-shapes.ts`. Some endpoints return a plain
dictionary, so the schema types them as `{[key: string]: unknown}`. Their shapes are copied there
by hand from what the Python returns, and `shaped<T>()` in `src/lib/api.ts` applies them:

| Endpoint                          | Copied from (under `apps/api/src/vmp/`)   |
| --------------------------------- | ----------------------------------------- |
| `GET /api/profiles/{id}/accounts` | `api/profiles.py`, `account_status`       |
| `GET /api/profiles/{id}/schedule` | `api/profiles.py`, `schedule`             |
| `GET /api/voices`                 | `clients/elevenlabs.py`, `list_voices`    |
| `GET /api/profiles/{id}/metrics`  | `analytics/ranking.py`, `profile_metrics` |
| `GET /api/formats/{id}/metrics`   | `api/formats.py`, `format_metrics`        |
| `GET /api/dashboard`              | `api/research.py`, `dashboard`            |

The same file reads the free-form JSON columns (a format's `definition`, a video's `review`, a
weekly report's `rankings` and `decisions`) through `read*` functions that accept anything and keep
what fits. Regenerating the types does not update this file: when one of those Python functions
changes its keys, change `api-shapes.ts` in the same commit. Giving these endpoints a response
model in the API would let this file shrink.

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
- Notifications link to `/profiles/{id}`, `/formats/{id}` and `/videos/{id}` (the API writes those
  links). `ShortLink` (`src/features/navigation/`) looks the thing up and replaces the URL with the
  full Project → Profile → Format path.
- Pages poll only while something is moving: the videos list while a video is in production or
  being posted (5 s), approvals while a format is being built (10 s). Schedule and dashboard
  refresh every minute.
- "Publish now" posts to the real accounts. It always asks for a second click; tests never reach
  a real API (`mockApi`).
- jsdom is pinned to v26: newer versions need a newer Node than 22.14.
- TypeScript is pinned below 6.1 and ESLint to v9 because `eslint-config-next` requires it.

## Pages

```text
/projects                                            Projects, new project, profiles at a glance
/approvals                                           Proposals, builds in progress, formats to approve
/notifications
/projects/[projectId]                                Overview · assets · intake · competitors · profiles
/projects/[projectId]/profiles/[profileId]           Formats (+ accounts, posting, settings) ·
                                                     schedule · research · reports
…/profiles/[profileId]/formats/[formatId]            Videos · hooks · template · chat
/profiles/[id][/section], /formats/[id], /videos/[id]   Forwarders, not pages (see Gotchas)
```

Each level has a frame (header and tabs) in its layout. Inside a profile the project's frame steps
aside, and inside a format the profile's does, so one header shows at a time; the breadcrumb leads
back up.

## Adding a page

1. Create the route under `src/app/(app)/...`, following Project → Profile → Format in the URL.
2. Add its entry in `src/lib/navigation.ts` (or switch a `planned` entry to `ready`). Tabs, sidebar
   and breadcrumb pick it up.
3. Put the page's component in `src/features/<area>/` and add its API calls to `src/lib/api.ts`.
4. For an agent chat, render `<AgentChat role="..." scope={{ ... }} onTurnComplete={...} />`.
