import type { Asset, ChatDetail, Notification, Project } from "@/lib/api";

export const project: Project = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Amora",
  category: "Dating",
  website_url: "https://amora.example",
  play_store_url: "https://play.google.com/store/apps/details?id=amora",
  app_store_url: "",
  notes: "AI dating coach.",
  profile: {},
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
