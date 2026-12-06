/**
 * Typed client for our API. Every type here comes from `api-types.ts`, which is generated from
 * the backend's OpenAPI schema (`pnpm gen:api`). Do not hand-write request or response types.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type {
  AccountStatus,
  Dashboard,
  FormatMetrics,
  ProfileMetrics,
  Schedule,
  Voice,
} from "./api-shapes";
import type { components, paths } from "./api-types";

type Schemas = components["schemas"];

export type User = Schemas["UserOut"];
export type Project = Schemas["ProjectOut"];
/** The app info of the project form. The repository has its own form and calls. */
export type ProjectInput = Omit<Schemas["ProjectIn"], "repo_url" | "repo_branch">;
export type ProjectPatch = Schemas["ProjectPatch"];
export type Asset = Schemas["AssetOut"];
export type Notification = Schemas["NotificationOut"];
export type ChatDetail = Schemas["ChatOut"];
export type ChatMessage = Schemas["MessageOut"];
export type ChatOpen = Schemas["ChatOpen"];
export type Profile = Schemas["ProfileOut"];
export type ProfileInput = Schemas["ProfileIn"];
export type ProfilePatch = Schemas["ProfilePatch"];
export type Format = Schemas["FormatOut"];
export type FormatInput = Schemas["FormatIn"];
export type FormatPatch = Schemas["FormatPatch"];
export type TemplateVersion = Schemas["VersionOut"];
export type Hook = Schemas["HookOut"];
export type HookInput = Schemas["HookIn"];
export type HookPatch = Schemas["HookPatch"];
export type Video = Schemas["VideoOut"];
export type VideoPost = Schemas["PostOut"];
export type Finding = Schemas["FindingOut"];
export type WeeklyReport = Schemas["ReportOut"];
export type Approval = Schemas["ApprovalOut"];

export const LOGIN_PATH = "/login";

/** An API call that did not succeed, with a message fit to show to the owner. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Turns FastAPI's error bodies (`{detail: string}` or a validation list) into one sentence. */
export function errorMessage(body: unknown, fallback = "Something went wrong."): string {
  if (typeof body === "string" && body.trim()) return body;
  if (typeof body !== "object" || body === null || !("detail" in body)) return fallback;
  const detail = (body as { detail: unknown }).detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const parts = detail.flatMap((entry: unknown) => {
      if (typeof entry !== "object" || entry === null) return [];
      const { loc, msg } = entry as { loc?: unknown; msg?: unknown };
      if (typeof msg !== "string") return [];
      const field = Array.isArray(loc) ? loc.filter((part) => part !== "body").join(".") : "";
      return [field ? `${field}: ${msg}` : msg];
    });
    if (parts.length > 0) return parts.join("; ");
  }
  return fallback;
}

/** Only same-site paths are accepted as a place to return to after login. */
export function safeNextPath(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return "/projects";
  }
  return next.startsWith(LOGIN_PATH) ? "/projects" : next;
}

/**
 * A full page load instead of a client-side route change. Used when the session starts or ends:
 * it drops every cached response and lets the proxy see the cookie as it now is.
 */
export function hardNavigate(path: string) {
  window.location.assign(path);
}

function redirectToLogin() {
  if (typeof window === "undefined") return;
  const { pathname, search } = window.location;
  if (pathname.startsWith(LOGIN_PATH)) return;
  hardNavigate(`${LOGIN_PATH}?next=${encodeURIComponent(pathname + search)}`);
}

/** A 401 anywhere but the login call means the session ended: go back to the login page. */
const sessionGuard: Middleware = {
  onResponse({ response, schemaPath }) {
    if (response.status === 401 && schemaPath !== "/api/auth/login") redirectToLogin();
  },
};

function baseUrl(): string {
  // The browser talks to its own origin; Next forwards /api to the backend.
  if (typeof window !== "undefined") return window.location.origin;
  return process.env.API_URL ?? "http://localhost:8000";
}

