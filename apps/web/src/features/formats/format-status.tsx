import { Badge, type Tone } from "@/components/ui/feedback";
import type { Format } from "@/lib/api";
import { humanize } from "@/lib/utils";

/** Call-to-action styles, as the API names them, with the words shown to the owner. */
export const CTA_STYLES = [
  { value: "none", label: "None" },
  { value: "caption", label: "In the caption" },
  { value: "woven", label: "Woven into the script" },
  { value: "end_card", label: "End card" },
] as const;

export function ctaLabel(style: string): string {
  return CTA_STYLES.find((item) => item.value === style)?.label ?? humanize(style);
}

const formatTones: Record<string, Tone> = {
  candidate: "accent",
  building: "accent",
  awaiting_approval: "warning",
  live: "success",
  retired: "neutral",
  rejected: "neutral",
};

/** Status of a format, plus "Test" and "Paused" when they apply. */
export function FormatBadges({
  format,
}: {
  format: Pick<Format, "status" | "is_test" | "paused">;
}) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Badge tone={formatTones[format.status] ?? "neutral"}>{humanize(format.status)}</Badge>
      {format.is_test && <Badge tone="accent">Test</Badge>}
      {format.paused && <Badge tone="warning">Paused</Badge>}
    </span>
  );
}

/** Video statuses in which nothing more happens on its own. */
const FINAL_VIDEO_STATUSES = new Set(["reviewed", "published", "failed", "skipped"]);

/** True while the video is still being produced or posted, so its page should keep polling. */
export function isVideoInProgress(status: string): boolean {
  return !FINAL_VIDEO_STATUSES.has(status);
}

const videoTones: Record<string, Tone> = {
  planned: "neutral",
  scripted: "accent",
  voiced: "accent",
  rendered: "accent",
  reviewed: "success",
  scheduled: "accent",
  submitted: "accent",
  published: "success",
  failed: "danger",
  skipped: "warning",
  none: "neutral",
};

/** Status of a video, a post or a schedule slot. */
export function VideoStatusBadge({ status }: { status: string }) {
  const label = status === "none" ? "No video" : humanize(status);
  return <Badge tone={videoTones[status] ?? "neutral"}>{label}</Badge>;
}
