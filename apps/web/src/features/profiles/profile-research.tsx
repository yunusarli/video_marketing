"use client";

import Link from "next/link";
import { useCallback } from "react";
import useSWR, { useSWRConfig } from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import { ChatLayout, chatPanelClass } from "@/components/chat/chat-layout";
import type { TurnSummary } from "@/components/chat/chat-state";
import { Section } from "@/components/ui/card";
import { Alert, Spinner } from "@/components/ui/feedback";
import { FormatActions } from "@/features/formats/format-actions";
import { FormatDefinitionView } from "@/features/formats/format-definition";
import { FormatBadges, ctaLabel } from "@/features/formats/format-status";
import { FindingsList } from "@/features/research/findings-list";
import { keys, profilesApi } from "@/lib/api";
import { formatPath } from "@/lib/navigation";

import { useFormats } from "./use-profile";

/** The format research agent, the candidate formats it proposed and the profile's findings. */
export function ProfileResearch({
  projectId,
  profileId,
}: {
  projectId: string;
  profileId: string;
}) {
  const { mutate } = useSWRConfig();
  const {
    data: findings,
    error: findingsError,
    mutate: reloadFindings,
  } = useSWR(keys.profileFindings(profileId), () => profilesApi.findings(profileId));
  const { data: formats, error: formatsError, mutate: reloadFormats } = useFormats(profileId);
  const candidates = formats?.filter((format) => format.status === "candidate");

  const formatsChanged = useCallback(async () => {
    await reloadFormats();
    void mutate(keys.approvals);
    void mutate(keys.dashboard);
  }, [mutate, reloadFormats]);

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length === 0) return;
      // The agent's tools save findings and propose formats.
      void reloadFindings();
      void formatsChanged();
    },
    [formatsChanged, reloadFindings],
  );

  return (
    <ChatLayout
      chat={
        <AgentChat
          role="format_research"
          scope={{ profileId }}
          title="Format research agent"
          description="Studies what works in this niche and proposes video formats for this profile."
          placeholder="Ask for format ideas, or paste links to videos you like…"
          emptyState={
            <p>
              Ask the agent to research formats for this profile. Each proposal shows up as a
              candidate that you build or reject.
            </p>
          }
          suggestions={[
            "Research what works in our niche and propose two formats.",
            "Propose a test format that is different from what we have.",
          ]}
          onTurnComplete={onTurnComplete}
          className={chatPanelClass}
        />
      }
    >
      <Section
        title="Candidate formats"
        description="Proposals that are not built yet. Building makes hooks, a template and sample videos."
        bodyClassName="p-0"
      >
        {formatsError && !formats && (
          <Alert tone="danger" className="m-4">
            {formatsError instanceof Error
              ? formatsError.message
              : "The formats could not be loaded."}
          </Alert>
        )}
        {!formats && !formatsError && <Spinner label="Loading candidates" className="p-4" />}
        {candidates?.length === 0 && (
          <p className="p-4 text-sm text-ink-3">
            <span className="font-medium text-ink">No candidates right now</span>
            <br />
            Formats that are being built or wait for your approval are on the Approvals page.
          </p>
        )}
        {candidates && candidates.length > 0 && (
          <ul className="divide-y divide-line">
            {candidates.map((format) => (
              <li key={format.id} aria-label={format.name} className="flex flex-col gap-3 p-4">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <Link
                    href={formatPath(projectId, profileId, format.id)}
                    className="text-sm font-medium text-ink underline-offset-2 hover:underline"
                  >
                    {format.name}
                  </Link>
                  <FormatBadges format={format} />
                  <span className="text-xs text-ink-3">
                    Call to action: {ctaLabel(format.cta_style)}
                  </span>
                </div>
                {format.description && <p className="text-sm text-ink-2">{format.description}</p>}
                <FormatDefinitionView definition={format.definition} />
                <FormatActions format={format} onChanged={formatsChanged} />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Findings" description="What this profile's agents learned, by category.">
        <FindingsList
          findings={findings}
          error={findingsError}
          onChanged={() => reloadFindings()}
          emptyHint="Ask the format research agent; what it learns is saved here."
        />
      </Section>
    </ChatLayout>
  );
}
