/**
 * Shapes the OpenAPI schema cannot describe, declared by hand. This is the ONLY file where a
 * response shape is written by hand; everything else comes from `api-types.ts`.
 *
 * Two kinds live here:
 *
 * 1. Endpoints that return a plain dictionary (no response model), copied from what the Python
 *    returns. When one of these changes in the backend, change it here in the same commit:
 *      GET /api/profiles/{id}/accounts   apps/api/src/vmp/api/profiles.py   account_status
 *      GET /api/profiles/{id}/schedule   apps/api/src/vmp/api/profiles.py   schedule
 *      GET /api/voices                   apps/api/src/vmp/clients/elevenlabs.py list_voices
 *      GET /api/profiles/{id}/metrics    apps/api/src/vmp/analytics/ranking.py profile_metrics
 *      GET /api/formats/{id}/metrics     apps/api/src/vmp/api/formats.py    format_metrics
 *      GET /api/dashboard                apps/api/src/vmp/api/research.py   dashboard
 *
 * 2. Free-form JSON columns that the schema types as `{[key: string]: unknown}`: a format's
 *    `definition`, a video's `review`, a weekly report's `rankings` and `decisions`. These are
 *    read through the `read*` functions below, which accept anything and keep what fits.
 */
import { isRecord } from "./utils";

// ---- GET /api/profiles/{id}/accounts ----

export interface AccountState {
  platform: string;
  handle: string;
  connected: boolean;
  reauth_required: boolean;
}

export interface AccountStatus {
  username: string;
  accounts: AccountState[];
  /** True when every platform the profile posts to is connected and needs no reconnecting. */
  ok: boolean;
}

// ---- GET /api/profiles/{id}/schedule ----

export interface ScheduleSlot {
  /** UTC, ISO 8601. */
  slot_at: string;
  /** The same moment with the profile's UTC offset. */
  local_time: string;
  format_id: string | null;
  format_name: string;
  video_id: string | null;
  /** A video status, or "planned" (upcoming, no video yet) or "none" (past, nothing was made). */
  status: string;
}

export interface Schedule {
  timezone: string;
  paused: boolean;
  upcoming: ScheduleSlot[];
  /** Newest first. */
  past: ScheduleSlot[];
}

// ---- GET /api/voices ----

export interface Voice {
  voice_id: string;
  name: string;
  labels: Record<string, string>;
  preview_url: string;
}

// ---- Metrics (analytics/ranking.py) ----

export interface VideoStats {
  video_id: string;
  idea: string;
  hook_id: string | null;
  published_at: string | null;
  views: number | null;
  completion_rate: number | null;
  skip_rate: number | null;
  profile_views: number | null;
  urls: string[];
}

export interface HookRanking {
  hook_id: string;
  text: string;
  status: string;
  videos: number;
  views_per_video: number | null;
  completion_rate: number | null;
  skip_rate: number | null;
  score: number;
}

export interface FormatRanking {
  format_id: string;
  name: string;
  status: string;
  is_test: boolean;
  cta_style: string;
  videos: number;
  total_posts: number;
  views_per_video: number | null;
  completion_rate: number | null;
  skip_rate: number | null;
  profile_views_per_video: number | null;
  score: number;
  rank: number;
}

export interface CtaComparison {
  cta_style: string;
  formats: string[];
  profile_views_per_video: number | null;
  views_per_video: number | null;
}

/** GET /api/profiles/{id}/metrics */
export interface ProfileMetrics {
  week_start: string;
  formats: (FormatRanking & { hooks: HookRanking[]; videos_this_week: VideoStats[] })[];
  cta_styles: CtaComparison[];
  note: string;
}

/** GET /api/formats/{id}/metrics */
export interface FormatMetrics {
  total_posts: number;
  hooks: HookRanking[];
  /** Newest first. */
  videos: VideoStats[];
}

// ---- GET /api/dashboard ----

export interface DashboardProfile {
  profile_id: string;
  profile_name: string;
  project_id: string;
  project_name: string;
  paused: boolean;
  live_formats: number;
  test_formats: number;
  next_slot: string | null;
  videos_by_status: Record<string, number>;
}

export interface Dashboard {
  profiles: DashboardProfile[];
  approvals_waiting: number;
}

// ---- Free-form JSON columns ----

function texts(value: unknown): string[] {
  if (typeof value === "string") return value.trim() ? [value] : [];
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string" && item.trim() !== "");
}

const text = (value: unknown): string => (typeof value === "string" ? value : "");

/** What the format research agent saves with a proposal (agents/tools.py, propose_format). */
export interface FormatDefinition {
  structure: string[];
  examples: string[];
  why: string;
  visual_style: string;
  cta_text: string;
}

export function readDefinition(definition: unknown): FormatDefinition {
  const source = isRecord(definition) ? definition : {};
  return {
    structure: texts(source.structure),
    examples: texts(source.examples),
    why: text(source.why),
    visual_style: text(source.visual_style),
    cta_text: text(source.cta_text),
  };
}

/** The review of a produced video (video/review.py, ReviewResult.as_dict). */
export interface VideoReview {
  passed: boolean;
  problems: string[];
  notes: string;
  /** "ai", or "technical" when code alone found the problems. */
  kind: string;
}

/** Null while the video has not been reviewed. */
export function readReview(review: unknown): VideoReview | null {
  if (!isRecord(review) || typeof review.passed !== "boolean") return null;
  return {
    passed: review.passed,
    problems: texts(review.problems),
    notes: text(review.notes),
    kind: text(review.kind),
  };
}

/** A weekly report's `rankings` (analytics/weekly.py). */
export interface ReportRankings {
  formats: FormatRanking[];
  cta_styles: CtaComparison[];
  note: string;
}

export function readRankings(rankings: unknown): ReportRankings {
  const source = isRecord(rankings) ? rankings : {};
  return {
    formats: (Array.isArray(source.formats) ? source.formats : []).filter(
      isRecord,
    ) as unknown as FormatRanking[],
    cta_styles: (Array.isArray(source.cta_styles) ? source.cta_styles : []).filter(
      isRecord,
    ) as unknown as CtaComparison[],
    note: text(source.note),
  };
}

/** One entry of a weekly report's `decisions` (analytics/weekly.py, apply_rule and _decide). */
export interface ReportDecision {
  type: string;
  name?: string;
  format_id?: string;
  weeks_behind?: number;
  is_test?: boolean;
  replaces?: string[];
  status?: string;
}

/** A decision as one plain sentence. */
export function describeDecision(decision: unknown): string {
  if (!isRecord(decision)) return String(decision);
  const { type, name, weeks_behind: weeks, is_test: isTest, replaces, status } = decision;
  const named = typeof name === "string" && name ? `"${name}"` : "A format";
  const count = typeof weeks === "number" ? weeks : 0;
  const weeksText = count === 1 ? "1 week" : `${count} weeks`;
  switch (type) {
    case "watch":
      return `${named} is clearly behind (${weeksText} in a row). It is being watched.`;
    case "replace":
      return `${named} was retired after ${weeksText} clearly behind.`;
    case "graduate":
      return `${named} won as a test format and became a normal live format.`;
    case "propose": {
      const replaced = texts(replaces);
      const what = isTest ? "A new test format" : "A replacement format";
      const why = replaced.length > 0 ? ` to replace ${replaced.join(", ")}` : "";
      const state = typeof status === "string" && status ? ` (${status})` : "";
      return `${what} is being proposed${why}${state}.`;
    }
    default:
      return typeof type === "string" ? `${type}: ${JSON.stringify(decision)}` : "";
  }
}
