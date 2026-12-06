"use client";

import { ExternalLink, RotateCw, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/ui/confirm-button";
import { Alert, Badge } from "@/components/ui/feedback";
import { Table, Td, Th } from "@/components/ui/table";
import { videosApi, type Video, type VideoPost } from "@/lib/api";
import { readReview } from "@/lib/api-shapes";
import { useAction } from "@/lib/use-action";
import { formatDateTime, formatNumber, formatPercent, humanize, isHttpUrl } from "@/lib/utils";

import { VideoStatusBadge, isVideoInProgress } from "./format-status";

const PLATFORM_NAMES: Record<string, string> = {
  tiktok: "TikTok",
  instagram: "Instagram",
  youtube: "YouTube",
};
export const platformName = (platform: string) => PLATFORM_NAMES[platform] ?? humanize(platform);

const label = "mb-1 text-2xs font-semibold tracking-wider text-ink-3 uppercase";

/** The file of a video, or a line saying why there is none. Portrait, as the videos are. */
export function VideoPlayer({ video, className }: { video: Video; className?: string }) {
  const title = video.idea || "Untitled video";
  if (!video.url) {
    return (
      <div
        className={`flex aspect-[9/16] items-center justify-center rounded-md border border-dashed border-line-strong bg-subtle p-3 text-center text-xs text-ink-3 ${className ?? ""}`}
      >
        {isVideoInProgress(video.status)
          ? "The video is being produced. This page updates on its own."
          : "This video has no file."}
      </div>
    );
  }
  return (
    <video
      aria-label={`Video: ${title}`}
      src={video.url}
      controls
      playsInline
      preload="metadata"
      className={`aspect-[9/16] rounded-md bg-black ${className ?? ""}`}
    />
  );
}

export function Review({ review }: { review: unknown }) {
  const result = readReview(review);
  if (!result) return null;
  return (
    <div>
      <p className={label}>Review</p>
      <div className="flex flex-col gap-1 text-sm">
        <p className={result.passed ? "font-medium text-success" : "font-medium text-danger"}>
          {result.passed ? "Review passed" : "Review failed"}
          {result.kind === "technical" && (
            <span className="font-normal text-ink-3"> (technical check)</span>
          )}
        </p>
        {result.problems.length > 0 && (
          <ul className="list-disc space-y-0.5 pl-4 text-ink marker:text-ink-3">
            {result.problems.map((problem, index) => (
              <li key={index}>{problem}</li>
            ))}
          </ul>
        )}
        {result.notes && <p className="text-ink-2">{result.notes}</p>}
      </div>
    </div>
  );
}

function Posts({ posts }: { posts: VideoPost[] }) {
  if (posts.length === 0) return null;
  return (
    <div>
      <p className={label}>Posts</p>
      <Table
        label="Posts"
        className="rounded-md border border-line"
        head={
          <>
            <Th>Platform</Th>
            <Th>Status</Th>
            <Th numeric>Views</Th>
            <Th numeric>Likes</Th>
            <Th numeric>Comments</Th>
            <Th numeric>Shares</Th>
            <Th numeric>Completion</Th>
            <Th numeric>Skip rate</Th>
            <Th />
          </>
        }
      >
        {posts.map((post) => (
          <tr key={post.platform}>
            <Td className="font-medium">{platformName(post.platform)}</Td>
            <Td>
              <VideoStatusBadge status={post.status} />
              {post.error && <p className="mt-1 text-xs text-danger">{post.error}</p>}
              {post.status === "scheduled" && post.scheduled_at && (
                <p className="mt-1 text-xs text-ink-3">for {formatDateTime(post.scheduled_at)}</p>
              )}
            </Td>
            <Td numeric>{formatNumber(post.views)}</Td>
            <Td numeric>{formatNumber(post.likes)}</Td>
            <Td numeric>{formatNumber(post.comments)}</Td>
            <Td numeric>{formatNumber(post.shares)}</Td>
            <Td numeric>{formatPercent(post.completion_rate)}</Td>
            <Td numeric>{formatPercent(post.skip_rate)}</Td>
            <Td numeric>
              {isHttpUrl(post.post_url) && (
                <a
                  href={post.post_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-accent-ink underline underline-offset-2"
                >
                  Open post
                  <ExternalLink aria-hidden className="size-3" />
                </a>
              )}
            </Td>
          </tr>
        ))}
      </Table>
    </div>
  );
}

/**
 * One video: the file, what was written for it, how the review went, where it was posted and
 * what can be done with it.
 */
export function VideoCard({ video, onChanged }: { video: Video; onChanged: () => unknown }) {
  const action = useAction();
  const title = video.idea || "Untitled video";
  const canRetry = video.status === "failed" || video.status === "skipped";
  const canPublish = video.status === "reviewed" && video.url !== "";
  const canDelete = video.status !== "scheduled" && video.status !== "published";

  const run = (name: string, call: () => Promise<unknown>) =>
    action.run(name, async () => {
      await call();
      await onChanged();
    });

  return (
    <article
      id={`video-${video.id}`}
      aria-label={title}
      className="grid scroll-mt-16 gap-4 rounded-lg border border-line bg-surface p-4 shadow-card sm:grid-cols-[11rem_minmax(0,1fr)]"
    >
      <VideoPlayer video={video} className="w-full max-w-44" />

      <div className="flex min-w-0 flex-col gap-3">
        <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <h3 className="text-sm font-semibold text-ink">{title}</h3>
          <VideoStatusBadge status={video.status} />
          {video.is_sample && <Badge tone="accent">Sample</Badge>}
          <span className="text-xs text-ink-3">
            {video.slot_at
              ? `Slot ${formatDateTime(video.slot_at)}`
              : `Made ${formatDateTime(video.created_at)}`}
            {video.duration_seconds !== null && ` · ${Math.round(video.duration_seconds)} s`}
            {video.template_version !== null && ` · template v${video.template_version}`}
            {video.attempts > 1 && ` · ${video.attempts} attempts`}
            {video.views !== null && ` · ${formatNumber(video.views)} views in total`}
          </span>
        </header>

        {video.error && (
          <Alert tone="danger" title="This video failed">
            {video.error}
          </Alert>
        )}

        {video.script && (
          <div>
            <p className={label}>Script</p>
            <p className="text-sm whitespace-pre-wrap text-ink">{video.script}</p>
          </div>
        )}
        {(video.caption || video.hashtags.length > 0) && (
          <div>
            <p className={label}>Caption</p>
            <p className="text-sm whitespace-pre-wrap text-ink">{video.caption}</p>
            {video.hashtags.length > 0 && (
              <p className="mt-0.5 text-xs text-ink-3">
                Hashtags: {video.hashtags.map((tag) => `#${tag.replace(/^#/, "")}`).join(" ")}
              </p>
            )}
          </div>
        )}
        <Review review={video.review} />
        <Posts posts={video.posts} />

        {(canRetry || canPublish || canDelete) && (
          <div className="flex flex-wrap items-center gap-1.5">
            {canRetry && (
              <Button
                size="sm"
                busy={action.busy === "retry"}
                onClick={() => run("retry", () => videosApi.retry(video.id))}
              >
                <RotateCw aria-hidden className="size-3.5" />
                Retry
              </Button>
            )}
            {canPublish && (
              <ConfirmButton
                variant="primary"
                confirmVariant="primary"
                confirmLabel="Yes, publish"
                warning="This posts to the real accounts of this profile, now."
                busy={action.busy === "publish"}
                onConfirm={() => run("publish", () => videosApi.publish(video.id))}
              >
                Publish now
              </ConfirmButton>
            )}
            {canDelete && (
              <ConfirmButton
                confirmLabel="Confirm delete"
                aria-label={`Delete ${title}`}
                busy={action.busy === "delete"}
                onConfirm={() => run("delete", () => videosApi.remove(video.id))}
              >
                <Trash2 aria-hidden className="size-3.5" />
                Delete
              </ConfirmButton>
            )}
          </div>
        )}
        {action.error && <Alert tone="danger">{action.error}</Alert>}
      </div>
    </article>
  );
}