export const api = createClient<paths>({
  baseUrl: baseUrl(),
  credentials: "same-origin",
  // Looked up on every call so tests can replace the global.
  fetch: (request) => globalThis.fetch(request),
});
api.use(sessionGuard);

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Unwraps an openapi-fetch result: returns the data or throws an `ApiError`. */
export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  let result: Result<T>;
  try {
    result = await call;
  } catch {
    throw new ApiError(0, "Could not reach the server. Check your connection and try again.");
  }
  if (!result.response.ok) {
    throw new ApiError(
      result.response.status,
      errorMessage(result.error, `The request failed (${result.response.status}).`),
    );
  }
  return result.data as T;
}

/** The unread-count endpoint declares no response schema, so its body is checked here. */
export function readCount(body: unknown): number {
  if (typeof body === "object" && body !== null && "count" in body) {
    const count = (body as { count: unknown }).count;
    if (typeof count === "number" && Number.isFinite(count)) return count;
  }
  return 0;
}

// ---- Calls, grouped by resource. Components use these rather than `api` directly. ----

export const authApi = {
  login: (body: Schemas["LoginIn"]) => unwrap(api.POST("/api/auth/login", { body })),
  logout: () => unwrap(api.POST("/api/auth/logout")),
  me: () => unwrap(api.GET("/api/auth/me")),
};

export const projectsApi = {
  list: () => unwrap(api.GET("/api/projects")),
  create: (body: ProjectInput) =>
    // The repository fields have defaults on the server.
    unwrap(api.POST("/api/projects", { body: body as Schemas["ProjectIn"] })),
  read: (projectId: string) =>
    unwrap(api.GET("/api/projects/{project_id}", { params: { path: { project_id: projectId } } })),
  update: (projectId: string, body: ProjectPatch) =>
    unwrap(
      api.PATCH("/api/projects/{project_id}", {
        params: { path: { project_id: projectId } },
        body,
      }),
    ),
  fetchRepository: (projectId: string) =>
    unwrap(
      api.POST("/api/projects/{project_id}/repository/fetch", {
        params: { path: { project_id: projectId } },
      }),
    ),
};

export const assetsApi = {
  list: (projectId: string) =>
    unwrap(
      api.GET("/api/projects/{project_id}/assets", {
        params: { path: { project_id: projectId } },
      }),
    ),
  upload: (projectId: string, input: { file: File; kind: string; caption: string }) =>
    unwrap(
      api.POST("/api/projects/{project_id}/assets", {
        params: { path: { project_id: projectId } },
        // The schema types a binary field as `string`; the real value is the File in the form.
        body: { file: input.file.name, kind: input.kind, caption: input.caption },
        bodySerializer: () => {
          const form = new FormData();
          form.append("file", input.file, input.file.name);
          form.append("kind", input.kind);
          form.append("caption", input.caption);
          return form;
        },
      }),
    ),
  remove: (projectId: string, assetId: string) =>
    unwrap(
      api.DELETE("/api/projects/{project_id}/assets/{asset_id}", {
        params: { path: { project_id: projectId, asset_id: assetId } },
      }),
    ),
};

export const notificationsApi = {
  list: () => unwrap(api.GET("/api/notifications")),
  unreadCount: async () => readCount(await unwrap(api.GET("/api/notifications/unread-count"))),
  readAll: () => unwrap(api.POST("/api/notifications/read-all")),
  readOne: (notificationId: string) =>
    unwrap(
      api.POST("/api/notifications/{notification_id}/read", {
        params: { path: { notification_id: notificationId } },
      }),
    ),
};

