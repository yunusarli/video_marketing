"use client";

import { useCallback } from "react";
import { useSWRConfig } from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import type { TurnSummary } from "@/components/chat/chat-state";
import { Section } from "@/components/ui/card";
import { keys } from "@/lib/api";

import { ProfileView, isProfileEmpty } from "./profile-view";
import { useProject } from "./use-project";

/** The intake chat next to the profile it writes, so a correction shows up as it is saved. */
export function ProjectIntake({ projectId }: { projectId: string }) {
  const { mutate } = useSWRConfig();
  const { data: project } = useProject(projectId);

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length > 0) {
        // The agent's tools write to the project (profile, sometimes the category).
        void mutate(keys.project(projectId));
        void mutate(keys.projects);
      }
      if (turn.failed) {
        // A failed turn raises a notification on the server.
        void mutate(keys.unreadCount);
        void mutate(keys.notifications);
      }
    },
    [mutate, projectId],
  );

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <AgentChat
        role="intake"
        scope={{ projectId }}
        title="Intake agent"
        description="Reads the website and store listings and writes the project profile."
        placeholder="Describe the app, or tell the agent what to correct…"
        emptyState={
          <p>
            Ask the agent to read the links in App info and build the profile. Afterwards, correct
            anything it got wrong in plain words.
          </p>
        }
        suggestions={[
          "Read the website and store listings and build the project profile.",
          "What is still missing from the profile?",
        ]}
        onTurnComplete={onTurnComplete}
        className="h-[calc(100dvh-14rem)] min-h-[26rem] xl:sticky xl:top-16"
      />

      <Section title="Project profile" description="Updates when the agent saves a change.">
        {!project || isProfileEmpty(project.profile) ? (
          <p className="text-sm text-ink-3">
            Nothing saved yet. The profile appears here once the agent has written it.
          </p>
        ) : (
          <ProfileView profile={project.profile} />
        )}
      </Section>
    </div>
  );
}
