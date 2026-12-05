"use client";

import { useEffect, useRef } from "react";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { keys, videosApi } from "@/lib/api";
import { useAction } from "@/lib/use-action";

import { isVideoInProgress } from "./format-status";
import type { FormatIds } from "./use-format";
import { VideoCard } from "./video-card";

/** How often the list is asked for again while a video is being produced or posted. */
export const VIDEO_POLL_MS = 5_000;

/** The videos of one format, newest first, with the button that orders a sample. */
export function FormatVideos({
  formatId,
  pollMs = VIDEO_POLL_MS,
}: FormatIds & {
  /** Polling interval in milliseconds; 0 switches polling off. */
  pollMs?: number;
}) {
  const {
    data: videos,
    error,
    isLoading,
    mutate,
  } = useSWR(keys.videos(formatId), () => videosApi.listForFormat(formatId), {
    // Poll only while something is still moving.
    refreshInterval: (latest) =>
      latest?.some((video) => isVideoInProgress(video.status)) ? pollMs : 0,
  });
  const action = useAction("The sample could not be ordered.");
  const working = videos?.filter((video) => isVideoInProgress(video.status)).length ?? 0;

  // A link such as …/formats/{id}#video-{id} (from the schedule or a notification) points at a
  // card that exists only once the list has loaded, so the browser cannot scroll to it itself.
  const scrolled = useRef(false);
  const loaded = videos !== undefined;
  useEffect(() => {
    if (!loaded || scrolled.current) return;
    scrolled.current = true;
    const id = window.location.hash.slice(1);
    if (id.startsWith("video-")) document.getElementById(id)?.scrollIntoView?.({ block: "start" });
  }, [loaded]);

  const orderSample = () =>
    action.run("sample", async () => {
      await videosApi.sample(formatId);
      await mutate();
    });

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-3" role="status">
          {working > 0
            ? `${working === 1 ? "1 video is" : `${working} videos are`} in progress. This page updates on its own.`
            : "Newest first. A sample is produced in the background and is never posted on its own."}
        </p>
        <Button variant="primary" busy={action.busy === "sample"} onClick={orderSample}>
          Produce a sample
        </Button>
      </div>
      {action.error && <Alert tone="danger">{action.error}</Alert>}

      {isLoading && <Spinner label="Loading videos" />}
      {error && !videos && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "The videos could not be loaded."}
        </Alert>
      )}
      {videos?.length === 0 && (
        <EmptyState title="No videos yet">
          Produce a sample to see what this format looks like. Scheduled videos appear here too.
        </EmptyState>
      )}
      {videos?.map((video) => (
        <VideoCard key={video.id} video={video} onChanged={() => mutate()} />
      ))}
    </div>
  );
}
