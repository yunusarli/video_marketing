"use client";

import { useCallback } from "react";
import { useSWRConfig } from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import type { TurnSummary } from "@/components/chat/chat-state";
import { keys } from "@/lib/api";

import type { FormatIds } from "./use-format";

/** The video agent of one format: it edits the template and produces samples on request. */
export function FormatChat({ formatId }: FormatIds) {
  const { mutate } = useSWRConfig();

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length === 0) return;
      // The agent's tools change the template (a new version) and may order videos.
      void mutate(keys.format(formatId));
      void mutate(keys.versions(formatId));
      void mutate(keys.videos(formatId));
    },
    [formatId, mutate],
  );

  return (
    <AgentChat
      role="video"
      scope={{ formatId }}
      title="Video agent"
      description="Shapes this format's template and script style. Ask for a change, then produce a sample to see it."
      placeholder="Say what to change in the videos of this format…"
      emptyState={
        <p>
          Describe what the videos of this format should look and sound like, or what to change.
          Earlier template versions stay available under Template.
        </p>
      }
      suggestions={[
        "Describe the current template and what a video looks like.",
        "Make the on-screen text larger and keep it inside the safe area.",
      ]}
      onTurnComplete={onTurnComplete}
      className="h-[calc(100dvh-16rem)] min-h-[26rem]"
    />
  );
}