export const chatsApi = {
  open: (body: ChatOpen) => unwrap(api.POST("/api/chats", { body })),
  read: (chatId: string) =>
    unwrap(api.GET("/api/chats/{session_id}", { params: { path: { session_id: chatId } } })),
  /** Sends a message and returns the reply as a byte stream of server-sent events. */
  async send(
    chatId: string,
    text: string,
    signal?: AbortSignal,
  ): Promise<ReadableStream<Uint8Array>> {
    const body = await unwrap(
      api.POST("/api/chats/{session_id}/messages", {
        params: { path: { session_id: chatId } },
        body: { text },
        parseAs: "stream",
        signal,
      }),
    );
    if (!(body instanceof ReadableStream)) {
      throw new ApiError(0, "The server sent an empty reply.");
    }
    return body as ReadableStream<Uint8Array>;
  },
};

const profileAt = (profileId: string) => ({ params: { path: { profile_id: profileId } } });
const formatAt = (formatId: string) => ({ params: { path: { format_id: formatId } } });
const videoAt = (videoId: string) => ({ params: { path: { video_id: videoId } } });
const hookAt = (hookId: string) => ({ params: { path: { hook_id: hookId } } });

/**
 * Endpoints without a response model are typed as a bare dictionary by the schema. Their shapes
 * are declared by hand in `api-shapes.ts`; this names the one place where that trust is given.
 */
async function shaped<T>(call: Promise<Result<unknown>>): Promise<T> {
  return (await unwrap(call)) as T;
}

export const profilesApi = {
  list: (projectId: string) =>
    unwrap(
      api.GET("/api/projects/{project_id}/profiles", {
        params: { path: { project_id: projectId } },
      }),
    ),
  create: (projectId: string, body: ProfileInput) =>
    unwrap(
      api.POST("/api/projects/{project_id}/profiles", {
        params: { path: { project_id: projectId } },
        body,
      }),
    ),
  read: (profileId: string) => unwrap(api.GET("/api/profiles/{profile_id}", profileAt(profileId))),
  update: (profileId: string, body: ProfilePatch) =>
    unwrap(api.PATCH("/api/profiles/{profile_id}", { ...profileAt(profileId), body })),
  pause: (profileId: string) =>
    unwrap(api.POST("/api/profiles/{profile_id}/pause", profileAt(profileId))),
  resume: (profileId: string) =>
    unwrap(api.POST("/api/profiles/{profile_id}/resume", profileAt(profileId))),
  remove: (profileId: string) =>
    unwrap(api.DELETE("/api/profiles/{profile_id}", profileAt(profileId))),
  accounts: (profileId: string) =>
    shaped<AccountStatus>(api.GET("/api/profiles/{profile_id}/accounts", profileAt(profileId))),
  schedule: (profileId: string, days = 7) =>
    shaped<Schedule>(
      api.GET("/api/profiles/{profile_id}/schedule", {
        params: { path: { profile_id: profileId }, query: { days } },
      }),
    ),
  metrics: (profileId: string) =>
    shaped<ProfileMetrics>(api.GET("/api/profiles/{profile_id}/metrics", profileAt(profileId))),
  reports: (profileId: string) =>
    unwrap(api.GET("/api/profiles/{profile_id}/reports", profileAt(profileId))),
  findings: (profileId: string) =>
    unwrap(api.GET("/api/profiles/{profile_id}/findings", profileAt(profileId))),
};

export const voicesApi = {
  list: () => shaped<Voice[]>(api.GET("/api/voices")),
};

export const formatsApi = {
  list: (profileId: string) =>
    unwrap(api.GET("/api/profiles/{profile_id}/formats", profileAt(profileId))),
  create: (profileId: string, body: FormatInput) =>
    unwrap(api.POST("/api/profiles/{profile_id}/formats", { ...profileAt(profileId), body })),
  read: (formatId: string) => unwrap(api.GET("/api/formats/{format_id}", formatAt(formatId))),
  update: (formatId: string, body: FormatPatch) =>
    unwrap(api.PATCH("/api/formats/{format_id}", { ...formatAt(formatId), body })),
  build: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/build", formatAt(formatId))),
  approve: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/approve", formatAt(formatId))),
  reject: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/reject", formatAt(formatId))),
  retire: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/retire", formatAt(formatId))),
  pause: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/pause", formatAt(formatId))),
  resume: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/resume", formatAt(formatId))),
  versions: (formatId: string) =>
    unwrap(api.GET("/api/formats/{format_id}/versions", formatAt(formatId))),
  restoreVersion: (formatId: string, number: number) =>
    unwrap(
      api.POST("/api/formats/{format_id}/versions/{number}/restore", {
        params: { path: { format_id: formatId, number } },
      }),
    ),
  metrics: (formatId: string) =>
    shaped<FormatMetrics>(api.GET("/api/formats/{format_id}/metrics", formatAt(formatId))),
};

