"use client";

import { useCallback } from "react";
import useSWR from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import { ChatLayout, chatPanelClass } from "@/components/chat/chat-layout";
import type { TurnSummary } from "@/components/chat/chat-state";
import { Markdown } from "@/components/chat/markdown";
import { Card, Section } from "@/components/ui/card";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { keys, profilesApi, type WeeklyReport } from "@/lib/api";
import { describeDecision, readRankings, type ProfileMetrics } from "@/lib/api-shapes";

import { CtaTable, FormatRankingTable, HookRankingTable } from "./metrics-tables";

interface Ids {
  projectId: string;
  profileId: string;
}

const day = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" });

/** "2026-11-30" → "Nov 30, 2026", without shifting the date into the browser's zone. */
function formatDay(isoDate: string): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? isoDate : day.format(date);
}

const subheading = "px-4 pt-4 pb-1 text-2xs font-semibold tracking-wider text-ink-3 uppercase";

function CurrentMetrics({ metrics, ids }: { metrics: ProfileMetrics; ids: Ids }) {
  if (metrics.formats.length === 0) {
    return (
      <p className="p-4 text-sm text-ink-3">
        {metrics.note || "No metrics are available for this week."}
      </p>
    );
  }
  return (
    <div className="flex flex-col pb-2">
      <p className={subheading}>Formats ranked</p>
      <FormatRankingTable label="Formats ranked" rows={metrics.formats} {...ids} />
      {metrics.cta_styles.length > 0 && (
        <>
          <p className={subheading}>Call-to-action comparison</p>
          <CtaTable rows={metrics.cta_styles} />
        </>
      )}
      {metrics.formats
        .filter((format) => format.hooks.length > 0)
        .map((format) => (
          <div key={format.format_id}>
            <p className={subheading}>Hooks of {format.name} (all time)</p>
            <HookRankingTable label={`Hooks of ${format.name}`} hooks={format.hooks} />
          </div>
        ))}
    </div>
  );
}

function ReportCard({ report, ids }: { report: WeeklyReport; ids: Ids }) {
  const rankings = readRankings(report.rankings);
  return (
    <Card>
      <article className="flex flex-col gap-4 p-4">
        <h2 className="text-sm font-semibold text-ink">Week of {formatDay(report.week_start)}</h2>
        {report.summary && <Markdown className="text-sm text-ink">{report.summary}</Markdown>}

        <div>
          <p className="mb-1 text-2xs font-semibold tracking-wider text-ink-3 uppercase">
            Rankings
          </p>
          {rankings.formats.length === 0 ? (
            <p className="text-sm text-ink-3">
              {rankings.note || "No metrics were available for this week."}
            </p>
          ) : (
            <FormatRankingTable label="Rankings" rows={rankings.formats} {...ids} />
          )}
        </div>

        <div>
          <p className="mb-1 text-2xs font-semibold tracking-wider text-ink-3 uppercase">
            Decisions
          </p>
          {report.decisions.length === 0 ? (
            <p className="text-sm text-ink-3">No decisions this week.</p>
          ) : (
            <ul className="list-disc space-y-1 pl-4 text-sm text-ink marker:text-ink-3">
              {report.decisions.map((decision, index) => (
                <li key={index}>{describeDecision(decision)}</li>
              ))}
            </ul>
          )}
        </div>
      </article>
    </Card>
  );
}

/** Weekly reports, the current numbers and the analytics agent of one profile. */
export function ProfileReports({ projectId, profileId }: Ids) {
  const ids = { projectId, profileId };
  const {
    data: metrics,
    error: metricsError,
    mutate: reloadMetrics,
  } = useSWR(keys.profileMetrics(profileId), () => profilesApi.metrics(profileId));
  const {
    data: reports,
    error: reportsError,
    mutate: reloadReports,
  } = useSWR(keys.reports(profileId), () => profilesApi.reports(profileId));
  const newestFirst = reports
    ? [...reports].sort((a, b) => b.week_start.localeCompare(a.week_start))
    : undefined;

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length === 0) return;
      void reloadMetrics();
      void reloadReports();
    },
    [reloadMetrics, reloadReports],
  );

  return (
    <ChatLayout
      chat={
        <AgentChat
          role="analytics"
          scope={{ profileId }}
          title="Analytics agent"
          description="Reads this profile's numbers and explains what is working."
          placeholder="Ask about formats, hooks or a single video…"
          emptyState={<p>Ask the agent why a format is ahead, or which hooks to retire.</p>}
          suggestions={["Which format is doing best, and why?", "Which hooks should we retire?"]}
          onTurnComplete={onTurnComplete}
          className={chatPanelClass}
        />
      }
    >
      <Section
        title="Current metrics"
        description={
          metrics
            ? `Week of ${formatDay(metrics.week_start)}, the latest finished week.`
            : undefined
        }
        bodyClassName="p-0"
      >
        {metricsError && !metrics && (
          <Alert tone="danger" className="m-4">
            {metricsError instanceof Error
              ? metricsError.message
              : "The metrics could not be loaded."}
          </Alert>
        )}
        {!metrics && !metricsError && <Spinner label="Loading metrics" className="p-4" />}
        {metrics && <CurrentMetrics metrics={metrics} ids={ids} />}
      </Section>

      <div className="flex flex-col gap-3">
        <h2 className="text-sm font-semibold text-ink">Weekly reports</h2>
        {reportsError && !reports && (
          <Alert tone="danger">
            {reportsError instanceof Error
              ? reportsError.message
              : "The reports could not be loaded."}
          </Alert>
        )}
        {!reports && !reportsError && <Spinner label="Loading reports" />}
        {newestFirst?.length === 0 && (
          <EmptyState title="No weekly report yet">
            A report is written every week once videos have been posted and measured.
          </EmptyState>
        )}
        {newestFirst?.map((report) => (
          <ReportCard key={report.id} report={report} ids={ids} />
        ))}
      </div>
    </ChatLayout>
  );
}
