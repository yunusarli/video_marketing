"use client";

import Link from "next/link";
import useSWR from "swr";

import { buttonClass } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Badge, Spinner } from "@/components/ui/feedback";
import { Table, Td, Th } from "@/components/ui/table";
import { dashboardApi, keys } from "@/lib/api";
import type { DashboardProfile } from "@/lib/api-shapes";
import { profilePath } from "@/lib/navigation";
import { formatDateTime, humanize } from "@/lib/utils";

/** How often the summary is asked for again, in milliseconds. */
export const DASHBOARD_POLL_MS = 60_000;

/** The dashboard summary, shared by the projects page and the sidebar's approvals count. */
export function useDashboard() {
  return useSWR(keys.dashboard, dashboardApi.read, { refreshInterval: DASHBOARD_POLL_MS });
}

const STATUS_ORDER = [
  "published",
  "scheduled",
  "reviewed",
  "rendered",
  "voiced",
  "scripted",
  "planned",
  "failed",
  "skipped",
];

function liveFormats({ live_formats: live, test_formats: tests }: DashboardProfile): string {
  if (live === 0 && tests === 0) return "No live format";
  return tests > 0 ? `${live} live, ${tests} test` : `${live} live`;
}

function videosByStatus(counts: Record<string, number>): string {
  const rank = (status: string) => {
    const index = STATUS_ORDER.indexOf(status);
    return index === -1 ? STATUS_ORDER.length : index;
  };
  const parts = Object.entries(counts)
    .filter(([, count]) => count > 0)
    .sort(([a], [b]) => rank(a) - rank(b))
    .map(([status, count]) => `${count} ${humanize(status).toLowerCase()}`);
  return parts.length > 0 ? parts.join(", ") : "No videos yet";
}

/** One row per profile across all projects: what is live, what is next, how videos went. */
export function DashboardSummary() {
  const { data, error } = useDashboard();
  const waiting = data?.approvals_waiting ?? 0;

  return (
    <Section
      title="Profiles at a glance"
      description="Every profile of every project."
      actions={
        waiting > 0 && (
          <Link href="/approvals" className={buttonClass("primary", "sm")}>
            {waiting === 1 ? "1 format waits for you" : `${waiting} formats wait for you`}
          </Link>
        )
      }
      bodyClassName="p-0"
    >
      {/* Not an alert: the projects list above is what this page is for. */}
      {error && !data && <p className="p-4 text-sm text-ink-3">The summary could not be loaded.</p>}
      {!data && !error && <Spinner label="Loading summary" className="p-4" />}
      {data?.profiles.length === 0 && (
        <p className="p-4 text-sm text-ink-3">
          No profiles yet. Open a project and add one under Profiles.
        </p>
      )}
      {data && data.profiles.length > 0 && (
        <Table
          label="Profiles"
          head={
            <>
              <Th>Profile</Th>
              <Th>Live formats</Th>
              <Th>Next post</Th>
              <Th>Videos</Th>
            </>
          }
        >
          {data.profiles.map((row) => {
            const href = profilePath(row.project_id, row.profile_id);
            return (
              <tr key={row.profile_id}>
                <Td>
                  <span className="flex flex-wrap items-center gap-1.5">
                    <Link href={href} className="font-medium underline-offset-2 hover:underline">
                      {row.profile_name}
                    </Link>
                    {row.paused && <Badge tone="warning">Paused</Badge>}
                  </span>
                  <span className="block text-xs text-ink-3">{row.project_name}</span>
                </Td>
                <Td className="whitespace-nowrap">{liveFormats(row)}</Td>
                <Td className="whitespace-nowrap">
                  {row.next_slot ? (
                    <Link href={`${href}/schedule`} className="underline-offset-2 hover:underline">
                      <time dateTime={row.next_slot}>{formatDateTime(row.next_slot)}</time>
                    </Link>
                  ) : (
                    <span className="text-ink-3">–</span>
                  )}
                </Td>
                <Td className="text-ink-2">{videosByStatus(row.videos_by_status)}</Td>
              </tr>
            );
          })}
        </Table>
      )}
    </Section>
  );
}