export const hooksApi = {
  list: (formatId: string) => unwrap(api.GET("/api/formats/{format_id}/hooks", formatAt(formatId))),
  create: (formatId: string, body: HookInput) =>
    unwrap(api.POST("/api/formats/{format_id}/hooks", { ...formatAt(formatId), body })),
  update: (hookId: string, body: HookPatch) =>
    unwrap(api.PATCH("/api/hooks/{hook_id}", { ...hookAt(hookId), body })),
  remove: (hookId: string) => unwrap(api.DELETE("/api/hooks/{hook_id}", hookAt(hookId))),
};

export const videosApi = {
  listForFormat: (formatId: string) =>
    unwrap(api.GET("/api/formats/{format_id}/videos", formatAt(formatId))),
  read: (videoId: string) => unwrap(api.GET("/api/videos/{video_id}", videoAt(videoId))),
  sample: (formatId: string) =>
    unwrap(api.POST("/api/formats/{format_id}/videos/sample", formatAt(formatId))),
  retry: (videoId: string) => unwrap(api.POST("/api/videos/{video_id}/retry", videoAt(videoId))),
  publish: (videoId: string) =>
    unwrap(api.POST("/api/videos/{video_id}/publish", videoAt(videoId))),
  remove: (videoId: string) => unwrap(api.DELETE("/api/videos/{video_id}", videoAt(videoId))),
};

export const findingsApi = {
  listForProject: (projectId: string) =>
    unwrap(
      api.GET("/api/projects/{project_id}/findings", {
        params: { path: { project_id: projectId } },
      }),
    ),
  remove: (findingId: string) =>
    unwrap(
      api.DELETE("/api/findings/{finding_id}", { params: { path: { finding_id: findingId } } }),
    ),
};

export const approvalsApi = {
  list: () => unwrap(api.GET("/api/approvals")),
};

export const dashboardApi = {
  read: () => shaped<Dashboard>(api.GET("/api/dashboard")),
};

/** SWR cache keys. One place, so a mutation can refresh exactly what it changed. */
export const keys = {
  me: "me",
  projects: "projects",
  project: (projectId: string) => `projects/${projectId}`,
  assets: (projectId: string) => `projects/${projectId}/assets`,
  notifications: "notifications",
  unreadCount: "notifications/unread-count",
  projectFindings: (projectId: string) => `projects/${projectId}/findings`,
  profiles: (projectId: string) => `projects/${projectId}/profiles`,
  profile: (profileId: string) => `profiles/${profileId}`,
  accounts: (profileId: string) => `profiles/${profileId}/accounts`,
  schedule: (profileId: string) => `profiles/${profileId}/schedule`,
  profileFindings: (profileId: string) => `profiles/${profileId}/findings`,
  profileMetrics: (profileId: string) => `profiles/${profileId}/metrics`,
  reports: (profileId: string) => `profiles/${profileId}/reports`,
  formats: (profileId: string) => `profiles/${profileId}/formats`,
  format: (formatId: string) => `formats/${formatId}`,
  versions: (formatId: string) => `formats/${formatId}/versions`,
  formatMetrics: (formatId: string) => `formats/${formatId}/metrics`,
  hooks: (formatId: string) => `formats/${formatId}/hooks`,
  videos: (formatId: string) => `formats/${formatId}/videos`,
  voices: "voices",
  approvals: "approvals",
  dashboard: "dashboard",
} as const;
