import type {
  Approval,
  Asset,
  ChatDetail,
  Finding,
  Format,
  Hook,
  Notification,
  Profile,
  Project,
  Video,
  WeeklyReport,
} from "@/lib/api";
import type {
  AccountStatus,
  Dashboard,
  FormatMetrics,
  ProfileMetrics,
  Schedule,
  Voice,
} from "@/lib/api-shapes";

export const project: Project = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Amora",
  category: "Dating",
  website_url: "https://amora.example",
  play_store_url: "https://play.google.com/store/apps/details?id=amora",
  app_store_url: "",
  notes: "AI dating coach.",
  profile: {},
  repo_url: "",
  repo_branch: "",
  repo_state: "none",
  repo_commit: "",
  repo_fetched_at: null,
  repo_error: "",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

export const profile = {
  summary: "An AI coach that helps people write better dating messages.",
  audience: "Singles aged 22 to 35",
  features: ["Reply suggestions", "Profile review"],
  selling_points: ["Works with every dating app"],
  brand: { colors: ["#FF6B6B", "Deep navy (#1B1F3B)"], fonts: ["Inter"] },
  launch_markets: ["US", "UK"],
};

export const asset: Asset = {
  id: "22222222-2222-4222-8222-222222222222",
  kind: "screenshot",
  filename: "chat.png",
  content_type: "image/png",
  size: 204800,
  caption: "Chat screen",
  url: "http://localhost:8000/api/files/projects/p/assets/a.png?token=t",
  created_at: "2026-12-05T10:00:00Z",
};

export const emptyChat: ChatDetail = {
  id: "33333333-3333-4333-8333-333333333333",
  role: "intake",
  project_id: project.id,
  profile_id: null,
  format_id: null,
  status: "idle",
  messages: [],
};

export function notification(overrides: Partial<Notification> = {}): Notification {
  return {
    id: "44444444-4444-4444-8444-444444444444",
    project_id: project.id,
    profile_id: null,
    kind: "agent_error",
    severity: "error",
    title: "The intake agent failed",
    body: "Claude is not configured.",
    link: "",
    read_at: null,
    resolved_at: null,
    created_at: "2026-12-05T10:00:00Z",
    ...overrides,
  };
}

// ---- Second pass: profiles, formats, hooks, videos, findings, reports ----

/** A social profile (the project's structured profile above is a different thing). */
export const socialProfile: Profile = {
  id: "55555555-5555-4555-8555-555555555555",
  project_id: project.id,
  upload_post_username: "amora_us",
  name: "Amora US",
  country: "US",
  timezone: "America/New_York",
  posts_per_day: 2,
  post_times: ["09:00", "18:00"],
  platforms: ["instagram", "tiktok"],
  test_slot_share: 4,
  voice_id: "voice-1",
  paused: false,
  created_at: "2026-12-02T10:00:00Z",
};

export const voices: Voice[] = [
  { voice_id: "voice-1", name: "Rachel", labels: { accent: "american" }, preview_url: "" },
  { voice_id: "voice-2", name: "Adam", labels: {}, preview_url: "" },
];

export const accountsOk: AccountStatus = {
  username: "amora_us",
  ok: true,
  accounts: [
    { platform: "instagram", handle: "amora.app", connected: true, reauth_required: false },
    { platform: "tiktok", handle: "amora", connected: true, reauth_required: false },
  ],
};

export function format(overrides: Partial<Format> = {}): Format {
  return {
    id: "66666666-6666-4666-8666-666666666666",
    project_id: project.id,
    profile_id: socialProfile.id,
    name: "Storytime",
    description: "A first-person dating story with a twist.",
    cta_style: "caption",
    definition: {},
    status: "live",
    is_test: false,
    paused: false,
    current_template_version: 2,
    weeks_behind: 0,
    approved_at: "2026-12-03T10:00:00Z",
    retired_at: null,
    created_at: "2026-12-02T12:00:00Z",
    ...overrides,
  };
}

export function hook(overrides: Partial<Hook> = {}): Hook {
  return {
    id: "77777777-7777-4777-8777-777777777777",
    format_id: format().id,
    text: "He replied after three days. Here is what I sent.",
    source: "research",
    status: "active",
    notes: "",
    use_count: 4,
    last_used_at: "2026-12-04T10:00:00Z",
    created_at: "2026-12-02T13:00:00Z",
    ...overrides,
  };
}

