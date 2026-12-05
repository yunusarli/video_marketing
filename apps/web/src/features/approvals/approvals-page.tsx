"use client";

import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";

import { Card } from "@/components/ui/card";
import { Alert, EmptyState, PageHeader, Spinner } from "@/components/ui/feedback";
import { FormatActions } from "@/features/formats/format-actions";
import { FormatDefinitionView } from "@/features/formats/format-definition";
import { FormatBadges, ctaLabel } from "@/features/formats/format-status";
import { Review, VideoPlayer } from "@/features/formats/video-card";
import { approvalsApi, keys, type Approval } from "@/lib/api";
import { formatPath, profilePath, projectPath } from "@/lib/navigation";

/** How often the list is asked for again while a format is being built. */
export const APPROVALS_POLL_MS = 10_000;

const linkClass = "underline-offset-2 hover:underline";

function ApprovalItem({ item, onChanged }: { item: Approval; onChanged: () => unknown }) {
  const { format, samples } = item;
  const formatHref = formatPath(format.project_id, format.profile_id, format.id);

  return (
    <Card>
      <article aria-label={format.name} className="flex flex-col gap-4 p-4">
        <header className="flex flex-col gap-1">
          <p className="text-xs text-ink-3">
            <Link href={projectPath(format.project_id)} className={linkClass}>
              {item.project_name}
            </Link>
            {" › "}
            <Link href={profilePath(format.project_id, format.profile_id)} className={linkClass}>
              {item.profile_name}
            </Link>
          </p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 className="text-base font-semibold text-ink">
              <Link href={formatHref} className={linkClass}>
                {format.name}
              </Link>
            </h2>
            <FormatBadges format={format} />
            <span className="text-xs text-ink-3">
              Call to action: {ctaLabel(format.cta_style)} ·{" "}
              {item.hooks === 1 ? "1 hook" : `${item.hooks} hooks`}
            </span>
          </div>
          {format.description && <p className="text-sm text-ink-2">{format.description}</p>}
        </header>

        <FormatDefinitionView definition={format.definition} />

        {samples.length > 0 && (
          <div>
            <p className="mb-2 text-2xs font-semibold tracking-wider text-ink-3 uppercase">
              Sample videos
            </p>
            <ul className="flex flex-wrap gap-4">
              {samples.map((sample) => (
                <li key={sample.id} className="flex w-44 flex-col gap-2">
                  <VideoPlayer video={sample} className="w-full" />
                  <p className="text-xs font-medium text-ink">{sample.idea || "Untitled video"}</p>
                  {sample.error && <p className="text-xs text-danger">{sample.error}</p>}
                  <Review review={sample.review} />
                </li>
              ))}
            </ul>
          </div>
        )}

        {format.status === "building" ? (
          <p role="status" className="text-sm text-ink-2">
            This format is being built: hooks, a template and sample videos are made in the
            background. It moves on by itself when the samples are ready.{" "}
            <Link href={formatHref} className="text-accent-ink underline underline-offset-2">
              Open the format
            </Link>
          </p>
        ) : (
          <>
            {format.status === "awaiting_approval" && (
              <p className="text-sm text-ink-2">
                Approving makes the format live: it posts to the real accounts on its own, from the
                next slot.
              </p>
            )}
            <FormatActions format={format} onChanged={onChanged} />
          </>
        )}
      </article>
    </Card>
  );
}

/** Everything that waits for the owner: proposals, builds in progress and formats to approve. */
export function ApprovalsPage({
  pollMs = APPROVALS_POLL_MS,
}: {
  /** Polling interval in milliseconds; 0 switches polling off. */
  pollMs?: number;
}) {
  const { mutate } = useSWRConfig();
  const {
    data: items,
    error,
    isLoading,
    mutate: reload,
  } = useSWR(keys.approvals, approvalsApi.list, {
    refreshInterval: (latest) =>
      latest?.some((item) => item.format.status === "building") ? pollMs : 0,
  });

  const changed = async () => {
    await reload();
    void mutate(keys.dashboard);
  };

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Approvals"
        description="Formats the agents proposed or built. Nothing goes live without your approval."
      />
      {isLoading && <Spinner label="Loading approvals" />}
      {error && !items && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "The approvals could not be loaded."}
        </Alert>
      )}
      {items?.length === 0 && (
        <EmptyState title="Nothing is waiting for you">
          New format proposals and finished builds show up here.
        </EmptyState>
      )}
      {items?.map((item) => (
        <ApprovalItem key={item.format.id} item={item} onChanged={changed} />
      ))}
    </div>
  );
}
