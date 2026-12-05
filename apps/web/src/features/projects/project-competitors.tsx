"use client";

import { useCallback } from "react";
import useSWR from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import { ChatLayout, chatPanelClass } from "@/components/chat/chat-layout";
import type { TurnSummary } from "@/components/chat/chat-state";
import { Section } from "@/components/ui/card";
import { FindingsList } from "@/features/research/findings-list";
import { findingsApi, keys } from "@/lib/api";

/** The competitor research agent next to the findings it saves for the whole project. */
export function ProjectCompetitors({ projectId }: { projectId: string }) {
  const {
    data: findings,
    error,
    mutate,
  } = useSWR(keys.projectFindings(projectId), () => findingsApi.listForProject(projectId));

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length > 0) void mutate();
    },
    [mutate],
  );

  return (
    <ChatLayout
      chat={
        <AgentChat
          role="competitor"
          scope={{ projectId }}
          title="Competitor research agent"
          description="Finds competing apps and how they market themselves on TikTok and Instagram."
          placeholder="Name a competitor, or ask the agent to find them…"
          emptyState={
            <p>
              Ask the agent to find the competitors of this app and what works for them. It saves
              what it learns as findings.
            </p>
          }
          suggestions={[
            "Find the main competitors and how they market on TikTok and Instagram.",
            "Which video formats work best for our competitors?",
          ]}
          onTurnComplete={onTurnComplete}
          className={chatPanelClass}
        />
      }
    >
      <Section
        title="Findings"
        description="Saved by the agent, grouped by category. Every agent of this project reads them."
      >
        <FindingsList
          findings={findings}
          error={error}
          onChanged={() => mutate()}
          emptyHint="Ask the competitor research agent; what it learns is saved here."
        />
      </Section>
    </ChatLayout>
  );
}