export function video(overrides: Partial<Video> = {}): Video {
  return {
    id: "88888888-8888-4888-8888-888888888888",
    project_id: project.id,
    profile_id: socialProfile.id,
    format_id: format().id,
    hook_id: hook().id,
    status: "reviewed",
    is_sample: true,
    slot_at: null,
    idea: "The three-day reply",
    script: "He left me on read for three days.",
    caption: "Would you reply? #dating",
    hashtags: ["dating"],
    template_version: 2,
    duration_seconds: 21.5,
    review: { passed: true, problems: [], notes: "Clean.", kind: "ai" },
    attempts: 1,
    error: "",
    url: "http://localhost:8000/api/files/videos/v.mp4?token=t",
    views: null,
    posts: [],
    created_at: "2026-12-05T09:00:00Z",
    ...overrides,
  };
}

export function finding(overrides: Partial<Finding> = {}): Finding {
  return {
    id: "99999999-9999-4999-8999-999999999999",
    project_id: project.id,
    profile_id: null,
    format_id: null,
    agent_role: "competitor",
    category: "competitors",
    title: "Rizz posts storytime videos daily",
    body: "Their best videos open with a screenshot of a chat.",
    sources: ["https://www.tiktok.com/@rizz/video/1"],
    data: {},
    created_at: "2026-12-05T08:00:00Z",
    ...overrides,
  };
}

export function chatFor(
  role: string,
  scope: { project_id?: string; profile_id?: string; format_id?: string } = {},
): ChatDetail {
  return {
    ...emptyChat,
    role,
    project_id: project.id,
    profile_id: scope.profile_id ?? null,
    format_id: scope.format_id ?? null,
  };
}

export const schedule: Schedule = {
  timezone: "America/New_York",
  paused: false,
  upcoming: [
    {
      slot_at: "2026-12-06T23:00:00+00:00",
      local_time: "2026-12-06T18:00:00-05:00",
      format_id: format().id,
      format_name: "Storytime",
      video_id: null,
      status: "planned",
    },
  ],
  past: [
    {
      slot_at: "2026-12-06T14:00:00+00:00",
      local_time: "2026-12-06T09:00:00-05:00",
      format_id: format().id,
      format_name: "Storytime",
      video_id: video().id,
      status: "published",
    },
    {
      slot_at: "2026-12-05T23:00:00+00:00",
      local_time: "2026-12-05T18:00:00-05:00",
      format_id: null,
      format_name: "",
      video_id: null,
      status: "none",
    },
  ],
};

const rankedFormat = {
  format_id: format().id,
  name: "Storytime",
  status: "live",
  is_test: false,
  cta_style: "caption",
  videos: 6,
  total_posts: 14,
  views_per_video: 12400,
  completion_rate: 0.412,
  skip_rate: 0.3,
  profile_views_per_video: 85,
  score: 1,
  rank: 1,
};

const rankedHook = {
  hook_id: hook().id,
  text: hook().text,
  status: "active",
  videos: 3,
  views_per_video: 15300,
  completion_rate: 0.45,
  skip_rate: null,
  score: 1,
};

export const profileMetrics: ProfileMetrics = {
  week_start: "2026-11-30",
  formats: [{ ...rankedFormat, hooks: [rankedHook], videos_this_week: [] }],
  cta_styles: [
    {
      cta_style: "caption",
      formats: ["Storytime"],
      profile_views_per_video: 85,
      views_per_video: 12400,
    },
  ],
  note: "",
};

export const formatMetrics: FormatMetrics = {
  total_posts: 14,
  hooks: [rankedHook],
  videos: [],
};

export const report: WeeklyReport = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  profile_id: socialProfile.id,
  week_start: "2026-11-30",
  rankings: {
    formats: [
      rankedFormat,
      { ...rankedFormat, format_id: "f2", name: "POV texts", rank: 2, score: 0.41 },
    ],
    cta_styles: profileMetrics.cta_styles,
  },
  decisions: [{ type: "watch", format_id: "f2", name: "POV texts", weeks_behind: 1 }],
  summary: "**Storytime** led the week.",
  created_at: "2026-12-07T06:00:00Z",
};

export function approval(overrides: Partial<Approval> = {}): Approval {
  return {
    format: format({ status: "awaiting_approval", approved_at: null }),
    project_name: "Amora",
    profile_name: "Amora US",
    hooks: 12,
    samples: [video()],
    ...overrides,
  };
}

export const dashboard: Dashboard = {
  approvals_waiting: 2,
  profiles: [
    {
      profile_id: socialProfile.id,
      profile_name: "Amora US",
      project_id: project.id,
      project_name: "Amora",
      paused: false,
      live_formats: 2,
      test_formats: 1,
      next_slot: "2026-12-06T23:00:00+00:00",
      videos_by_status: { published: 14, failed: 1 },
    },
  ],
};
